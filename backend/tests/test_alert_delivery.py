"""Tests for notification provider validation and transport behavior."""

from __future__ import annotations

import json
from datetime import UTC, datetime, time
from email.message import EmailMessage

import pytest

from app.models import AlertChannel
from app.services import alert_delivery
from app.services.alert_delivery import AlertDeliveryError


@pytest.mark.parametrize("port", ["bad", 0, 65536, None])
def test_smtp_rejects_invalid_ports(port: object) -> None:
    with pytest.raises(AlertDeliveryError, match="SMTP port"):
        alert_delivery._validate_config(
            "smtp",
            {
                "host": "smtp.example.com",
                "sender": "monitor@example.com",
                "recipient": "ops@example.com",
                "port": port,
            },
        )


def test_smtp_boolean_options_must_be_json_booleans() -> None:
    with pytest.raises(AlertDeliveryError, match="must be booleans"):
        alert_delivery._validate_config(
            "smtp",
            {
                "host": "smtp.example.com",
                "sender": "monitor@example.com",
                "recipient": "ops@example.com",
                "starttls": "false",
            },
        )


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "attacker.example"},
        {"X-Test": "valid\r\nInjected: yes"},
        {"": "value"},
    ],
)
def test_webhook_rejects_restricted_headers(headers: dict[str, str]) -> None:
    with pytest.raises(AlertDeliveryError, match="headers"):
        alert_delivery._validate_config(
            "webhook",
            {"url": "https://hooks.example.com/notify", "headers": headers},
        )


@pytest.mark.parametrize("url", ["https://hooks.example.com:70000/send", "https://[invalid/send"])
def test_webhook_rejects_malformed_urls(url: str) -> None:
    with pytest.raises(AlertDeliveryError, match="URL"):
        alert_delivery._validate_config("webhook", {"url": url})


def test_telegram_rejection_is_not_reported_as_a_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alert_delivery, "_post_json", lambda *_args: b'{"ok":false}')

    with pytest.raises(AlertDeliveryError, match="Telegram rejected"):
        alert_delivery._send_telegram(
            {"bot_token": "token", "chat_id": "123"},
            {"title": "Alert", "message": "Host is down"},
        )


def test_telegram_accepts_only_a_positive_provider_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[tuple[str, bytes]] = []
    monkeypatch.setattr(
        alert_delivery,
        "_post_json",
        lambda url, body, *_args: requests.append((url, body)) or b'{"ok":true}',
    )

    alert_delivery._send_telegram(
        {"bot_token": "secret-token", "chat_id": "123"},
        {"title": "Alert", "message": "Host is down"},
    )

    assert len(requests) == 1
    assert "/botsecret-token/sendMessage" in requests[0][0]
    assert b'"chat_id":"123"' in requests[0][1]


@pytest.mark.parametrize(
    ("provider", "config", "expected"),
    [
        ("teams", {"url": "https://teams.example/hook"}, {"text"}),
        ("slack", {"url": "https://slack.example/hook"}, {"text"}),
        ("webhook", {"url": "https://hooks.example/alert"}, {"incident", "title", "message"}),
        (
            "sms_webhook",
            {"url": "https://sms.example/send", "recipient": "+15551234567"},
            {"to", "message", "incident"},
        ),
    ],
)
def test_webhook_providers_send_their_expected_payloads(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    config: dict[str, str],
    expected: set[str],
) -> None:
    requests: list[tuple[str, bytes]] = []
    monkeypatch.setattr(
        alert_delivery,
        "_post_json",
        lambda url, body, *_args: requests.append((url, body)) or b"",
    )

    alert_delivery._send_webhook(
        provider,
        config,
        {"title": "Alert", "message": "Host is down", "incident": {"id": 42}},
    )

    request_url, body = requests[0]
    assert request_url == config["url"]
    assert set(json.loads(body)) == expected


def test_smtp_delivers_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[EmailMessage] = []

    class FakeSmtp:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> FakeSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self, **_kwargs: object) -> None:
            return None

        def send_message(self, message: EmailMessage) -> None:
            sent.append(message)

    monkeypatch.setattr(alert_delivery.smtplib, "SMTP", FakeSmtp)
    alert_delivery._send_smtp(
        {
            "host": "smtp.example.com",
            "port": 587,
            "sender": "monitor@example.com",
            "recipient": "ops@example.com",
            "username": "",
            "password": "",
            "starttls": True,
            "ssl": False,
        },
        {"title": "Alert\r\nInjected", "message": "Host is down"},
    )

    assert len(sent) == 1
    assert sent[0]["Subject"] == "Alert  Injected"


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 5, 4, 23, 0, tzinfo=UTC), datetime(2026, 5, 5, 6, 0, tzinfo=UTC)),
        (datetime(2026, 5, 5, 5, 30, tzinfo=UTC), datetime(2026, 5, 5, 6, 0, tzinfo=UTC)),
    ],
)
def test_quiet_hours_resume_at_the_local_end(
    now: datetime, expected: datetime
) -> None:
    channel = AlertChannel(
        quiet_start=time(22),
        quiet_end=time(6),
        timezone="UTC",
    )

    assert alert_delivery._quiet_resume(channel, now, "warning") == expected


def test_critical_notifications_bypass_quiet_hours() -> None:
    channel = AlertChannel(
        quiet_start=time(22),
        quiet_end=time(6),
        timezone="UTC",
    )

    assert (
        alert_delivery._quiet_resume(
            channel,
            datetime(2026, 5, 4, 23, 0, tzinfo=UTC),
            "critical",
        )
        is None
    )
