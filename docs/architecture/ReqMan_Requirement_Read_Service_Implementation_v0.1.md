# Req Man Requirement Read Service — Implementation Baseline

**Artifact ID:** RS-RM-03  
**Version:** 0.1  
**Status:** Draft — Increment 3D hardening baseline  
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
- Requirement create/update REST APIs or UI.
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
