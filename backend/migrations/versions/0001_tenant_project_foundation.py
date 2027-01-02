"""Create organization, project and membership tables.

Revision ID: 0001_tenant_project
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_tenant_project"
down_revision = None
branch_labels = None
depends_on = None


def uuid_type():
    return sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", uuid_type(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by_subject", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
        sa.CheckConstraint("status IN ('active', 'suspended')", name="ck_organizations_status"),
    )
    op.create_table(
        "organization_memberships",
        sa.Column("id", uuid_type(), primary_key=True, nullable=False),
        sa.Column("organization_id", uuid_type(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_subject", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_subject", name="uq_org_membership_subject"),
        sa.CheckConstraint("role IN ('owner', 'admin', 'member', 'viewer')", name="ck_org_membership_role"),
    )
    op.create_index("ix_org_memberships_user_subject", "organization_memberships", ["user_subject"])
    op.create_table(
        "projects",
        sa.Column("id", uuid_type(), primary_key=True, nullable=False),
        sa.Column("organization_id", uuid_type(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("description", sa.String(2000), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by_subject", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "key", name="uq_projects_org_key"),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
    )
    op.create_index("ix_projects_organization_id", "projects", ["organization_id"])
    op.create_table(
        "project_memberships",
        sa.Column("id", uuid_type(), primary_key=True, nullable=False),
        sa.Column("project_id", uuid_type(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_subject", sa.String(255), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "user_subject", name="uq_project_membership_subject"),
        sa.CheckConstraint("role IN ('project_owner', 'project_manager', 'engineer', 'reviewer', 'viewer')", name="ck_project_membership_role"),
    )
    op.create_index("ix_project_memberships_user_subject", "project_memberships", ["user_subject"])


def downgrade() -> None:
    op.drop_index("ix_project_memberships_user_subject", table_name="project_memberships")
    op.drop_table("project_memberships")
    op.drop_index("ix_projects_organization_id", table_name="projects")
    op.drop_table("projects")
    op.drop_index("ix_org_memberships_user_subject", table_name="organization_memberships")
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
