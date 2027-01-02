"""Add project-scoped Req Man OPL persistence.

Revision ID: 0008_reqman_opl_foundation
Revises: 0007_reqman_lifecycle_review
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_reqman_opl_foundation"
down_revision = "0007_reqman_lifecycle_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_opl_policies",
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
        sa.UniqueConstraint("project_id", name="uq_reqman_opl_policy_project"),
    )
    op.create_index(
        "ix_reqman_opl_policy_project", "reqman_opl_policies", ["project_id"]
    )

    op.create_table(
        "reqman_opls",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("origin_requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("origin_revision_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("resolving_requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("duplicate_of_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("priority", sa.String(40), nullable=False),
        sa.Column("state", sa.String(20), nullable=False, server_default="Open"),
        sa.Column("responsible_subject", sa.String(255), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("resolved_by_subject", sa.String(255), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "state IN ('Open', 'Answered', 'Rejected', 'Deferred', 'Obsolete')",
            name="ck_reqman_opl_state",
        ),
        sa.CheckConstraint("version >= 1", name="ck_reqman_opl_version_positive"),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_reqman_opl_title_nonempty"),
        sa.CheckConstraint("length(trim(question)) > 0", name="ck_reqman_opl_question_nonempty"),
    )
    op.create_index("ix_reqman_opls_project_state", "reqman_opls", ["project_id", "state"])
    op.create_index("ix_reqman_opls_origin_requirement", "reqman_opls", ["origin_requirement_id"])
    op.create_index("ix_reqman_opls_resolving_requirement", "reqman_opls", ["resolving_requirement_id"])
    op.create_index("ix_reqman_opls_duplicate_of", "reqman_opls", ["duplicate_of_id"])

    op.create_table(
        "reqman_opl_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("opl_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("command", sa.String(40), nullable=False),
        sa.Column("from_state", sa.String(20), nullable=True),
        sa.Column("to_state", sa.String(20), nullable=False),
        sa.Column("actor_subject", sa.String(255), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("version_before", sa.Integer(), nullable=False),
        sa.Column("version_after", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reqman_opl_events_opl_time", "reqman_opl_events", ["opl_id", "created_at"])
    op.create_index("ix_reqman_opl_events_project_time", "reqman_opl_events", ["project_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_reqman_opl_events_project_time", table_name="reqman_opl_events")
    op.drop_index("ix_reqman_opl_events_opl_time", table_name="reqman_opl_events")
    op.drop_table("reqman_opl_events")
    op.drop_index("ix_reqman_opls_duplicate_of", table_name="reqman_opls")
    op.drop_index("ix_reqman_opls_resolving_requirement", table_name="reqman_opls")
    op.drop_index("ix_reqman_opls_origin_requirement", table_name="reqman_opls")
    op.drop_index("ix_reqman_opls_project_state", table_name="reqman_opls")
    op.drop_table("reqman_opls")
    op.drop_index("ix_reqman_opl_policy_project", table_name="reqman_opl_policies")
    op.drop_table("reqman_opl_policies")
