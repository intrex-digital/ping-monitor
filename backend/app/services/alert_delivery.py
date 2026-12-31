"""Encrypted alert channel configuration and durable notification delivery."""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import json
import logging
import smtplib
import ssl
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as day_time
from email.message import EmailMessage, Message
from typing import IO, Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.credentials import protect, unprotect
from app.core.database import session_scope
from app.models import AlertChannel, AlertIncident, NotificationOutbox

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
MAX_BACKOFF_SECONDS = 3600
DELIVERY_LEASE_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 8
DELIVERY_WORKERS = 4
ROUTES = frozenset({"email", "chat", "page", "recovery"})
PROVIDERS = frozenset({"smtp", "telegram", "teams", "slack", "webhook", "sms_webhook"})


class AlertDeliveryError(RuntimeError):
    """Invalid channel configuration or failed notification delivery."""


@dataclass(frozen=True, slots=True)
class ChannelSummary:
    id: int
    name: str
    route: str
    provider: str
    enabled: bool
    configured: bool
    quiet_start: str | None
    quiet_end: str | None
    timezone: str


class AlertDeliveryService:
    """Manage alert routes and deliver the durable notification outbox."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        encrypt: Callable[[str], str] = protect,
        decrypt: Callable[[str], str] = unprotect,
    ) -> None:
        self._session_factory = session_factory
        self._encrypt = encrypt
        self._decrypt = decrypt

    async def channels(self) -> list[ChannelSummary]:
        async with session_scope(self._session_factory) as session:
            rows = list(
                (await session.execute(select(AlertChannel).order_by(AlertChannel.route))).scalars()
            )
            return [_summary(row) for row in rows]

    async def health(self) -> dict[str, object]:
        async with session_scope(self._session_factory) as session:
            counts = dict(
                (
                    await session.execute(
                        select(NotificationOutbox.status, func.count())
                        .group_by(NotificationOutbox.status)
                    )
                ).all()
            )
            latest_sent = await session.scalar(select(func.max(NotificationOutbox.sent_at)))
            oldest_pending = await session.scalar(
                select(func.min(NotificationOutbox.created_at)).where(
                    NotificationOutbox.status == "pending"
                )
            )
            return {
                "counts": counts,
                "latest_sent_at": latest_sent,
                "oldest_pending_at": oldest_pending,
            }

    async def save_channel(
        self,
        *,
        route: str,
        name: str,
        provider: str,
        config: dict[str, Any],
        enabled: bool = True,
        quiet_start: day_time | None = None,
        quiet_end: day_time | None = None,
        timezone: str = "UTC",
    ) -> ChannelSummary:
        route = route.strip().lower()
        provider = provider.strip().lower()
        cleaned_name = name.strip()
        if route not in ROUTES:
            raise AlertDeliveryError("unsupported alert route")
        if provider not in PROVIDERS:
            raise AlertDeliveryError("unsupported alert provider")
        if not cleaned_name or len(cleaned_name) > 100:
            raise AlertDeliveryError("channel name must be between 1 and 100 characters")
        if (quiet_start is None) != (quiet_end is None):
            raise AlertDeliveryError("quiet hours need both a start and an end time")
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise AlertDeliveryError("unknown time zone") from error
        if len(timezone) > 64:
            raise AlertDeliveryError("time zone name is too long")

        normalized = _validate_config(provider, config)
        serialized = json.dumps(normalized, separators=(",", ":"))
        if len(serialized.encode("utf-8")) > 16_384:
            raise AlertDeliveryError("channel configuration must be 16 KB or smaller")
        encrypted = self._encrypt(serialized)
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(select(AlertChannel).where(AlertChannel.route == route))
            if row is None:
                row = AlertChannel(
                    name=cleaned_name,
                    route=route,
                    provider=provider,
                    encrypted_config=encrypted,
                    enabled=enabled,
                    quiet_start=quiet_start,
                    quiet_end=quiet_end,
                    timezone=timezone,
                )
                session.add(row)
            else:
                row.name = cleaned_name
                row.provider = provider
                row.encrypted_config = encrypted
                row.enabled = enabled
                row.quiet_start = quiet_start
                row.quiet_end = quiet_end
                row.timezone = timezone
            await session.flush()
            return _summary(row)

    async def delete_channel(self, route: str) -> bool:
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(select(AlertChannel).where(AlertChannel.route == route))
            if row is None:
                return False
            await session.delete(row)
            return True

    async def test_channel(self, route: str) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(
                select(AlertChannel).where(
                    AlertChannel.route == route,
                    AlertChannel.enabled.is_(True),
                )
            )
            if row is None:
                raise AlertDeliveryError("no enabled channel is configured for this route")
            provider = row.provider
            config = self._load_config(row)
        await asyncio.to_thread(
            deliver_notification,
            provider,
            config,
            {
                "title": "PulseMonitor alert channel test",
                "message": "Alert notifications are configured and reachable.",
            },
        )

    async def deliver_once(self, *, now: datetime | None = None) -> bool:
        """Claim and deliver one due outbox row. Returns whether work was attempted."""
        moment = (now or datetime.now(UTC)).astimezone(UTC)
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(
                select(NotificationOutbox)
                .where(
                    or_(
                        (
                            (NotificationOutbox.status == "pending")
                            & (
                                NotificationOutbox.next_attempt_at.is_(None)
                                | (NotificationOutbox.next_attempt_at <= moment)
                            )
                        ),
                        (
                            (NotificationOutbox.status == "sending")
                            & (NotificationOutbox.lease_expires_at <= moment)
                        ),
                    )
                )
                .order_by(NotificationOutbox.created_at, NotificationOutbox.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if row is None:
                return False
            row.status = "sending"
            row.attempt_count += 1
            row.lease_expires_at = moment + timedelta(seconds=DELIVERY_LEASE_SECONDS)
            outbox_id = row.id
            route = row.channel
            urgency = row.urgency
            payload = row.payload_json

        try:
            async with session_scope(self._session_factory) as session:
                channel = await session.scalar(
                    select(AlertChannel).where(
                        AlertChannel.route == route,
                        AlertChannel.enabled.is_(True),
                    )
                )
                outbox = await session.get(NotificationOutbox, outbox_id)
                if outbox is None:
                    return True
                if channel is None:
                    outbox.status = "suppressed"
                    outbox.error_detail = "no enabled delivery channel is configured"
                    outbox.lease_expires_at = None
                    await _sync_incident_notification_state(session, outbox_id)
                    return True
                resume_at = _quiet_resume(channel, moment, urgency)
                if resume_at is not None:
                    outbox.status = "pending"
                    outbox.next_attempt_at = resume_at
                    outbox.lease_expires_at = None
                    return True
                provider = channel.provider
                config = self._load_config(channel)
            await asyncio.to_thread(deliver_notification, provider, config, payload)
        except Exception as error:
            logger.warning(
                "notification delivery failed for outbox row %s (%s)",
                outbox_id,
                type(error).__name__,
            )
            await self._retry(outbox_id, moment)
            return True

        await self._finish(outbox_id, status="sent", sent_at=datetime.now(UTC))
        return True

    async def run_forever(self, stop: asyncio.Event, *, poll_seconds: float = 1.0) -> None:
        """Deliver pending outbox records until stopped."""
        async with asyncio.TaskGroup() as workers:
            for worker_number in range(DELIVERY_WORKERS):
                workers.create_task(
                    self._run_worker(stop, poll_seconds),
                    name=f"notification-delivery-{worker_number + 1}",
                )

    async def _run_worker(self, stop: asyncio.Event, poll_seconds: float) -> None:
        while not stop.is_set():
            try:
                worked = await self.deliver_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("notification delivery pass failed")
                worked = False
            if not worked:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)

    def _load_config(self, row: AlertChannel) -> dict[str, Any]:
        try:
            value = json.loads(self._decrypt(row.encrypted_config))
        except (ValueError, TypeError) as error:
            raise AlertDeliveryError("stored channel configuration cannot be decrypted") from error
        if not isinstance(value, dict):
            raise AlertDeliveryError("stored channel configuration is invalid")
        return value

    async def _finish(
        self,
        outbox_id: int,
        *,
        status: str,
        error: str | None = None,
        sent_at: datetime | None = None,
    ) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(NotificationOutbox, outbox_id)
            if row is None:
                return
            row.status = status
            row.error_detail = error
            row.sent_at = sent_at
            row.next_attempt_at = None
            row.lease_expires_at = None
            await _sync_incident_notification_state(session, outbox_id)

    async def _retry(self, outbox_id: int, now: datetime) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(NotificationOutbox, outbox_id)
            if row is None:
                return
            row.error_detail = "delivery failed; see service log for the failure class"
            row.lease_expires_at = None
            if row.attempt_count >= MAX_ATTEMPTS:
                row.status = "failed"
                row.next_attempt_at = None
            else:
                row.status = "pending"
                delay = min(2 ** (row.attempt_count - 1) * 15, MAX_BACKOFF_SECONDS)
                row.next_attempt_at = now + timedelta(seconds=delay)
            await _sync_incident_notification_state(session, outbox_id)


async def _sync_incident_notification_state(session: AsyncSession, outbox_id: int) -> None:
    outbox = await session.get(NotificationOutbox, outbox_id)
    if outbox is None:
        return
    incident_id = outbox.incident_id
    if incident_id is None:
        return
    incident = await session.get(AlertIncident, incident_id)
    if incident is None:
        return
    states = list(
        (
            await session.execute(
                select(NotificationOutbox.status).where(
                    NotificationOutbox.incident_id == incident_id
                )
            )
        ).scalars()
    )
    if any(state in {"pending", "sending"} for state in states):
        incident.notification_state = "pending"
    elif "failed" in states:
        incident.notification_state = "failed"
    elif states and all(state == "suppressed" for state in states):
        incident.notification_state = "suppressed"
    else:
        incident.notification_state = "sent"


def _summary(row: AlertChannel) -> ChannelSummary:
    return ChannelSummary(
        id=row.id,
        name=row.name,
        route=row.route,
        provider=row.provider,
        enabled=row.enabled,
        configured=bool(row.encrypted_config),
        quiet_start=None if row.quiet_start is None else row.quiet_start.isoformat(),
        quiet_end=None if row.quiet_end is None else row.quiet_end.isoformat(),
        timezone=row.timezone,
    )


def _required(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if not isinstance(value, str) or not value.strip():
        raise AlertDeliveryError(f"{key} is required")
    cleaned = value.strip()
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise AlertDeliveryError(f"{key} contains invalid control characters")
    return cleaned


def _validate_config(provider: str, config: dict[str, Any]) -> dict[str, Any]:
    if provider == "smtp":
        host = _required(config, "host")
        sender = _required(config, "sender")
        recipient = _required(config, "recipient")
        try:
            port = int(config.get("port", 587))
        except (TypeError, ValueError) as error:
            raise AlertDeliveryError("SMTP port must be an integer") from error
        if not 1 <= port <= 65535:
            raise AlertDeliveryError("SMTP port must be between 1 and 65535")
        starttls = config.get("starttls", True)
        use_ssl = config.get("ssl", False)
        if not isinstance(starttls, bool) or not isinstance(use_ssl, bool):
            raise AlertDeliveryError("SMTP starttls and ssl options must be booleans")
        if starttls and use_ssl:
            raise AlertDeliveryError("SMTP starttls and ssl cannot both be enabled")
        return {
            "host": host,
            "port": port,
            "sender": sender,
            "recipient": recipient,
            "username": str(config.get("username") or "").strip(),
            "password": str(config.get("password") or ""),
            "starttls": starttls,
            "ssl": use_ssl,
        }
    if provider == "telegram":
        return {
            "bot_token": _required(config, "bot_token"),
            "chat_id": _required(config, "chat_id"),
        }

    url = _required(config, "url")
    if len(url) > 2048:
        raise AlertDeliveryError("channel URL must be 2048 characters or fewer")
    try:
        parsed = urlsplit(url)
        url_port = parsed.port
    except ValueError as error:
        raise AlertDeliveryError("channel URL is invalid") from error
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise AlertDeliveryError("channel URL must be an absolute HTTP or HTTPS URL")
    if url_port is not None and not 1 <= url_port <= 65535:
        raise AlertDeliveryError("channel URL port must be between 1 and 65535")
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise AlertDeliveryError("channel URL cannot contain credentials or a fragment")
    if provider in {"teams", "slack"} and parsed.scheme != "https":
        raise AlertDeliveryError("Teams and Slack webhook URLs must use HTTPS")
    normalized: dict[str, Any] = {"url": url}
    if provider == "sms_webhook":
        normalized["recipient"] = _required(config, "recipient")
    if config.get("headers") is not None:
        headers = config["headers"]
        if not isinstance(headers, dict) or any(
            not isinstance(key, str) or not isinstance(value, str) for key, value in headers.items()
        ):
            raise AlertDeliveryError("webhook headers must be string pairs")
        if len(headers) > 20:
            raise AlertDeliveryError("at most 20 webhook headers are allowed")
        if any(
            not key.strip()
            or key.lower()
            in {"host", "content-length", "transfer-encoding", "content-type", "user-agent"}
            or any(ord(char) < 32 or ord(char) == 127 for char in key + value)
            for key, value in headers.items()
        ):
            raise AlertDeliveryError("webhook headers contain an invalid or restricted value")
        normalized["headers"] = headers
    return normalized


def _message(payload: dict[str, Any]) -> str:
    title = str(payload.get("title") or "PulseMonitor notification")
    message = str(payload.get("message") or "")
    if not message:
        message = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    return f"{title}\n{message}"[:8000]


def deliver_notification(provider: str, config: dict[str, Any], payload: dict[str, Any]) -> None:
    """Perform one bounded transport call. Exceptions deliberately contain no endpoint secrets."""
    if provider == "smtp":
        _send_smtp(config, payload)
    elif provider == "telegram":
        _send_telegram(config, payload)
    elif provider in {"teams", "slack", "webhook", "sms_webhook"}:
        _send_webhook(provider, config, payload)
    else:
        raise AlertDeliveryError("unsupported notification provider")


def _send_smtp(config: dict[str, Any], payload: dict[str, Any]) -> None:
    message = EmailMessage()
    subject = str(payload.get("title") or "PulseMonitor notification")
    message["Subject"] = subject.replace("\r", " ").replace("\n", " ")[:200]
    message["From"] = config["sender"]
    message["To"] = config["recipient"]
    message.set_content(_message(payload))
    encoded_pdf = payload.get("report_pdf_base64")
    if isinstance(encoded_pdf, str):
        try:
            pdf = base64.b64decode(encoded_pdf, validate=True)
        except (binascii.Error, ValueError) as error:
            raise AlertDeliveryError("scheduled report PDF is invalid") from error
        filename = str(payload.get("report_filename") or "sla-report.pdf")
        message.add_attachment(
            pdf,
            maintype="application",
            subtype="pdf",
            filename=filename,
        )
    context = ssl.create_default_context()
    try:
        if config["ssl"]:
            with smtplib.SMTP_SSL(
                config["host"], config["port"], timeout=REQUEST_TIMEOUT_SECONDS, context=context
            ) as client:
                _smtp_auth_and_send(client, config, message)
        else:
            with smtplib.SMTP(
                config["host"], config["port"], timeout=REQUEST_TIMEOUT_SECONDS
            ) as client:
                if config["starttls"]:
                    client.starttls(context=context)
                _smtp_auth_and_send(client, config, message)
    except (OSError, smtplib.SMTPException) as error:
        raise AlertDeliveryError("SMTP notification failed") from error


def _smtp_auth_and_send(
    client: smtplib.SMTP | smtplib.SMTP_SSL,
    config: dict[str, Any],
    message: EmailMessage,
) -> None:
    if config["username"]:
        client.login(config["username"], config["password"])
    client.send_message(message)


def _send_telegram(config: dict[str, Any], payload: dict[str, Any]) -> None:
    encoded_pdf = payload.get("report_pdf_base64")
    if isinstance(encoded_pdf, str):
        try:
            pdf = base64.b64decode(encoded_pdf, validate=True)
        except (binascii.Error, ValueError) as error:
            raise AlertDeliveryError("scheduled report PDF is invalid") from error
        url = f"https://api.telegram.org/bot{config['bot_token']}/sendDocument"
        filename = str(payload.get("report_filename") or "sla-report.pdf")
        response = _post_multipart(
            url,
            {"chat_id": config["chat_id"], "caption": _message(payload)},
            "document",
            filename,
            pdf,
        )
    else:
        url = f"https://api.telegram.org/bot{config['bot_token']}/sendMessage"
        body = json.dumps(
            {"chat_id": config["chat_id"], "text": _message(payload)},
            separators=(",", ":"),
        ).encode("utf-8")
        response = _post_json(url, body)
    try:
        result = json.loads(response)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AlertDeliveryError("Telegram returned an invalid response") from error
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise AlertDeliveryError("Telegram rejected the notification")


def _send_webhook(provider: str, config: dict[str, Any], payload: dict[str, Any]) -> None:
    if provider in {"teams", "slack", "sms_webhook"} and payload.get("report_pdf_base64"):
        raise AlertDeliveryError(
            f"{provider} cannot deliver a scheduled report as a PDF attachment"
        )
    if provider == "teams":
        body: dict[str, Any] = {"text": _message(payload)}
    elif provider == "slack":
        body = {"text": _message(payload)}
    elif provider == "sms_webhook":
        body = {
            "to": config["recipient"],
            "message": _message(payload),
            "incident": payload,
        }
    else:
        body = payload
    headers = {"Content-Type": "application/json", "User-Agent": "PulseMonitor"}
    headers.update(config.get("headers", {}))
    _post_json(config["url"], json.dumps(body, ensure_ascii=True).encode("utf-8"), headers)


def _post_json(
    url: str,
    body: bytes,
    headers: dict[str, str] | None = None,
) -> bytes:
    request = urllib.request.Request(
        url,
        data=body,
        headers=headers or {"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise AlertDeliveryError("notification endpoint returned an unsuccessful status")
            body = response.read(65537)
            if not isinstance(body, bytes):
                raise AlertDeliveryError("notification endpoint returned an invalid response")
            return body
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AlertDeliveryError("webhook notification failed") from error


def _post_multipart(
    url: str,
    fields: dict[str, str],
    file_field: str,
    filename: str,
    file_data: bytes,
) -> bytes:
    boundary = f"PulseMonitor-{uuid.uuid4().hex}"
    chunks = bytearray()
    for key, value in fields.items():
        chunks.extend(f"--{boundary}\r\n".encode())
        chunks.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode())
        chunks.extend(value.encode("utf-8"))
        chunks.extend(b"\r\n")
    chunks.extend(f"--{boundary}\r\n".encode())
    chunks.extend(
        (
            f'Content-Disposition: form-data; name="{file_field}"; '
            f'filename="{filename}"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode()
    )
    chunks.extend(file_data)
    chunks.extend(f"\r\n--{boundary}--\r\n".encode())
    request = urllib.request.Request(
        url,
        data=bytes(chunks),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "PulseMonitor",
        },
        method="POST",
    )
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise AlertDeliveryError("notification endpoint returned an unsuccessful status")
            return response.read(65537)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AlertDeliveryError("Telegram PDF delivery failed") from error


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        request: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        message: str,
        headers: Message,
        new_url: str,
    ) -> urllib.request.Request | None:
        return None


def _quiet_resume(channel: AlertChannel, now: datetime, urgency: str) -> datetime | None:
    if urgency == "critical" or channel.quiet_start is None or channel.quiet_end is None:
        return None
    local_now = now.astimezone(ZoneInfo(channel.timezone))
    current = local_now.timetz().replace(tzinfo=None)
    start = channel.quiet_start
    end = channel.quiet_end
    quiet = start <= current < end if start < end else current >= start or current < end
    if not quiet:
        return None
    end_date = local_now.date()
    if start >= end and current >= start:
        end_date += timedelta(days=1)
    local_end = datetime.combine(end_date, end, tzinfo=ZoneInfo(channel.timezone))
    return local_end.astimezone(UTC)


__all__ = [
    "AlertDeliveryError",
    "AlertDeliveryService",
    "ChannelSummary",
    "deliver_notification",
]
