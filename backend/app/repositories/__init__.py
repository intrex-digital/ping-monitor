"""Database access. Only this package reads or writes through SQLAlchemy.

Each repository takes a session and never commits: the caller owns the transaction, so a service can
group several writes and roll them back together.
"""

from app.repositories.hosts import HostRepository
from app.repositories.leases import ProbeLeaseRepository
from app.repositories.ping_results import NewPingResult, PingResultRepository
from app.repositories.settings import SettingRepository
from app.repositories.status_events import StatusEventRepository
from app.repositories.targets import TargetRepository
from app.repositories.users import SessionRepository, UserRepository

__all__ = [
    "HostRepository",
    "NewPingResult",
    "PingResultRepository",
    "ProbeLeaseRepository",
    "SessionRepository",
    "SettingRepository",
    "StatusEventRepository",
    "TargetRepository",
    "UserRepository",
]
