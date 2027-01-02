# Req Man Requirement Read Service — Implementation Baseline

**Artifact ID:** RS-RM-03  
**Version:** 0.1  
**Status:** Draft — Increment 3F identifier and alias foundation  
**Related:** RS-RM-01 Req Man Functional Specification v1.0; RS-RM-02 Req Man Domain Model and API Design v0.1; RS-AI-06 Req Man Context Provider Contract v0.1  
**Target branch:** `feature/tenant-project-foundation`

## 1. Scope

Increment 3C establishes the first persisted Req Man requirement data model and a concrete in-process application-service read port used by the Req Man Context Provider. It is intentionally limited to requirement-scope reads.

Included:
- Req Man-owned current working requirement records.
- Immutable controlled requirement revision snapshots.
- Project-scoped lookup by immutable UUID or current primary identifier.
- Authorization using Core organization/project membership records.
- Current-working reads and exact explicit revision reads.
- ETag/version provenance for working content that has no immutable revision ID.
- Concrete SQLAlchemy implementation of `ReqManContextReader`.

Not included:
- Requirement UI, identifier aliases and temporary-to-permanent ID promotion.
- Identifier aliases and temporary-to-permanent ID promotion.
- Requirement lifecycle transition and acceptance commands.
- OPL, relationship expansion, review assignment, findings and analysis persistence.
- Generic Core artifact/revision integration, until its contract is implemented and agreed.
- Related-requirement and project-context retrieval.

## 2. Current working content and revision storage

The Req Man requirement row is the single authoritative representation of editable current working content. The service does not keep a second editable draft copy in a Draft revision row.

`ReqManRequirementRevision` stores controlled immutable snapshots. An explicit revision request reads only that snapshot. A default `current_working` request reads the current requirement columns and returns no fabricated revision UUID; its ETag is the current requirement version.

This choice supports the approved context selection policy: current working content, including Draft and InReview states. It also avoids competing authoritative draft representations.

## 3. Read and authorization contract

The concrete reader:
1. Validates that the project belongs to the trusted organization.
2. Requires an organization membership and, unless the principal is an organization owner/admin, a project membership.
3. Resolves a UUID reference as immutable identity; otherwise resolves the exact primary identifier within the authorized project.
4. Returns only a record from the requested organization/project.
5. For explicit revision reads, requires an exact revision UUID belonging to that requirement; it never substitutes another revision.
6. Returns typed not-found/access/revision errors and does not disclose records outside the project.

The provider remains responsible for mapping the typed record to the versioned Context Manager payload and provenance. The Context Manager remains responsible for immutable snapshot creation and hashing.

## 4. Persistence

Migration `0004_reqman_requirement_foundation` adds:
- `reqman_requirements`: tenant/project scope, immutable UUID, primary identifier, requirement attributes, current working content, version/ETag counter and audit timestamps/subjects.
- `reqman_requirement_revisions`: immutable revision UUID, display revision number, JSON content snapshot, state and provenance.

The initial uniqueness rule is one primary identifier per project. Alias namespaces and configurable identifier allocation are deferred; this is not a claim that the final identifier policy is complete.

## 5. Execution integration (Increment 3C)

The Execution Manager now constructs the Req Man provider using the active database session and retrieves every work-item requirement through `SqlAlchemyReqManContextReader`. The Context Manager allowlist contains only `reqman`; Task input is no longer registered as a context source. Task input supplies a requirement reference and optional `parameters` object only. Requirement content fields supplied in Task input are not forwarded as authoritative content to Agents.

The execution path fails the work item when Req Man lookup, authorization or contract validation fails. It does not fall back to Task input. The resulting immutable snapshot records the resolved Req Man UUID, current-working ETag/version and retrieval provenance. Agents assigned to the same work item continue to share the same snapshot.

## 6. Verification

Unit tests cover:
- Current working content and ETag.
- Exact immutable revision retrieval.
- Missing requirement and revision failures.
- Project membership enforcement.
- Project-scoped identifier resolution.
- Cross-tenant project/requirement mismatch rejection.
- Explicit revision snapshot shape validation.
- Provider rejection of mismatched requirement identity/identifier.
- Invalid explicit revision reference rejection.

The migration is checked through the existing CI downgrade/upgrade path. Increment 3D adds tenant-boundary checks at both the database reader and provider projection boundary, plus malformed revision snapshot and requirement identity tests. Live production data migration and end-to-end Agent execution against production Req Man data are not claimed.

## 7. Known limitations

- The implementation uses SQLAlchemy JSON for portability with the current test database; PostgreSQL JSONB specialization can be introduced through the persistence mapping when needed.
- Current working content is versioned by an integer concurrency token. A write API must use optimistic concurrency before allowing concurrent edits.
- Revision creation/acceptance is not implemented; only the immutable revision storage/read foundation exists.
- OPL references currently return an empty tuple because OPL persistence is not implemented.
- Req Man API endpoints and UI are not implemented.


## 8. Requirement write foundation (Increment 3E)

Increment 3E adds the first controlled requirement write path through the Req Man service boundary. It does not expose generic Core persistence operations.

### 8.1 Commands and APIs

Under `/organizations/{organization_id}/projects/{project_id}/requirements`:

- `POST /`: create a Draft requirement. The caller supplies a project-unique primary identifier; the service assigns immutable UUID identity and version 1.
- `GET /{requirement_id}`: read a requirement by immutable UUID.
- `PATCH /{requirement_id}`: update current working content. The request must include an `If-Match` ETag matching the current integer version.
- `POST /{requirement_id}/revisions`: explicitly capture an immutable snapshot of current working content. This operation also advances the working version using compare-and-swap.
- `GET /{requirement_id}/revisions`: list immutable revisions in creation order.

Write commands require project_owner, project_manager or engineer. Reads require project membership or organization owner/admin access. Tenant and project identifiers are validated against persisted project records; the service does not trust client-supplied organization/project fields inside the requirement payload.

### 8.2 Concurrency and revision behaviour

- Missing `If-Match` returns HTTP 428; malformed ETags return HTTP 400; stale versions return HTTP 409.
- Working-content updates atomically compare the expected version and increment it.
- Revision creation uses the same version compare-and-swap and commits the revision snapshot in the same database transaction.
- Revision numbers are generated as `1.0`, `2.0`, etc. for the current initial revision scheme.
- Revision snapshots are immutable by application command design; later working-content changes do not mutate prior snapshots.
- New revisions are created in Draft state. Acceptance, approval and lifecycle transition commands are intentionally not implied by snapshot creation.

### 8.3 Increment 3E verification

The write-service tests cover requirement creation and stable UUID identity, working version increments, stale update rejection, immutable revision snapshot behaviour, revision creation concurrency checks and tenant/project-scoped reads.

### 8.4 Remaining limitations

- No identifier allocation/alias service, temporary-to-permanent promotion or configurable numbering rules.
- No lifecycle transition, review/acceptance command or role-specific approval workflow.
- No audit event/outbox integration; actor and timestamps are stored on requirement/revision records, but this is not a substitute for the planned Core audit service.
- No requirement list/filter/search endpoint or UI.
- No OPL, relationship, traceability, analysis or quality finding persistence.
- Revision numbering is a simple major counter and needs a governed policy before broader use.
- PostgreSQL concurrency and transaction behaviour must be exercised in CI/integration tests; SQLite unit tests alone do not establish production concurrency guarantees.


## 9. Identifier and alias foundation (Increment 3F)

### 9.1 Identity model

The immutable Req Man requirement UUID remains the authoritative internal identity. Human-readable identifiers are project-scoped names and aliases; they do not replace the UUID.

A new `reqman_requirement_identifiers` registry stores:
- Organization and project scope.
- Requirement UUID.
- Identifier value.
- Identifier type: `temporary`, `permanent` or `legacy`.
- Whether the identifier is the current primary identifier.
- Creation actor and timestamp.

Identifier values are unique within a project. Identifier values are retained as aliases when a requirement is promoted, so references using the former temporary identifier continue to resolve to the same requirement UUID. The current primary identifier remains on the requirement row for compatibility and display.

### 9.2 Creation and promotion

Requirement creation registers the supplied initial identifier as temporary by default. A caller may explicitly mark it permanent.

Promotion is an explicit Req Man command. The caller supplies the permanent identifier and the current requirement ETag. The service:
1. Checks project scope and expected version.
2. Rejects a stale version or blank identifier.
3. Registers the new permanent identifier under the same requirement UUID.
4. Retains the old identifier as a non-primary alias.
5. Updates the requirement's primary identifier and increments its version atomically.

A project-scoped uniqueness constraint prevents an identifier from being assigned to another requirement. Promotion does not generate identifiers automatically; numbering/prefix allocation and its configuration policy remain a separate increment.

### 9.3 API additions

- `GET /{requirement_id}/identifiers`: list current and historical identifiers.
- `POST /{requirement_id}/identifiers/promote`: promote a requirement using `If-Match` and a supplied permanent identifier.

The context provider resolves UUIDs, current primary identifiers and registered aliases. The context payload returns the current primary identifier while provenance records the originally requested reference.

### 9.4 Migration and verification

Migration `0005_reqman_identifiers` creates the identifier registry and backfills existing primary identifiers as permanent identifiers without changing their values or requirement UUIDs.

Tests cover initial temporary identifier registration, promotion, preservation of the temporary alias, stale promotion rejection, project-level duplicate rejection and context retrieval using a historical temporary alias.

### 9.5 Remaining limitations

- Automatic identifier generation, configurable prefixes/sequences and allocation concurrency are not implemented.
- Identifier retirement, alias correction and controlled reuse are not implemented. Identifier values are not reused by this foundation.
- Bulk import and conflict-resolution workflows are not implemented.
- Alias uniqueness and promotion need PostgreSQL integration/concurrency verification before production readiness is claimed.


## 10. Configurable identifier allocation (Increment 3G)

A separate draft design baseline is recorded in `docs/architecture/ReqMan_Identifier_Allocation_Policy_v0.1.md`.

The implementation adds project-scoped identifier policies and named sequence namespaces:
- A project policy defines namespace, prefix, separator, suffix, starting value, minimum zero-padding width, identifier type and enabled state.
- Policy updates affect future allocations only. Existing identifiers and aliases remain unchanged.
- Sequences are independent per project and namespace.
- Manual identifiers remain supported; generated identifiers are explicitly requested during requirement creation.
- Generated identifiers are registered through the existing alias registry.
- The sequence counter is persisted and locked during allocation; sequence gaps are acceptable.

API:
- GET/PUT `/organizations/{organization_id}/projects/{project_id}/requirements/identifier-policy`
- Requirement creation accepts `generate_identifier=true` instead of `primary_identifier`.

The initial policy is explicit per project. Projects without a configured enabled policy cannot request generated identifiers. A future Config Manager integration may provide hierarchical policy resolution behind the same Req Man policy contract.

Verification currently includes unit tests for formatting, sequence increment, namespace separation, generated requirement creation and missing policy. PostgreSQL multi-worker concurrency and API authorization/E2E coverage remain required before production readiness.
