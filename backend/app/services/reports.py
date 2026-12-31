"""SLA reporting, exports, and scheduled report delivery."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import csv
from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO, StringIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    DeviceGroup,
    MaintenanceWindow,
    NotificationOutbox,
    ProbeRollup1h,
    ProbeRollup1m,
    ReportSchedule,
    Site,
    Target,
)
from app.schemas.reports import (
    ReportFormat,
    ReportScheduleRead,
    ReportScheduleUpdate,
    ReportScheduleWrite,
    SlaReportQuery,
    SlaReportRead,
    SlaTargetRow,
)
from app.services.scope import TargetScopes, load_target_scopes, maintenance_applies

REPORT_SCHEDULER_INTERVAL_SECONDS = 30
MINUTE_ROLLUP_MAX_DAYS = 90


class ReportError(Exception):
    """A report or schedule operation was refused."""


class ReportNotFoundError(ReportError):
    pass


class ReportConflictError(ReportError):
    pass


class ReportService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def sla_report(self, query: SlaReportQuery) -> SlaReportRead:
        async with session_scope(self._session_factory) as session:
            return await self._calculate(session, query)

    async def export(self, query: SlaReportQuery, file_format: ReportFormat) -> bytes:
        report = await self.sla_report(query)
        if file_format == "csv":
            output = StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(
                [
                    "target_id",
                    "target_name",
                    "host_or_ip",
                    "site",
                    "groups",
                    "sent",
                    "successful",
                    "failed",
                    "maintenance_excluded",
                    "availability_pct",
                    "sla_target_pct",
                    "meets_sla",
                    "estimated_downtime_seconds",
                    "incidents",
                    "critical_incidents",
                ]
            )
            for row in report.targets:
                writer.writerow(
                    [
                        row.target_id,
                        row.target_name,
                        row.host_or_ip,
                        row.site or "",
                        "; ".join(row.groups),
                        row.sent_count,
                        row.ok_count,
                        row.failed_count,
                        row.excluded_count,
                        row.availability_pct,
                        row.sla_target_pct,
                        row.meets_sla,
                        row.estimated_downtime_seconds,
                        row.incident_count,
                        row.critical_incident_count,
                    ]
                )
            return output.getvalue().encode("utf-8-sig")
        if file_format == "xlsx":
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "SLA report"
            sheet.append(
                [
                    "Target",
                    "Address",
                    "Site",
                    "Groups",
                    "Sent",
                    "Successful",
                    "Failed",
                    "Excluded",
                    "Availability %",
                    "SLA target %",
                    "Meets SLA",
                    "Downtime seconds",
                    "Incidents",
                    "Critical incidents",
                ]
            )
            for row in report.targets:
                sheet.append(
                    [
                        row.target_name,
                        row.host_or_ip,
                        row.site,
                        ", ".join(row.groups),
                        row.sent_count,
                        row.ok_count,
                        row.failed_count,
                        row.excluded_count,
                        row.availability_pct,
                        row.sla_target_pct,
                        row.meets_sla,
                        row.estimated_downtime_seconds,
                        row.incident_count,
                        row.critical_incident_count,
                    ]
                )
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            output = BytesIO()
            workbook.save(output)
            return output.getvalue()
        return _pdf_report(report)

    async def schedules(self) -> list[ReportScheduleRead]:
        async with session_scope(self._session_factory) as session:
            schedules = list(
                (
                    await session.execute(
                        select(ReportSchedule).order_by(ReportSchedule.name, ReportSchedule.id)
                    )
                ).scalars()
            )
            return [_schedule_read(row) for row in schedules]

    async def create_schedule(self, payload: ReportScheduleWrite) -> ReportScheduleRead:
        async with session_scope(self._session_factory) as session:
            await self._validate_scope(session, payload.scope_type, payload.scope_id)
            existing = await session.scalar(
                select(ReportSchedule.id).where(ReportSchedule.name == payload.name)
            )
            if existing is not None:
                raise ReportConflictError("A report schedule with that name already exists")
            row = ReportSchedule(
                **payload.model_dump(exclude={"channels"}),
                channels_json=payload.channels,
            )
            row.next_run_at = next_schedule_time(payload, datetime.now(UTC))
            session.add(row)
            await session.flush()
            await session.refresh(row)
            return _schedule_read(row)

    async def update_schedule(
        self, schedule_id: int, changes: ReportScheduleUpdate
    ) -> ReportScheduleRead:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ReportSchedule, schedule_id)
            if row is None:
                raise ReportNotFoundError("report schedule does not exist")
            row.enabled = changes.enabled
            row.updated_at = datetime.now(UTC)
            row.next_run_at = (
                next_schedule_time(_schedule_write(row), datetime.now(UTC))
                if row.enabled
                else None
            )
            await session.flush()
            return _schedule_read(row)

    async def delete_schedule(self, schedule_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ReportSchedule, schedule_id)
            if row is None:
                raise ReportNotFoundError("report schedule does not exist")
            await session.execute(
                delete(NotificationOutbox).where(
                    NotificationOutbox.report_schedule_id == schedule_id
                )
            )
            await session.delete(row)

    async def run_due(self, *, now: datetime | None = None) -> int:
        moment = (now or datetime.now(UTC)).astimezone(UTC)
        processed = 0
        async with session_scope(self._session_factory) as session:
            due = list(
                (
                    await session.execute(
                        select(ReportSchedule)
                        .where(
                            ReportSchedule.enabled.is_(True),
                            ReportSchedule.next_run_at <= moment,
                        )
                        .order_by(ReportSchedule.next_run_at, ReportSchedule.id)
                        .with_for_update(skip_locked=True)
                    )
                ).scalars()
            )
            for schedule in due:
                current = _schedule_write(schedule)
                start, end = schedule_period(current, moment)
                report = await self._calculate(
                    session,
                    SlaReportQuery(
                        scope_type=schedule.scope_type,
                        scope_id=schedule.scope_id,
                        start_at=start,
                        end_at=end,
                        sla_target_pct=schedule.sla_target_pct,
                    ),
                )
                period_key = start.isoformat()
                payload = {
                    "title": f"SLA report: {schedule.name}",
                    "message": (
                        f"{report.scope_name}: availability "
                        f"{_format_percent(report.availability_pct)} for "
                        f"{report.start_at.isoformat()} to {report.end_at.isoformat()}. "
                        f"Targets meeting SLA: "
                        f"{sum(row.meets_sla is True for row in report.targets)}"
                        f"/{len(report.targets)}. Export from the Reports page."
                    ),
                    "report": {
                        "scope_type": report.scope_type,
                        "scope_id": report.scope_id,
                        "start_at": report.start_at.isoformat(),
                        "end_at": report.end_at.isoformat(),
                        "availability_pct": report.availability_pct,
                        "sla_target_pct": report.sla_target_pct,
                        "estimated_downtime_seconds": report.estimated_downtime_seconds,
                        "incident_count": report.incident_count,
                    },
                    "report_pdf_base64": base64.b64encode(_pdf_report(report)).decode("ascii"),
                    "report_filename": f"sla-report-{schedule.id}-{period_key[:10]}.pdf",
                }
                for channel in schedule.channels_json:
                    session.add(
                        NotificationOutbox(
                            incident_id=None,
                            report_schedule_id=schedule.id,
                            channel=channel,
                            urgency="info",
                            status="pending",
                            dedup_key=f"report:{schedule.id}:{period_key}:{channel}",
                            payload_json=payload,
                        )
                    )
                schedule.next_run_at = next_schedule_time(current, moment)
                schedule.updated_at = moment
                processed += 1
        return processed

    async def run_forever(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.run_due()
            except asyncio.CancelledError:
                raise
            except Exception:
                import logging

                logging.getLogger(__name__).exception("scheduled SLA report pass failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=REPORT_SCHEDULER_INTERVAL_SECONDS)

    async def _calculate(self, session: AsyncSession, query: SlaReportQuery) -> SlaReportRead:
        targets = list(
            (await session.execute(select(Target).order_by(Target.name, Target.id))).scalars()
        )
        scopes = await load_target_scopes(session, targets)
        targets = [
            target
            for target in targets
            if _matches_scope(query.scope_type, query.scope_id, target, scopes)
        ]
        scope_name = await self._scope_name(session, query.scope_type, query.scope_id)
        if not targets:
            return _empty_report(query, scope_name)

        target_ids = [target.id for target in targets]
        bucket_seconds = (
            60
            if query.end_at - query.start_at <= timedelta(days=MINUTE_ROLLUP_MAX_DAYS)
            else 3600
        )
        bucket_delta = timedelta(seconds=bucket_seconds)
        rollup_model = ProbeRollup1m if bucket_seconds == 60 else ProbeRollup1h
        rollups = list(
            (
                await session.execute(
                    select(rollup_model).where(
                        rollup_model.target_id.in_(target_ids),
                        rollup_model.bucket_start < query.end_at,
                        rollup_model.bucket_start + bucket_delta > query.start_at,
                    )
                )
            ).scalars()
        )
        windows = list(
            (
                await session.execute(
                    select(MaintenanceWindow).where(
                        MaintenanceWindow.starts_at < query.end_at,
                        MaintenanceWindow.ends_at > query.start_at,
                    )
                )
            ).scalars()
        )
        windows_by_target: dict[int, list[tuple[datetime, datetime]]] = {
            target.id: [] for target in targets
        }
        for target in targets:
            for window in windows:
                if maintenance_applies(window, target, scopes):
                    windows_by_target[target.id].append(
                        (
                            max(query.start_at, window.starts_at),
                            min(query.end_at, window.ends_at),
                        )
                    )

        totals: dict[int, dict[str, float | int]] = {
            target.id: {
                "sent": 0.0,
                "ok": 0.0,
                "excluded": 0.0,
                "excluded_seconds": _merged_overlap_seconds(
                    windows_by_target[target.id], query.start_at, query.end_at
                ),
                "incidents": 0,
                "critical": 0,
            }
            for target in targets
        }
        for bucket in rollups:
            target_total = totals.get(bucket.target_id)
            if target_total is None:
                continue
            bucket_start = max(query.start_at, bucket.bucket_start)
            bucket_end = min(query.end_at, bucket.bucket_start + bucket_delta)
            bucket_duration = (bucket_end - bucket_start).total_seconds()
            if bucket_duration <= 0:
                continue
            maintenance_seconds = _merged_overlap_seconds(
                windows_by_target[bucket.target_id], bucket_start, bucket_end
            )
            factor = bucket_duration / bucket_seconds
            excluded_factor = min(maintenance_seconds / bucket_seconds, factor)
            available_factor = max(0.0, factor - excluded_factor)
            target_total["sent"] += bucket.sent_count * available_factor
            target_total["ok"] += bucket.ok_count * available_factor
            target_total["excluded"] += bucket.sent_count * excluded_factor

        incident_rows = (
            await session.execute(
                select(AlertIncident, AlertRule.severity).join(
                    AlertRule, AlertRule.id == AlertIncident.rule_id
                ).where(
                    AlertIncident.target_id.in_(target_ids),
                    AlertIncident.opened_at < query.end_at,
                    func.coalesce(AlertIncident.resolved_at, query.end_at) >= query.start_at,
                    AlertIncident.suppressed.is_(False),
                )
            )
        ).all()
        for incident, severity in incident_rows:
            if _is_time_excluded(
                incident.opened_at, windows_by_target[incident.target_id]
            ):
                continue
            totals[incident.target_id]["incidents"] += 1
            if severity == "critical":
                totals[incident.target_id]["critical"] += 1

        group_names = dict(
            (
                await session.execute(select(DeviceGroup.id, DeviceGroup.name))
            ).all()
        )
        site_names = dict((await session.execute(select(Site.id, Site.name))).all())
        rows: list[SlaTargetRow] = []
        for target in targets:
            values = totals[target.id]
            sent = float(values["sent"])
            ok = min(float(values["ok"]), sent)
            failed = max(0.0, sent - ok)
            availability = None if sent == 0 else ok / sent * 100
            group_ids = scopes.groups.get(target.id, frozenset())
            rows.append(
                SlaTargetRow(
                    target_id=target.id,
                    target_name=target.name,
                    host_or_ip=target.host_or_ip,
                    site=site_names.get(target.site_id, target.site),
                    groups=sorted(
                        group_names[group_id]
                        for group_id in group_ids
                        if group_id in group_names
                    ),
                    sent_count=sent,
                    ok_count=ok,
                    failed_count=failed,
                    excluded_count=float(values["excluded"]),
                    availability_pct=availability,
                    sla_target_pct=query.sla_target_pct,
                    meets_sla=(
                        None
                        if availability is None
                        else availability >= query.sla_target_pct
                    ),
                    estimated_downtime_seconds=failed * target.interval_ms / 1000,
                    incident_count=int(values["incidents"]),
                    critical_incident_count=int(values["critical"]),
                )
            )
        sent_total = sum(row.sent_count for row in rows)
        ok_total = sum(row.ok_count for row in rows)
        availability_total = None if sent_total == 0 else ok_total / sent_total * 100
        return SlaReportRead(
            scope_type=query.scope_type,
            scope_id=query.scope_id,
            scope_name=scope_name,
            start_at=query.start_at.astimezone(UTC),
            end_at=query.end_at.astimezone(UTC),
            sla_target_pct=query.sla_target_pct,
            availability_pct=availability_total,
            meets_sla=(
                None if availability_total is None else availability_total >= query.sla_target_pct
            ),
            sent_count=sent_total,
            ok_count=ok_total,
            failed_count=max(0.0, sent_total - ok_total),
            excluded_count=sum(row.excluded_count for row in rows),
            excluded_seconds=sum(float(row["excluded_seconds"]) for row in totals.values()),
            estimated_downtime_seconds=sum(row.estimated_downtime_seconds for row in rows),
            incident_count=sum(row.incident_count for row in rows),
            critical_incident_count=sum(row.critical_incident_count for row in rows),
            targets=rows,
        )

    @staticmethod
    async def _validate_scope(
        session: AsyncSession, scope_type: str, scope_id: int | None
    ) -> None:
        model = {"target": Target, "group": DeviceGroup, "site": Site}.get(scope_type)
        if (
            model is not None
            and scope_id is not None
            and await session.get(model, scope_id) is None
        ):
            raise ReportNotFoundError(f"{scope_type} does not exist")

    async def _scope_name(
        self, session: AsyncSession, scope_type: str, scope_id: int | None
    ) -> str:
        if scope_type == "all":
            return "All targets"
        model = {"target": Target, "group": DeviceGroup, "site": Site}[scope_type]
        row = await session.get(model, scope_id)
        if row is None:
            raise ReportNotFoundError(f"{scope_type} does not exist")
        return row.name


def _matches_scope(
    scope_type: str, scope_id: int | None, target: Target, scopes: TargetScopes
) -> bool:
    if scope_type == "all":
        return True
    if scope_type == "target":
        return target.id == scope_id
    if scope_type == "group":
        return scope_id in scopes.groups.get(target.id, frozenset())
    if scope_type == "site":
        return scope_id in scopes.sites.get(target.id, frozenset())
    return False


def _merged_overlap_seconds(
    intervals: list[tuple[datetime, datetime]], start: datetime, end: datetime
) -> float:
    clipped = sorted(
        (max(start, left), min(end, right))
        for left, right in intervals
        if left < end and right > start
    )
    total = 0.0
    current_start: datetime | None = None
    current_end: datetime | None = None
    for left, right in clipped:
        if right <= left:
            continue
        if current_end is None or left > current_end:
            if current_start is not None and current_end is not None:
                total += (current_end - current_start).total_seconds()
            current_start, current_end = left, right
        elif right > current_end:
            current_end = right
    if current_start is not None and current_end is not None:
        total += (current_end - current_start).total_seconds()
    return total


def _is_time_excluded(at: datetime, intervals: list[tuple[datetime, datetime]]) -> bool:
    return any(start <= at < end for start, end in intervals)


def _empty_report(query: SlaReportQuery, scope_name: str) -> SlaReportRead:
    return SlaReportRead(
        scope_type=query.scope_type,
        scope_id=query.scope_id,
        scope_name=scope_name,
        start_at=query.start_at.astimezone(UTC),
        end_at=query.end_at.astimezone(UTC),
        sla_target_pct=query.sla_target_pct,
        availability_pct=None,
        meets_sla=None,
        sent_count=0,
        ok_count=0,
        failed_count=0,
        excluded_count=0,
        excluded_seconds=0,
        estimated_downtime_seconds=0,
        incident_count=0,
        critical_incident_count=0,
        targets=[],
    )


def _schedule_read(row: ReportSchedule) -> ReportScheduleRead:
    return ReportScheduleRead(
        id=row.id,
        name=row.name,
        cadence=row.cadence,
        period=row.period,
        scope_type=row.scope_type,
        scope_id=row.scope_id,
        sla_target_pct=row.sla_target_pct,
        channels=row.channels_json,
        timezone=row.timezone,
        delivery_time=row.delivery_time,
        weekday=row.weekday,
        day_of_month=row.day_of_month,
        enabled=row.enabled,
        next_run_at=row.next_run_at,
    )


def _schedule_write(row: ReportSchedule) -> ReportScheduleWrite:
    return ReportScheduleWrite(
        name=row.name,
        cadence=row.cadence,
        period=row.period,
        scope_type=row.scope_type,
        scope_id=row.scope_id,
        sla_target_pct=row.sla_target_pct,
        channels=row.channels_json,
        timezone=row.timezone,
        delivery_time=row.delivery_time,
        weekday=row.weekday,
        day_of_month=row.day_of_month,
        enabled=row.enabled,
    )


def next_schedule_time(schedule: ReportScheduleWrite, now: datetime) -> datetime:
    local_now = now.astimezone(ZoneInfo(schedule.timezone))
    candidate_date = local_now.date()
    if schedule.cadence == "daily":
        candidate = datetime.combine(
            candidate_date,
            schedule.delivery_time,
            ZoneInfo(schedule.timezone),
        )
        if candidate <= local_now:
            candidate += timedelta(days=1)
        return candidate.astimezone(UTC)
    if schedule.cadence == "weekly":
        days = (int(schedule.weekday) - candidate_date.weekday()) % 7
        candidate = datetime.combine(
            candidate_date + timedelta(days=days),
            schedule.delivery_time,
            ZoneInfo(schedule.timezone),
        )
        if candidate <= local_now:
            candidate += timedelta(days=7)
        return candidate.astimezone(UTC)
    day_of_month = int(schedule.day_of_month)
    candidate = datetime.combine(
        date(candidate_date.year, candidate_date.month, day_of_month),
        schedule.delivery_time,
        ZoneInfo(schedule.timezone),
    )
    if candidate <= local_now:
        year, month = _next_month(candidate_date.year, candidate_date.month)
        candidate = datetime.combine(
            date(year, month, day_of_month), schedule.delivery_time, ZoneInfo(schedule.timezone)
        )
    return candidate.astimezone(UTC)


def schedule_period(schedule: ReportScheduleWrite, due_at: datetime) -> tuple[datetime, datetime]:
    end = due_at.astimezone(UTC)
    if schedule.period == "calendar_month":
        local_end = end.astimezone(ZoneInfo(schedule.timezone))
        current_month_start = datetime.combine(
            date(local_end.year, local_end.month, 1), time.min, ZoneInfo(schedule.timezone)
        )
        start_local = current_month_start - timedelta(days=1)
        start = datetime.combine(
            date(start_local.year, start_local.month, 1), time.min, ZoneInfo(schedule.timezone)
        )
        return start.astimezone(UTC), current_month_start.astimezone(UTC)
    period_duration = {
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
        "90d": timedelta(days=90),
        "365d": timedelta(days=365),
    }[schedule.period]
    return end - period_duration, end


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _format_percent(value: float | None) -> str:
    return "no data" if value is None else f"{value:.4f}%"


def _pdf_report(report: SlaReportRead) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(letter))
    rows = [["Target", "Address", "Availability", "SLA", "Downtime (s)", "Incidents"]]
    rows.extend(
        [
            [
                _ascii(row.target_name),
                _ascii(row.host_or_ip),
                _format_percent(row.availability_pct),
                f"{row.sla_target_pct:.3f}%",
                f"{row.estimated_downtime_seconds:.1f}",
                str(row.incident_count),
            ]
            for row in report.targets
        ]
    )
    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324d")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    document.build([table])
    return output.getvalue()


def _ascii(value: str) -> str:
    return value.encode("ascii", "replace").decode("ascii")


__all__ = [
    "ReportConflictError",
    "ReportError",
    "ReportNotFoundError",
    "ReportService",
    "next_schedule_time",
    "schedule_period",
]
