"""API schemas for Req Man requirement commands and queries."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator



LifecycleState = Literal["Draft", "InReview", "Accepted", "Rejected", "Obsolete"]
LifecycleCommand = Literal["submit", "resubmit", "accept", "reject", "obsolete"]
ProjectRole = Literal["project_owner", "project_manager", "engineer", "reviewer"]


class LifecycleTransitionPolicy(BaseModel):
    from_state: LifecycleState
    to_state: LifecycleState
    command: LifecycleCommand
    roles: list[ProjectRole] = Field(min_length=1)
    require_assigned_reviewer: bool = False
    require_reason: bool = False


class RequirementLifecyclePolicyUpsert(BaseModel):
    policy_id: str = Field(default="reqman.lifecycle.default", min_length=1, max_length=200)
    policy_version: str = Field(default="1.0", min_length=1, max_length=64)
    enabled_states: list[LifecycleState] = Field(
        default_factory=lambda: ["Draft", "InReview", "Accepted", "Rejected", "Obsolete"],
        min_length=2,
    )
    transitions: list[LifecycleTransitionPolicy] = Field(min_length=1)
    allow_self_review: bool = False
    editable_states: list[LifecycleState] = Field(default_factory=lambda: ["Draft", "Rejected"])
    reviewer_roles: list[ProjectRole] = Field(
        default_factory=lambda: ["reviewer", "project_manager", "project_owner"],
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_policy(self):
        if len(set(self.enabled_states)) != len(self.enabled_states):
            raise ValueError("enabled_states must be unique")
        if len(set(self.editable_states)) != len(self.editable_states):
            raise ValueError("editable_states must be unique")
        seen = set()
        for transition in self.transitions:
            if transition.from_state not in self.enabled_states or transition.to_state not in self.enabled_states:
                raise ValueError("Transition states must be enabled by the policy")
            if transition.from_state == transition.to_state:
                raise ValueError("Lifecycle self-transitions are not supported")
            key = (transition.from_state, transition.to_state, transition.command)
            if key in seen:
                raise ValueError("Duplicate lifecycle transition")
            seen.add(key)
            expected = {
                "submit": ("Draft", "InReview"),
                "resubmit": ("Rejected", "InReview"),
                "accept": ("InReview", "Accepted"),
                "reject": ("InReview", "Rejected"),
                "obsolete": (None, "Obsolete"),
            }[transition.command]
            if transition.to_state != expected[1] or (
                expected[0] is not None and transition.from_state != expected[0]
            ):
                raise ValueError("Transition states do not match the lifecycle command semantics")
            if transition.command in {"submit", "resubmit"} and not transition.require_assigned_reviewer:
                raise ValueError("Submission transitions must require an assigned reviewer")
            if transition.command in {"reject", "obsolete"} and not transition.require_reason:
                raise ValueError("Reject and obsolete transitions must require a rationale")
            if transition.command == "obsolete" and transition.from_state not in {"Draft", "Rejected", "Accepted"}:
                raise ValueError("Obsolete transitions are only allowed from Draft, Rejected, or Accepted")
        if "Obsolete" in self.enabled_states and any(
            transition.from_state == "Obsolete" for transition in self.transitions
        ):
            raise ValueError("Obsolete cannot be a source state for lifecycle transitions")
        if not set(self.editable_states).issubset(set(self.enabled_states)):
            raise ValueError("Editable states must be enabled")
        if any(state not in {"Draft", "Rejected"} for state in self.editable_states):
            raise ValueError("Only Draft and Rejected may be editable")
        return self


class RequirementLifecyclePolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    policy_id: str
    policy_version: str
    policy_data: dict[str, Any]
    updated_by: str
    updated_at: datetime


class RequirementReviewerAssignment(BaseModel):
    reviewer_subject: str | None


class RequirementReviewDecisionCreate(BaseModel):
    revision_id: UUID
    decision: Literal["Accepted", "Rejected"]
    rationale: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.decision == "Rejected" and not (self.rationale or "").strip():
            raise ValueError("A rejection rationale is required")
        return self


class RequirementObsoleteCommand(BaseModel):
    rationale: str = Field(min_length=1, max_length=4000)


class RequirementLifecycleEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requirement_id: UUID
    revision_id: UUID | None
    command: str
    from_state: str
    to_state: str
    actor_subject: str
    reviewer_subject: str | None
    rationale: str | None
    policy_id: str
    policy_version: str
    version_before: int
    version_after: int
    created_at: datetime


class RequirementReviewDecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requirement_id: UUID
    revision_id: UUID
    decision: str
    reviewer_subject: str
    rationale: str | None
    policy_id: str
    policy_version: str
    version_before: int
    version_after: int
    created_at: datetime


class RequirementIdentifierPolicyUpsert(BaseModel):
    namespace: str = Field(default="requirement", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    prefix: str | None = Field(default=None, max_length=80)
    separator: str = Field(default="-", max_length=10)
    suffix: str | None = Field(default=None, max_length=80)
    start_at: int = Field(default=1, ge=1)
    padding_width: int = Field(default=4, ge=0, le=20)
    identifier_type: Literal["temporary", "permanent"] = "temporary"
    enabled: bool = True


class RequirementIdentifierPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    namespace: str
    prefix: str | None
    separator: str
    suffix: str | None
    start_at: int
    padding_width: int
    identifier_type: Literal["temporary", "permanent"]
    enabled: bool
    updated_by: str
    updated_at: datetime

class RequirementCreate(BaseModel):
    primary_identifier: str | None = Field(default=None, min_length=1, max_length=200)
    generate_identifier: bool = False
    identifier_namespace: str = Field(default="requirement", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    identifier_type: Literal["temporary", "permanent"] = "temporary"
    requirement_type: str = Field(min_length=1, max_length=100)
    source_type: str = Field(min_length=1, max_length=100)
    engineering_level: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1)
    derived: bool = False
    terminal: bool = False
    injection_level: str | None = Field(default=None, max_length=100)
    rationale: str | None = None
    verification_criteria: str | None = None
    verification_method: str | None = Field(default=None, max_length=100)
    verification_status: str | None = Field(default=None, max_length=100)
    quality_review_status: str | None = Field(default=None, max_length=100)
    extension_attributes: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_identifier_selection(self):
        if bool(self.primary_identifier) == self.generate_identifier:
            raise ValueError("Provide exactly one of primary_identifier or generate_identifier")
        return self


class RequirementIdentifierPromotion(BaseModel):
    permanent_identifier: str = Field(min_length=1, max_length=200)


class RequirementIdentifierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requirement_id: UUID
    identifier: str
    identifier_type: Literal["temporary", "permanent", "legacy"]
    is_primary: bool
    created_by: str
    created_at: datetime


class RequirementUpdate(BaseModel):
    requirement_type: str | None = Field(default=None, min_length=1, max_length=100)
    source_type: str | None = Field(default=None, min_length=1, max_length=100)
    engineering_level: str | None = Field(default=None, min_length=1, max_length=100)
    text: str | None = Field(default=None, min_length=1)
    derived: bool | None = None
    terminal: bool | None = None
    injection_level: str | None = Field(default=None, max_length=100)
    rationale: str | None = None
    verification_criteria: str | None = None
    verification_method: str | None = Field(default=None, max_length=100)
    verification_status: str | None = Field(default=None, max_length=100)
    quality_review_status: str | None = Field(default=None, max_length=100)
    extension_attributes: dict[str, Any] | None = None


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    primary_identifier: str
    review_responsible_subject: str | None
    active_review_revision_id: UUID | None
    requirement_type: str
    source_type: str
    engineering_level: str
    lifecycle_state: str
    terminal: bool
    injection_level: str | None
    derived: bool
    text: str
    rationale: str | None
    verification_criteria: str | None
    verification_method: str | None
    verification_status: str | None
    quality_review_status: str | None
    extension_attributes: dict[str, Any]
    version: int
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


class RequirementRevisionCreate(BaseModel):
    change_summary: str = Field(min_length=1, max_length=4000)


class RequirementRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requirement_id: UUID
    revision_number: str
    content_snapshot: dict[str, Any]
    change_summary: str | None
    revision_state: str
    source_revision_id: UUID | None
    created_by: str
    accepted_by: str | None
    created_at: datetime
    accepted_at: datetime | None
