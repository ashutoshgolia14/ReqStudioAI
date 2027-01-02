"""Add project-scoped requirement identifier and alias registry.

Revision ID: 0005_reqman_identifiers
Revises: 0004_reqman_foundation
"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0005_reqman_identifiers"
down_revision = "0004_reqman_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_requirement_identifiers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("identifier", sa.String(200), nullable=False),
        sa.Column("identifier_type", sa.String(20), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "identifier",
                            name="uq_reqman_identifier_project_value"),
        sa.CheckConstraint(
            "identifier_type IN ('temporary', 'permanent', 'legacy')",
            name="ck_reqman_identifier_type",
        ),
    )
    op.create_index(
        "ix_reqman_identifiers_requirement",
        "reqman_requirement_identifiers", ["requirement_id"],
    )
    op.create_index(
        "ix_reqman_identifiers_project",
        "reqman_requirement_identifiers", ["project_id"],
    )
    # Existing primary identifiers are preserved and imported as permanent IDs.
    identifiers = sa.table(
        "reqman_requirement_identifiers",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("organization_id", sa.Uuid(as_uuid=True)),
        sa.column("project_id", sa.Uuid(as_uuid=True)),
        sa.column("requirement_id", sa.Uuid(as_uuid=True)),
        sa.column("identifier", sa.String(200)),
        sa.column("identifier_type", sa.String(20)),
        sa.column("is_primary", sa.Boolean()),
        sa.column("created_by", sa.String(255)),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    requirements = sa.table(
        "reqman_requirements",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("organization_id", sa.Uuid(as_uuid=True)),
        sa.column("project_id", sa.Uuid(as_uuid=True)),
        sa.column("primary_identifier", sa.String(200)),
        sa.column("created_by", sa.String(255)),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    connection = op.get_bind()
    existing = connection.execute(
        sa.select(
            requirements.c.organization_id, requirements.c.project_id,
            requirements.c.id, requirements.c.primary_identifier,
            requirements.c.created_by, requirements.c.created_at,
        )
    ).mappings()
    for row in existing:
        connection.execute(
            sa.insert(identifiers).values(
                id=uuid4(),
                organization_id=row["organization_id"],
                project_id=row["project_id"],
                requirement_id=row["id"],
                identifier=row["primary_identifier"],
                identifier_type="permanent",
                is_primary=True,
                created_by=row["created_by"],
                created_at=row["created_at"],
            )
        )


def downgrade() -> None:
    op.drop_index("ix_reqman_identifiers_project", table_name="reqman_requirement_identifiers")
    op.drop_index("ix_reqman_identifiers_requirement", table_name="reqman_requirement_identifiers")
    op.drop_table("reqman_requirement_identifiers")
