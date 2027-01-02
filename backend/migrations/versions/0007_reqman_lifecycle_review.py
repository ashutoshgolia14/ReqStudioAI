"""Add Req Man lifecycle and review persistence foundation.

Revision ID: 0007_reqman_lifecycle_review
Revises: 0006_reqman_identifier_policy
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_reqman_lifecycle_review"
down_revision = "0006_reqman_identifier_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "reqman_requirements",
        sa.Column("review_responsible_subject", sa.String(255), nullable=True),
    )
    op.add_column(
        "reqman_requirements",
        sa.Column("active_review_revision_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_reqman_requirement_active_review_revision",
        "reqman_requirements", "reqman_requirement_revisions",
        ["active_review_revision_id"], ["id"], ondelete="RESTRICT",
    )

    op.create_table(
        "reqman_lifecycle_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_id", sa.String(200), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("policy_data", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", name="uq_reqman_lifecycle_policy_project"),
    )
    op.create_index(
        "ix_reqman_lifecycle_policy_project",
        "reqman_lifecycle_policies", ["project_id"],
    )

    op.create_table(
        "reqman_requirement_lifecycle_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("command", sa.String(40), nullable=False),
        sa.Column("from_state", sa.String(32), nullable=False),
        sa.Column("to_state", sa.String(32), nullable=False),
        sa.Column("actor_subject", sa.String(255), nullable=False),
        sa.Column("reviewer_subject", sa.String(255), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("policy_id", sa.String(200), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("version_before", sa.Integer(), nullable=False),
        sa.Column("version_after", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_reqman_lifecycle_events_requirement_time",
        "reqman_requirement_lifecycle_events", ["requirement_id", "created_at"],
    )
    op.create_index(
        "ix_reqman_lifecycle_events_project_time",
        "reqman_requirement_lifecycle_events", ["project_id", "created_at"],
    )

    op.create_table(
        "reqman_requirement_review_decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("reviewer_subject", sa.String(255), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("policy_id", sa.String(200), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("version_before", sa.Integer(), nullable=False),
        sa.Column("version_after", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("revision_id", name="uq_reqman_review_decision_revision"),
        sa.CheckConstraint("decision IN ('Accepted', 'Rejected')",
                           name="ck_reqman_review_decision_value"),
    )
    op.create_index(
        "ix_reqman_review_decisions_requirement_time",
        "reqman_requirement_review_decisions", ["requirement_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reqman_review_decisions_requirement_time",
        table_name="reqman_requirement_review_decisions",
    )
    op.drop_table("reqman_requirement_review_decisions")
    op.drop_index(
        "ix_reqman_lifecycle_events_project_time",
        table_name="reqman_requirement_lifecycle_events",
    )
    op.drop_index(
        "ix_reqman_lifecycle_events_requirement_time",
        table_name="reqman_requirement_lifecycle_events",
    )
    op.drop_table("reqman_requirement_lifecycle_events")
    op.drop_index(
        "ix_reqman_lifecycle_policy_project",
        table_name="reqman_lifecycle_policies",
    )
    op.drop_table("reqman_lifecycle_policies")
    op.drop_constraint(
        "fk_reqman_requirement_active_review_revision",
        "reqman_requirements", type_="foreignkey",
    )
    op.drop_column("reqman_requirements", "active_review_revision_id")
    op.drop_column("reqman_requirements", "review_responsible_subject")
