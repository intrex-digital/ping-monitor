"""Database models mapped to the tables.

Every model is imported here so that `Base.metadata` is complete for Alembic and for creating a
schema in tests.
"""

from app.models.base import Base
from app.models.event import StatusEvent
from app.models.host import Host
from app.models.ping import OUTCOME_VALUES, PingHourly, PingRecord
from app.models.setting import Setting
from app.models.user import User, UserSession

__all__ = [
    "OUTCOME_VALUES",
    "Base",
    "Host",
    "PingHourly",
    "PingRecord",
    "Setting",
    "StatusEvent",
    "User",
    "UserSession",
]
