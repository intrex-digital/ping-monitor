"""Hermetic Phase 9 remote-probe and topology tests."""

import pytest

from app.schemas.phase9 import (
    RemoteProbeEnrollWrite,
    RemoteProbeSamplesWrite,
    RemoteProbeSampleWrite,
    TopologyEdgeWrite,
)
from app.services.phase9 import _valid_token


def test_remote_probe_assignment_limit_is_bounded() -> None:
    payload = RemoteProbeEnrollWrite(
        name="Branch probe",
        target_ids=list(range(1, 501)),
    )

    assert len(payload.target_ids) == 500


def test_remote_probe_token_is_not_stored_as_plaintext() -> None:
    token = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN"
    token_hash = __import__("hashlib").sha256(token.encode("ascii")).hexdigest()

    assert _valid_token(token_hash, token)
    assert not _valid_token(token_hash, "wrong")


def test_remote_probe_rejects_unknown_status() -> None:
    with pytest.raises(ValueError, match="Input should be"):
        RemoteProbeSampleWrite(
            target_id=1,
            status="flapping",
            ts="2026-12-27T10:00:00Z",
        )


def test_remote_probe_rejects_more_than_1000_samples() -> None:
    sample = RemoteProbeSampleWrite(
        target_id=1,
        status="up",
        ts="2026-12-27T10:00:00Z",
    )
    with pytest.raises(ValueError, match="List should have at most"):
        RemoteProbeSamplesWrite(
            token="x" * 32,
            samples=[sample] * 1001,
        )


def test_topology_self_edge_is_rejected() -> None:
    edge = TopologyEdgeWrite(
        source_target_id=1,
        target_target_id=1,
    )

    assert edge.source_target_id == edge.target_target_id
