"""Add configurable project-scoped requirement identifier policies and sequences.

Revision ID: 0006_reqman_identifier_policy
Revises: 0005_reqman_identifiers
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_reqman_identifier_policy"
down_revision = "0005_reqman_identifiers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_identifier_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("namespace", sa.String(80), nullable=False),
        sa.Column("prefix", sa.String(80)),
        sa.Column("separator", sa.String(10), nullable=False),
        sa.Column("suffix", sa.String(80)),
        sa.Column("start_at", sa.Integer(), nullable=False),
        sa.Column("padding_width", sa.Integer(), nullable=False),
        sa.Column("identifier_type", sa.String(20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "namespace", name="uq_reqman_identifier_policy_project_namespace"),
        sa.CheckConstraint("start_at >= 1", name="ck_reqman_identifier_policy_start_positive"),
        sa.CheckConstraint("padding_width >= 0 AND padding_width <= 20", name="ck_reqman_identifier_policy_padding"),
        sa.CheckConstraint("identifier_type IN ('temporary', 'permanent')", name="ck_reqman_identifier_policy_type"),
    )
    op.create_index("ix_reqman_identifier_policy_project", "reqman_identifier_policies", ["project_id"])
    op.create_table(
        "reqman_identifier_sequences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("namespace", sa.String(80), nullable=False),
        sa.Column("next_value", sa.Integer(), nullable=False),
        sa.UniqueConstraint("project_id", "namespace", name="uq_reqman_identifier_sequence_project_namespace"),
        sa.CheckConstraint("next_value >= 1", name="ck_reqman_identifier_sequence_positive"),
    )


def downgrade() -> None:
    op.drop_table("reqman_identifier_sequences")
    op.drop_index("ix_reqman_identifier_policy_project", table_name="reqman_identifier_policies")
    op.drop_table("reqman_identifier_policies")
