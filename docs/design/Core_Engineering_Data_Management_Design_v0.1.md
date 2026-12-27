# Core Engineering Data Management — Interface and Design Baseline

**Artifact ID:** RS-PA-09  
**Version:** 0.1  
**Status:** Draft — proposed design for review  
**Target branch:** `feature/tenant-project-foundation`  
**Derived from:** ReqStudio Architecture Plan v0.1; Technical Architecture v1.0; Req Man Functional Specification v1.0; Req Man Domain Model and API Design v0.1; Tenant and Project Data Model v0.1

---

## 1. Purpose

This document defines the reusable Core Engineering Data Management (EDM) foundation and the interfaces through which Engineering Services use it. Its purpose is to avoid each Engineering Service independently implementing generic artifact identity, relationships, revision history, baselines, audit and configuration access.

This is a draft design proposal, not an implementation record. The capabilities described below are not claimed to exist in the current repository.

## 2. Architectural placement and ownership

### 2.1 Core responsibilities

Core EDM provides domain-neutral capabilities:

1. Artifact identity, registration and common metadata.
2. Organization/project scope enforcement.
3. Generic artifact relationship persistence and query.
4. Revision identity, immutable revision history and baseline membership.
5. Common lifecycle execution primitives where a service opts in.
6. Audit event recording and retrieval.
7. Common search/query primitives and pagination conventions.
8. Interfaces to configuration, files, events and notifications.

### 2.2 Engineering Service responsibilities

Each Engineering Service owns its domain entities, attributes, validation, engineering rules, lifecycle state names and transition guards, domain-specific relationship meaning, commands/APIs, reports and metrics.

For Req Man, Requirement, OPL, Quality Finding, Review and Analysis Run remain Req Man concepts. Core must not implement requirement-specific semantics such as Derived, Terminal, Injection Level, requirement acceptance rules or OPL consolidation.

### 2.3 Ownership rule

Core owns the common envelope and cross-cutting mechanisms. The Engineering Service owns the meaning and validation of the domain payload. A generic artifact record must not become a competing source of truth for service domain content.

## 3. Design principles

1. **Stable identity:** Internal artifact identity is immutable and independent of human-readable identifiers.
2. **Tenant isolation:** Every organization-owned artifact belongs to exactly one organization and, where applicable, one project.
3. **Service ownership:** Artifact type registration identifies its owning service.
4. **Domain neutrality:** Core stores common metadata and generic relationships, not domain business rules.
5. **Hybrid persistence:** Relational columns for identity, scope, ownership and query-critical fields; JSONB for extensible attributes or snapshots where appropriate.
6. **Immutable history:** Committed revisions and released baselines are not silently overwritten.
7. **Explicit mutation:** Changes use authorized commands and concurrency checks.
8. **Config-first variability:** Variable behaviour is configured and schema-validated where practical.
9. **AI independence:** Core EDM remains usable without AI.
10. **Service APIs remain authoritative:** Generic Core APIs cannot bypass service validation.
11. **Modular monolith:** Initial implementation uses in-process interfaces, not premature microservices.
12. **Auditable operations:** Important mutations record actor, action, scope, time, correlation and outcome.

## 4. Core conceptual model

### 4.1 Entities

| Entity | Ownership | Purpose |
|---|---|---|
| Artifact | Core | Stable identity and common metadata |
| ArtifactTypeDefinition | Core registry; service declares | Identifies owning service and supported type |
| ArtifactRevision | Core metadata; service supplies snapshot | Immutable revision identity and history |
| ArtifactRelationship | Core | Typed link between artifacts |
| RelationshipTypeDefinition | Core registry; service declares | Defines relationship constraints and semantics |
| Baseline | Core | Named, scoped collection of fixed revision references |
| BaselineItem | Core | Exact artifact/revision membership |
| AuditEvent | Core | Append-oriented record of significant actions |
| ConfigurationDefinition | Core registry | Configuration namespace/schema definition |
| ConfigurationRevision | Core | Versioned configuration content and activation history |

Organization, OrganizationMembership, Project and ProjectMembership remain the existing tenant foundation; EDM does not duplicate them.

### 4.2 Artifact identity and envelope

Every registered artifact has:
- Immutable UUID `artifact_id`.
- `organization_id` and optional `project_id`.
- `service_id` and `artifact_type`.
- Creation actor/time and last-modified actor/time.
- Optional current revision reference.
- Optional common availability disposition (active/archived).

The Core UUID is not a human-readable identifier. Services own their human-readable identifiers and aliases, including namespace, promotion and uniqueness rules. Req Man temporary/permanent Req IDs and OPL IDs are service-owned. Artifact IDs are never recycled.

### 4.3 Artifact type registration

Services register stable type identifiers, for example `reqman.requirement`, `reqman.opl` or `architecture.system_element`. A definition declares type ID, owning service/version, required scope, revision/baseline support, supported relationship types, common searchable fields and domain schema identifier/version.

Core validates registration consistency but does not interpret domain-specific payload fields.

## 5. Relationship service

### 5.1 Generic relationship record

A relationship contains an immutable UUID, organization scope, source artifact UUID, target artifact UUID, relationship type ID, optional attributes/evidence, creation metadata and retirement metadata. Relationships are first-class records, not only embedded JSON arrays.

### 5.2 Relationship type definitions

Registered, versioned definitions may specify:
- Allowed source and target artifact types.
- Direction and inverse display label.
- Cardinality constraints where enforceable.
- Whether cross-project links are permitted.
- Whether self-links or cycles are permitted.
- Whether the link is traceability-critical.
- Whether retirement requires a reason or approval.

Names such as `derives_from`, `decomposes_to`, `verifies`, `satisfies` and `relates_to` are examples only. Exact semantics are declared by the owning service or a jointly governed cross-service contract.

### 5.3 Scope and validation

- Cross-organization relationships are prohibited by default.
- Same-project links are the default.
- Cross-project links within one organization require explicit type/configuration permission and authorization.
- Source/target existence, scope and visibility are checked server-side.
- Domain-specific constraints are validated by the owning service before persistence.
- Retirement preserves history; physical deletion is not the default.
- Cycle detection applies only when the relationship definition requires an acyclic graph.

Core provides persistence/query, not engineering interpretation.

## 6. Revision and baseline management

### 6.1 Revision model

The service owns current editable domain state and decides when a revision is committed. Core provides common revision identity, immutable history metadata and baseline references.

A revision includes:
- `revision_id`, `artifact_id` and monotonic sequence within the artifact.
- Reconstructable payload snapshot or immutable service-owned snapshot reference.
- Payload schema/version identifier.
- Change summary/reason.
- Author and timestamp.
- Optional parent revision.
- Content hash.

The exact payload storage mechanism is to be finalized before implementation. The initial design should support JSONB snapshots while allowing normalized or larger service payloads behind an adapter. A pointer to mutable current data is not a valid immutable revision.

### 6.2 Mutation rules

- Draft edits may update working state without committing a revision for every keystroke.
- A service command commits a revision at defined engineering checkpoints.
- Committed revisions are immutable.
- Further changes create a subsequent revision.
- Optimistic concurrency uses an expected revision/version token; stale writes fail with conflict.
- Revision creation and audit recording are atomic.
- Services determine which lifecycle transitions require a revision.

This avoids forcing every service into an identical draft/approval lifecycle.

### 6.3 Baselines

A baseline is an immutable named snapshot of exact artifact revision membership. It includes baseline identity/scope, name/description/type, creator/time, approval/release metadata as applicable, governing configuration revision references, and baseline items containing exact `artifact_id` + `revision_id` pairs.

Where reproducible traceability is required, the baseline also captures relationship revision/snapshot information. A content hash/manifest supports integrity verification.

Creation validates scope, access, existence and compatibility. A released baseline is immutable; correction requires a new or superseding baseline. Core supplies the mechanism; each service defines eligibility, approval gates and completeness.

## 7. Audit and event model

### 7.1 Audit event

An audit event captures event UUID/time, organization/project scope, actor subject and actor type (human/service/agent/system), action, target resource identity/type, outcome, correlation/request ID, optional causation ID, safe before/after references or change summary, reason/comment where required, and source service/client context.

Credentials, tokens, secrets and unnecessary personal data must never be included.

### 7.2 Guarantees

- Critical mutation audit capture is part of the same transaction or uses a transactional outbox so a successful mutation cannot silently lose its audit record.
- Normal application APIs cannot edit audit records.
- Audit reads are scope- and permission-checked.
- Retention/archival policies are configurable subject to platform security requirements.
- Audit history complements, but does not replace, artifact revisions.

Domain events for notifications, indexing and integrations use a transactional outbox. Consumers must be idempotent. Event delivery is not the audit system of record.

## 8. Configuration integration contract

Configuration is a separate Core capability, but EDM and Engineering Services consume it through a stable interface.

Required operations:
- Resolve effective configuration for scope and namespace.
- Read a specific immutable configuration revision.
- Validate proposed content against a registered schema.
- Create a configuration revision.
- Activate or roll back a revision through an authorized operation.
- Return provenance showing which layer supplied each effective value.

The architecture baseline defines platform defaults, organization overrides, project overrides and service-specific overrides. Environment/deployment settings and secrets remain separate and cannot be overridden by tenant/project configuration.

Effective configuration returns values, revision IDs, schema version, resolution timestamp and provenance. Configuration cannot weaken tenant isolation, bypass authorization or silently invalidate released baselines. Detailed entity model, merge semantics and APIs require a dedicated Core Configuration design.

## 9. Authorization and API boundaries

### 9.1 Authorization rules

Core enforces authentication and organization/project authorization on every operation. Service-level permission checks remain necessary for domain commands.

- Resource scope is resolved from persisted records, not trusted from arbitrary client payload fields.
- List queries are scoped before pagination.
- Cross-tenant resource existence is not leaked.
- Artifact, relationship, revision, baseline, configuration and audit operations all require scope checks.
- Agent/service identities use least-privilege scoped authorization.
- Frontend visibility is never a security boundary.

### 9.2 Proposed logical interfaces

| Interface | Representative operations |
|---|---|
| ArtifactRegistry | Register type; create identity; get/list envelope; archive |
| RelationshipService | Create; retire; list incoming/outgoing; validate scope |
| RevisionService | Commit; get; list history; compare |
| BaselineService | Create draft; add/validate items; release; read manifest |
| AuditService | Append event; query authorized history |
| ConfigurationService | Resolve; validate; create revision; activate; read provenance |
| AuthorizationService | Authorize action/resource; resolve effective project permissions |

These are logical contracts, not frozen method names or REST routes.

### 9.3 Domain command boundary

Clients invoke a domain service command for domain mutations. For example, requirement creation goes through Req Man, which validates requirement content and then uses Core to create/register artifact identity and revision. A generic Core endpoint must not let a client bypass Req Man validation.

For the modular monolith, use typed in-process Python ports/interfaces. Expose REST endpoints where useful to clients/integrations; do not make internal HTTP round trips inside the same process.

## 10. Persistence strategy

### 10.1 Proposed logical tables

| Table | Purpose |
|---|---|
| `core_artifacts` | Identity, tenant/project scope, service/type and common metadata |
| `core_artifact_type_definitions` | Registered artifact types |
| `core_relationships` | Typed artifact relationships |
| `core_relationship_type_definitions` | Registered relationship definitions |
| `core_artifact_revisions` | Immutable revision metadata and payload/snapshot reference |
| `core_baselines` | Baseline header and lifecycle metadata |
| `core_baseline_items` | Exact artifact/revision membership |
| `core_audit_events` | Append-oriented audit record |
| `core_configuration_definitions` | Configuration namespaces and schema metadata |
| `core_configuration_revisions` | Immutable configuration content/revision metadata |

Names are provisional. Existing tenant tables remain unchanged unless a separately reviewed migration requires otherwise.

### 10.2 Constraints and indexes

Use UUID primary keys, foreign keys, unique artifact identity constraints appropriate to scope, unique revision sequence per artifact, unique baseline item per baseline/artifact, and indexes on organization/project, service/type, artifact IDs, relationship source/target/type, revision sequence, baseline scope and audit query dimensions.

Use database transactions for revision, baseline and audit consistency. PostgreSQL Row-Level Security may be added as defence in depth; it does not replace application authorization. SQLite tests remain useful, but PostgreSQL integration tests are required for production-specific constraints and concurrency.

## 11. Existing implementation mapping

| Capability | Current repository status | Direction |
|---|---|---|
| Organization/project identity | Implemented in tenant/project foundation | Reuse; do not duplicate |
| Membership and role checks | Implemented for organization/project operations | Extend through shared authorization interfaces |
| Keycloak authentication | Existing OIDC/JWT integration | Reuse |
| Generic artifact identity | Not implemented | Add Core artifact registry |
| Artifact type registry | Not implemented | Add service registration contract |
| Generic relationships | Not implemented | Add Core relationship service |
| Immutable revisions | Not implemented | Add Core revision service |
| Baselines | Not implemented | Add Core baseline service |
| Audit history | Not implemented | Add Core audit and transactional recording |
| Tenant/project configuration resolution | Not implemented | Separate Core Configuration capability |
| Req Man domain persistence | Design only | Build after Core contracts are agreed |
| AI integration/Agent runtime | Not implemented in current foundation | Separate design and later implementation |

The current `backend/app/core/config.py` contains deployment/environment settings. It is not the organization/project Configuration Management capability in the architecture.

## 12. Implementation sequence

1. **Contract/ADR review:** agree artifact envelope, service ownership, relationship rules, revision model, baseline semantics and configuration boundary.
2. **Core module structure:** establish package boundaries and typed interfaces without changing tenant behaviour.
3. **Artifact registry:** implement type registration and identity with tenant/project authorization.
4. **Relationship service:** implement definitions, persistence, scope validation and queries.
5. **Revision service:** implement immutable snapshots/metadata, optimistic concurrency and history.
6. **Baseline service:** implement immutable manifests and revision membership.
7. **Audit/outbox:** implement transactional audit capture and event outbox.
8. **Configuration capability:** implement schema registry, hierarchical resolution, versioning and governance under its own design baseline.
9. **Req Man adapter:** integrate through Core interfaces, then implement requirement/OPL domain persistence and APIs.

Each step requires migrations, unit/integration tests, tenant-isolation tests and interface tests. PostgreSQL concurrency/transaction behaviour must be tested before production readiness is claimed.

## 13. Verification requirements

Verify artifact UUID immutability and type registration; tenant/project isolation for all operations; rejection of cross-organization links; configured cross-project link rules; relationship type compatibility and history preservation; revision sequence uniqueness under concurrency; stale-token rejection; snapshot reconstructability/hash integrity; exact baseline revision membership and released-baseline immutability; configuration provenance and baseline association; audit capture and transaction failure handling; outbox idempotency; authorization for human/service/agent actors; query scoping before pagination; and inability to bypass service validation through generic Core APIs.

## 14. Decisions to confirm before implementation

Proposed defaults are recommendations, not frozen decisions.

| ID | Decision | Proposed default |
|---|---|---|
| EDM-D01 | Core artifact envelope vs service payload | Core owns envelope/identity; service owns domain payload |
| EDM-D02 | Human-readable IDs | Service-owned identifiers/aliases; Core UUID immutable |
| EDM-D03 | Relationship persistence | Shared Core relationship table with service-registered types |
| EDM-D04 | Cross-project links | Denied by default; selectively enabled within one organization |
| EDM-D05 | Revision payload | Immutable metadata plus reconstructable payload snapshot/reference; JSONB supported |
| EDM-D06 | Draft editing | Service owns working state; Core stores committed immutable revisions |
| EDM-D07 | Baseline contents | Exact artifact/revision pairs; optional relationship snapshot |
| EDM-D08 | Lifecycle | Service owns states/rules; Core may provide reusable transition primitives |
| EDM-D09 | Audit | Append-oriented Core audit plus transactional outbox |
| EDM-D10 | Configuration | Separate Core service/API; hierarchical resolution, deployment settings isolated |
| EDM-D11 | API boundary | In-process Python ports; public REST only where required |
| EDM-D12 | Physical deletion | No routine hard deletion of referenced engineering artifacts; controlled retention policy |

## 15. Change control and status

This draft is derived from the current architecture and Req Man baselines. It does not supersede the frozen Technical Architecture v1.0 or Req Man Functional Specification v1.0.

After review and approval, this design shall be frozen as a controlled baseline. Changes shall be recorded through a new revision and assessed for impact on Engineering Services.

---

**End of draft design**
