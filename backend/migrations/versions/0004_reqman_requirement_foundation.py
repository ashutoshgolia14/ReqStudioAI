"""Create the initial Req Man requirement storage foundation.

Revision ID: 0004_reqman_requirement_foundation
Revises: 0003_context_work_items
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_reqman_requirement_foundation"
down_revision = "0003_context_work_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_requirements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("primary_identifier", sa.String(200), nullable=False),
        sa.Column("requirement_type", sa.String(100), nullable=False),
        sa.Column("source_type", sa.String(100), nullable=False),
        sa.Column("engineering_level", sa.String(100), nullable=False),
        sa.Column("lifecycle_state", sa.String(100), nullable=False, server_default="Draft"),
        sa.Column("terminal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("injection_level", sa.String(100)),
        sa.Column("derived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text()),
        sa.Column("verification_criteria", sa.Text()),
        sa.Column("verification_method", sa.String(100)),
        sa.Column("verification_status", sa.String(100)),
        sa.Column("quality_review_status", sa.String(100)),
        sa.Column("extension_attributes", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "primary_identifier", name="uq_reqman_requirement_project_identifier"),
        sa.CheckConstraint("length(trim(text)) > 0", name="ck_reqman_requirement_text_nonempty"),
        sa.CheckConstraint("version >= 1", name="ck_reqman_requirement_version_positive"),
    )
    op.create_index("ix_reqman_requirements_project_state", "reqman_requirements", ["project_id", "lifecycle_state"])
    op.create_index("ix_reqman_requirements_project_level", "reqman_requirements", ["project_id", "engineering_level"])

    op.create_table(
        "reqman_requirement_revisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True), sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision_number", sa.String(64), nullable=False),
        sa.Column("content_snapshot", sa.JSON(), nullable=False),
        sa.Column("change_summary", sa.Text()),
        sa.Column("revision_state", sa.String(32), nullable=False),
        sa.Column("source_revision_id", sa.Uuid(as_uuid=True), sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT")),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("accepted_by", sa.String(255)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("requirement_id", "revision_number", name="uq_reqman_revision_number"),
    )
    op.create_index("ix_reqman_revisions_requirement_created", "reqman_requirement_revisions", ["requirement_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_reqman_revisions_requirement_created", table_name="reqman_requirement_revisions")
    op.drop_table("reqman_requirement_revisions")
    op.drop_index("ix_reqman_requirements_project_level", table_name="reqman_requirements")
    op.drop_index("ix_reqman_requirements_project_state", table_name="reqman_requirements")
    op.drop_table("reqman_requirements")
