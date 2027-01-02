"""SQLAlchemy persistence models for platform and agent execution data."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_organizations_slug"),
        CheckConstraint("status IN ('active', 'suspended')", name="ck_organizations_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_subject", name="uq_org_membership_subject"),
        CheckConstraint("role IN ('owner', 'admin', 'member', 'viewer')", name="ck_org_membership_role"),
        Index("ix_org_memberships_user_subject", "user_subject"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    user_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("organization_id", "key", name="uq_projects_org_key"),
        CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
        Index("ix_projects_organization_id", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    key: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ProjectMembership(Base):
    __tablename__ = "project_memberships"
    __table_args__ = (
        UniqueConstraint("project_id", "user_subject", name="uq_project_membership_subject"),
        CheckConstraint(
            "role IN ('project_owner', 'project_manager', 'engineer', 'reviewer', 'viewer')",
            name="ck_project_membership_role",
        ),
        Index("ix_project_memberships_user_subject", "user_subject"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AgentExecutionRun(Base):
    __tablename__ = "agent_execution_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'waiting_for_human', 'completed', "
            "'completed_with_findings', 'failed', 'cancelled', 'timed_out')",
            name="ck_agent_execution_run_status",
        ),
        Index("ix_agent_runs_project_created", "project_id", "created_at"),
        Index("ix_agent_runs_org_status", "organization_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    requested_by_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    service_pack_id: Mapped[str] = mapped_column(String(200), nullable=False)
    service_pack_version: Mapped[str] = mapped_column(String(64), nullable=False)
    task_id: Mapped[str] = mapped_column(String(200), nullable=False)
    task_version: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(200), nullable=False)
    workflow_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    resolved_manifest: Mapped[dict] = mapped_column(JSON, nullable=False)
    result_data: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(String(4000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AgentExecutionNodeRun(Base):
    __tablename__ = "agent_execution_node_runs"
    __table_args__ = (
        UniqueConstraint("run_id", "work_item_id", "node_id", name="uq_agent_execution_node_work_item"),
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'skipped', 'cancelled')",
            name="ck_agent_execution_node_status",
        ),
        Index("ix_agent_node_runs_run_status", "run_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_execution_runs.id", ondelete="CASCADE"), nullable=False)
    node_id: Mapped[str] = mapped_column(String(160), nullable=False)
    node_type: Mapped[str] = mapped_column(String(40), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(200))
    agent_version: Mapped[str | None] = mapped_column(String(64))
    work_item_id: Mapped[str] = mapped_column(String(200), nullable=False, default="__single__")
    context_snapshot_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_context_snapshots.id", ondelete="RESTRICT"))
    context_content_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    input_data: Mapped[dict | None] = mapped_column(JSON)
    result_data: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(String(4000))
    attempt: Mapped[int] = mapped_column(nullable=False, default=1)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AgentContextSnapshot(Base):
    __tablename__ = "agent_context_snapshots"
    __table_args__ = (
        UniqueConstraint("run_id", "requirement_id", name="uq_context_snapshot_run_requirement"),
        Index("ix_context_snapshots_project_run", "project_id", "run_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_execution_runs.id", ondelete="CASCADE"), nullable=False)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    requirement_id: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_snapshot_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_context_snapshots.id", ondelete="RESTRICT"))
    policy_id: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    granted_scopes: Mapped[list] = mapped_column(JSON, nullable=False)
    payload_json: Mapped[str] = mapped_column(String, nullable=False)
    provenance_json: Mapped[str] = mapped_column(String, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class ReqManIdentifierPolicy(Base):
    __tablename__ = "reqman_identifier_policies"
    __table_args__ = (
        UniqueConstraint("project_id", "namespace", name="uq_reqman_identifier_policy_project_namespace"),
        CheckConstraint("start_at >= 1", name="ck_reqman_identifier_policy_start_positive"),
        CheckConstraint("padding_width >= 0 AND padding_width <= 20", name="ck_reqman_identifier_policy_padding"),
        CheckConstraint("identifier_type IN ('temporary', 'permanent')", name="ck_reqman_identifier_policy_type"),
        Index("ix_reqman_identifier_policy_project", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    namespace: Mapped[str] = mapped_column(String(80), nullable=False, default="requirement")
    prefix: Mapped[str | None] = mapped_column(String(80))
    separator: Mapped[str] = mapped_column(String(10), nullable=False, default="-")
    suffix: Mapped[str | None] = mapped_column(String(80))
    start_at: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    padding_width: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    identifier_type: Mapped[str] = mapped_column(String(20), nullable=False, default="temporary")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManIdentifierSequence(Base):
    __tablename__ = "reqman_identifier_sequences"
    __table_args__ = (
        UniqueConstraint("project_id", "namespace", name="uq_reqman_identifier_sequence_project_namespace"),
        CheckConstraint("next_value >= 1", name="ck_reqman_identifier_sequence_positive"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    namespace: Mapped[str] = mapped_column(String(80), nullable=False)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False)


class ReqManRequirement(Base):
    """Req Man-owned current working requirement content and stable identity."""

    __tablename__ = "reqman_requirements"
    __table_args__ = (
        UniqueConstraint("project_id", "primary_identifier", name="uq_reqman_requirement_project_identifier"),
        CheckConstraint("length(trim(text)) > 0", name="ck_reqman_requirement_text_nonempty"),
        CheckConstraint("version >= 1", name="ck_reqman_requirement_version_positive"),
        Index("ix_reqman_requirements_project_state", "project_id", "lifecycle_state"),
        Index("ix_reqman_requirements_project_level", "project_id", "engineering_level"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    primary_identifier: Mapped[str] = mapped_column(String(200), nullable=False)
    review_responsible_subject: Mapped[str | None] = mapped_column(String(255))
    active_review_revision_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "reqman_requirement_revisions.id", ondelete="RESTRICT",
            name="fk_reqman_requirement_active_review_revision", use_alter=True,
        )
    )
    requirement_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source_type: Mapped[str] = mapped_column(String(100), nullable=False)
    engineering_level: Mapped[str] = mapped_column(String(100), nullable=False)
    lifecycle_state: Mapped[str] = mapped_column(String(100), nullable=False, default="Draft")
    terminal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    injection_level: Mapped[str | None] = mapped_column(String(100))
    derived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    verification_criteria: Mapped[str | None] = mapped_column(Text)
    verification_method: Mapped[str | None] = mapped_column(String(100))
    verification_status: Mapped[str | None] = mapped_column(String(100))
    quality_review_status: Mapped[str | None] = mapped_column(String(100))
    extension_attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManRequirementIdentifier(Base):
    """Project-scoped identifier/alias history for a stable requirement UUID."""

    __tablename__ = "reqman_requirement_identifiers"
    __table_args__ = (
        UniqueConstraint("project_id", "identifier", name="uq_reqman_identifier_project_value"),
        CheckConstraint("identifier_type IN ('temporary', 'permanent', 'legacy')",
                        name="ck_reqman_identifier_type"),
        Index("ix_reqman_identifiers_requirement", "requirement_id"),
        Index("ix_reqman_identifiers_project", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    identifier: Mapped[str] = mapped_column(String(200), nullable=False)
    identifier_type: Mapped[str] = mapped_column(String(20), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReqManRequirementRevision(Base):
    """Immutable controlled snapshot; current working content remains on Requirement."""

    __tablename__ = "reqman_requirement_revisions"
    __table_args__ = (
        UniqueConstraint("requirement_id", "revision_number", name="uq_reqman_revision_number"),
        Index("ix_reqman_revisions_requirement_created", "requirement_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    revision_number: Mapped[str] = mapped_column(String(64), nullable=False)
    content_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text)
    revision_state: Mapped[str] = mapped_column(String(32), nullable=False)
    source_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"))
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    accepted_by: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))



class ReqManLifecyclePolicy(Base):
    """Versioned project-scoped lifecycle and review policy."""

    __tablename__ = "reqman_lifecycle_policies"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_reqman_lifecycle_policy_project"),
        Index("ix_reqman_lifecycle_policy_project", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManRequirementLifecycleEvent(Base):
    """Append-only record of a controlled requirement lifecycle command."""

    __tablename__ = "reqman_requirement_lifecycle_events"
    __table_args__ = (
        Index("ix_reqman_lifecycle_events_requirement_time", "requirement_id", "created_at"),
        Index("ix_reqman_lifecycle_events_project_time", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"))
    command: Mapped[str] = mapped_column(String(40), nullable=False)
    from_state: Mapped[str] = mapped_column(String(32), nullable=False)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    reviewer_subject: Mapped[str | None] = mapped_column(String(255))
    rationale: Mapped[str | None] = mapped_column(Text)
    policy_id: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    version_before: Mapped[int] = mapped_column(Integer, nullable=False)
    version_after: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReqManRequirementReviewDecision(Base):
    """Immutable accept/reject decision tied to an exact requirement revision."""

    __tablename__ = "reqman_requirement_review_decisions"
    __table_args__ = (
        UniqueConstraint("revision_id", name="uq_reqman_review_decision_revision"),
        Index("ix_reqman_review_decisions_requirement_time", "requirement_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    reviewer_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    policy_id: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    version_before: Mapped[int] = mapped_column(Integer, nullable=False)
    version_after: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReqManOPLPolicy(Base):
    """Project-scoped OPL lifecycle and classification policy."""

    __tablename__ = "reqman_opl_policies"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_reqman_opl_policy_project"),
        Index("ix_reqman_opl_policy_project", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManOPL(Base):
    """Project-scoped open point raised against an originating requirement."""

    __tablename__ = "reqman_opls"
    __table_args__ = (
        CheckConstraint("state IN ('Open', 'Answered', 'Rejected', 'Deferred', 'Obsolete')", name="ck_reqman_opl_state"),
        CheckConstraint("version >= 1", name="ck_reqman_opl_version_positive"),
        CheckConstraint("length(trim(title)) > 0", name="ck_reqman_opl_title_nonempty"),
        CheckConstraint("length(trim(question)) > 0", name="ck_reqman_opl_question_nonempty"),
        Index("ix_reqman_opls_project_state", "project_id", "state"),
        Index("ix_reqman_opls_origin_requirement", "origin_requirement_id"),
        Index("ix_reqman_opls_resolving_requirement", "resolving_requirement_id"),
        Index("ix_reqman_opls_duplicate_of", "duplicate_of_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    origin_requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    origin_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"))
    resolving_requirement_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"))
    duplicate_of_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    priority: Mapped[str] = mapped_column(String(40), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="Open")
    responsible_subject: Mapped[str | None] = mapped_column(String(255))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by_subject: Mapped[str | None] = mapped_column(String(255))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManOPLEvent(Base):
    """Append-only OPL lifecycle event."""

    __tablename__ = "reqman_opl_events"
    __table_args__ = (
        Index("ix_reqman_opl_events_opl_time", "opl_id", "created_at"),
        Index("ix_reqman_opl_events_project_time", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    opl_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False)
    command: Mapped[str] = mapped_column(String(40), nullable=False)
    from_state: Mapped[str | None] = mapped_column(String(20))
    to_state: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    version_before: Mapped[int] = mapped_column(Integer, nullable=False)
    version_after: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReqManOPLDuplicateCandidate(Base):
    """Human-reviewable nomination that two project OPLs describe the same open point."""

    __tablename__ = "reqman_opl_duplicate_candidates"
    __table_args__ = (
        CheckConstraint("candidate_opl_id <> canonical_opl_id", name="ck_reqman_opl_duplicate_candidate_not_self"),
        CheckConstraint("status IN ('Pending', 'Confirmed', 'Rejected')", name="ck_reqman_opl_duplicate_candidate_status"),
        UniqueConstraint("project_id", "candidate_opl_id", "canonical_opl_id", name="uq_reqman_opl_duplicate_candidate_pair"),
        Index("ix_reqman_opl_duplicate_candidate_status", "project_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    candidate_opl_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False)
    canonical_opl_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending")
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    nominated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    candidate_version: Mapped[int] = mapped_column(Integer, nullable=False)
    canonical_version: Mapped[int] = mapped_column(Integer, nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(255))
    decision_rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReqManOPLDuplicateLink(Base):
    """Immutable audit record of a confirmed duplicate-to-canonical OPL link."""

    __tablename__ = "reqman_opl_duplicate_links"
    __table_args__ = (
        CheckConstraint("duplicate_opl_id <> canonical_opl_id", name="ck_reqman_opl_duplicate_link_not_self"),
        UniqueConstraint("project_id", "duplicate_opl_id", name="uq_reqman_opl_duplicate_link_duplicate"),
        Index("ix_reqman_opl_duplicate_link_canonical", "project_id", "canonical_opl_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    duplicate_opl_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False)
    canonical_opl_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opls.id", ondelete="RESTRICT"), nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_opl_duplicate_candidates.id", ondelete="RESTRICT"), nullable=False)
    confirmed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    duplicate_version_before: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicate_version_after: Mapped[int] = mapped_column(Integer, nullable=False)
    canonical_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReqManRelationshipTypeRegistry(Base):
    """Versioned project-scoped relationship type definitions."""

    __tablename__ = "reqman_relationship_type_registries"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_reqman_relationship_registry_project"),
        Index("ix_reqman_relationship_registry_project", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    registry_id: Mapped[str] = mapped_column(String(200), nullable=False)
    registry_version: Mapped[str] = mapped_column(String(64), nullable=False)
    definitions: Mapped[list] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ReqManRequirementRelationship(Base):
    """Typed project-scoped relationship between requirement identities/revisions."""

    __tablename__ = "reqman_requirement_relationships"
    __table_args__ = (
        CheckConstraint("source_requirement_id <> target_requirement_id", name="ck_reqman_relationship_not_self"),
        Index("ix_reqman_relationship_source", "project_id", "source_requirement_id"),
        Index("ix_reqman_relationship_target", "project_id", "target_requirement_id"),
        Index("ix_reqman_relationship_type", "project_id", "relationship_type"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    source_requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    target_requirement_id: Mapped[UUID] = mapped_column(ForeignKey("reqman_requirements.id", ondelete="RESTRICT"), nullable=False)
    source_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"))
    target_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("reqman_requirement_revisions.id", ondelete="RESTRICT"))
    relationship_type: Mapped[str] = mapped_column(String(100), nullable=False)
    registry_version: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    deactivated_by: Mapped[str | None] = mapped_column(String(255))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivation_reason: Mapped[str | None] = mapped_column(Text)
