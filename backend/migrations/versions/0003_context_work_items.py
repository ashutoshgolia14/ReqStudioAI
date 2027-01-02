"""Persist immutable context snapshots and per-work-item node evidence.

Revision ID: 0003_context_work_items
Revises: 0002_agent_execution
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_context_work_items"
down_revision = "0002_agent_execution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_context_snapshots",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_execution_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", sa.String(200), nullable=False),
        sa.Column("parent_snapshot_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_context_snapshots.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("policy_id", sa.String(200), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.String(32), nullable=False),
        sa.Column("granted_scopes", sa.JSON(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("provenance_json", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "requirement_id", name="uq_context_snapshot_run_requirement"),
    )
    op.create_index("ix_context_snapshots_project_run", "agent_context_snapshots", ["project_id", "run_id"])
    op.add_column("agent_execution_node_runs", sa.Column("work_item_id", sa.String(200), nullable=False, server_default="__single__"))
    op.add_column("agent_execution_node_runs", sa.Column("context_snapshot_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_context_snapshots.id", ondelete="RESTRICT"), nullable=True))
    op.add_column("agent_execution_node_runs", sa.Column("context_content_hash", sa.String(64), nullable=True))
    op.drop_constraint("uq_agent_execution_node_run", "agent_execution_node_runs", type_="unique")
    op.create_unique_constraint("uq_agent_execution_node_work_item", "agent_execution_node_runs", ["run_id", "work_item_id", "node_id"])


def downgrade() -> None:
    op.drop_constraint("uq_agent_execution_node_work_item", "agent_execution_node_runs", type_="unique")
    op.create_unique_constraint("uq_agent_execution_node_run", "agent_execution_node_runs", ["run_id", "node_id"])
    op.drop_column("agent_execution_node_runs", "context_content_hash")
    op.drop_column("agent_execution_node_runs", "context_snapshot_id")
    op.drop_column("agent_execution_node_runs", "work_item_id")
    op.drop_index("ix_context_snapshots_project_run", table_name="agent_context_snapshots")
    op.drop_table("agent_context_snapshots")
