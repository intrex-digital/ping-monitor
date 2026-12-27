"""Phase 6 inventory, IPAM, discovery, Wake-on-LAN and mail health services."""

from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import (
    DiscoveryResult,
    DiscoveryRun,
    IpReservation,
    Target,
)
from app.network.icmp import IcmpPinger
from app.network.lookup.dns_rr import query_dns
from app.network.lookup.validation import validate_domain, validate_mac
from app.network.tcp import TcpProbe
from app.schemas.phase6 import (
    DiscoveryRequest,
    DiscoveryResultRead,
    DiscoveryRunRead,
    IpamAllocationRead,
    IpamRangeRead,
    IpReservationRead,
    IpReservationWrite,
    MailHealthRead,
)

MAX_DISCOVERY_ADDRESSES = 256
DISCOVERY_TIMEOUT_SECONDS = 300
DISCOVERY_CONCURRENCY = 32
MAIL_CACHE_SECONDS = 300


class Phase6Error(Exception):
    pass


class Phase6NotFoundError(Phase6Error):
    pass


class Phase6ConflictError(Phase6Error):
    pass


class Phase6InvalidError(Phase6Error):
    pass


class Phase6Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._mail_cache: dict[str, tuple[float, MailHealthRead]] = {}

    @staticmethod
    def ipam_range(cidr: str) -> IpamRangeRead:
        network = _network(cidr)
        if network.version == 4:
            hosts = list(network.hosts())
            if hosts:
                first_usable, last_usable = str(hosts[0]), str(hosts[-1])
            else:
                first_usable = last_usable = None
            usable_count = len(hosts)
        else:
            first_usable = str(network.network_address)
            last_usable = str(network.broadcast_address)
            usable_count = network.num_addresses
        return IpamRangeRead(
            cidr=str(network),
            network=str(network.network_address),
            broadcast=str(network.broadcast_address),
            first_usable=first_usable,
            last_usable=last_usable,
            usable_count=usable_count,
            total_count=network.num_addresses,
        )

    async def reservations(self, subnet: str | None = None) -> list[IpReservation]:
        async with session_scope(self._session_factory) as session:
            statement = select(IpReservation).order_by(IpReservation.address, IpReservation.id)
            if subnet:
                statement = statement.where(IpReservation.subnet == str(_network(subnet)))
            return list((await session.execute(statement)).scalars())

    async def create_reservation(self, payload: IpReservationWrite) -> IpReservation:
        network = _network(payload.subnet)
        address = ipaddress.ip_address(payload.address)
        if address not in network:
            raise Phase6InvalidError("The reservation address is outside the subnet")
        mac = validate_mac(payload.mac) if payload.mac else None
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            if (
                payload.target_id is not None
                and await session.get(Target, payload.target_id) is None
            ):
                raise Phase6NotFoundError("target does not exist")
            duplicate = await session.scalar(
                select(IpReservation.id).where(
                    IpReservation.subnet == str(network),
                    IpReservation.address == str(address),
                )
            )
            if duplicate is not None:
                raise Phase6ConflictError("That address is already reserved")
            conflicts = await self._address_conflicts(session, str(address))
            if conflicts:
                raise Phase6ConflictError(
                    "Address conflicts with an existing inventory or target: "
                    + ", ".join(conflicts)
                )
            row = IpReservation(
                subnet=str(network),
                address=str(address),
                name=payload.name,
                kind=payload.kind,
                mac=mac,
                owner=payload.owner,
                notes=payload.notes,
                target_id=payload.target_id,
                site_id=payload.site_id,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await self._flush(session, "That reservation conflicts with existing inventory")
            await session.refresh(row)
            return row

    async def delete_reservation(self, reservation_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(IpReservation, reservation_id)
            if row is None:
                raise Phase6NotFoundError("reservation does not exist")
            await session.delete(row)

    async def allocations(self, cidr: str) -> IpamAllocationRead:
        network = _network(cidr)
        if network.version != 4:
            raise Phase6InvalidError("Address allocation reports are limited to IPv4 subnets")
        async with session_scope(self._session_factory) as session:
            reservations = list(
                (
                    await session.execute(
                        select(IpReservation)
                        .where(IpReservation.subnet == str(network))
                        .order_by(IpReservation.address)
                    )
                ).scalars()
            )
            reserved_set = {ipaddress.ip_address(row.address) for row in reservations}
            all_targets = list(
                (await session.execute(select(Target.id, Target.name, Target.host_or_ip))).all()
            )
            target_conflicts: dict[str, str] = {}
            for target_id, name, address in all_targets:
                try:
                    parsed = ipaddress.ip_address(address)
                except ValueError:
                    continue
                if parsed in network:
                    target_conflicts[str(parsed)] = f"target:{target_id}:{name}"
            conflicts = sorted(

                    f"{address} ({target_conflicts[address]})"
                    for address in target_conflicts
                    if ipaddress.ip_address(address) not in reserved_set

            )
            free = [
                str(address)
                for address in network.hosts()
                if ipaddress.ip_address(address) not in reserved_set
                and str(address) not in target_conflicts
            ]
            reservation_conflicts = sorted(
                f"{row.address} ({row.name})"
                for row in reservations
                if row.address in target_conflicts
            )
            return IpamAllocationRead(
                reserved_addresses=[
                    IpReservationRead.model_validate(row) for row in reservations
                ],
                free_addresses=free,
                conflicts=conflicts,
                reservation_conflicts=reservation_conflicts,
            )

    async def export_reservations(self, subnet: str | None = None) -> str:
        reservations = await self.reservations(subnet)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            ["subnet", "address", "name", "kind", "mac", "owner", "notes", "target_id", "site_id"]
        )
        for row in reservations:
            writer.writerow(
                [
                    row.subnet,
                    row.address,
                    row.name,
                    row.kind,
                    row.mac or "",
                    row.owner or "",
                    row.notes or "",
                    row.target_id or "",
                    row.site_id or "",
                ]
            )
        return output.getvalue()

    async def import_reservations(self, content: bytes) -> tuple[int, int]:
        if len(content) > 2_000_000:
            raise Phase6InvalidError("IPAM CSV is too large")
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if (
            not reader.fieldnames
            or "address"
            not in {name.lower().strip() for name in reader.fieldnames}
        ):
            raise Phase6InvalidError("CSV needs an address column")
        imported = 0
        conflicts = 0
        rows = list(reader)
        if len(rows) > 2000:
            raise Phase6InvalidError("IPAM CSV cannot contain more than 2000 rows")
        for raw in rows:
            normalized = {str(key).lower().strip(): value for key, value in raw.items()}
            try:
                payload = IpReservationWrite(
                    subnet=normalized.get("subnet", ""),
                    address=normalized.get("address", ""),
                    name=normalized.get("name", ""),
                    kind=normalized.get("kind", "reserved") or "reserved",
                    mac=normalized.get("mac") or None,
                    owner=normalized.get("owner") or None,
                    notes=normalized.get("notes") or None,
                    target_id=int(normalized["target_id"]) if normalized.get("target_id") else None,
                    site_id=int(normalized["site_id"]) if normalized.get("site_id") else None,
                )
                await self.create_reservation(payload)
            except (Phase6ConflictError, Phase6InvalidError, ValueError):
                conflicts += 1
            else:
                imported += 1
        return imported, conflicts

    async def discovery(self, payload: DiscoveryRequest) -> DiscoveryRunRead:
        network = _network(payload.cidr)
        if payload.method == "icmp" and not network.is_private:
            raise Phase6InvalidError("ICMP discovery is restricted to private or loopback networks")
        if payload.method == "tcp" and not network.is_private:
            raise Phase6InvalidError("TCP discovery is restricted to private or loopback networks")
        if network.version != 4:
            raise Phase6InvalidError("Discovery is limited to IPv4 subnets")
        if network.num_addresses > MAX_DISCOVERY_ADDRESSES:
            raise Phase6InvalidError(
                f"Discovery is limited to {MAX_DISCOVERY_ADDRESSES} addresses per run"
            )
        addresses = [str(address) for address in network.hosts()]
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            run = DiscoveryRun(
                subnet=str(network),
                method=payload.method,
                port=payload.port,
                status="running",
                started_at=now,
                finished_at=None,
                total_addresses=len(addresses),
                responsive_addresses=0,
                error_detail=None,
            )
            session.add(run)
            await session.flush()
            run_id = run.id
            previous = await self._previous_results(session, str(network))

        outcomes = await asyncio.to_thread(
            _probe_addresses,
            addresses,
            payload.method,
            payload.port,
        )
        async with session_scope(self._session_factory) as session:
            run = await session.get(DiscoveryRun, run_id)
            if run is None:
                raise Phase6NotFoundError("discovery run does not exist")
            responsive = 0
            for outcome in outcomes:
                if outcome["responsive"]:
                    responsive += 1
                prior = previous.get(outcome["address"])
                change = _change_type(prior, outcome)
                session.add(
                    DiscoveryResult(
                        run_id=run.id,
                        address=outcome["address"],
                        hostname=outcome["hostname"],
                        mac=outcome["mac"],
                        vendor=outcome["vendor"],
                        responsive=outcome["responsive"],
                        latency_ms=outcome["latency_ms"],
                        change_type=change,
                        details_json={"method": payload.method, "port": payload.port},
                    )
                )
            run.status = "complete"
            run.finished_at = datetime.now(UTC)
            run.responsive_addresses = responsive
            await session.flush()
            results = list(
                (
                    await session.execute(
                        select(DiscoveryResult)
                        .where(DiscoveryResult.run_id == run.id)
                        .order_by(DiscoveryResult.address)
                    )
                ).scalars()
            )
            return _discovery_read(run, results)

    async def discovery_runs(self) -> list[DiscoveryRunRead]:
        async with session_scope(self._session_factory) as session:
            runs = list(
                (
                    await session.execute(
                        select(DiscoveryRun).order_by(DiscoveryRun.started_at.desc()).limit(100)
                    )
                ).scalars()
            )
            output: list[DiscoveryRunRead] = []
            for run in runs:
                results = list(
                    (
                        await session.execute(
                            select(DiscoveryResult)
                            .where(DiscoveryResult.run_id == run.id)
                            .order_by(DiscoveryResult.address)
                        )
                    ).scalars()
                )
                output.append(_discovery_read(run, results))
            return output

    async def discovery_run(self, run_id: int) -> DiscoveryRunRead:
        async with session_scope(self._session_factory) as session:
            run = await session.get(DiscoveryRun, run_id)
            if run is None:
                raise Phase6NotFoundError("discovery run does not exist")
            results = list(
                (
                    await session.execute(
                        select(DiscoveryResult)
                        .where(DiscoveryResult.run_id == run_id)
                        .order_by(DiscoveryResult.address)
                    )
                ).scalars()
            )
            return _discovery_read(run, results)

    async def wake_on_lan(self, mac: str, subnet: str, *, client: str) -> dict[str, str]:
        normalised = validate_mac(mac)
        network = _network(subnet)
        if not network.is_private:
            raise Phase6InvalidError("Wake-on-LAN is restricted to private or loopback networks")
        if network.version != 4:
            raise Phase6InvalidError("Wake-on-LAN requires an IPv4 subnet")
        if network.num_addresses > 4096:
            raise Phase6InvalidError("Wake-on-LAN subnet is too large")
        packet = b"\xff" * 6 + bytes.fromhex(normalised.replace(":", "")) * 16
        broadcast = str(network.broadcast_address)
        await asyncio.to_thread(_send_magic_packet, broadcast, packet)
        audit(
            "tool.wake_on_lan",
            client=client,
            mac=normalised,
            subnet=str(network),
            broadcast=broadcast,
        )
        return {"mac": normalised, "subnet": str(network), "broadcast": broadcast}

    async def mail_health(
        self,
        *,
        domain: str,
        dkim_selector: str | None,
        blocklist_ip: str | None,
        include_blocklists: bool,
    ) -> MailHealthRead:
        normalized = validate_domain(domain)
        cache_key = f"{normalized}|{dkim_selector or ''}|{blocklist_ip or ''}|{include_blocklists}"
        cached = self._mail_cache.get(cache_key)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        result = await asyncio.to_thread(
            _mail_health_sync,
            normalized,
            dkim_selector,
            blocklist_ip,
            include_blocklists,
        )
        self._mail_cache[cache_key] = (time.monotonic() + MAIL_CACHE_SECONDS, result)
        return result

    @staticmethod
    async def _previous_results(
        session: AsyncSession, subnet: str
    ) -> dict[str, DiscoveryResult]:
        prior_run = await session.scalar(
            select(DiscoveryRun.id)
            .where(DiscoveryRun.subnet == subnet, DiscoveryRun.status == "complete")
            .order_by(DiscoveryRun.started_at.desc())
            .limit(1)
        )
        if prior_run is None:
            return {}
        rows = list(
            (
                await session.execute(
                    select(DiscoveryResult).where(
                        DiscoveryResult.run_id == prior_run
                    )
                )
            ).scalars()
        )
        return {row.address: row for row in rows}

    @staticmethod
    async def _address_conflicts(session: AsyncSession, address: str) -> list[str]:
        target = await session.scalar(
            select(Target.name).where(Target.host_or_ip == address).limit(1)
        )
        return [] if target is None else [target]

    @staticmethod
    async def _flush(session: AsyncSession, message: str) -> None:
        try:
            await session.flush()
        except IntegrityError as error:
            raise Phase6ConflictError(message) from error


def _network(cidr: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    try:
        network = ipaddress.ip_network(cidr.strip(), strict=False)
    except ValueError as error:
        raise Phase6InvalidError("Enter a valid CIDR subnet") from error
    return network


def _probe_addresses(
    addresses: list[str], method: str, port: int | None
) -> list[dict[str, Any]]:
    pinger = IcmpPinger()
    tcp = TcpProbe()
    def probe(address: str) -> dict[str, Any]:
        if method == "icmp":
            ping = pinger.ping(address, timeout_ms=300)
            responsive = ping.is_reply
            latency = ping.rtt_ms
        else:
            assert port is not None
            ping = tcp.probe(address, port=port, timeout_ms=300)
            responsive = ping.is_reply
            latency = ping.rtt_ms
        hostname = None
        if responsive:
            try:
                hostname = socket.gethostbyaddr(address)[0]
            except OSError:
                hostname = None
        return {
            "address": address,
            "hostname": hostname,
            "mac": None,
            "vendor": None,
            "responsive": responsive,
            "latency_ms": None if latency is None else round(float(latency), 3),
        }

    with ThreadPoolExecutor(max_workers=DISCOVERY_CONCURRENCY) as executor:
        return list(executor.map(probe, addresses))


def _change_type(
    prior: DiscoveryResult | None, outcome: dict[str, Any]
) -> str:
    if prior is None:
        return "new" if outcome["responsive"] else "unchanged"
    if not prior.responsive and outcome["responsive"]:
        return "new"
    if prior.responsive and not outcome["responsive"]:
        return "missing"
    if prior.responsive and outcome["responsive"]:
        fingerprint = (
            prior.hostname,
            prior.mac,
        )
        current = (
            outcome["hostname"],
            outcome["mac"],
        )
        return "changed" if fingerprint != current else "unchanged"
    return "unchanged"


def _discovery_read(
    run: DiscoveryRun, results: list[DiscoveryResult]
) -> DiscoveryRunRead:
    return DiscoveryRunRead(
        id=run.id,
        subnet=run.subnet,
        method=run.method,
        port=run.port,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        total_addresses=run.total_addresses,
        responsive_addresses=run.responsive_addresses,
        error_detail=run.error_detail,
        results=[
            DiscoveryResultRead(
                address=row.address,
                hostname=row.hostname,
                mac=row.mac,
                vendor=row.vendor,
                responsive=row.responsive,
                latency_ms=row.latency_ms,
                change_type=row.change_type,
                details_json=row.details_json,
            )
            for row in results
        ],
    )


def _send_magic_packet(broadcast: str, packet: bytes) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(packet, (broadcast, 9))
    finally:
        sock.close()


def _mail_health_sync(
    domain: str,
    dkim_selector: str | None,
    blocklist_ip: str | None,
    include_blocklists: bool,
) -> MailHealthRead:
    spf_lookup = query_dns(domain, "TXT")
    spf_records = [
        record.value
        for record in spf_lookup.records
        if "v=spf1" in record.value.lower()
    ]
    spf = {
        "status": "ok" if spf_records else "missing",
        "records": spf_records,
        "error": spf_lookup.error,
        "resolver": spf_lookup.resolver,
    }

    dmarc_lookup = query_dns(f"_dmarc.{domain}", "TXT")
    dmarc_records = [
        record.value
        for record in dmarc_lookup.records
        if record.value.lower().startswith("v=dmarc1")
    ]
    dmarc = {
        "status": "ok" if dmarc_records else "missing",
        "records": dmarc_records,
        "error": dmarc_lookup.error,
        "resolver": dmarc_lookup.resolver,
    }

    dkim = None
    if dkim_selector:
        dkim_lookup = query_dns(f"{dkim_selector}._domainkey.{domain}", "TXT")
        dkim_records = [record.value for record in dkim_lookup.records]
        dkim = {
            "status": "ok" if dkim_records else "missing",
            "records": dkim_records,
            "error": dkim_lookup.error,
            "resolver": dkim_lookup.resolver,
        }

    blocklists: list[dict[str, object]] = []
    if include_blocklists and blocklist_ip:
        try:
            ipaddress.ip_address(blocklist_ip)
        except ValueError:
            blocklists.append(
                {
                    "provider": "input",
                    "status": "invalid",
                    "error": "The blocklist IP is not valid",
                }
            )
        else:
            reversed_ip = ".".join(reversed(blocklist_ip.split(".")))
            for provider in (
                "zen.spamhaus.org",
                "bl.spamcop.net",
                "b.barracudacentral.org",
            ):
                lookup = query_dns(f"{reversed_ip}.{provider}", "A")
                blocklists.append(
                    {
                        "provider": provider,
                        "status": "listed" if lookup.records else "clear",
                        "records": [record.value for record in lookup.records],
                        "error": lookup.error,
                        "source": "external DNS",
                    }
                )

    partial = bool(
        spf.get("error")
        or dmarc.get("error")
        or (dkim is not None and dkim.get("error"))
        or any(item.get("error") for item in blocklists)
    )
    sources = ["DNS"]
    if include_blocklists:
        sources.append("External blocklist DNS providers")
    return MailHealthRead(
        domain=domain,
        spf=spf,
        dkim=dkim,
        dmarc=dmarc,
        blocklists=blocklists,
        sources=sources,
        partial=partial,
    )


__all__ = [
    "Phase6ConflictError",
    "Phase6Error",
    "Phase6InvalidError",
    "Phase6NotFoundError",
    "Phase6Service",
]
