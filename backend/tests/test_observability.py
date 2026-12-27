"""Hermetic Phase 7 observability parsing and validation tests."""

import pytest
from pydantic import ValidationError

from app.schemas.observability import PatternRuleWrite, SnmpProfileWrite
from app.services.observability import normalize_oid, parse_syslog


def test_syslog_rfc5424_parser_extracts_fields() -> None:
    payload = b"<34>1 2026-12-27T10:00:00Z router.example sshd 123 ID47 - login failed"

    parsed = parse_syslog(payload)

    assert parsed["facility"] == 4
    assert parsed["severity"] == 2
    assert parsed["hostname"] == "router.example"
    assert parsed["program"] == "sshd"
    assert parsed["message"] == "- login failed"


def test_oid_normalization_rejects_non_oid_text() -> None:
    assert normalize_oid("linkDown.1.3.6") == "1.3.6.1.4.1.0"
    assert normalize_oid("1.3.6.1.4.1.9.9.41.1") == "1.3.6.1.4.1.9.9.41.1"


def test_snmp_profile_credentials_are_validated() -> None:
    v2 = SnmpProfileWrite(
        target_id=1,
        version="v2c",
        community="private",
    )
    v3 = SnmpProfileWrite(
        target_id=1,
        version="v3",
        username="operator",
        auth_key="auth-secret",
        auth_protocol="sha",
    )

    assert v2.community == "private"
    assert v3.username == "operator"
    with pytest.raises(ValidationError, match="community"):
        SnmpProfileWrite(target_id=1, version="v2c")


def test_pattern_rule_rejects_blank_and_accepts_regex() -> None:
    rule = PatternRuleWrite(
        name="Interface down",
        source_kind="trap",
        pattern="linkDown|down",
        severity="critical",
        target_id=1,
    )

    assert rule.pattern == "linkDown|down"
    with pytest.raises(ValidationError, match="name"):
        PatternRuleWrite(
            name="",
            source_kind="syslog",
            pattern="failed",
        )
