"""Database models mapped to the tables.

Every model is imported here so that `Base.metadata` is complete for Alembic and for creating a
schema in tests.
"""

from app.models.alerting import (
    AlertChannel,
    AlertIncident,
    AlertRule,
    AlertRuleState,
    NotificationOutbox,
)
from app.models.base import Base
from app.models.diagnostics import DiagnosticJob, TraceHop, TraceRun
from app.models.event import StatusEvent
from app.models.host import Host
from app.models.inventory import DeviceGroup, Site, TargetGroupMembership
from app.models.inventory_phase6 import DiscoveryResult, DiscoveryRun, IpReservation
from app.models.ipam import (
    IanaSpecialPrefix,
    IpamAssignment,
    IpamAuditEvent,
    IpamCustomer,
    IpamImportBatch,
    IpamPrefix,
    IpamRegistryBlock,
)
from app.models.observability import (
    ObservabilityPatternRule,
    SnmpProfile,
    SnmpSample,
    SnmpTrap,
    SyslogEvent,
)
from app.models.phase8 import (
    AgentSample,
    ConfigBackupProfile,
    ConfigSnapshot,
    ServerAgent,
)
from app.models.phase9 import RemoteProbeAssignment, TopologyEdge, TopologyNode
from app.models.phase10 import ApiToken
from app.models.phase12 import BackupRecord
from app.models.ping import OUTCOME_VALUES, PingHourly, PingRecord
from app.models.reports import ReportSchedule
from app.models.setting import Setting
from app.models.targets import (
    MaintenanceWindow,
    ProbeLease,
    ProbeWorker,
    ServiceCheck,
    ServiceCheckResult,
    ServiceCheckRollup,
    Target,
    TargetBaseline,
    TargetDependency,
    TargetHealthEvent,
    TargetState,
)
from app.models.telemetry import ProbeRollup1h, ProbeRollup1m, ProbeSample
from app.models.user import DirectoryConfig, User, UserSession, UserSiteScope

__all__ = [
    "OUTCOME_VALUES",
    "AgentSample",
    "AlertChannel",
    "AlertIncident",
    "AlertRule",
    "AlertRuleState",
    "ApiToken",
    "BackupRecord",
    "Base",
    "ConfigBackupProfile",
    "ConfigSnapshot",
    "DeviceGroup",
    "DiagnosticJob",
    "DirectoryConfig",
    "DiscoveryResult",
    "DiscoveryRun",
    "Host",
    "IanaSpecialPrefix",
    "IpReservation",
    "IpamAssignment",
    "IpamAuditEvent",
    "IpamCustomer",
    "IpamImportBatch",
    "IpamPrefix",
    "IpamRegistryBlock",
    "MaintenanceWindow",
    "NotificationOutbox",
    "ObservabilityPatternRule",
    "PingHourly",
    "PingRecord",
    "ProbeLease",
    "ProbeRollup1h",
    "ProbeRollup1m",
    "ProbeSample",
    "ProbeWorker",
    "RemoteProbeAssignment",
    "ReportSchedule",
    "ServerAgent",
    "ServiceCheck",
    "ServiceCheckResult",
    "ServiceCheckRollup",
    "Setting",
    "Site",
    "SnmpProfile",
    "SnmpSample",
    "SnmpTrap",
    "StatusEvent",
    "SyslogEvent",
    "Target",
    "TargetBaseline",
    "TargetDependency",
    "TargetGroupMembership",
    "TargetHealthEvent",
    "TargetState",
    "TopologyEdge",
    "TopologyNode",
    "TraceHop",
    "TraceRun",
    "User",
    "UserSession",
    "UserSiteScope",
]
