"""Add path diagnostics: trace runs, hops and diagnostic jobs.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12

Diagnostic history is separate from `probe_samples` so a 30-hop MTR or a PMTUD sweep cannot
bloat the high-frequency telemetry stream. See `docs/PATH-DIAGNOSTICS.md` and ADR-026...029.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diagnostic_jobs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("requested_by", sa.String(length=100), nullable=False),
        sa.Column(
            "target_id",
            sa.BigInteger(),
            sa.ForeignKey("targets.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "worker_id",
            sa.Integer(),
            sa.ForeignKey("probe_workers.id"),
            nullable=False,
        ),
        sa.Column("tool_type", sa.String(length=16), nullable=False),
        sa.Column(
            "params_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("output_summary", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("error_detail", sa.Text()),
        sa.CheckConstraint(
            "tool_type IN ('mtr','pmtud','tcp_probe','dns_trace')",
            name=op.f("ck_diagnostic_jobs_tool_type"),
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','completed','failed','cancelled')",
            name=op.f("ck_diagnostic_jobs_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diagnostic_jobs")),
    )
    op.create_index(
        "ix_diagnostic_jobs_status_created",
        "diagnostic_jobs",
        ["status", "created_at"],
    )

    op.create_table(
        "trace_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "target_id",
            sa.BigInteger(),
            sa.ForeignKey("targets.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "worker_id",
            sa.Integer(),
            sa.ForeignKey("probe_workers.id"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("mode", sa.String(length=8), nullable=False),
        sa.Column("probe_impl", sa.String(length=32), server_default="icmp-api", nullable=False),
        sa.Column("dest_port", sa.Integer()),
        sa.Column("max_hops", sa.Integer(), nullable=False),
        sa.Column("packet_size", sa.Integer(), nullable=False),
        sa.Column("df_flag", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("probes_per_hop", sa.Integer(), nullable=False),
        sa.Column("path_hash", sa.String(length=64)),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_detail", sa.Text()),
        sa.Column("initiated_by", sa.String(length=100)),
        sa.Column(
            "diagnostic_job_id",
            sa.BigInteger(),
            sa.ForeignKey("diagnostic_jobs.id", ondelete="SET NULL"),
        ),
        sa.CheckConstraint("mode IN ('icmp','udp','tcp')", name=op.f("ck_trace_runs_mode")),
        sa.CheckConstraint(
            "status IN ('running','completed','failed','cancelled')",
            name=op.f("ck_trace_runs_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trace_runs")),
    )
    op.create_index(
        "ix_trace_runs_target_started",
        "trace_runs",
        ["target_id", "started_at"],
    )

    op.create_table(
        "trace_hops",
        sa.Column(
            "run_id",
            sa.BigInteger(),
            sa.ForeignKey("trace_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hop_num", sa.Integer(), nullable=False),
        sa.Column("hop_ip", postgresql.INET()),
        sa.Column("hop_ip_alt", postgresql.ARRAY(postgresql.INET())),
        sa.Column("hop_hostname", sa.String(length=253)),
        sa.Column("asn", sa.Integer()),
        sa.Column("as_org", sa.String(length=200)),
        sa.Column("sent_count", sa.Integer(), nullable=False),
        sa.Column("recv_count", sa.Integer(), nullable=False),
        sa.Column("loss_pct", sa.Numeric(6, 3), nullable=False),
        sa.Column("rtt_min_us", sa.Integer()),
        sa.Column("rtt_avg_us", sa.Integer()),
        sa.Column("rtt_max_us", sa.Integer()),
        sa.Column("jitter_us", sa.Integer()),
        sa.Column("last_rtt_us", sa.Integer()),
        sa.Column(
            "probable_rate_limit",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("statuses", postgresql.ARRAY(sa.Text())),
        sa.PrimaryKeyConstraint("run_id", "hop_num", name=op.f("pk_trace_hops")),
    )


def downgrade() -> None:
    op.drop_table("trace_hops")
    op.drop_index("ix_trace_runs_target_started", table_name="trace_runs")
    op.drop_table("trace_runs")
    op.drop_index("ix_diagnostic_jobs_status_created", table_name="diagnostic_jobs")
    op.drop_table("diagnostic_jobs")
