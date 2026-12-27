"""SNMP polling and bounded syslog/trap ingestion."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import ipaddress
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.credentials import protect, unprotect
from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    ObservabilityPatternRule,
    ProbeWorker,
    SnmpProfile,
    SnmpSample,
    SnmpTrap,
    SyslogEvent,
    Target,
)
from app.schemas.observability import (
    PatternRuleWrite,
    SnmpProfileWrite,
)
from app.services.notifications import enqueue_initial_notifications

MAX_EVENTS_PER_PASS = 500
MAX_MESSAGE_BYTES = 4096
SNMP_OIDS = (
    ("1.3.6.1.2.1.1.3.0", "uptime"),
    ("1.3.6.1.2.1.25.3.3.1.2", "cpu"),
    ("1.3.6.1.2.1.25.2.2.0", "memory_total"),
    ("1.3.6.1.2.1.25.2.3.5.6", "memory_used"),
)
SYSLOG_TAG = re.compile(r"^([^: ]+)(?:\[([0-9]+)\])?:\s?(.*)$")


class ObservabilityError(Exception):
    pass


class ObservabilityNotFoundError(ObservabilityError):
    pass


class ObservabilityConflictError(ObservabilityError):
    pass


class ObservabilityInvalidError(ObservabilityError):
    pass


class ObservabilityService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        trap_allowlist: tuple[str, ...] = (),
        syslog_allowlist: tuple[str, ...] = (),
    ) -> None:
        self._session_factory = session_factory
        self._trap_allowlist = trap_allowlist
        self._syslog_allowlist = syslog_allowlist

    async def profiles(self) -> list[SnmpProfile]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(SnmpProfile).order_by(SnmpProfile.target_id)
                    )
                ).scalars()
            )

    async def save_profile(self, payload: SnmpProfileWrite) -> SnmpProfile:
        config: dict[str, str] = {}
        if payload.version == "v2c":
            config = {"community": payload.community or ""}
        else:
            config = {
                "username": payload.username or "",
                "auth_key": payload.auth_key or "",
                "privacy_key": payload.privacy_key or "",
                "auth_protocol": payload.auth_protocol,
                "privacy_protocol": payload.privacy_protocol,
            }
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, payload.target_id)
            if target is None:
                raise ObservabilityNotFoundError("target does not exist")
            if not _address_authorized(target.host_or_ip):
                raise ObservabilityInvalidError(
                    "SNMP target is outside an authorized local address scope"
                )
            row = await session.scalar(
                select(SnmpProfile).where(SnmpProfile.target_id == payload.target_id)
            )
            now = datetime.now(UTC)
            if row is None:
                row = SnmpProfile(
                    target_id=payload.target_id,
                    version=payload.version,
                    encrypted_config=protect(config),
                    port=payload.port,
                    interval_seconds=payload.interval_seconds,
                    enabled=payload.enabled,
                    next_poll_at=now,
                    last_poll_at=None,
                    last_error=None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.version = payload.version
                row.encrypted_config = protect(config)
                row.port = payload.port
                row.interval_seconds = payload.interval_seconds
                row.enabled = payload.enabled
                row.next_poll_at = now
                row.updated_at = now
            await session.flush()
            await session.refresh(row)
            return row

    async def delete_profile(self, profile_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(SnmpProfile, profile_id)
            if row is None:
                raise ObservabilityNotFoundError("SNMP profile does not exist")
            await session.delete(row)

    async def poll_due(self, now: datetime | None = None) -> int:
        moment = (now or datetime.now(UTC)).astimezone(UTC)
        async with session_scope(self._session_factory) as session:
            profiles = list(
                (
                    await session.execute(
                        select(SnmpProfile)
                        .where(
                            SnmpProfile.enabled.is_(True),
                            SnmpProfile.next_poll_at <= moment,
                        )
                        .order_by(SnmpProfile.next_poll_at, SnmpProfile.id)
                        .limit(100)
                        .with_for_update(skip_locked=True)
                    )
                ).scalars()
            )
            for profile in profiles:
                target = await session.get(Target, profile.target_id)
                if target is None:
                    continue
                try:
                    values = await asyncio.wait_for(
                        _poll_snmp(profile, target.host_or_ip, unprotect(profile.encrypted_config)),
                        timeout=12,
                    )
                except Exception as error:
                    profile.last_error = type(error).__name__
                    profile.last_poll_at = moment
                else:
                    profile.last_error = None
                    profile.last_poll_at = moment
                    session.add(
                        SnmpSample(
                            profile_id=profile.id,
                            target_id=target.id,
                            sampled_at=moment,
                            uptime_ticks=values.get("uptime"),
                            cpu_pct=values.get("cpu"),
                            memory_pct=values.get("memory"),
                            temperature_c=values.get("temperature"),
                            ups_status=values.get("ups_status"),
                            battery_pct=values.get("battery"),
                            interfaces_json=values.get("interfaces", []),
                            unknown_oids_json=values.get("unknown", []),
                        )
                    )
                profile.next_poll_at = moment + timedelta(seconds=profile.interval_seconds)
            return len(profiles)

    async def run_forever(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.poll_due()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=30)

    async def start_receivers(self) -> tuple[object | None, object | None]:
        loop = asyncio.get_running_loop()
        trap_transport = None
        syslog_transport = None
        try:
            trap_transport, _ = await loop.create_datagram_endpoint(
                lambda: _ObservabilityDatagramProtocol(
                    kind="trap",
                    service=self,
                ),
                local_addr=("0.0.0.0", 1162),
            )
        except OSError:
            trap_transport = None
        try:
            syslog_transport, _ = await loop.create_datagram_endpoint(
                lambda: _ObservabilityDatagramProtocol(
                    kind="syslog",
                    service=self,
                ),
                local_addr=("0.0.0.0", 1514),
            )
        except OSError:
            syslog_transport = None
        return trap_transport, syslog_transport

    async def ingest_syslog(self, source_ip: str, payload: bytes) -> SyslogEvent | None:
        if not _source_allowed(source_ip, self._syslog_allowlist):
            return None
        if len(payload) > MAX_MESSAGE_BYTES:
            payload = payload[:MAX_MESSAGE_BYTES]
        parsed = parse_syslog(payload)
        now = datetime.now(UTC)
        raw_hash = hashlib.sha256(payload).hexdigest()
        async with session_scope(self._session_factory) as session:
            target = await _target_for_address(session, source_ip)
            row = SyslogEvent(
                target_id=None if target is None else target.id,
                source_ip=source_ip,
                hostname=parsed["hostname"],
                facility=parsed["facility"],
                severity=parsed["severity"],
                program=parsed["program"],
                message=parsed["message"][:4096],
                raw_hash=raw_hash,
                received_at=now,
            )
            session.add(row)
            await session.flush()
            await self._apply_pattern(
                session,
                source_kind="syslog",
                target_id=row.target_id,
                source_ip=source_ip,
                text=row.message,
                now=now,
            )
            await session.refresh(row)
            return row

    async def ingest_trap(
        self,
        source_ip: str,
        oid: str,
        values: dict[str, object],
    ) -> SnmpTrap | None:
        if not _source_allowed(source_ip, self._trap_allowlist):
            return None
        normalized = normalize_oid(oid)
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            target = await _target_for_address(session, source_ip)
            recognized = normalized.startswith(
                ("1.3.6.1.6.3.", "1.3.6.1.2.1.", "1.3.6.1.4.1.")
            )
            row = SnmpTrap(
                target_id=None if target is None else target.id,
                source_ip=source_ip,
                normalized_oid=normalized,
                values_json=values,
                recognized=recognized,
                received_at=now,
            )
            session.add(row)
            await session.flush()
            await self._apply_pattern(
                session,
                source_kind="trap",
                target_id=row.target_id,
                source_ip=source_ip,
                text=f"{normalized} {values}",
                now=now,
            )
            await session.refresh(row)
            return row

    async def syslog_events(
        self,
        *,
        target_id: int | None = None,
        severity: int | None = None,
        source_ip: str | None = None,
        limit: int = 200,
    ) -> list[SyslogEvent]:
        async with session_scope(self._session_factory) as session:
            statement = select(SyslogEvent).order_by(
                SyslogEvent.received_at.desc(), SyslogEvent.id.desc()
            ).limit(min(limit, 1000))
            if target_id is not None:
                statement = statement.where(SyslogEvent.target_id == target_id)
            if severity is not None:
                statement = statement.where(SyslogEvent.severity == severity)
            if source_ip is not None:
                statement = statement.where(SyslogEvent.source_ip == source_ip)
            return list((await session.execute(statement)).scalars())

    async def traps(self, limit: int = 200) -> list[SnmpTrap]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(SnmpTrap)
                        .order_by(SnmpTrap.received_at.desc(), SnmpTrap.id.desc())
                        .limit(min(limit, 1000))
                    )
                ).scalars()
            )

    async def samples(self, target_id: int, limit: int = 200) -> list[SnmpSample]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(SnmpSample)
                        .where(SnmpSample.target_id == target_id)
                        .order_by(SnmpSample.sampled_at.desc())
                        .limit(min(limit, 1000))
                    )
                ).scalars()
            )

    async def pattern_rules(self) -> list[ObservabilityPatternRule]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(ObservabilityPatternRule).order_by(
                            ObservabilityPatternRule.name
                        )
                    )
                ).scalars()
            )

    async def create_pattern_rule(
        self, payload: PatternRuleWrite
    ) -> ObservabilityPatternRule:
        try:
            re.compile(payload.pattern)
        except re.error as error:
            raise ObservabilityInvalidError("Enter a valid regular expression") from error
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            if (
                payload.target_id is not None
                and await session.get(Target, payload.target_id) is None
            ):
                raise ObservabilityNotFoundError("target does not exist")
            row = ObservabilityPatternRule(
                name=payload.name,
                source_kind=payload.source_kind,
                pattern=payload.pattern,
                severity=payload.severity,
                target_id=payload.target_id,
                enabled=payload.enabled,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            return row

    async def delete_pattern_rule(self, rule_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ObservabilityPatternRule, rule_id)
            if row is None:
                raise ObservabilityNotFoundError("pattern rule does not exist")
            await session.delete(row)

    async def _apply_pattern(
        self,
        session: AsyncSession,
        *,
        source_kind: str,
        target_id: int | None,
        source_ip: str,
        text: str,
        now: datetime,
    ) -> None:
        if target_id is None:
            return
        rules = list(
            (
                await session.execute(
                    select(ObservabilityPatternRule).where(
                        ObservabilityPatternRule.enabled.is_(True),
                        ObservabilityPatternRule.source_kind == source_kind,
                        (
                            ObservabilityPatternRule.target_id.is_(None)
                            | (ObservabilityPatternRule.target_id == target_id)
                        ),
                    )
                )
            ).scalars()
        )
        target = await session.get(Target, target_id)
        if target is None:
            return
        worker_id = await session.scalar(
            select(ProbeWorker.id).where(ProbeWorker.status == "active").order_by(ProbeWorker.id)
        )
        worker_id = int(worker_id or 1)
        for rule in rules:
            if re.search(rule.pattern, text, re.IGNORECASE) is None:
                continue
            alert_rule = await session.scalar(
                select(AlertRule).where(AlertRule.name == f"observability:{rule.id}")
            )
            if alert_rule is None:
                alert_rule = AlertRule(
                    name=f"observability:{rule.id}",
                    metric="pattern_match",
                    operator="gte",
                    threshold_value=Decimal("1"),
                    baseline_multiplier=None,
                    window_seconds=60,
                    min_samples=1,
                    clear_window_seconds=60,
                    severity=rule.severity,
                    enabled=True,
                    description=f"{source_kind} pattern matched: {rule.pattern}",
                )
                session.add(alert_rule)
                await session.flush()
            dedup_key = f"observability:{rule.id}:{target_id}:{worker_id}"
            incident = await session.scalar(
                select(AlertIncident).where(
                    AlertIncident.dedup_key == dedup_key,
                    AlertIncident.resolved_at.is_(None),
                )
            )
            if incident is None:
                incident = AlertIncident(
                    rule_id=alert_rule.id,
                    target_id=target_id,
                    worker_id=worker_id,
                    state="firing",
                    opened_at=now,
                    resolved_at=None,
                    peak_value=Decimal("1"),
                    last_value=Decimal("1"),
                    sample_count=1,
                    suppressed=False,
                    suppressed_by=None,
                    dedup_key=dedup_key,
                    group_key=f"target:{target_id}",
                    last_seen_at=now,
                    escalation_tier=0,
                    notification_state="pending",
                )
                session.add(incident)
                await session.flush()
                enqueue_initial_notifications(
                    session,
                    incident,
                    alert_rule,
                    target,
                    value=1,
                    threshold=1,
                )
            else:
                incident.last_seen_at = now
                incident.sample_count += 1


def parse_syslog(payload: bytes) -> dict[str, Any]:
    text = payload.decode("utf-8", "replace").strip()[:4096]
    hostname = None
    facility = 1
    severity = 5
    program = None
    message = text

    if text.startswith("<"):
        end = text.find(">")
        if end > 1:
            try:
                priority = int(text[1:end])
            except ValueError:
                priority = 13
            facility = priority // 8
            severity = priority % 8
            text = text[end + 1 :]

    if text.startswith(("1 ",)):
        parts = text.split(" ", 6)
        if len(parts) >= 7:
            hostname = parts[2] if parts[2] != "-" else None
            program = parts[3] if parts[3] != "-" else None
            message = parts[6].strip()
    else:
        match = re.match(r"^([A-Z][a-z]{2}\s+\d+\s+\d\d:\d\d:\d\d)\s+(\S+)\s+(.*)$", text)
        if match:
            hostname = match.group(2)
            remainder = match.group(3)
            tag_match = SYSLOG_TAG.match(remainder)
            if tag_match:
                program = tag_match.group(1)
                message = tag_match.group(3)
            else:
                message = remainder
        else:
            match = re.match(r"^(\S+)\s+(.*)$", text)
            if match:
                hostname = match.group(1)
                message = match.group(2)

    return {
        "hostname": hostname,
        "facility": facility,
        "severity": severity,
        "program": program,
        "message": message,
    }


def normalize_oid(oid: str) -> str:
    cleaned = oid.strip().lower()
    cleaned = re.sub(r"\s+", "", cleaned)
    cleaned = re.sub(r"[^0-9.]", "", cleaned)
    parts = cleaned.split(".")
    if len(parts) < 2 or parts[0] not in {"0", "1", "2"}:
        return "1.3.6.1.4.1.0"
    return ".".join(part for part in parts if part)


def _source_allowed(source_ip: str, allowlist: tuple[str, ...]) -> bool:
    try:
        address = ipaddress.ip_address(source_ip)
    except ValueError:
        return False
    if not allowlist:
        return address.is_private or address.is_loopback
    for item in allowlist:
        try:
            if "/" in item:
                if address in ipaddress.ip_network(item, strict=False):
                    return True
            elif address == ipaddress.ip_address(item):
                return True
        except ValueError:
            continue
    return False


def _address_authorized(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    return parsed.is_private or parsed.is_loopback


async def _target_for_address(
    session: AsyncSession, source_ip: str
) -> Target | None:
    return await session.scalar(
        select(Target).where(Target.host_or_ip == source_ip).limit(1)
    )


async def _poll_snmp(
    profile: SnmpProfile,
    address: str,
    config: dict[str, str],
) -> dict[str, Any]:
    from pysnmp.hlapi.v1arch import (
        CommunityData,
        ObjectIdentity,
        ObjectType,
        SnmpDispatcher,
        UdpTransportTarget,
        get_cmd,
    )

    values: dict[str, Any] = {
        "interfaces": [],
        "unknown": [],
    }
    if profile.version == "v2c":
        dispatcher = SnmpDispatcher()
        transport = await UdpTransportTarget.create((address, profile.port), timeout=2, retries=1)
        auth = CommunityData(config.get("community", ""), mpModel=1)
        try:
            for oid, kind in SNMP_OIDS:
                error, _status, _index, var_binds = await get_cmd(
                    dispatcher,
                    auth,
                    transport,
                    ObjectType(ObjectIdentity(oid)),
                )
                if error:
                    values["unknown"].append(oid)
                    continue
                for _var_oid, var_value in var_binds:
                    text = str(var_value)
                    if kind == "uptime":
                        with contextlib.suppress(ValueError):
                            values["uptime"] = int(text)
                    elif kind in {"cpu", "memory_used", "memory_total"}:
                        try:
                            number = float(text)
                        except ValueError:
                            continue
                        if kind == "cpu":
                            values["cpu"] = min(100.0, number)
                        elif kind == "memory_total":
                            values["memory_total"] = number
                        elif kind == "memory_used":
                            values["memory_used"] = number
            if "memory_total" in values and "memory_used" in values:
                total = float(values["memory_total"])
                used = float(values["memory_used"])
                if total > 0:
                    values["memory"] = min(100.0, used / total * 100)
        finally:
            dispatcher.transport_dispatcher.closeDispatcher()
    else:
        import pysnmp.entity.config as snmp_config
        from pysnmp.hlapi.v3arch.asyncio import (
            ContextData,
            SnmpEngine,
            UdpTransportTarget,
            UsmUserData,
            get_cmd,
        )

        auth_protocol = {
            "sha": snmp_config.USM_AUTH_HMAC96_SHA,
            "sha224": snmp_config.USM_AUTH_HMAC128_SHA224,
            "sha256": snmp_config.USM_AUTH_HMAC192_SHA256,
            "sha384": snmp_config.USM_AUTH_HMAC256_SHA384,
            "sha512": snmp_config.USM_AUTH_HMAC384_SHA512,
        }.get(config.get("auth_protocol", "none"), snmp_config.USM_AUTH_NONE)
        privacy_protocol = {
            "des": snmp_config.USM_PRIV_CBC56_DES,
            "aes128": snmp_config.USM_PRIV_CFB128_AES,
            "aes192": snmp_config.USM_PRIV_CFB192_AES,
            "aes256": snmp_config.USM_PRIV_CFB256_AES,
        }.get(config.get("privacy_protocol", "none"), snmp_config.USM_PRIV_NONE)
        auth = UsmUserData(
            config.get("username", ""),
            authKey=config.get("auth_key") or None,
            privKey=config.get("privacy_key") or None,
            authProtocol=auth_protocol,
            privProtocol=privacy_protocol,
        )
        engine = SnmpEngine()
        transport = await UdpTransportTarget.create((address, profile.port), timeout=2, retries=1)
        try:
            for oid, kind in SNMP_OIDS:
                error, _status, _index, var_binds = await get_cmd(
                    engine,
                    auth,
                    transport,
                    ContextData(),
                    ObjectType(ObjectIdentity(oid)),
                )
                if error:
                    values["unknown"].append(oid)
                    continue
                for _var_oid, var_value in var_binds:
                    text = str(var_value)
                    if kind == "uptime":
                        with contextlib.suppress(ValueError):
                            values["uptime"] = int(text)
                    elif kind in {"cpu", "memory_used", "memory_total"}:
                        try:
                            number = float(text)
                        except ValueError:
                            continue
                        if kind == "cpu":
                            values["cpu"] = min(100.0, number)
                        elif kind == "memory_total":
                            values["memory_total"] = number
                        elif kind == "memory_used":
                            values["memory_used"] = number
            if "memory_total" in values and "memory_used" in values:
                total = float(values["memory_total"])
                used = float(values["memory_used"])
                if total > 0:
                    values["memory"] = min(100.0, used / total * 100)
        finally:
            await engine.transport_dispatcher.closeDispatcher()
    return values


class _ObservabilityDatagramProtocol(asyncio.DatagramProtocol):
    def __init__(self, *, kind: str, service: ObservabilityService) -> None:
        self._kind = kind
        self._service = service
        self._tasks: set[asyncio.Task[None]] = set()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        source_ip = addr[0]
        task = asyncio.create_task(
            self._handle(source_ip, data),
            name=f"{self._kind}-observability-ingest",
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _handle(self, source_ip: str, data: bytes) -> None:
        if self._kind == "syslog":
            await self._service.ingest_syslog(source_ip, data)
        else:
            await self._service.ingest_trap(
                source_ip,
                oid="1.3.6.1.4.1.0",
                values={
                    "raw_hex": data[:2048].hex(),
                    "format": "unrecognized_udp_payload",
                },
            )


__all__ = [
    "ObservabilityConflictError",
    "ObservabilityError",
    "ObservabilityInvalidError",
    "ObservabilityNotFoundError",
    "ObservabilityService",
    "normalize_oid",
    "parse_syslog",
]
