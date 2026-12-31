"""API schemas for Req Man requirement commands and queries."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator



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
