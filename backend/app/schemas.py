from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


OrganizationRole = Literal["owner", "admin", "member", "viewer"]
ProjectRole = Literal["project_owner", "project_manager", "engineer", "reviewer", "viewer"]


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    status: str
    created_at: datetime


class OrganizationListItem(OrganizationOut):
    role: OrganizationRole


class OrganizationMemberCreate(BaseModel):
    user_subject: str = Field(min_length=1, max_length=255)
    role: OrganizationRole


class OrganizationMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_subject: str
    role: OrganizationRole


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    key: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("key")
    @classmethod
    def normalize_key(cls, value: str) -> str:
        return value.upper()


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    key: str
    description: str | None
    status: str
    created_at: datetime


class ProjectListItem(ProjectOut):
    role: str | None = None


class ProjectMemberCreate(BaseModel):
    user_subject: str = Field(min_length=1, max_length=255)
    role: ProjectRole


class ProjectMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_subject: str
    role: ProjectRole
