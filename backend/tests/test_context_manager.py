from uuid import uuid4
import pytest
from app.agents.context.manager import ContextAccessDenied, ContextLimitExceeded, ContextManager
from app.agents.context.models import (ContextExpansionRequest, ContextItem, ContextPolicy,
    ContextSourceResult, ExecutionAuthorization)
from app.agents.context.store import InMemoryContextSnapshotStore

class FakeSource:
    source_id = "reqman"
    def __init__(self): self.calls = []
    def retrieve(self, request, authorization):
        self.calls.append((request, authorization))
        return ContextSourceResult(items=(ContextItem(source_id=self.source_id,
            artifact_id=request.requirement_id, artifact_type="requirement", revision="3",
            content={"text": "The system shall respond."}),), source_version="test-1")

def setup_manager():
    auth = ExecutionAuthorization(run_id=uuid4(), organization_id=uuid4(),
        project_id=uuid4(), subject="user-1",
        allowed_scopes=frozenset({"requirement", "related_requirements"}),
        allowed_source_ids=frozenset({"reqman"}))
    policy = ContextPolicy(policy_id="reqstudio.context.requirement", version="1.0.0",
        allowed_scopes=frozenset({"requirement"}),
        allowed_expansion_scopes=frozenset({"related_requirements"}),
        max_items=10, max_payload_bytes=100000, max_expansions=2)
    source, store = FakeSource(), InMemoryContextSnapshotStore()
    return ContextManager(sources={"reqman": source}, store=store), auth, policy, source, store

def test_snapshot_hash_and_provenance():
    manager, auth, policy, source, _ = setup_manager()
    snapshot = manager.create_requirement_snapshot(authorization=auth,
        requirement_id="REQ-1", policy=policy)
    assert snapshot.payload["scopes"]["requirement"][0]["content"]["text"] == "The system shall respond."
    assert snapshot.provenance[0]["source_id"] == "reqman"
    assert len(snapshot.content_hash) == 64 and len(source.calls) == 1

def test_snapshot_content_is_detached_and_store_rejects_overwrite():
    manager, auth, policy, _, store = setup_manager()
    snapshot = manager.create_requirement_snapshot(authorization=auth,
        requirement_id="REQ-1", policy=policy)
    snapshot.payload["scopes"]["requirement"].clear()
    assert snapshot.payload["scopes"]["requirement"]
    with pytest.raises(ValueError, match="cannot be overwritten"):
        store.save(snapshot.model_copy(update={"payload_json": "{}"}))

def test_disallowed_scope_is_rejected():
    manager, auth, policy, _, _ = setup_manager()
    with pytest.raises(ContextAccessDenied):
        manager.create_requirement_snapshot(authorization=auth,
            requirement_id="REQ-1", policy=policy, scopes=("related_requirements",))

def test_expansion_creates_linked_child_without_mutating_parent():
    manager, auth, policy, _, _ = setup_manager()
    parent = manager.create_requirement_snapshot(authorization=auth,
        requirement_id="REQ-1", policy=policy)
    child = manager.expand_context(authorization=auth, policy=policy,
        request=ContextExpansionRequest(snapshot_id=parent.snapshot_id,
            requested_scope="related_requirements", reason="Assess traceability."))
    assert child.parent_snapshot_id == parent.snapshot_id
    assert child.snapshot_id != parent.snapshot_id
    assert "related_requirements" not in parent.payload["scopes"]
    assert child.payload["scopes"]["related_requirements"]
    assert child.content_hash != parent.content_hash

def test_cross_project_snapshot_access_is_rejected():
    manager, auth, policy, _, _ = setup_manager()
    snapshot = manager.create_requirement_snapshot(authorization=auth,
        requirement_id="REQ-1", policy=policy)
    other = auth.model_copy(update={"project_id": uuid4()})
    with pytest.raises(ContextAccessDenied):
        manager.get_snapshot(snapshot_id=snapshot.snapshot_id, authorization=other)

def test_payload_size_limit_is_enforced():
    manager, auth, policy, _, _ = setup_manager()
    limited = policy.model_copy(update={"max_payload_bytes": 256})
    with pytest.raises(ContextLimitExceeded):
        manager.create_requirement_snapshot(authorization=auth,
            requirement_id="REQ-1", policy=limited)
