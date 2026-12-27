# ReqStudio — Req Man Domain Model and API Design

**Artifact ID:** RS-RM-02  
**Version:** 0.1  
**Status:** Draft — derived from RS-RM-01 v1.0  
**Service:** Requirements Management  
**Architectural layer:** Layer 3B — Engineering Services  
**Date:** 2026-12-27

---

## 1. Purpose and design status

This document translates the frozen Req Man Functional Specification (RS-RM-01 v1.0) into a proposed domain model, persistence boundaries and REST API contract.

This is a design proposal, not an implementation contract yet. It separates Core-owned platform primitives from Req Man-owned domain concepts. The design must be reviewed against the existing Core implementation before migrations or endpoints are implemented.

## 2. Design principles

1. Use Core identity, organization/project authorization, configuration, audit, storage and AI execution interfaces.
2. Keep requirement and OPL semantics inside Req Man.
3. Use relational columns for identity, ownership, lifecycle, references and query-critical fields; use JSONB for configured extension attributes and snapshots.
4. Use immutable UUID identities internally. Human-readable IDs are aliases/labels and may change from temporary to permanent.
5. Scope every domain object to an organization and project; enforce ownership and access in backend services.
6. Preserve history for accepted revisions, OPL duplicates, OPL resolutions, analysis and review decisions.
7. Treat AI output as a proposal with provenance, not as a trusted state mutation.
8. Use configuration for project-specific fields, hierarchy, validation, lifecycle and ID patterns, while keeping integrity/security invariants in code.
9. Avoid direct cross-service database coupling. Use service interfaces and Core artifact/relationship contracts where available.
10. Deliver as a modular monolith initially, preserving clear module boundaries.

## 3. Ownership boundary

### 3.1 Core-owned capabilities

| Capability | Core responsibility |
|---|---|
| Organization / Project | Tenant and project identity, membership and access checks. |
| Identity | Authenticated principal and user subject. |
| Configuration | Resolve and validate platform/org/project/service configuration. |
| Artifact foundation | Generic artifact identity and common metadata, if supported by the agreed Core contract. |
| Relationships | Generic cross-artifact relationship mechanism, if supported by the agreed Core contract. |
| Audit | Actor, operation, timestamp and before/after change evidence. |
| Versioning / Baselines | Generic revision and baseline infrastructure, if supported by the agreed Core contract. |
| AI Integration | Provider-independent model and agent invocation. |
| Files / Events | Evidence storage, event delivery and notifications. |

### 3.2 Req Man-owned domain

- Requirement content and requirement-specific attributes.
- Requirement type, source, engineering level and Injection Level semantics.
- Requirement lifecycle and validation profiles.
- Requirement review assignments, review records and quality findings.
- OPL content, state, duplicate/canonical relationships and resolution.
- Req Man analysis runs and their findings.
- Req Man-specific traceability rules and projections.
- Requirement ID promotion policy and OPL-specific business rules.

### 3.3 Integration rule

The first implementation shall not assume that every Core capability above already has a production-ready generic API. Before implementation, each integration shall be mapped to an existing Core contract or recorded as a prerequisite Core work item. Req Man must not bypass Core authorization, configuration or audit by querying private Core tables.

## 4. Conceptual domain model

The logical model contains the following main relationships:

- Project contains many Requirements and OPLs.
- Requirement has one or more controlled revisions and one or more identifier records.
- Requirement links connect requirements using configured relationship types.
- Requirement has review assignments, review records, quality findings and verification references.
- OPL has identifier records, revisions and links to one or more originating/affected requirements.
- A duplicate OPL points to one canonical OPL; canonical links must not form cycles.
- AnalysisRun produces zero or more QualityFindings.
- A QualityFinding may reference the requirement revision analysed.

## 5. Proposed entities

### 5.1 Requirement

Represents the stable identity of a requirement across revisions and identifier changes.

| Field | Type | Notes |
|---|---|---|
| id | UUID | Immutable primary key. |
| organization_id | UUID | Tenant owner; indexed. |
| project_id | UUID | Project owner; indexed. |
| primary_identifier | string | Current display ID; unique in configured scope. |
| requirement_type | string | Configured type key. |
| source_type | string | Configured source classification. |
| engineering_level | string | Current level in project hierarchy. |
| lifecycle_state | string | Configured workflow state; default Draft. |
| terminal | boolean | Terminal semantics from RS-RM-01. |
| injection_level | string/null | Next elaboration level, not current level. |
| derived | boolean | Derived from parent requirement(s). |
| text | text | Requirement statement; required. |
| rationale | text/null | Engineering rationale. |
| verification_criteria | text/null | Objective verification conditions. |
| verification_method | string/null | Configured method key. |
| verification_status | string | Separate from lifecycle state. |
| quality_review_status | string | Separate from lifecycle state. |
| owner_subject | string/null | Keycloak subject or Core user reference. |
| extension_attributes | JSONB | Configured custom attributes only. |
| created_at / updated_at | timestamp | UTC. |
| created_by / updated_by | string | Principal subject. |

Constraints:
- Unique immutable UUID and unique active primary identifier in configured scope.
- Organization/project ownership must match the referenced project.
- Requirement text must be non-empty after normalization.
- If Derived is true, at least one active parent link is required before acceptance.
- Terminal and Injection Level consistency is validated by the active project profile.
- State, type, source, engineering level and verification method must be valid configuration keys.
- No hard delete for accepted or baselined requirements.

### 5.2 RequirementIdentifier

Stores current and historical human-readable identifiers.

| Field | Type | Notes |
|---|---|---|
| id | UUID | Primary key. |
| requirement_id | UUID | FK to Requirement. |
| identifier | string | Temporary or permanent ID. |
| identifier_kind | enum | temporary / permanent / alias. |
| is_primary | boolean | Exactly one primary identifier for active requirement. |
| assigned_at | timestamp | UTC. |
| assigned_by | string | Actor. |
| retired_at | timestamp/null | When replaced or retired. |
| allocation_config_version | string/null | Configuration version used. |

Unique constraint on normalized identifier within project and namespace. Promotion is transactional; previous ID becomes searchable alias and the internal requirement UUID remains unchanged.

### 5.3 RequirementRevision

Immutable snapshot of requirement content at a controlled revision point.

| Field | Type | Notes |
|---|---|---|
| id | UUID | Revision identity. |
| requirement_id | UUID | Stable requirement. |
| revision_number | string | Display revision generated by policy. |
| content_snapshot | JSONB | Complete controlled attribute snapshot. |
| change_summary | text | Reason for revision. |
| revision_state | string | Draft / InReview / Accepted / Superseded / Rejected. |
| created_at / created_by | timestamp/string | Provenance. |
| accepted_at / accepted_by | timestamp/string/null | Approval metadata. |
| source_revision_id | UUID/null | Previous revision reference. |

Accepted revision content is immutable. The implementation must choose one authoritative representation for editable draft content: either current working fields on Requirement or a Draft RequirementRevision. Do not maintain competing authoritative copies.

### 5.4 RequirementLink

Req Man projection or service-owned relationship record, depending on Core relationship support.

| Field | Type | Notes |
|---|---|---|
| id | UUID | Relationship identity. |
| organization_id / project_id | UUID | Scope. |
| source_requirement_id | UUID | Source. |
| target_requirement_id | UUID | Target. |
| relationship_type | string | derived_from, decomposes_to, related_to, duplicates, satisfies, etc. |
| rationale | text/null | Why the relationship exists. |
| created_at / created_by | timestamp/string | Provenance. |
| retired_at / retired_by | timestamp/string/null | Controlled removal. |

Prevent self-links and duplicate active relationships. Validate acyclic constraints for hierarchical relationship types. Relationship type and allowed direction come from configuration. Cross-project links are disallowed by default and require an explicit future policy.

### 5.5 ReviewAssignment and ReviewRecord

ReviewAssignment stores a human assignment; AI execution is never represented as a human assignment.

ReviewAssignment fields:
- id, requirement_id, reviewer_subject, assignment_role (reviewer/approver/specialist).
- status (pending/in_progress/completed/withdrawn).
- assigned_by, assigned_at, due_at, completed_at.

ReviewRecord fields:
- id, requirement_id, requirement_revision_id, reviewer_subject.
- decision (approve/reject/request_changes/comment).
- comments, decided_at and optional Core workflow_run_id.

### 5.6 AnalysisRun

| Field | Type | Notes |
|---|---|---|
| id | UUID | Analysis run identity. |
| organization_id / project_id | UUID | Scope. |
| scope_type | string | individual / related / project. |
| requested_by | string | Principal. |
| status | string | queued / running / completed / failed / cancelled. |
| input_snapshot_ref | string/JSONB | Revision or snapshot reference. |
| agent_id / agent_version | string/null | Agent provenance. |
| rule_set_version | string/null | Deterministic check provenance. |
| model_metadata | JSONB/null | Non-secret provider/model metadata. |
| started_at / completed_at | timestamp/null | UTC. |
| summary | JSONB/null | Structured aggregate result. |
| error_code / error_summary | string/null | Sanitized failure information. |

Do not store provider credentials or secrets in analysis records.

### 5.7 QualityFinding

| Field | Type | Notes |
|---|---|---|
| id | UUID | Finding identity. |
| analysis_run_id | UUID/null | Originating analysis. |
| requirement_id | UUID | Primary requirement. |
| requirement_revision_id | UUID/null | Revision context. |
| category | string | Clarity, atomicity, verifiability, consistency, traceability, etc. |
| severity | string | critical / major / minor / observation. |
| description | text | Finding statement. |
| evidence | JSONB | Supporting text spans, references and context. |
| recommendation | text/null | Suggested correction. |
| origin | string | ai / human / rule. |
| status | string | open / accepted / rejected / resolved / waived. |
| assigned_subject | string/null | Owner. |
| disposition | text/null | Decision rationale. |
| created_at / created_by | timestamp/string | Provenance. |
| resolved_at / resolved_by | timestamp/string/null | Resolution metadata. |

### 5.8 OPL

Stable identity and current state for an open point.

| Field | Type | Notes |
|---|---|---|
| id | UUID | Immutable primary key. |
| organization_id / project_id | UUID | Scope. |
| primary_identifier | string | Current display ID. |
| open_point | text | Required. |
| context | text/null | Context and evidence. |
| status | string | Configured OPL workflow. |
| priority | string/null | Configured value. |
| owner_subject | string/null | Follow-up owner. |
| answer | text/null | Recorded response. |
| answer_source | string/null | customer / stakeholder / internal / requirement / configured. |
| resolution_evidence | JSONB/null | Evidence references. |
| canonical_opl_id | UUID/null | Self-FK when duplicate; no self-reference. |
| resolved_by_requirement_id | UUID/null | Existing/updated requirement. |
| origin | string | user / ai / rule. |
| created_at / updated_at | timestamp | UTC. |
| created_by / updated_by | string | Actor. |
| resolved_at / resolved_by | timestamp/string/null | Resolution metadata. |

### 5.9 OPLIdentifier, OPLRevision and OPLRequirementLink

Follow the same identity/alias and immutable revision principles as Requirement. OPLRequirementLink supports multiple source requirements and resolution links with relationship roles such as origin, affected_by or resolved_by.

### 5.10 VerificationReference

A lightweight Req Man reference to an external verification artifact/result. It does not own test execution.

Fields: id, requirement_id, external_artifact_type, external_artifact_id, relationship_type, optional status_snapshot, created_at and created_by.

## 6. Persistence and integrity recommendations

1. Use UUID primary keys for all domain entities.
2. Add organization_id and project_id to primary tenant-scoped records, even where derivable, for efficient scope enforcement; validate consistency in service and database constraints where feasible.
3. Use foreign keys and composite tenant keys to prevent accidental cross-project references.
4. Add indexes for project/state, project/primary_identifier, requirement parent/child links, OPL status/owner, finding status/severity and analysis status/created_at.
5. Use PostgreSQL JSONB for extension_attributes, evidence and immutable snapshots; do not place all core fields in JSONB.
6. Use optimistic concurrency (version counter or ETag) for concurrent edits.
7. Use transactions for identifier allocation/promotion, state transitions and canonical OPL consolidation.
8. Use soft retirement/archive for records with history; do not hard-delete accepted/baselined records.
9. Use UTC timestamps.
10. Apply backend tenant authorization on every read/write and consider PostgreSQL RLS as defence in depth.

## 7. Configuration contract

Req Man expects a resolved configuration object from Core. Logical sections include:

- requirements.types and requirements.sources
- requirements.engineering_hierarchy.levels and allow_parallel_paths
- requirements.identifier temporary_pattern, permanent_pattern and scope
- requirements.validation_profiles
- requirements.lifecycle.states and transitions
- requirements.review policies
- requirements.verification methods and statuses
- opl.identifier and opl.lifecycle states/transitions
- opl.duplicate_detection thresholds and auto_consolidate policy
- analysis.scopes and analysis.severities

The exact schemas, precedence and safe override rules belong to the Core Configuration specification. Project overrides cannot weaken tenant isolation or mandatory data integrity.

## 8. REST API design

Base path: /api/v1/projects/{project_id}/reqman

All endpoints require authenticated project access. The server resolves organization ownership from the project and rejects mismatched context. Mutating endpoints enforce permission policy and audit operations.

### 8.1 Requirements

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /requirements | Create requirement with temporary ID. |
| GET | /requirements | Search/list with pagination and filters. |
| GET | /requirements/{requirement_id} | Read requirement and selected expansions. |
| PATCH | /requirements/{requirement_id} | Update draft/current working content with concurrency check. |
| POST | /requirements/{requirement_id}/submit-review | Submit to configured review workflow. |
| POST | /requirements/{requirement_id}/transition | Execute validated lifecycle transition. |
| POST | /requirements/{requirement_id}/promote-id | Promote temporary ID to permanent ID. |
| GET | /requirements/{requirement_id}/history | Read revisions and audit timeline. |
| GET | /requirements/{requirement_id}/traceability | Read incoming/outgoing links. |
| POST | /requirements/{requirement_id}/links | Create relationship. |
| DELETE | /requirements/{requirement_id}/links/{link_id} | Retire relationship; preserve audit history. |

### 8.2 Reviews and findings

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /requirements/{id}/review-assignments | Assign human reviewer(s). |
| GET | /requirements/{id}/reviews | Read review assignments and decisions. |
| POST | /requirements/{id}/reviews | Submit human review decision. |
| GET | /findings | Search findings by project/requirement/status/severity. |
| PATCH | /findings/{finding_id} | Update disposition, owner or resolution. |

### 8.3 Analysis

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /analysis/individual | Start individual requirement analysis. |
| POST | /analysis/related | Start analysis for selected requirements/context. |
| POST | /analysis/project | Start project analysis. |
| GET | /analysis/{analysis_run_id} | Read execution status and summary. |
| GET | /analysis/{analysis_run_id}/findings | Read findings produced by a run. |
| POST | /analysis/{analysis_run_id}/cancel | Cancel where execution policy permits. |

Analysis initiation returns HTTP 202 with an analysis_run_id. Execution uses Core AI/Agent interfaces and background orchestration where appropriate.

### 8.4 OPL

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /opls | Create OPL. |
| GET | /opls | Search/list OPLs. |
| GET | /opls/{opl_id} | Read OPL and links. |
| PATCH | /opls/{opl_id} | Update permitted OPL content. |
| POST | /opls/{opl_id}/transition | Execute validated OPL state transition. |
| POST | /opls/{opl_id}/answer | Record answer and source. |
| POST | /opls/{opl_id}/duplicate-candidates | Return duplicate candidates. |
| POST | /opls/{opl_id}/consolidate | Confirm canonical/duplicate relationship. |
| POST | /opls/{opl_id}/resolve-by-requirement | Link an answering requirement and resolve. |
| GET | /opls/{opl_id}/history | Read OPL revisions and events. |

Duplicate detection returns candidate scores/evidence. Consolidation requires explicit confirmation unless a separately approved deterministic policy is configured. Canonical selection and link updates must be transactional.

### 8.5 Configuration and reporting

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /configuration/effective | Read resolved Req Man project configuration (authorized admin/diagnostic view). |
| GET | /dashboard/summary | Project requirement/OPL/review summary. |
| GET | /reports/quality | Quality metrics and trend summary. |
| GET | /reports/traceability | Traceability coverage and orphan summary. |
| GET | /reports/verification | Verification planning status summary. |

Req Man shall not write Core configuration tables directly. Configuration changes shall use the Core Configuration API.

## 9. API payload conventions

### 9.1 Create requirement

    {
      "text": "The system shall ...",
      "requirement_type": "functional",
      "source_type": "customer",
      "engineering_level": "SYS",
      "derived": false,
      "terminal": false,
      "injection_level": "SW",
      "rationale": null,
      "verification_criteria": null,
      "verification_method": null,
      "extension_attributes": {}
    }

The server allocates a temporary ID and returns immutable UUID plus primary identifier. Client-supplied organization/project ownership, lifecycle state, audit metadata and permanent ID shall be rejected or ignored.

### 9.2 Create OPL

    {
      "open_point": "Clarify the operating voltage range.",
      "context": "Source requirement does not define the lower operating limit.",
      "source_requirement_ids": ["uuid"],
      "priority": "major",
      "owner_subject": null,
      "origin": "user"
    }

### 9.3 Analysis request

    {
      "requirement_ids": ["uuid"],
      "include_parent_context": true,
      "include_related_requirements": true,
      "analysis_profile": "default"
    }

Analysis profile must be a configured identifier. The API must not accept arbitrary prompts or tool instructions from untrusted clients as privileged execution directives.

### 9.4 Common response envelope

Successful response:

    {
      "data": {},
      "meta": {
        "request_id": "uuid",
        "config_version": "version"
      }
    }

Paginated response:

    {
      "data": [],
      "meta": {
        "page": 1,
        "page_size": 50,
        "total": 0,
        "request_id": "uuid"
      }
    }

Error response:

    {
      "error": {
        "code": "VALIDATION_FAILED",
        "message": "The request could not be completed.",
        "details": []
      },
      "meta": {
        "request_id": "uuid"
      }
    }

Avoid leaking cross-tenant resource existence. Use consistent 404 concealment where required by Core authorization policy.

## 10. API security and concurrency

- Every request is authenticated through the existing OIDC/JWT Core security boundary.
- Every operation performs server-side organization/project authorization.
- Project ID in the route is resolved and validated; caller-supplied organization IDs cannot override it.
- List endpoints scope filters before pagination.
- Mutating operations require appropriate permission capabilities.
- Use ETag/If-Match or an explicit version field for concurrent requirement/OPL edits.
- Use idempotency keys for create/consolidate/transition operations where retries could duplicate or repeat state changes.
- Analysis requests enforce project limits, configured agent access and execution quotas.
- Do not expose prompts, secrets, provider credentials or raw internal stack traces.
- File/evidence references must be checked for tenant/project ownership.
- AI tools execute only with scoped, least-privilege service context.

## 11. Transactional workflows

### 11.1 Temporary-to-permanent ID promotion

1. Load requirement/OPL and effective ID configuration.
2. Check permission and eligibility.
3. Allocate next identifier using a transaction/locking strategy.
4. Insert new identifier record and set it primary.
5. Retire prior temporary primary identifier as alias.
6. Write audit event.
7. Commit atomically; retry safely on collision.

### 11.2 OPL consolidation

1. Load both OPLs in the same project and validate permissions.
2. Confirm candidate contexts and answer applicability.
3. Select canonical record, preferring an applicable answered OPL.
4. Prevent cycles in canonical links.
5. Repoint eligible source links and preserve original provenance.
6. Mark duplicate OPL as Duplicate and set canonical_opl_id.
7. Record consolidation evidence and audit event.
8. Commit atomically.

### 11.3 Resolve OPL by existing requirement

1. Validate candidate requirement belongs to permitted project scope.
2. Record resolution evidence and relationship.
3. Apply configured auto-confirm or human-confirmation policy.
4. Transition OPL to ResolvedByExistingRequirement.
5. Preserve OPL and source links/history.
6. Identify affected requirements for controlled change review.
7. Commit atomically.

## 12. Indexing and query patterns

Recommended indexes:
- Requirement: (project_id, lifecycle_state), (project_id, primary_identifier), (project_id, engineering_level), (project_id, requirement_type).
- RequirementIdentifier: (project_id, normalized_identifier) unique.
- RequirementLink: (source_requirement_id, relationship_type), (target_requirement_id, relationship_type).
- OPL: (project_id, status), (project_id, owner_subject), (project_id, primary_identifier).
- QualityFinding: (project_id, status, severity), (requirement_id, created_at).
- AnalysisRun: (project_id, status, created_at).

For semantic duplicate detection and requirement similarity, use pgvector only behind a service query contract. Embeddings shall be versioned with model identity and regenerated when source text changes. Similarity produces candidates, not silent merges.

## 13. Implementation phases

1. Confirm Core interface mappings and configuration contract.
2. Implement Req Man domain package, migrations and repository/service boundaries.
3. Implement requirement create/read/update/list and temporary ID allocation.
4. Implement validation profiles, hierarchy and Injection Level rules.
5. Implement lifecycle transitions, revision history and human review.
6. Implement traceability and OPL foundations.
7. Implement OPL duplicate candidates, consolidation and resolution.
8. Integrate AI analysis runs/findings using Core AI interfaces.
9. Implement dashboards, reports, import/export and end-to-end verification.

## 14. Design questions to resolve before implementation

1. Does Core Engineering Data Management already expose a generic artifact and relationship API, or should Req Man own requirement tables initially with a future adapter to Core?
2. Does Core provide generic immutable revisions/baselines, or should Req Man implement first revision tables behind an interface?
3. Should current editable requirement content live on Requirement or exclusively in a Draft RequirementRevision?
4. What is the exact configured ID namespace: per project, per level, per requirement type or combinations?
5. Are cross-project traceability links required within one organization?
6. What are the initial engineering hierarchy values and allowed transitions?
7. Which OPL consolidation actions may run automatically, and which require human confirmation?
8. What is the required approval quorum and separation-of-duty policy?
9. Which standard attributes are mandatory for each initial source/type/level profile?
10. What import format is required for the first usable release (CSV, Excel, ReqIF or other)?

## 15. Verification approach

Design verification shall cover:
- Tenant and project isolation for every entity and relationship.
- Unique ID allocation under concurrent requests.
- Immutable accepted revisions and baseline membership.
- Lifecycle and validation profile enforcement.
- Derived/parent and Terminal/Injection Level consistency.
- Human/AI review separation.
- OPL canonical selection, duplicate-cycle prevention and resolution history.
- Concurrency conflicts and idempotent retries.
- API pagination, filtering and authorization.
- AI failure, timeout, invalid structured output and unavailable-provider handling.

---

**End of draft design**
