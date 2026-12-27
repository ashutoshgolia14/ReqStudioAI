"""Shared, authorization-aware Agent execution context management."""
from app.agents.context.manager import ContextAccessDenied, ContextLimitExceeded, ContextManager, ContextSnapshotNotFound
from app.agents.context.models import (ContextExpansionRequest, ContextItem, ContextPolicy,
    ContextScope, ContextSnapshot, ContextSnapshotReference, ContextSourceRequest,
    ContextSourceResult, ExecutionAuthorization)
from app.agents.context.store import ContextSnapshotStore, InMemoryContextSnapshotStore

__all__ = ["ContextAccessDenied", "ContextExpansionRequest", "ContextItem",
    "ContextLimitExceeded", "ContextManager", "ContextPolicy", "ContextScope",
    "ContextSnapshot", "ContextSnapshotNotFound", "ContextSnapshotReference",
    "ContextSnapshotStore", "ContextSourceRequest", "ContextSourceResult",
    "ExecutionAuthorization", "InMemoryContextSnapshotStore"]
