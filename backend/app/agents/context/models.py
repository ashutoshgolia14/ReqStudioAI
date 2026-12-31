"""Immutable contracts for Agent execution context."""
from __future__ import annotations
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any, Literal
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field

ContextScope = Literal["requirement", "related_requirements", "project"]

def canonical_json(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("context payload must contain finite JSON-compatible values") from exc

class ImmutableContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class ExecutionAuthorization(ImmutableContract):
    run_id: UUID
    organization_id: UUID
    project_id: UUID
    subject: str = Field(min_length=1, max_length=255)
    allowed_scopes: frozenset[ContextScope] = frozenset({"requirement"})
    allowed_source_ids: frozenset[str] = frozenset()

class ContextPolicy(ImmutableContract):
    policy_id: str = Field(min_length=3, max_length=200)
    version: str = Field(min_length=1, max_length=64)
    allowed_scopes: frozenset[ContextScope] = frozenset({"requirement"})
    allowed_expansion_scopes: frozenset[ContextScope] = frozenset()
    max_items: int = Field(default=100, ge=1, le=10000)
    max_payload_bytes: int = Field(default=256000, ge=256, le=10000000)
    max_expansions: int = Field(default=3, ge=0, le=100)

class ContextSourceRequest(ImmutableContract):
    run_id: UUID
    organization_id: UUID
    project_id: UUID
    requirement_id: str = Field(min_length=1, max_length=200)
    scope: ContextScope
    target_ref: str | None = Field(default=None, max_length=500)
    query: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=100, ge=1, le=10000)

class ContextItem(ImmutableContract):
    source_id: str = Field(min_length=1, max_length=200)
    artifact_id: str = Field(min_length=1, max_length=500)
    artifact_type: str = Field(min_length=1, max_length=100)
    revision: str | None = Field(default=None, max_length=200)
    content: dict[str, Any]
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ContextSourceResult(ImmutableContract):
    items: tuple[ContextItem, ...] = ()
    source_version: str | None = None
    provenance: tuple[dict[str, Any], ...] = ()

class ContextExpansionRequest(ImmutableContract):
    snapshot_id: UUID
    requested_scope: ContextScope
    reason: str = Field(min_length=3, max_length=1000)
    target_ref: str | None = Field(default=None, max_length=500)
    query: dict[str, Any] = Field(default_factory=dict)

class ContextSnapshotReference(ImmutableContract):
    snapshot_id: UUID
    parent_snapshot_id: UUID | None
    run_id: UUID
    requirement_id: str
    organization_id: UUID
    project_id: UUID
    content_hash: str
    schema_version: str
    created_at: datetime
    granted_scopes: tuple[ContextScope, ...]

class ContextSnapshot(ImmutableContract):
    """Canonical JSON storage prevents callers mutating nested snapshot content."""
    snapshot_id: UUID = Field(default_factory=uuid4)
    parent_snapshot_id: UUID | None = None
    run_id: UUID
    requirement_id: str
    organization_id: UUID
    project_id: UUID
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    schema_version: str = "1.0"
    policy_id: str
    policy_version: str
    granted_scopes: tuple[ContextScope, ...]
    provenance_json: str
    payload_json: str
    content_hash: str
    expansion_count: int = Field(default=0, ge=0)

    @classmethod
    def create(cls, *, authorization: ExecutionAuthorization, requirement_id: str,
               policy: ContextPolicy, granted_scopes: tuple[ContextScope, ...],
               payload: dict[str, Any], provenance: list[dict[str, Any]],
               parent_snapshot_id: UUID | None = None, expansion_count: int = 0):
        payload_json, provenance_json = canonical_json(payload), canonical_json(provenance)
        digest_data = canonical_json({
            "schema_version": "1.0", "run_id": str(authorization.run_id),
            "requirement_id": requirement_id, "organization_id": str(authorization.organization_id),
            "project_id": str(authorization.project_id), "policy_id": policy.policy_id,
            "policy_version": policy.version,
            "parent_snapshot_id": str(parent_snapshot_id) if parent_snapshot_id else None,
            "granted_scopes": sorted(granted_scopes),
            "payload": json.loads(payload_json), "provenance": json.loads(provenance_json),
        })
        return cls(parent_snapshot_id=parent_snapshot_id, run_id=authorization.run_id,
                   requirement_id=requirement_id, organization_id=authorization.organization_id,
                   project_id=authorization.project_id, policy_id=policy.policy_id,
                   policy_version=policy.version, granted_scopes=granted_scopes,
                   provenance_json=provenance_json, payload_json=payload_json,
                   content_hash=sha256(digest_data.encode("utf-8")).hexdigest(),
                   expansion_count=expansion_count)

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)

    @property
    def provenance(self) -> list[dict[str, Any]]:
        return json.loads(self.provenance_json)

    def reference(self) -> ContextSnapshotReference:
        return ContextSnapshotReference(snapshot_id=self.snapshot_id,
            parent_snapshot_id=self.parent_snapshot_id, run_id=self.run_id,
            requirement_id=self.requirement_id, organization_id=self.organization_id,
            project_id=self.project_id, content_hash=self.content_hash,
            schema_version=self.schema_version, created_at=self.created_at,
            granted_scopes=self.granted_scopes)
