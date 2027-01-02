"""Request and response schemas for Agent execution APIs."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentExecutionCreate(BaseModel):
    service_pack_id: str = Field(min_length=3, max_length=200)
    service_pack_version: str = Field(pattern=r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
    task_id: str = Field(min_length=3, max_length=200)
    task_version: str = Field(pattern=r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
    input_data: dict[str, Any] = Field(default_factory=dict)


class AgentExecutionNodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    node_id: str
    node_type: str
    work_item_id: str
    context_snapshot_id: UUID | None
    context_content_hash: str | None
    agent_id: str | None
    agent_version: str | None
    status: Literal["pending", "running", "succeeded", "failed", "skipped", "cancelled"]
    input_data: dict[str, Any] | None
    result_data: dict[str, Any] | None
    error_message: str | None
    attempt: int
    started_at: datetime | None
    completed_at: datetime | None


class AgentExecutionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    requested_by_subject: str
    service_pack_id: str
    service_pack_version: str
    task_id: str
    task_version: str
    workflow_id: str
    workflow_version: str
    status: Literal[
        "queued", "running", "waiting_for_human", "completed",
        "completed_with_findings", "failed", "cancelled", "timed_out",
    ]
    cancel_requested: bool
    input_data: dict[str, Any]
    result_data: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class AgentExecutionDetailOut(AgentExecutionRunOut):
    nodes: list[AgentExecutionNodeOut]
