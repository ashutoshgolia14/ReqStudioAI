"""Add auditable OPL duplicate nomination and confirmation.

Revision ID: 0010_reqman_opl_duplicates
Revises: 0009_reqman_relationships
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_reqman_opl_duplicates"
down_revision = "0009_reqman_relationships"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reqman_opl_duplicate_candidates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("candidate_opl_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("canonical_opl_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="Pending"),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("nominated_by", sa.String(255), nullable=False),
        sa.Column("candidate_version", sa.Integer(), nullable=False),
        sa.Column("canonical_version", sa.Integer(), nullable=False),
        sa.Column("decided_by", sa.String(255), nullable=True),
        sa.Column("decision_rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("candidate_opl_id <> canonical_opl_id",
                           name="ck_reqman_opl_duplicate_candidate_not_self"),
        sa.CheckConstraint("status IN ('Pending', 'Confirmed', 'Rejected')",
                           name="ck_reqman_opl_duplicate_candidate_status"),
        sa.UniqueConstraint("project_id", "candidate_opl_id", "canonical_opl_id",
                            name="uq_reqman_opl_duplicate_candidate_pair"),
    )
    op.create_index(
        "ix_reqman_opl_duplicate_candidate_status",
        "reqman_opl_duplicate_candidates", ["project_id", "status"],
    )
    op.create_table(
        "reqman_opl_duplicate_links",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("duplicate_opl_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("canonical_opl_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("candidate_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("reqman_opl_duplicate_candidates.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("confirmed_by", sa.String(255), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("duplicate_version_before", sa.Integer(), nullable=False),
        sa.Column("duplicate_version_after", sa.Integer(), nullable=False),
        sa.Column("canonical_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("duplicate_opl_id <> canonical_opl_id",
                           name="ck_reqman_opl_duplicate_link_not_self"),
        sa.UniqueConstraint("project_id", "duplicate_opl_id",
                            name="uq_reqman_opl_duplicate_link_duplicate"),
    )
    op.create_index(
        "ix_reqman_opl_duplicate_link_canonical",
        "reqman_opl_duplicate_links", ["project_id", "canonical_opl_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_reqman_opl_duplicate_link_canonical",
                  table_name="reqman_opl_duplicate_links")
    op.drop_table("reqman_opl_duplicate_links")
    op.drop_index("ix_reqman_opl_duplicate_candidate_status",
                  table_name="reqman_opl_duplicate_candidates")
    op.drop_table("reqman_opl_duplicate_candidates")
