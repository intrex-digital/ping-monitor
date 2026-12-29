"""Live WebSocket message scope tests."""

from app.api.live import filter_status_message, filter_tool_message


def test_scoped_live_status_excludes_other_hosts_but_keeps_tool_events() -> None:
    status = {
        "type": "status",
        "hosts": [{"host_id": 1}, {"host_id": 2}],
    }
    tool = {"type": "tool", "run_id": "run-1", "event": "completed"}

    assert filter_status_message(status, frozenset({2})) == {
        "type": "status",
        "hosts": [{"host_id": 2}],
    }
    assert filter_status_message(tool, frozenset({2})) is tool
    assert filter_status_message(status, None) is status


def test_live_tool_events_are_visible_only_to_their_owner() -> None:
    event = {"type": "tool", "run_id": "run-1", "event": "completed"}

    def owner_check(run_id: str, user_id: int) -> bool:
        return run_id == "run-1" and user_id == 7

    assert filter_tool_message(event, 7, owner_check) is event
    assert filter_tool_message(event, 8, owner_check) is None
    assert filter_tool_message({"type": "tool"}, 7, owner_check) is None
