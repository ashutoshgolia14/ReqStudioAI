# Req Man Context Provider — Contract and Integration Design

**Artifact ID:** RS-AI-06  
**Version:** 0.1  
**Status:** Draft — Increment 3A contract proposal  
**Related:** RS-AI-05 Context Manager and Requirement Context Design; RS-RM-02 Req Man Domain Model and API Design; RS-PA-09 Core Engineering Data Management Design  
**Target branch:** `feature/tenant-project-foundation`  
**Date:** 2026-12-28

---

## 1. Purpose

Define the service boundary and data contract for retrieving authoritative requirement context from Req Man into the Core AI Context Manager.

This document is the Increment 3A deliverable. It defines what the provider must request, what Req Man must return, how authorization and revision consistency are enforced, and how the returned data is represented in an immutable Context Snapshot.

It does not claim that Req Man persistence, Core Engineering Data Management, or the provider implementation already exists.

## 2. Current baseline and implementation boundary

The current Context Manager has:
- a typed `ContextSource` protocol;
- `ContextSourceRequest`, `ContextSourceResult` and `ContextItem` contracts;
- trusted `ExecutionAuthorization` derived from the persisted execution run;
- immutable snapshots with content hashes and provenance;
- a `task_input` source used by Increment 2.

The current Req Man repository state is:
- Req Man Functional Specification v1.0 exists as the functional baseline;
- Req Man Domain Model and API Design v0.1 is a draft proposal;
- requirement, revision, relationship, OPL and finding persistence are not implemented;
- the Core EDM design is also draft and explicitly identifies artifact identity, relationships, revisions and baselines as not implemented.

Therefore, the provider shall depend on a Req Man-owned application/service interface, not on private database tables. The first implementation may be an in-process adapter in the modular monolith. A REST adapter can be added later without changing the Context Manager contract.

## 3. Ownership and responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| Execution Manager | Supply persisted run identity, project scope and requester subject; select Task context policy | Accept organization/project scope from Agent input |
| Context Manager | Enforce scope/source allowlists, limits, snapshot creation, hashing and provenance | Implement Req Man business rules or query Req Man tables |
| Req Man Context Provider | Adapt Context Manager requests to Req Man read operations; map authoritative records to context items | Mutate requirements or bypass Req Man authorization |
| Req Man application service | Resolve requirement identity, authorize project access, select consistent revisions and return domain records | Depend on AI prompts or Agent-supplied tenant identity |
| Agent Runtime | Consume the authorized snapshot as untrusted engineering data | Query Req Man directly or widen access |

Req Man remains authoritative for requirement content, lifecycle, revisions, requirement links, OPL semantics and domain validation. Core remains authoritative for organization/project identity and execution authorization.

## 4. Provider boundary

### 4.1 Context Source adapter

The provider implements the existing `ContextSource` protocol:

```python
class ContextSource(Protocol):
    source_id: str

    def retrieve(
        self,
        request: ContextSourceRequest,
        authorization: ExecutionAuthorization,
    ) -> ContextSourceResult:
        ...
```

The provider's stable source identifier shall be:

```text
reqman
```

The provider shall not open its own unrestricted SQLAlchemy session or query Req Man/Core tables directly. It shall call a Req Man application-service port.

### 4.2 Req Man application-service port

The proposed read port is:

```python
class ReqManContextReader(Protocol):
    def read_requirement_context(
        self,
        *,
        project_id: UUID,
        requirement_ref: str,
        revision_ref: str | None,
        include_opl_references: bool,
    ) -> RequirementContextRecord:
        ...

    def read_requirement_relationships(
        self,
        *,
        project_id: UUID,
        requirement_ref: str,
        relationship_types: tuple[str, ...],
        limit: int,
    ) -> tuple[RequirementRelationshipRecord, ...]:
        ...
```

The port is an internal application boundary, not a commitment to a particular HTTP route. The Req Man service implementation must resolve the project and organization ownership from trusted Core services and enforce the caller's authorization before returning data.

The first provider increment shall implement requirement-scope retrieval. The relationship method is defined now so the related-requirement integration does not require a second incompatible contract; it may remain unimplemented until its owning Req Man relationship service is available.

### 4.3 Request identity

The execution work-item reference must resolve to the immutable Req Man requirement UUID before authoritative retrieval.

- Preferred input: canonical requirement UUID.
- Human-readable Req ID: may be accepted only as a project-scoped lookup alias.
- The provider records both the requested reference and resolved immutable UUID.
- Ambiguous, retired, unknown or cross-project references fail closed.
- A display identifier must never be treated as a globally unique identity.

The current work-item contract stores a string `requirement_id`. Increment 3B must preserve compatibility while formalizing the distinction between the submitted reference and resolved Req Man UUID in provider evidence.

## 5. Data contract

### 5.1 Requirement context record

The Req Man application service shall return a typed record equivalent to:

| Field | Required | Meaning |
|---|---:|---|
| requirement_id | Yes | Immutable Req Man UUID |
| primary_identifier | Yes | Current human-readable Req ID |
| identifier_aliases | No | Active/historical identifiers relevant to lookup |
| organization_id | Yes | Authoritative tenant owner |
| project_id | Yes | Authoritative project owner |
| requirement_type | Yes | Configured requirement type |
| source_type | Yes | Configured source classification |
| engineering_level | Yes | Current engineering level |
| text | Yes | Requirement statement |
| derived | Yes | Derived-from-parent flag |
| terminal | Yes | Terminal requirement flag |
| injection_level | No | Next elaboration level |
| lifecycle_state | Yes | Current Req Man lifecycle state |
| rationale | No | Engineering rationale |
| verification_criteria | No | Verification criteria |
| verification_method | No | Configured verification method |
| verification_status | No | Verification status |
| quality_review_status | No | Quality-review status |
| extension_attributes | No | Validated configured extension attributes |
| revision_id | Yes | Immutable revision UUID or equivalent stable revision reference |
| revision_number | No | Human-readable revision label |
| revision_state | Yes | Revision state |
| content_etag | No | Concurrency/content version token |
| updated_at | Yes | UTC source update timestamp |

The exact field names shall be mapped from the Req Man domain model. Optional values must be represented as null or omitted consistently; the provider must not fabricate missing engineering content.

The provider shall not include mutable fields from two different revisions in one record. If Req Man supports a working draft plus accepted revisions, the requested revision-selection policy must be explicit.

### 5.2 Requirement-scope payload

The Context Manager payload for `requirement` scope shall use a versioned, namespaced shape:

```json
{
  "requirement": {
    "id": "immutable-reqman-uuid",
    "identifier": "REQ-123",
    "type": "functional",
    "source_type": "customer",
    "engineering_level": "SYS",
    "text": "The system shall ...",
    "derived": false,
    "terminal": false,
    "injection_level": "SW",
    "lifecycle_state": "Accepted",
    "rationale": null,
    "verification": {
      "criteria": "...",
      "method": "test",
      "status": "planned"
    },
    "quality_review_status": "pending",
    "extension_attributes": {}
  },
  "revision": {
    "id": "immutable-revision-uuid",
    "number": "1.0",
    "state": "Accepted",
    "content_etag": "optional-source-token"
  },
  "related_opl_references": []
}
```

This is a logical context payload, not a new Req Man storage schema. It deliberately separates requirement content from revision metadata. The provider shall include OPL references only when Req Man can return authorized references; it must not infer OPLs from requirement text.

### 5.3 Context item mapping

For the existing Context Manager contract:

| ContextItem field | Mapping |
|---|---|
| source_id | `reqman` |
| artifact_id | Canonical immutable requirement UUID |
| artifact_type | `reqman.requirement` |
| revision | Immutable revision UUID (not merely a display revision number) |
| content | Versioned requirement-scope payload |
| retrieved_at | Provider retrieval timestamp |

The Context Manager continues to generate the snapshot ID and content hash. The provider shall not generate or override either.

## 6. Revision and consistency rules

1. A provider read must identify the exact requirement revision used.
2. If the caller supplies `revision_ref`, Req Man must return that revision or a typed not-found/inaccessible error; it must not silently substitute the latest revision.
3. If no revision is supplied, Req Man must resolve the configured analysis revision policy and return the selected immutable revision reference.
4. The same context snapshot must not combine requirement fields from different revisions.
5. The provider records the resolved revision reference in `ContextItem.revision` and provenance.
6. New Task executions retrieve fresh context according to policy; they do not reuse a previous run's snapshot by default.
7. A source change after retrieval does not mutate the snapshot. The captured content remains the evidence used by that run.
8. If the Req Man implementation cannot yet supply immutable revisions, it must return the retrieved content with a source version/ETag and retrieval timestamp, and the limitation must be explicit in provenance. It must not invent a revision ID.

## 7. Authorization and failure behavior

### 7.1 Trusted authorization

The provider receives `ExecutionAuthorization` from the Context Manager. It may use:
- `run_id` for correlation;
- `organization_id` and `project_id` as trusted execution scope;
- `subject` as the requesting principal;
- `allowed_scopes` and `allowed_source_ids` for capability enforcement.

The provider must verify that the resolved requirement belongs to the supplied project and organization through Req Man/Core application services. It must not trust tenant/project IDs embedded in Task input, requirement content or Agent output.

### 7.2 Fail-closed conditions

| Condition | Required behavior |
|---|---|
| Source `reqman` not in allowed source IDs | Context Manager does not invoke provider |
| Requirement reference missing or malformed | Reject work item with a sanitized validation error |
| Requirement does not exist | Return typed not-found error; do not create an empty successful context |
| Requirement belongs to another project/org | Deny access; do not disclose its existence |
| Revision is unavailable or inaccessible | Fail retrieval; do not silently fall back |
| Req Man service unavailable | Fail the work item/run according to execution policy; do not fall back to Task input |
| Response has mismatched tenant/project identity | Reject response as an integrity/security error |
| Response has malformed or non-JSON content | Reject response before snapshot creation |
| More items/payload bytes than policy allows | Context Manager rejects snapshot using existing limits |

The initial authoritative integration must not silently fall back to `task_input`. Such fallback would make the source of truth ambiguous and could produce apparently successful analysis against stale or fabricated input.

### 7.3 Error taxonomy

The Req Man adapter should translate application-service failures into a small sanitized taxonomy:
- `requirement_not_found`
- `requirement_access_denied`
- `requirement_revision_not_found`
- `requirement_reference_ambiguous`
- `reqman_unavailable`
- `reqman_contract_violation`

Raw database errors, SQL text, credentials and internal provider exception details must not be exposed to Agents or API clients.

## 8. Provenance requirements

Each retrieved context item shall contribute provenance containing:
- source ID and source contract/version;
- artifact type and immutable artifact UUID;
- resolved human-readable identifier (for diagnostics only);
- immutable revision reference or explicit absence reason;
- organization/project scope used for authorization;
- retrieval timestamp;
- source content version/ETag when available;
- requested reference and resolution method (UUID or project-scoped identifier).

The snapshot's canonical content hash remains calculated by the existing Context Manager over payload, provenance, policy and execution identity. Provenance must not contain secrets or unnecessary personal data.

## 9. Configuration

Provider behavior shall be controlled through the versioned Task context policy where it affects task intent, and platform/service configuration where it affects deployment or safe operating limits.

Proposed Task context policy keys:

```yaml
context:
  policy_id: reqstudio.context.reqman_requirement
  version: "1.0.0"
  scopes:
    - requirement
  sources:
    - reqman
  requirement:
    revision_selection: analysis_baseline
    include_opl_references: true
  limits:
    max_items: 100
    max_payload_bytes: 256000
```

The example is a proposed schema, not currently accepted by the existing runtime. Increment 3B must add Pydantic validation for any newly introduced keys. Unknown keys should be rejected rather than silently ignored. Deployment URLs, credentials and timeouts belong in deployment configuration/secrets, not Service Pack or Task definitions.

## 10. REST mapping (future adapter)

The draft Req Man API design already proposes:
- `GET /api/v1/projects/{project_id}/reqman/requirements/{requirement_id}`;
- `GET /api/v1/projects/{project_id}/reqman/requirements/{requirement_id}/history`;
- `GET /api/v1/projects/{project_id}/reqman/requirements/{requirement_id}/traceability`.

These endpoints are proposed in RS-RM-02 and are not implemented. A future REST adapter may use them only after their response schemas, expansion behavior, revision selection and authorization semantics are agreed. The in-process application-service port remains the preferred initial integration for the modular monolith.

## 11. Test and acceptance criteria for Increment 3

### Contract tests (3A/3B)
- Provider conforms to the existing `ContextSource` protocol.
- Correct mapping of all Req Man requirement fields and revision metadata.
- Canonical UUID and project-scoped human-ID resolution behave as specified.
- Exact revision requests never silently fall back to another revision.
- Missing optional values remain missing/null; no invented content.
- OPL references are included only when returned by Req Man.

### Authorization and integrity tests (3B)
- Same-project authorized requirement retrieval succeeds.
- Cross-project and cross-organization references are denied without existence disclosure.
- A response whose organization/project differs from trusted authorization is rejected.
- Agent/Task-supplied tenant identifiers cannot widen access.
- Disallowed source IDs prevent provider invocation.
- Req Man outage or contract violation fails closed; no Task-input fallback.

### Snapshot and execution integration tests (3C)
- One authoritative snapshot is created per requirement work item.
- Every Agent for that work item receives the same snapshot ID and content hash.
- Different requirements receive separate snapshots.
- Snapshot provenance contains the resolved immutable requirement and revision references.
- Snapshot content/hash is stable after source records change.
- New runs retrieve fresh source data and create new snapshots.

## 12. Increment plan

| Increment | Deliverable | Exit condition |
|---|---|---|
| 3A | This provider contract and field/revision/security mapping | Contract reviewed and accepted |
| 3B | Req Man application-service read port and authoritative provider implementation | Contract and authorization tests pass against Req Man service |
| 3C | Execution Manager integration and removal of authoritative-path dependency on `task_input` | End-to-end tests prove snapshots use Req Man |
| 3D | Hardening, PostgreSQL integration, failure/revision/tenant tests and CI | Full CI passes on the implementation commit |

Increment 3A does not implement Req Man persistence, endpoints, Core EDM, related/project scopes, or context expansion. Those remain separate deliverables.

## 13. Open design points before 3B

1. **Analysis revision selection — decided:** Default to `current_working`. Req Man returns the current authoritative working content, including Draft/InReview changes. If no working content exists, its application service returns the effective current content according to Req Man lifecycle semantics. The provider captures the returned content and source ETag/version. If the working content has no immutable revision UUID, `ContextItem.revision` remains null and provenance records why; the provider must not invent one. An explicit revision reference, when supplied, must resolve exactly.
2. **Draft content:** RS-RM-02 leaves open whether draft content is held on the Requirement row or in a Draft RequirementRevision. The provider must use the single authoritative representation selected by Req Man.
3. **OPL expansion:** Confirm whether requirement context returns full OPL summaries or references only. The provider contract defaults to references to avoid unbounded context growth.
4. **Stable identifier in execution input:** Increment 3B must decide whether Task input standardizes on UUID-only or accepts project-scoped human-readable aliases with resolution evidence. UUID is preferred.
5. **Revision infrastructure dependency:** If Req Man revisions depend on Core EDM, the required Core revision interface must be implemented or an explicitly approved Req Man-owned interim revision mechanism must be selected. The provider must not fabricate revision guarantees.

---

### 14. Decision record — current working content\n\nThe selected default is `current_working`, confirmed by the ReqStudio product owner on 2026-12-31. Requirement quality analysis must be possible before formal acceptance. The snapshot is the immutable evidence of the exact content analysed, even when the source working record is mutable and does not yet have a committed immutable revision.\n\n**End of draft contract**
