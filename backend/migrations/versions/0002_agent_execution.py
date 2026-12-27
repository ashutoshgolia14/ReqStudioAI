"""Persist agent execution runs and workflow node evidence.

Revision ID: 0002_agent_execution
Revises: 0001_tenant_project
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_agent_execution"
down_revision = "0001_tenant_project"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_execution_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_by_subject", sa.String(255), nullable=False),
        sa.Column("service_pack_id", sa.String(200), nullable=False),
        sa.Column("service_pack_version", sa.String(64), nullable=False),
        sa.Column("task_id", sa.String(200), nullable=False),
        sa.Column("task_version", sa.String(64), nullable=False),
        sa.Column("workflow_id", sa.String(200), nullable=False),
        sa.Column("workflow_version", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("input_data", sa.JSON(), nullable=False),
        sa.Column("resolved_manifest", sa.JSON(), nullable=False),
        sa.Column("result_data", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(4000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'waiting_for_human', 'completed', "
            "'completed_with_findings', 'failed', 'cancelled', 'timed_out')",
            name="ck_agent_execution_run_status",
        ),
    )
    op.create_index("ix_agent_runs_project_created", "agent_execution_runs", ["project_id", "created_at"])
    op.create_index("ix_agent_runs_org_status", "agent_execution_runs", ["organization_id", "status"])

    op.create_table(
        "agent_execution_node_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_execution_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("node_id", sa.String(160), nullable=False),
        sa.Column("node_type", sa.String(40), nullable=False),
        sa.Column("agent_id", sa.String(200), nullable=True),
        sa.Column("agent_version", sa.String(64), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("input_data", sa.JSON(), nullable=True),
        sa.Column("result_data", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(4000), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "node_id", name="uq_agent_execution_node_run"),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'skipped', 'cancelled')",
            name="ck_agent_execution_node_status",
        ),
    )
    op.create_index("ix_agent_node_runs_run_status", "agent_execution_node_runs", ["run_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_agent_node_runs_run_status", table_name="agent_execution_node_runs")
    op.drop_table("agent_execution_node_runs")
    op.drop_index("ix_agent_runs_org_status", table_name="agent_execution_runs")
    op.drop_index("ix_agent_runs_project_created", table_name="agent_execution_runs")
    op.drop_table("agent_execution_runs")
