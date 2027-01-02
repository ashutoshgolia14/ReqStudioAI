"""Snapshot persistence boundary and immutable SQLAlchemy implementation."""
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.context.models import ContextSnapshot
from app.models import AgentContextSnapshot


class ContextSnapshotStore(Protocol):
    def save(self, snapshot: ContextSnapshot) -> None: ...
    def get(self, snapshot_id: UUID) -> ContextSnapshot | None: ...


class InMemoryContextSnapshotStore:
    """Development/test store; not intended for production persistence."""
    def __init__(self):
        self._snapshots: dict[UUID, ContextSnapshot] = {}

    def save(self, snapshot: ContextSnapshot) -> None:
        existing = self._snapshots.get(snapshot.snapshot_id)
        if existing is not None and existing != snapshot:
            raise ValueError("context snapshots are immutable and cannot be overwritten")
        self._snapshots[snapshot.snapshot_id] = snapshot

    def get(self, snapshot_id: UUID) -> ContextSnapshot | None:
        return self._snapshots.get(snapshot_id)


class SqlAlchemyContextSnapshotStore:
    """Persists complete immutable snapshots in the execution database."""
    def __init__(self, db: Session):
        self.db = db

    def save(self, snapshot: ContextSnapshot) -> None:
        existing = self.db.get(AgentContextSnapshot, snapshot.snapshot_id)
        if existing is not None:
            if existing.content_hash != snapshot.content_hash:
                raise ValueError("context snapshots are immutable and cannot be overwritten")
            return
        self.db.add(AgentContextSnapshot(
            id=snapshot.snapshot_id, run_id=snapshot.run_id,
            organization_id=snapshot.organization_id, project_id=snapshot.project_id,
            requirement_id=snapshot.requirement_id,
            parent_snapshot_id=snapshot.parent_snapshot_id,
            policy_id=snapshot.policy_id, policy_version=snapshot.policy_version,
            schema_version=snapshot.schema_version,
            granted_scopes=list(snapshot.granted_scopes),
            payload_json=snapshot.payload_json, provenance_json=snapshot.provenance_json,
            content_hash=snapshot.content_hash, created_at=snapshot.created_at,
        ))
        self.db.flush()

    def get(self, snapshot_id: UUID) -> ContextSnapshot | None:
        row = self.db.get(AgentContextSnapshot, snapshot_id)
        if row is None:
            return None
        return ContextSnapshot(
            snapshot_id=row.id, run_id=row.run_id, organization_id=row.organization_id,
            project_id=row.project_id, requirement_id=row.requirement_id,
            parent_snapshot_id=row.parent_snapshot_id, policy_id=row.policy_id,
            policy_version=row.policy_version, schema_version=row.schema_version,
            granted_scopes=tuple(row.granted_scopes), payload_json=row.payload_json,
            provenance_json=row.provenance_json, content_hash=row.content_hash,
            created_at=row.created_at,
        )
