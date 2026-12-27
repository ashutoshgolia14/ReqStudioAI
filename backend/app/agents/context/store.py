"""Snapshot persistence boundary and in-memory test implementation."""
from typing import Protocol
from uuid import UUID
from app.agents.context.models import ContextSnapshot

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
