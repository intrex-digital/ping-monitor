"""Tests for the request models that enforce SECURITY.md limits."""

import pytest
from pydantic import ValidationError

from app.api.monitoring import SettingsUpdate


def settings_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "interval_seconds": 5.0,
        "retry_seconds": 2.0,
        "timeout_ms": 1000,
        "failure_threshold": 3,
        "warning_latency_ms": 150,
        "warning_loss_percent": 2.0,
    }
    payload.update(overrides)
    return payload


def test_the_documented_defaults_are_valid() -> None:
    model = SettingsUpdate.model_validate(settings_payload())

    assert model.interval_seconds == 5.0


@pytest.mark.parametrize("interval", [0, 0.5, -1])
def test_an_interval_below_one_second_is_refused(interval: float) -> None:
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(interval_seconds=interval))


@pytest.mark.parametrize("retry", [0, 0.5, -1])
def test_a_retry_below_one_second_is_refused(retry: float) -> None:
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(retry_seconds=retry))


def test_an_interval_above_an_hour_is_refused() -> None:
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(interval_seconds=3601))


def test_lookup_settings_accept_valid_servers_and_refuse_urls() -> None:
    model = SettingsUpdate.model_validate(
        settings_payload(
            external_lookups=True,
            external_http_checks=True,
            rdap_lookups=True,
            port_scan_remote=True,
            sntp_server=" pool.ntp.org ",
            dns_resolver=" 1.1.1.1 ",
            dns_resolver_secondary=" 8.8.8.8 ",
        )
    )
    assert model.external_lookups is True
    assert model.external_http_checks is True
    assert model.rdap_lookups is True
    assert model.port_scan_remote is True
    assert model.sntp_server == "pool.ntp.org"
    assert model.dns_resolver == "1.1.1.1"
    assert model.dns_resolver_secondary == "8.8.8.8"

    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(sntp_server="https://pool.ntp.org"))
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(dns_resolver="bad server"))
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(dns_resolver_secondary="bad server"))

    tok = SettingsUpdate.model_validate(settings_payload(ipinfo_token=" sample-token "))
    assert tok.ipinfo_token == "sample-token"
    with pytest.raises(ValidationError):
        SettingsUpdate.model_validate(settings_payload(ipinfo_token="bad token with spaces"))
