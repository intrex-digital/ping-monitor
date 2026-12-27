"""Schema smoke tests for the alert-delivery migration."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.integration


async def test_alert_delivery_schema_is_installed(session: AsyncSession) -> None:
    channel_columns = {
        row[0]
        for row in await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'alert_channels'"
            )
        )
    }
    assert {
        "id",
        "route",
        "provider",
        "encrypted_config",
        "quiet_start",
        "quiet_end",
        "timezone",
    } <= channel_columns

    outbox_columns = {
        row[0]
        for row in await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'notification_outbox'"
            )
        )
    }
    assert {"attempt_count", "next_attempt_at", "lease_expires_at"} <= outbox_columns
