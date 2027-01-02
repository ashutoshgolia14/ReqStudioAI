# Req Man Lifecycle and Review Workflow Design v0.1

**Status:** Draft — proposed implementation baseline; not frozen  
**Scope:** Requirement working-state transitions, reviewer assignment, controlled review decisions, and audit-ready decision history.

## 1. Purpose

Req Man already supports tenant/project-scoped requirement creation, optimistic working-content updates, immutable revision snapshots, identifier aliases, and configurable identifier allocation. This design adds a controlled lifecycle and review workflow without moving requirement-domain rules into Core.

The lifecycle service remains the authority for requirement state and review decisions. APIs expose commands; callers cannot directly patch lifecycle state or revision acceptance fields.

## 2. Design principles

1. **Service ownership:** Req Man owns lifecycle states, transition rules, review assignment, and review decisions.
2. **Configuration first:** project policy defines enabled states, transitions, role requirements, self-review policy, and required review data. Core supplies configuration resolution later; Req Man uses a typed policy-provider boundary.
3. **Human authority:** AI may propose quality findings or review recommendations, but cannot accept or reject a requirement.
4. **Immutable review target:** every review decision is tied to an exact immutable requirement revision.
5. **Optimistic concurrency:** lifecycle commands require the current requirement ETag; decisions also identify the exact revision.
6. **Tenant isolation:** all commands enforce organization/project membership and role authorization from persisted records.
7. **Traceable decisions:** record actor, decision, reason, target revision, and timestamp. This is Req Man decision history, not a replacement for the planned Core-wide audit service.
8. **No silent fallback:** missing policy, stale versions, missing reviewers, and invalid transitions fail explicitly.

## 3. Lifecycle model

Initial supported states:

- `Draft`: editable working content; not submitted for formal review.
- `InReview`: a specific immutable revision is under review; working-content edits are blocked.
- `Accepted`: the submitted revision has been accepted by an authorized reviewer.
- `Rejected`: the submitted revision was rejected; author may revise and resubmit.
- `Obsolete`: requirement is withdrawn from active use through an authorized controlled transition.

Initial default transition set (subject to project policy):

| From | To | Command | Default authorized roles | Preconditions |
|---|---|---|---|---|
| Draft | InReview | Submit | engineer, project_manager, project_owner | Reviewer assigned; immutable revision captured |
| Rejected | InReview | Resubmit | engineer, project_manager, project_owner | New immutable revision captured; reviewer assigned |
| InReview | Accepted | Accept | assigned reviewer, project_manager, project_owner | Decision targets active review revision |
| InReview | Rejected | Reject | assigned reviewer, project_manager, project_owner | Rejection rationale is non-blank |
| Draft | Obsolete | Obsolete | project_manager, project_owner | Obsolescence rationale is non-blank |
| Rejected | Obsolete | Obsolete | project_manager, project_owner | Obsolescence rationale is non-blank |
| Accepted | Obsolete | Obsolete | project_manager, project_owner | Obsolescence rationale is non-blank |

No direct transition from Accepted or Obsolete back to Draft is supported initially. A future change/reopen workflow must create a new controlled revision and preserve the accepted historical baseline.

## 4. Review and revision semantics

### 4.1 Submission

Submitting a requirement for review is one atomic Req Man command:

1. Check organization/project scope, caller role, current ETag, and allowed transition.
2. Require an assigned reviewer.
3. Prevent self-review unless project policy explicitly allows it.
4. Capture an immutable snapshot of current working content.
5. Mark that revision as the active review revision.
6. Transition the requirement to InReview and increment its version.
7. Persist a lifecycle event with actor, timestamp, source/target states, revision ID, and optional comment.

The revision snapshot and state transition must commit in one database transaction. The API returns the updated requirement, created revision reference, and new ETag.

### 4.2 Review decision

An Accept or Reject command must identify the active revision and include the current requirement ETag.

- Only the assigned reviewer or an explicitly authorized project role may decide.
- A reviewer must be an active project member with the reviewer role or a higher role permitted by policy.
- Self-review is denied by default.
- Reject requires a non-empty rationale.
- Accept may include an optional review comment.
- Decision, revision state, requirement lifecycle state, and lifecycle event are committed atomically.
- The command must fail if the requirement is no longer InReview or the submitted revision is not the active review revision.

On acceptance, the exact active revision becomes Accepted and the requirement becomes Accepted. On rejection, the revision becomes Rejected and the requirement becomes Rejected. Subsequent edits occur only after rejection and use the current working record; prior revision snapshots remain unchanged.

### 4.3 Editing restrictions

- Working content is editable in Draft and Rejected.
- Working content is read-only in InReview, Accepted, and Obsolete.
- Reviewer assignment can be changed in Draft or Rejected. InReview reassignment is a separate controlled command that records old/new reviewer and rationale.
- Identifier promotion remains an identity operation and must not bypass lifecycle restrictions; policy will define whether it is allowed in each state. Initial implementation should permit it only in Draft/Rejected.
- No direct PATCH of lifecycle state, revision state, accepted_by, accepted_at, or active review revision is allowed.

## 5. Reviewer assignment

Add a nullable `review_responsible_subject` field to the requirement working record. It stores the authenticated user subject, not a display name or email.

Assignment command requirements:
- Caller must have project_manager or project_owner role, or be allowed by explicit project policy.
- Target must be an active project member with reviewer, project_manager, or project_owner role.
- Assignment changes require If-Match and increment requirement version.
- During submission, the reviewer is copied into the review event/decision context so later reassignment cannot rewrite historical attribution.

A user directory/display-name integration is outside this increment.

## 6. Configuration contract

Introduce a versioned project policy document, initially stored in Req Man policy persistence and later resolved through Core Config Manager. Proposed logical shape:

```yaml
schema_version: "1.0"
policy_id: "reqman.lifecycle.default"
enabled_states: [Draft, InReview, Accepted, Rejected, Obsolete]
transitions:
  - from: Draft
    to: InReview
    command: submit
    roles: [engineer, project_manager, project_owner]
    require_assigned_reviewer: true
  - from: Rejected
    to: InReview
    command: resubmit
    roles: [engineer, project_manager, project_owner]
    require_assigned_reviewer: true
  - from: InReview
    to: Accepted
    command: accept
    roles: [reviewer, project_manager, project_owner]
  - from: InReview
    to: Rejected
    command: reject
    roles: [reviewer, project_manager, project_owner]
    require_reason: true
  - from: Draft
    to: Obsolete
    command: obsolete
    roles: [project_manager, project_owner]
    require_reason: true
  - from: Rejected
    to: Obsolete
    command: obsolete
    roles: [project_manager, project_owner]
    require_reason: true
  - from: Accepted
    to: Obsolete
    command: obsolete
    roles: [project_manager, project_owner]
    require_reason: true
review:
  allow_self_review: false
  editable_states: [Draft, Rejected]
  reviewer_roles: [reviewer, project_manager, project_owner]
```

The above is an illustrative default policy, not an immutable hardcoded state machine. Policy validation must reject duplicate or contradictory transitions, unknown states/roles, missing command identifiers, and unsafe transitions such as arbitrary direct state assignment.

Policy updates affect future commands only. Existing lifecycle events and decisions retain the policy ID/version used at decision time.

## 7. Persistence model

Proposed additions:

### Requirement
- `review_responsible_subject` (nullable string).
- `active_review_revision_id` (nullable FK to immutable requirement revision).
- Existing `lifecycle_state` remains the current state.

### Lifecycle event
New `reqman_requirement_lifecycle_events` append-only table:
- UUID, organization ID, project ID, requirement ID.
- From-state, to-state, command.
- Target revision UUID where applicable.
- Actor subject, reviewer subject where applicable.
- Rationale/comment.
- Policy ID and policy version.
- Requirement version before and after.
- Timestamp.

### Review decision
New `reqman_requirement_review_decisions` table:
- UUID, organization ID, project ID, requirement ID, revision ID.
- Decision (Accepted/Rejected), reviewer subject, rationale/comment.
- Policy ID/version, requirement version before/after, timestamp.
- Unique constraint prevents multiple final decisions for the same active review cycle/revision unless a future explicit reopen workflow is introduced.

The lifecycle event and review decision are inserted in the same transaction as state/revision changes. Records are append-only by application command design.

## 8. API proposal

Under the existing project-scoped requirements route:

- `PUT /{requirement_id}/reviewer`: assign or clear reviewer (clear only while Draft/Rejected); requires If-Match.
- `POST /{requirement_id}/submit-review`: snapshot current content and transition to InReview; requires If-Match.
- `POST /{requirement_id}/review-decision`: Accept/Reject exact active revision; requires If-Match.
- `POST /{requirement_id}/obsolete`: controlled Obsolete transition; requires If-Match and rationale.
- `GET /{requirement_id}/lifecycle-events`: list lifecycle history.
- `GET /{requirement_id}/review-decisions`: list review decisions.

Do not add a generic endpoint that accepts arbitrary target lifecycle state.

## 9. Transaction and concurrency requirements

- Every state-changing command uses an atomic version compare-and-swap against the requirement row.
- Snapshot creation, state transition, lifecycle event and decision writes must be in one database transaction.
- A stale If-Match returns HTTP 409; missing If-Match returns HTTP 428.
- A concurrent second review decision must fail without partially changing revision or requirement state.
- Database uniqueness constraints provide final protection against duplicate active decisions.
- PostgreSQL concurrency tests are required; SQLite unit tests alone do not prove row-lock/CAS behaviour.

## 10. Implementation status

### Increment 3H-A — Policy and persistence foundation

Implemented on the feature branch:

- Project-scoped lifecycle policy persistence with policy ID/version and JSON policy payload.
- Pydantic policy contracts for enabled states, transitions, command roles, reviewer roles, editability, self-review setting, and required preconditions.
- Policy validation rejects duplicate transitions, disabled-state references, command/state mismatches, unassigned-reviewer submission, missing rejection/obsolescence rationale requirements, and transitions out of Obsolete.
- Requirement persistence includes reviewer subject and active review revision reference.
- Append-oriented lifecycle event and review decision tables are defined.
- Project-scoped GET/PUT lifecycle-policy endpoints; policy updates require project_owner or project_manager.
- Migration and unit tests cover persistence and schema validation.

### Increment 3H-B — Lifecycle commands

Implemented:

- Reviewer assignment/clearing in policy-configured editable states, using If-Match compare-and-swap.
- Reviewer target must be a project member whose role is included in the project's configured reviewer_roles.
- Submit/resubmit resolves the configured transition, checks caller role and reviewer assignment, enforces self-review policy, creates an immutable InReview revision, binds it as the active review revision, advances the requirement version, and appends a lifecycle event in one transaction.
- Accept/reject requires the exact active revision and current ETag, resolves the configured transition, enforces caller role and self-review policy, updates the revision and requirement, and appends both decision and lifecycle event atomically.
- Reject requires a non-blank rationale. A revision can have only one final decision.
- Obsolete resolves the configured transition and requires a rationale according to policy.
- Requirement working-content edits, manual revision creation, and identifier promotion are restricted to configured editable states.
- Lifecycle event and review decision query functions are available.

### Increment 3H-C — API and authorization

Implemented:

- `PUT /{requirement_id}/reviewer`
- `POST /{requirement_id}/submit-review`
- `POST /{requirement_id}/review-decision`
- `POST /{requirement_id}/obsolete`
- `GET /{requirement_id}/lifecycle-events`
- `GET /{requirement_id}/review-decisions`
- State-changing endpoints require If-Match and return the updated ETag.
- API authorization uses persisted project membership roles; org owners/admins retain the existing elevated project access.
- Missing If-Match returns 428; malformed If-Match returns 400; stale versions return 409; authorization failures return 403.

### Remaining verification and limitations

- CI for the resulting exact commit is required before this increment is considered verified.
- Service-level lifecycle tests and dedicated API integration tests now cover reviewer assignment, submit, accept, event/decision history, stale ETags, invalid reviewer roles, and wrong active revision references.
- A PostgreSQL-only compare-and-swap concurrency test has been added. CI provisions PostgreSQL 16 and runs it using a disposable test database; SQLite remains the default for the rest of the fast unit suite.
- PostgreSQL concurrent review-decision races are not separately stress-tested yet; the current PostgreSQL test validates the shared optimistic compare-and-swap update primitive used by lifecycle commands.
- Policy is stored in Req Man project policy persistence; Core Config Manager hierarchical resolution is not integrated.
- Reviewer reassignment while InReview is not supported.
- Lifecycle events/decisions are append-oriented by application command design; database-level update/delete prevention and Core audit/outbox integration are deferred.
- The API returns the new review revision ID in the `X-ReqMan-Review-Revision` response header on submission.
- No UI, notifications, bulk review, quorum, signatures, or AI lifecycle mutation is included.

## 11. Implementation increments

1. **3H-A — Policy and persistence foundation:** validated policy schema/provider, reviewer field, active revision reference, lifecycle event/decision tables, migration.
2. **3H-B — Commands:** assign reviewer, submit/re-submit, accept/reject, obsolete, transactional state and revision updates.
3. **3H-C — API and authorization:** endpoints, ETag handling, role checks, reviewer membership and self-review enforcement.
4. **3H-D — Verification:** unit/API tests, tenant isolation, stale versions, invalid transitions, duplicate decisions, migration downgrade/upgrade, PostgreSQL-backed concurrency tests where CI infrastructure permits.

## 12. Explicit exclusions

- UI screens and notifications.
- Bulk review queues and multi-reviewer quorum.
- AI auto-acceptance or automatic lifecycle mutation.
- Config Manager hierarchical policy integration (the typed policy-provider boundary is prepared for it).
- Core audit/outbox integration.
- Reopen/supersede accepted revision workflow.
- Electronic signatures or regulatory compliance claims.

## 13. Acceptance criteria

- Invalid transitions cannot be performed through API or service commands.
- Only authorized project members can assign reviewers or decide reviews.
- Submission always creates and binds an immutable revision.
- Review decisions always target the exact active revision.
- Self-review is denied by default.
- Rejected requirements can be edited and resubmitted with a new revision.
- Accepted and Obsolete requirements cannot be edited through working-content APIs.
- All lifecycle events and decisions preserve actor, timestamp, rationale, revision and policy version.
- Tenant/project boundaries and ETag concurrency are enforced.
- CI validates migrations and all automated tests for the exact resulting commit.
