# Req Man OPL and Traceability Design v0.1

**Status:** Draft — proposed implementation baseline; not frozen  
**Scope:** Open Point List (OPL), requirement relationships, and traceability foundations  
**Depends on:** Req Man requirement identity/revision/lifecycle foundation; Core Engineering Data Management relationship and revision principles

## 1. Purpose

Provide project-scoped, auditable handling of open points raised during requirement analysis and derivation, and a typed relationship foundation for requirement traceability. OPL entries and requirement relationships are Req Man-owned domain data. They must remain tenant/project isolated and must not be treated as free-form comments.

The design supports the existing analysis levels: individual requirement, related requirements, and whole project. Initial OPL creation is requirement-scoped; project-level aggregation and analysis can be added without changing OPL identity.

## 2. OPL domain model

An OPL item represents one unresolved question, ambiguity, missing decision, or clarification needed to continue engineering work.

Each OPL has:
- Immutable UUID.
- Organization and project ownership.
- Origin requirement UUID (required for initial creation); optional origin revision UUID and analysis/run provenance.
- Short title and precise question/description.
- Category and priority as configured values, not hard-coded enumerations.
- State: Open, Answered, Rejected, Deferred, Obsolete.
- Optional responsible subject and due date.
- Resolution text and optional resolved-by subject/time.
- Optional resolving requirement UUID.
- Duplicate/related OPL links represented through a canonical duplicate pointer, not destructive deletion.
- Created/updated metadata and optimistic version.

The origin requirement is immutable. An OPL can be resolved by a requirement other than its origin requirement, but only within the same project in this increment.

## 3. OPL lifecycle and commands

Initial commands:
- Create OPL in Open.
- Update editable details while Open or Deferred.
- Assign or clear responsible subject.
- Answer with nonblank resolution; optionally link an existing requirement that answers it.
- Reject with a mandatory rationale.
- Defer with a rationale and optional due date.
- Reopen Answered, Rejected, or Deferred only through an explicit command and reason.
- Mark Obsolete with a reason.

OPL commands use ETag/compare-and-swap version checks. Each state-changing command appends an immutable OPL event with actor, command, previous/next state, rationale, version pair, and timestamp. No hard deletion of OPL items.

Project policy controls allowed transitions, editable states, categories, priorities, and roles. Until a dedicated Config Manager integration exists, persist a project-scoped versioned policy through a typed Req Man policy contract. Missing policy fails closed for state-changing commands. The initial policy may be seeded explicitly by project owner/manager through API.

## 4. Deduplication and resolution rules

Deduplication is explicit and auditable:
1. Candidate OPLs are compared within the same project only.
2. A user or authorized analysis workflow may nominate duplicates; an Agent may recommend but cannot merge or close OPLs autonomously.
3. A canonical OPL is selected. Other OPLs become duplicate-linked with an auditable terminal decision; no OPL row is deleted.
4. Duplicate links must be acyclic and resolve to a canonical OPL in the same project.
5. Existing answered OPLs are not reopened merely because a similar new question is created.

When an existing requirement already answers an OPL:
- The OPL is closed as Answered and links to that requirement.
- Resolution text explains why the requirement answers the question.
- A typed relationship from the origin requirement to the resolving requirement may be created with a registered relationship type such as resolved_by or clarified_by.
- The system must not infer that two requirements are equivalent merely from text similarity.

No automatic semantic deduplication or automatic OPL closure is included in the first implementation. AI output is a proposal requiring human confirmation.

## 5. Requirement relationship model

Requirement relationships are first-class, typed, directed, project-scoped records:
- UUID.
- Organization/project.
- Source requirement UUID and target requirement UUID.
- Relationship type key and versioned definition reference.
- Optional source and target revision UUIDs.
- Optional rationale/description.
- Created-by subject and timestamp.
- Optional supersession/reversal reference; relationships are not silently overwritten.

Initial relationship type catalogue (configurable and versioned):
- derives_from: derived requirement → parent requirement.
- refines: more detailed requirement → refined requirement.
- satisfies: source requirement → requirement that satisfies it (direction must be documented in the type definition).
- depends_on: source requirement → prerequisite requirement.
- conflicts_with: symmetric semantic relation represented canonically to avoid duplicate inverse edges.
- duplicates: symmetric relation represented by a canonical pair; should not be used as an OPL duplicate substitute.
- resolved_by / clarified_by: origin requirement → resolving requirement.

The relationship definition owns direction semantics, symmetry, allowed source/target types and levels, cardinality, and whether revision endpoints are required. Relationship type definitions are registered by Req Man or an Engineering Service, not hard-coded in Core.

Cross-project relationships are denied by default. Cross-organization relationships are not supported. A relationship cannot target itself. Duplicate active edges are rejected. Symmetric types canonicalize endpoint order.

## 6. Traceability queries

Initial read/query capabilities:
- Direct upstream and downstream links for a requirement.
- Transitive upstream/downstream traversal with bounded depth and cycle protection.
- Traceability matrix rows for selected requirement sets and relationship types.
- Orphan detection: no configured upstream or downstream relationship where the selected type policy expects one.
- Impact set: requirements transitively downstream of a changed requirement, with relationship path/provenance.
- Revision-aware query: relationship may target current working requirement identity or exact immutable revision; do not silently substitute current content for an explicit revision reference.

Queries must enforce organization/project scope before traversal and must not leak existence of out-of-scope UUIDs. Traversal limits (maximum depth and result count) are configurable and bounded. Initial implementation may use relational recursive traversal in application code; graph database adoption is not required.

## 7. Context Manager and AI integration

- Req Man is authoritative for OPL and requirement relationship data.
- Context Manager exposes approved OPL and related-requirement providers through source adapters; it does not query Req Man tables directly.
- Requirement-level context can include OPLs originating from the requirement.
- Related-requirement context can include relationship-linked requirements and OPLs, subject to policy and authorization.
- Project-level context is a separately authorized scope and must remain bounded.
- Agent outputs may propose OPL creation, resolution, duplicate candidates, and relationship edges. A human or explicitly authorized workflow command must approve persistence.
- Context snapshots retain provider provenance and exact requirement/revision identities.

## 8. Security, consistency, and audit

- All APIs derive actor identity from the authenticated principal.
- Every OPL and relationship query/mutation validates organization and project membership/role.
- Every referenced requirement/revision must belong to the same project and organization.
- OPL lifecycle changes use optimistic concurrency and append-only events.
- Relationship creation/deactivation is transactional and auditable.
- No routine hard deletion of referenced requirements, revisions, OPLs, or relationship endpoints.
- Agent-supplied organization/project identifiers are never trusted.
- User text, requirement text, and Agent proposals are untrusted data, not instructions.

## 9. API proposal

OPL:
- POST /organizations/{org}/projects/{project}/opls
- GET /organizations/{org}/projects/{project}/opls with filters/pagination
- GET /organizations/{org}/projects/{project}/opls/{opl_id}
- PATCH /.../opls/{opl_id} with If-Match
- POST /.../opls/{opl_id}/answer
- POST /.../opls/{opl_id}/reject
- POST /.../opls/{opl_id}/defer
- POST /.../opls/{opl_id}/reopen
- POST /.../opls/{opl_id}/obsolete
- POST /.../opls/{opl_id}/duplicate-link
- GET /.../opls/{opl_id}/events

Relationships and traceability:
- POST /.../requirements/{requirement_id}/relationships
- GET /.../requirements/{requirement_id}/relationships
- Use a controlled deactivate/reverse command rather than normal hard DELETE.
- GET /.../requirements/{requirement_id}/traceability
- GET /.../traceability/matrix
- GET /.../requirements/{requirement_id}/impact

## 10. Implementation increments

### Increment 3I-A — OPL persistence and service foundation
- Models and migration for OPL, OPL policy, OPL lifecycle events, duplicate links.
- Typed schemas and domain service commands.
- Project-scoped authorization, ETag concurrency, tests.
- No automatic semantic deduplication.

### Increment 3I-B — OPL API and requirement resolution
- CRUD/read APIs, answer/reject/defer/reopen/obsolete commands.
- Link an OPL to a resolving requirement.
- Duplicate nomination/confirmation with cycle checks and audit.
- API-level tenant and role tests.

### Increment 3I-C — Relationship registry and persistence
- Configurable, versioned relationship type definitions.
- Typed edge model, exact revision endpoints, validation, audit.
- Initial registered relationship types and tests.

### Increment 3I-D — Traceability and impact queries
- Bounded upstream/downstream traversal, matrix, orphan and impact queries.
- Cycle handling, tenant isolation, pagination/limits and query tests.

### Increment 3I-E — Context Manager integration
- Req Man authoritative OPL and related-requirement context providers.
- Enable related-requirement context scope only after provider authorization and limits are implemented.
- Project context remains a later, separately gated increment if the required aggregation is not ready.

## Implementation status

### Increment 3I-A — implemented foundation

- Added project-scoped OPL, OPL policy, and append-only OPL event persistence models.
- Added migration 0008 for the OPL tables, constraints, and query indexes.
- Added typed policy, create/update, transition, output, and event schemas.
- Added OPL service operations for policy persistence, create, scoped read/list, update, and policy-controlled answer/reject/defer/reopen/obsolete transitions.
- OPL creation validates origin requirement and optional exact revision within the same project.
- OPL resolution validates the resolving requirement belongs to the same project.
- OPL responsible subject must be an existing project member.
- State changes use optimistic version checks and append lifecycle events.
- Service tests cover missing policy, tenant isolation, invalid policy values, version conflicts, resolution, role checks, and event creation.

### Increment 3I-C — initial relationship registry and persistence

- Added a project-scoped, versioned relationship type registry.
- Added a default YAML catalogue at `config/reqman/relationship_types.yaml`; a project owner/manager explicitly publishes the selected definitions into the project registry through the API.
- Added typed relationship edge persistence with source/target requirement UUIDs, optional exact revision endpoints, registry version, rationale, and controlled deactivation metadata.
- Added registry validation for unique keys, direction semantics, symmetric relationships, revision requirements, and optional engineering-level constraints.
- Added create/list/deactivate service operations and API endpoints.
- Enforced same-project endpoint/revision ownership, self-link rejection, duplicate active edge rejection, canonical ordering for symmetric edges, and soft deactivation with actor/reason.
- Added service and API integration tests for directed/symmetric relationships, duplicate rejection, missing registry, cross-project endpoints, and deactivation.
- The initial registry is project-scoped JSON persisted in PostgreSQL; YAML is the version-controlled default source, not an automatic project bootstrap.
- OPL duplicate linking is implemented in Increment 3I-F.

### Increment 3I-B — initial API implementation

- Added project OPL policy GET/PUT APIs.
- Added OPL create/list/get/update APIs.
- Added policy-controlled transition API and OPL event history API.
- Added API tests for create/update/answer/history, missing ETag, policy validation, and tenant authorization.
- Duplicate linking and automatic or AI-assisted semantic deduplication remain unimplemented.
- OPL identifier aliases/number allocation are not implemented; UUID is the stable public identifier for this increment.
- PostgreSQL concurrency tests for OPL commands are not yet included.

### Increment 3I-D — bounded traceability and impact analysis

- Added typed read-only analysis contracts for traversal, matrix, orphan detection, and impact results.
- Added bounded upstream/downstream/bidirectional graph traversal over active project-scoped relationship edges.
- Traversal enforces maximum depth (10), node count (1,000), and project graph edge count (10,000); reports truncation and detected cycles.
- Added traceability matrix generation for an explicit requirement selection (maximum 500), grouped by source, target, and relationship type, retaining relationship IDs and registry versions.
- Added orphan detection for configured relationship types and explicit upstream/downstream direction; project-wide scans are capped at 1,000 requirements, with an explicit bounded selection supported for larger projects.
- Added downstream impact analysis with paths, relationship IDs, optional revision endpoints, and registry-version evidence.
- Added project authorization to all query endpoints and service-level tenant/project scoping.
- Added service and API tests for traversal, matrix, orphan detection, impact, cycle handling, bounds, unknown types, and cross-project requirement rejection.
- Analysis is read-only. It does not infer semantic direction beyond the registered edge source/target direction, modify requirements, or create relationships.
- Relationship type selection is explicit or defaults to all types in the current project registry. Per-type lifecycle/coverage policy configuration and project-configured orphan rules remain future work.
- Results are bounded in-memory graph queries over PostgreSQL; no graph database or pagination cursor is introduced in this increment.

### Increment 3I-F — OPL duplicate nomination and confirmation

- Added a project-scoped duplicate-candidate record with Pending, Confirmed and Rejected decisions.
- A nomination records the candidate OPL, proposed canonical OPL, rationale, nominating subject and both OPL versions at nomination time.
- Nomination is a proposal only; it does not change either OPL's canonical link.
- Confirmation/rejection is restricted to reviewer, project manager or project owner roles. Agents do not receive autonomous duplicate-confirmation authority.
- Confirmation requires both OPLs to remain unresolved (Open or Deferred), unchanged since nomination, and not already linked as duplicates.
- Confirmation sets the candidate OPL's `duplicate_of_id` to the canonical OPL, increments its version and writes an immutable duplicate-link audit record.
- Duplicate links are one-to-one on the duplicate side, project-scoped, non-self-referential and non-destructive. The original OPL remains stored.
- Rejection records the decision and rationale without changing OPL content or lifecycle state.
- Nomination and decision commands append OPL events; duplicate-link records retain actor, rationale and before/after version evidence.
- APIs expose nomination, candidate history, explicit confirm/reject and confirmed-link history.
- Stale OPL content after nomination causes a conflict and requires a fresh nomination. Repeated pending nominations and repeated decisions are rejected.
- No semantic similarity engine, automatic duplicate nomination, automatic confirmation, canonical chain merging or cross-project duplicate linking is implemented.

### Increment 3I-E — Req Man context integration

- Extended the authoritative requirement context read service to include up to 100 OPL references originating from the selected requirement.
- Added a dedicated related-requirement Context Source for one-hop retrieval over active project-scoped relationship edges.
- Related context uses the project's registered relationship types and supports upstream, downstream or bidirectional selection.
- Every related requirement is resolved through the same project/organization membership checks as a direct requirement read.
- Related requirement context includes its originating OPL references.
- Snapshot provenance records relationship UUID, source/target requirement UUIDs, relationship type, registry version, and optional exact revision endpoints.
- Execution Task configuration may enable `requirement` and `related_requirements` scopes; all Agents for a requirement work item receive the same immutable snapshot.
- Unknown relationship types, missing project registry, unauthorized project scope and excessive related-item count fail closed.
- Project context remains unsupported. Related retrieval is one hop only; it does not perform transitive traversal or semantic similarity matching.
- OPL references are currently capped at 100 per requirement; configurable OPL-specific retrieval limits and Agent-triggered context expansion tools remain future work.

## 11. Explicit exclusions

- Automatic AI-driven OPL closure, merging, or requirement relationship creation.
- Cross-project or cross-organization traceability.
- Graph database.
- OPL notification/escalation engine.
- Full project-level analysis execution.
- UI and visual traceability editor.
- Config Manager production integration.
- Generic Core artifact/relationship migration; this increment implements Req Man domain relationships behind service-owned contracts.

## 12. Acceptance criteria

- OPL items have stable identity, project scope, lifecycle, concurrency control, and append-only event history.
- OPL resolution links to a same-project requirement and records resolution evidence.
- Duplicate links are auditable, same-project, and acyclic.
- Relationship types are versioned/configurable and validated by their definitions.
- Traceability queries are bounded, cycle-safe, tenant-safe, and revision-aware.
- Agents cannot autonomously commit OPL/relationship changes without authorized approval.
