"""Add typed Req Man relationship registry and persistence.

Revision ID: 0009_reqman_relationships
Revises: 0008_reqman_opl_foundation
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_reqman_relationships"
down_revision = "0008_reqman_opl_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_relationship_type_registries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("registry_id", sa.String(200), nullable=False),
        sa.Column("registry_version", sa.String(64), nullable=False),
        sa.Column("definitions", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", name="uq_reqman_relationship_registry_project"),
    )
    op.create_index(
        "ix_reqman_relationship_registry_project",
        "reqman_relationship_type_registries", ["project_id"],
    )

    op.create_table(
        "reqman_requirement_relationships",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("target_requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_revision_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("target_revision_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("relationship_type", sa.String(100), nullable=False),
        sa.Column("registry_version", sa.String(64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deactivated_by", sa.String(255), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivation_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "source_requirement_id <> target_requirement_id",
            name="ck_reqman_relationship_not_self",
        ),
    )
    op.create_index(
        "ix_reqman_relationship_source", "reqman_requirement_relationships",
        ["project_id", "source_requirement_id"],
    )
    op.create_index(
        "ix_reqman_relationship_target", "reqman_requirement_relationships",
        ["project_id", "target_requirement_id"],
    )
    op.create_index(
        "ix_reqman_relationship_type", "reqman_requirement_relationships",
        ["project_id", "relationship_type"],
    )
    # Separate partial indexes cover current-identity edges and exact-revision edges;
    # NULL values in ordinary unique constraints are not sufficient for this invariant.
    op.create_index(
        "uq_reqman_relationship_current_edge",
        "reqman_requirement_relationships",
        ["project_id", "relationship_type", "source_requirement_id", "target_requirement_id"],
        unique=True,
        postgresql_where=sa.text(
            "active AND source_revision_id IS NULL AND target_revision_id IS NULL"
        ),
        sqlite_where=sa.text(
            "active = 1 AND source_revision_id IS NULL AND target_revision_id IS NULL"
        ),
    )
    op.create_index(
        "uq_reqman_relationship_revision_edge",
        "reqman_requirement_relationships",
        ["project_id", "relationship_type", "source_requirement_id",
         "target_requirement_id", "source_revision_id", "target_revision_id"],
        unique=True,
        postgresql_where=sa.text(
            "active AND source_revision_id IS NOT NULL AND target_revision_id IS NOT NULL"
        ),
        sqlite_where=sa.text(
            "active = 1 AND source_revision_id IS NOT NULL AND target_revision_id IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_reqman_relationship_revision_edge", table_name="reqman_requirement_relationships")
    op.drop_index("uq_reqman_relationship_current_edge", table_name="reqman_requirement_relationships")
    op.drop_index("ix_reqman_relationship_type", table_name="reqman_requirement_relationships")
    op.drop_index("ix_reqman_relationship_target", table_name="reqman_requirement_relationships")
    op.drop_index("ix_reqman_relationship_source", table_name="reqman_requirement_relationships")
    op.drop_table("reqman_requirement_relationships")
    op.drop_index(
        "ix_reqman_relationship_registry_project",
        table_name="reqman_relationship_type_registries",
    )
    op.drop_table("reqman_relationship_type_registries")
