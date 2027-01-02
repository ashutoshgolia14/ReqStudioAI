"""Authorization-aware Context Manager for immutable requirement snapshots."""
from __future__ import annotations
from typing import Any
from uuid import UUID
from app.agents.context.models import (ContextExpansionRequest, ContextItem, ContextPolicy,
    ContextScope, ContextSnapshot, ContextSourceRequest, ExecutionAuthorization, canonical_json)
from app.agents.context.sources import ContextSource
from app.agents.context.store import ContextSnapshotStore

class ContextAccessDenied(PermissionError): pass
class ContextSnapshotNotFound(LookupError): pass
class ContextLimitExceeded(ValueError): pass

class ContextManager:
    def __init__(self, *, sources: dict[str, ContextSource], store: ContextSnapshotStore):
        self._sources, self._store = dict(sources), store

    def create_requirement_snapshot(self, *, authorization: ExecutionAuthorization,
            requirement_id: str, policy: ContextPolicy,
            scopes: tuple[ContextScope, ...] = ("requirement",)) -> ContextSnapshot:
        requested = tuple(dict.fromkeys(scopes))
        self._authorize_scopes(authorization, policy, requested, expansion=False)
        payload: dict[str, Any] = {"requirement_id": requirement_id, "scopes": {}}
        provenance: list[dict[str, Any]] = []
        count = 0
        for scope in requested:
            items, evidence = self._retrieve_scope(authorization, requirement_id, scope,
                                                   policy, None, {})
            count += len(items)
            payload["scopes"][scope] = [item.model_dump(mode="json") for item in items]
            provenance.extend(evidence)
        self._validate_size(payload, provenance, policy, count)
        snapshot = ContextSnapshot.create(authorization=authorization,
            requirement_id=requirement_id, policy=policy, granted_scopes=requested,
            payload=payload, provenance=provenance)
        self._store.save(snapshot)
        return snapshot

    def expand_context(self, *, authorization: ExecutionAuthorization,
            policy: ContextPolicy, request: ContextExpansionRequest) -> ContextSnapshot:
        parent = self._store.get(request.snapshot_id)
        if parent is None: raise ContextSnapshotNotFound("context snapshot was not found")
        self._verify_scope(parent, authorization)
        self._authorize_scopes(authorization, policy, (request.requested_scope,), expansion=True)
        if (parent.policy_id, parent.policy_version) != (policy.policy_id, policy.version):
            raise ContextAccessDenied("context policy does not match the parent snapshot")
        if parent.expansion_count >= policy.max_expansions:
            raise ContextLimitExceeded("context expansion request limit exceeded")
        items, evidence = self._retrieve_scope(authorization, parent.requirement_id,
            request.requested_scope, policy, request.target_ref, request.query)
        payload = parent.payload
        current = payload.setdefault("scopes", {}).setdefault(request.requested_scope, [])
        known = {(x.get("source_id"), x.get("artifact_id"), x.get("revision")) for x in current}
        additions = [item.model_dump(mode="json") for item in items]
        current.extend(x for x in additions
            if (x.get("source_id"), x.get("artifact_id"), x.get("revision")) not in known)
        provenance = parent.provenance + evidence + [{
            "event": "context_expansion", "reason": request.reason,
            "requested_scope": request.requested_scope}]
        granted = tuple(sorted(set(parent.granted_scopes) | {request.requested_scope}))
        count = sum(len(values) for values in payload["scopes"].values())
        self._validate_size(payload, provenance, policy, count)
        child = ContextSnapshot.create(authorization=authorization,
            requirement_id=parent.requirement_id, policy=policy, granted_scopes=granted,
            payload=payload, provenance=provenance, parent_snapshot_id=parent.snapshot_id,
            expansion_count=parent.expansion_count + 1)
        self._store.save(child)
        return child

    def get_snapshot(self, *, snapshot_id: UUID,
                     authorization: ExecutionAuthorization) -> ContextSnapshot:
        snapshot = self._store.get(snapshot_id)
        if snapshot is None: raise ContextSnapshotNotFound("context snapshot was not found")
        self._verify_scope(snapshot, authorization)
        return snapshot

    def _retrieve_scope(self, authorization, requirement_id, scope, policy, target_ref, query):
        request = ContextSourceRequest(run_id=authorization.run_id,
            organization_id=authorization.organization_id, project_id=authorization.project_id,
            requirement_id=requirement_id, scope=scope, target_ref=target_ref,
            query=query, limit=policy.max_items)
        items, provenance = [], []
        for source_id, source in sorted(self._sources.items()):
            if source_id not in authorization.allowed_source_ids:
                continue
            supported_scopes = getattr(source, "supported_scopes", None)
            if supported_scopes is not None and request.scope not in supported_scopes:
                continue
            result = source.retrieve(request, authorization)
            if len(items) + len(result.items) > policy.max_items:
                raise ContextLimitExceeded("context item limit exceeded")
            for item in result.items:
                if item.source_id != source_id:
                    raise ValueError("context source returned a mismatched source_id")
                canonical_json(item.content)
                items.append(item)
                provenance.append({"source_id": source_id, "artifact_id": item.artifact_id,
                    "artifact_type": item.artifact_type, "revision": item.revision,
                    "retrieved_at": item.retrieved_at.isoformat(),
                    "source_version": result.source_version})
            for source_evidence in result.provenance:
                canonical_json(source_evidence)
                provenance.append({"source_id": source_id, **source_evidence})
        return items, provenance

    @staticmethod
    def _authorize_scopes(authorization, policy, scopes, *, expansion):
        allowed = policy.allowed_expansion_scopes if expansion else policy.allowed_scopes
        for scope in scopes:
            if scope not in authorization.allowed_scopes or scope not in allowed:
                raise ContextAccessDenied(f"context scope '{scope}' is not authorized")

    @staticmethod
    def _verify_scope(snapshot, authorization):
        if (snapshot.run_id != authorization.run_id
            or snapshot.organization_id != authorization.organization_id
            or snapshot.project_id != authorization.project_id):
            raise ContextAccessDenied("context snapshot is outside the active execution scope")

    @staticmethod
    def _validate_size(payload, provenance, policy, count):
        if count > policy.max_items: raise ContextLimitExceeded("context item limit exceeded")
        size = len(canonical_json({"payload": payload, "provenance": provenance}).encode("utf-8"))
        if size > policy.max_payload_bytes: raise ContextLimitExceeded("context payload size limit exceeded")
