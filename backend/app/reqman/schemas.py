"""API schemas for Req Man requirement commands and queries."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator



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


OPLState = Literal["Open", "Answered", "Rejected", "Deferred", "Obsolete"]
OPLCommand = Literal["answer", "reject", "defer", "reopen", "obsolete"]


class OPLTransitionPolicy(BaseModel):
    from_state: OPLState
    to_state: OPLState
    command: OPLCommand
    roles: list[ProjectRole] = Field(min_length=1)
    require_reason: bool = False


class OPLPolicyUpsert(BaseModel):
    policy_id: str = Field(default="reqman.opl.default", min_length=1, max_length=200)
    policy_version: str = Field(default="1.0", min_length=1, max_length=64)
    categories: list[str] = Field(min_length=1)
    priorities: list[str] = Field(min_length=1)
    create_roles: list[ProjectRole] = Field(default_factory=lambda: ["engineer", "project_manager", "project_owner"], min_length=1)
    enabled_states: list[OPLState] = Field(
        default_factory=lambda: ["Open", "Answered", "Rejected", "Deferred", "Obsolete"],
        min_length=2,
    )
    editable_states: list[OPLState] = Field(default_factory=lambda: ["Open", "Deferred"])
    transitions: list[OPLTransitionPolicy] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_opl_policy(self):
        if len(set(self.categories)) != len(self.categories) or any(not item.strip() for item in self.categories):
            raise ValueError("OPL categories must be unique and non-blank")
        if len(set(self.priorities)) != len(self.priorities) or any(not item.strip() for item in self.priorities):
            raise ValueError("OPL priorities must be unique and non-blank")
        if len(set(self.enabled_states)) != len(self.enabled_states):
            raise ValueError("OPL enabled_states must be unique")
        if len(set(self.editable_states)) != len(self.editable_states):
            raise ValueError("OPL editable_states must be unique")
        if not set(self.editable_states).issubset(set(self.enabled_states)):
            raise ValueError("OPL editable states must be enabled")
        seen = set()
        expected = {
            "answer": ({"Open", "Deferred"}, "Answered"),
            "reject": ({"Open", "Deferred"}, "Rejected"),
            "defer": ({"Open"}, "Deferred"),
            "reopen": ({"Answered", "Rejected", "Deferred"}, "Open"),
            "obsolete": ({"Open", "Answered", "Rejected", "Deferred"}, "Obsolete"),
        }
        for item in self.transitions:
            if item.from_state not in self.enabled_states or item.to_state not in self.enabled_states:
                raise ValueError("OPL transition states must be enabled")
            if item.from_state not in expected[item.command][0] or item.to_state != expected[item.command][1]:
                raise ValueError("OPL transition states do not match command semantics")
            key = (item.from_state, item.command)
            if key in seen:
                raise ValueError("Duplicate OPL transition command from state")
            seen.add(key)
            if item.command in {"reject", "defer", "reopen", "obsolete"} and not item.require_reason:
                raise ValueError("Reject, defer, reopen and obsolete commands must require a reason")
        if "Obsolete" in self.enabled_states and any(t.from_state == "Obsolete" for t in self.transitions):
            raise ValueError("Obsolete cannot be an OPL transition source state")
        return self


class OPLPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    policy_id: str
    policy_version: str
    policy_data: dict[str, Any]
    updated_by: str
    updated_at: datetime


class OPLCreate(BaseModel):
    origin_requirement_id: UUID
    origin_revision_id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    question: str = Field(min_length=1)
    category: str = Field(min_length=1, max_length=100)
    priority: str = Field(min_length=1, max_length=40)
    responsible_subject: str | None = Field(default=None, max_length=255)
    due_at: datetime | None = None


class OPLUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    question: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    priority: str | None = Field(default=None, min_length=1, max_length=40)
    responsible_subject: str | None = Field(default=None, max_length=255)
    due_at: datetime | None = None


class OPLDuplicateNominationCreate(BaseModel):
    canonical_opl_id: UUID
    rationale: str = Field(min_length=1, max_length=4000)

    @field_validator("rationale")
    @classmethod
    def rationale_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Duplicate nomination rationale must not be blank")
        return value.strip()


class OPLDuplicateDecisionCreate(BaseModel):
    rationale: str = Field(min_length=1, max_length=4000)

    @field_validator("rationale")
    @classmethod
    def rationale_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Duplicate decision rationale must not be blank")
        return value.strip()


class OPLDuplicateCandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    candidate_opl_id: UUID
    canonical_opl_id: UUID
    status: Literal["Pending", "Confirmed", "Rejected"]
    rationale: str
    nominated_by: str
    candidate_version: int
    canonical_version: int
    decided_by: str | None
    decision_rationale: str | None
    created_at: datetime
    decided_at: datetime | None


class OPLDuplicateLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    duplicate_opl_id: UUID
    canonical_opl_id: UUID
    candidate_id: UUID
    confirmed_by: str
    rationale: str
    duplicate_version_before: int
    duplicate_version_after: int
    canonical_version: int
    created_at: datetime


class OPLTransitionCommand(BaseModel):
    rationale: str | None = Field(default=None, max_length=4000)
    resolving_requirement_id: UUID | None = None


class OPLOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    origin_requirement_id: UUID
    origin_revision_id: UUID | None
    resolving_requirement_id: UUID | None
    duplicate_of_id: UUID | None
    title: str
    question: str
    category: str
    priority: str
    state: OPLState
    responsible_subject: str | None
    due_at: datetime | None
    resolution: str | None
    resolved_by_subject: str | None
    resolved_at: datetime | None
    version: int
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


class OPLEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    opl_id: UUID
    command: str
    from_state: OPLState | None
    to_state: OPLState
    actor_subject: str
    rationale: str | None
    version_before: int
    version_after: int
    created_at: datetime


class RelationshipTypeDefinition(BaseModel):
    key: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=160)
    direction: Literal["directed", "symmetric"] = "directed"
    allow_same_level: bool = True
    require_source_revision: bool = False
    require_target_revision: bool = False
    allowed_source_levels: list[str] = Field(default_factory=list)
    allowed_target_levels: list[str] = Field(default_factory=list)


class RelationshipRegistryUpsert(BaseModel):
    registry_id: str = Field(default="reqman.relationships", min_length=1, max_length=200)
    registry_version: str = Field(min_length=1, max_length=64)
    definitions: list[RelationshipTypeDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_relationship_registry(self):
        keys = [item.key for item in self.definitions]
        if len(keys) != len(set(keys)):
            raise ValueError("Relationship type keys must be unique")
        return self


class RelationshipCreate(BaseModel):
    source_requirement_id: UUID
    target_requirement_id: UUID
    relationship_type: str = Field(min_length=1, max_length=100)
    source_revision_id: UUID | None = None
    target_revision_id: UUID | None = None
    rationale: str | None = Field(default=None, max_length=4000)


class RelationshipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    source_requirement_id: UUID
    target_requirement_id: UUID
    source_revision_id: UUID | None
    target_revision_id: UUID | None
    relationship_type: str
    registry_version: str
    rationale: str | None
    active: bool
    created_by: str
    created_at: datetime
    deactivated_by: str | None
    deactivated_at: datetime | None
    deactivation_reason: str | None


class RelationshipDeactivation(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


TraceabilityDirection = Literal["upstream", "downstream", "both"]


class TraceabilityTraversalRequest(BaseModel):
    direction: TraceabilityDirection = "both"
    relationship_types: list[str] = Field(default_factory=list, max_length=50)
    max_depth: int = Field(default=3, ge=1, le=10)
    max_nodes: int = Field(default=200, ge=1, le=1000)


class TraceabilityMatrixRequest(BaseModel):
    requirement_ids: list[UUID] = Field(min_length=1, max_length=500)
    relationship_types: list[str] = Field(default_factory=list, max_length=50)


class OrphanDetectionRequest(BaseModel):
    direction: Literal["upstream", "downstream"] = "upstream"
    relationship_types: list[str] = Field(min_length=1, max_length=50)
    requirement_ids: list[UUID] | None = Field(default=None, max_length=1000)


class TraceabilityNodeOut(BaseModel):
    requirement_id: UUID
    identifier: str
    engineering_level: str
    lifecycle_state: str
    depth: int


class TraceabilityEdgeOut(BaseModel):
    relationship_id: UUID
    source_requirement_id: UUID
    target_requirement_id: UUID
    relationship_type: str
    registry_version: str
    source_revision_id: UUID | None
    target_revision_id: UUID | None
    depth: int


class TraceabilityTraversalOut(BaseModel):
    root_requirement_id: UUID
    direction: TraceabilityDirection
    max_depth: int
    truncated: bool
    cycle_detected: bool
    nodes: list[TraceabilityNodeOut]
    edges: list[TraceabilityEdgeOut]


class TraceabilityMatrixCellOut(BaseModel):
    source_requirement_id: UUID
    target_requirement_id: UUID
    relationship_type: str
    relationship_ids: list[UUID]
    registry_versions: list[str]


class TraceabilityMatrixOut(BaseModel):
    project_id: UUID
    requirement_ids: list[UUID]
    relationship_types: list[str]
    cells: list[TraceabilityMatrixCellOut]
    truncated: bool


class OrphanRequirementOut(BaseModel):
    requirement_id: UUID
    identifier: str
    engineering_level: str
    lifecycle_state: str


class OrphanDetectionOut(BaseModel):
    project_id: UUID
    direction: Literal["upstream", "downstream"]
    relationship_types: list[str]
    examined_count: int
    orphans: list[OrphanRequirementOut]
    truncated: bool


class ImpactAnalysisOut(BaseModel):
    root_requirement_id: UUID
    max_depth: int
    truncated: bool
    cycle_detected: bool
    impacted_requirements: list[TraceabilityNodeOut]
    paths: list[TraceabilityEdgeOut]
