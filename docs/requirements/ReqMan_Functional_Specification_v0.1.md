# ReqStudio — Requirements Management Functional Specification

**Artifact ID:** RS-RM-01  
**Version:** 0.1  
**Status:** Proposed — pending stakeholder review and approval  
**Service:** Requirements Management (Req Man)  
**Architectural layer:** Layer 3B — Engineering Services  
**Dependencies:** Core Platform, Platform Management and AI Agent Layer  
**Baseline date:** 2026-12-27

---

## 1. Purpose

This specification defines the functional scope and expected behaviour of the ReqStudio Requirements Management (Req Man) service. It establishes a reviewable functional baseline before implementation.

Req Man shall support engineering requirements from customer/stakeholder inputs through analysis, decomposition, review, acceptance, traceability and verification planning. It shall provide AI-assisted engineering analysis while preserving human responsibility for engineering decisions and approval.

This is a functional specification, not a detailed software or database design. Detailed design artifacts shall be derived after this specification is reviewed and frozen.

## 2. Scope

### 2.1 In scope

1. Requirement creation, import, editing and organization.
2. Requirement attributes and configurable validation profiles.
3. Temporary and permanent requirement identifiers.
4. Requirement decomposition and parent/child traceability.
5. Configurable engineering hierarchy and Injection Level assignment.
6. Requirement lifecycle and review workflow.
7. AI-assisted individual, related-requirement and project-level analysis.
8. Human review assignment, findings, responses and disposition.
9. OPL creation, duplicate detection, consolidation, resolution and traceability.
10. Verification criteria, verification method and verification status tracking.
11. Requirement version history, baselines and change impact support.
12. Project-level dashboards, reports and quality metrics.
13. Organization/project configuration of fields, types, rules, workflows and ID formats.

### 2.2 Out of scope

1. Detailed implementation of Core artifact storage, identity, RBAC, audit, notification, configuration or AI gateway.
2. AI model/provider selection, prompt engineering and agent orchestration implementation.
3. Full test-case authoring and test execution management.
4. System architecture, functional safety or cybersecurity artifact authoring beyond requirement links and metadata.
5. Automatic approval or release of engineering requirements by AI.
6. Customer portal or external stakeholder collaboration unless separately specified.
7. Detailed import/export formats and integrations beyond extensible interfaces.

## 3. Architectural placement and principles

Req Man is an independently activatable Engineering Service in Layer 3B. It shall use Core Platform capabilities and own requirement-specific data, workflows, semantics and business rules.

### 3.1 Core Platform responsibilities

- Generic engineering artifact persistence and retrieval.
- Generic artifact identity, versioning and lifecycle infrastructure.
- Generic relationships between engineering artifacts.
- Identity, authentication, authorization and audit.
- Configuration resolution and validation framework.
- AI provider and Agent execution interfaces.
- File/document, notification, event and API infrastructure.

### 3.2 Req Man responsibilities

- Requirement and OPL domain models.
- Requirement-specific attributes, validation and lifecycle rules.
- Requirement decomposition and traceability semantics.
- Requirement quality criteria and analysis rules.
- Requirement review and approval workflow definitions.
- OPL generation, consolidation and resolution rules.
- Requirement-specific reporting and metrics.

### 3.3 Architectural constraints

1. Req Man shall not directly access AI provider APIs or AI framework APIs; it shall use Core AI interfaces.
2. AI Agents shall not directly read or modify database tables. They shall use authorized platform/service interfaces.
3. AI shall enhance Req Man but shall not be mandatory for basic requirement operations.
4. AI-generated engineering content shall not become accepted or baselined without the configured human approval process.
5. Organization and project variability shall be handled through configuration wherever practical.
6. Deactivating Req Man shall not delete its engineering data.
7. Tenant and project access shall be enforced server-side through Core authorization services.

## 4. Users and roles

Req Man shall use Core organization and project membership and authorization. It shall not create a separate identity system.

| Role/capability | Expected responsibilities |
|---|---|
| Requirements Author | Create and edit draft requirements, propose decomposition and respond to findings. |
| Requirements Engineer | Analyze, derive, link and maintain requirements and OPLs. |
| Human Reviewer | Review assigned requirements, raise findings and provide review disposition. |
| Requirements Approver | Accept or reject requirements according to project workflow. |
| Project Requirements Manager | Configure project requirement workflows, assign reviewers and manage project quality. |
| Viewer | Read permitted requirements, OPLs, reports and history. |
| AI Agent | Perform authorized analysis and propose findings/recommendations; cannot approve requirements. |

These are logical capabilities. Exact role-to-permission mappings shall be configurable and mapped to platform roles. A user may hold multiple capabilities. Human review assignment shall be explicit and distinguishable from AI review.

## 5. Requirement information model

### 5.1 Standard requirement attributes

| Attribute | Meaning | Initial validation expectation |
|---|---|---|
| Req ID | Human-readable requirement identifier. | System-managed temporary/permanent identity; unique in configured scope. |
| Req Text | Requirement statement. | Required for every requirement. |
| Derived | Indicates whether the requirement is derived from one or more parent requirements. | Boolean. If true, parent traceability is required before acceptance. |
| Terminal | Indicates that the requirement is at the lowest engineering level and is directly implementable/verifiable. | Boolean. |
| Injection Level | The next engineering requirement level at which the current requirement needs to be elaborated. | Selected from configured engineering hierarchy; normally not applicable to terminal requirements. |
| Resp to Review | Human person(s) responsible for performing the review, in addition to AI review. | One or more valid project members when human review is required. |
| Req State | Requirement lifecycle state. | Configured workflow; initial states defined in Section 6. |
| Verification Criteria | Objective conditions/evidence by which satisfaction can be determined. | Required by applicable downstream validation profile before acceptance. |
| Comments | General discussion and remarks. | Optional; comments shall be attributable and timestamped. |
| Rationale | Reason, justification or engineering basis for the requirement. | Required by applicable downstream validation profile before acceptance. |
| Environmental Impact | Environmental implications or assessment associated with the requirement. | Field schema and requiredness configurable by project/profile. |
| Traceability | Links to parent, child, related and other engineering artifacts. | Relationship types and rules configurable; required links enforced by validation profile. |
| Verification Method | Method used to verify the requirement, e.g. Test, Analysis, Inspection or Demonstration. | Required by applicable downstream validation profile before acceptance. |

### 5.2 Additional recommended attributes

| Attribute | Purpose |
|---|---|
| Requirement Type | Functional, performance, interface, safety, security, diagnostic, environmental, constraint or project-defined type. |
| Source | Customer, stakeholder, standard, regulation, derived/internal or other configured source. |
| Priority | Project-defined priority or criticality. |
| Owner | Person accountable for requirement content and maintenance. |
| Quality Review Status | Aggregated quality-review progress/outcome, separate from Req State. |
| Verification Status | Verification planning/execution status, separate from Req State. |
| Created By / Created At | Origin and creation audit metadata. |
| Modified By / Modified At | Last modification audit metadata. |
| Version | Requirement revision/version managed by the platform. |

Additional attributes shall be configurable, subject to mandatory platform metadata and data-integrity constraints.

### 5.3 Source and downstream requirements

- Source customer/stakeholder requirements shall not be forced to populate all engineering-specific fields.
- Requirements flowing to subsequent engineering levels shall be validated against the applicable requirement profile.
- A project may define different validation profiles by source, requirement type, engineering level, lifecycle state or other configured condition.
- Required fields shall be enforced at the configured workflow gate, normally before acceptance or release to a downstream level.
- Missing source information shall be representable through OPLs rather than fabricated or silently assumed.

The default profile shall require, for accepted downstream requirements, applicable engineering attributes including rationale, verification criteria, verification method, traceability and required review completion. Exact mandatory-field rules shall be configurable.

### 5.4 Derived semantics

Derived means derived from parent requirement(s). It does not describe whether the requirement was authored manually or generated with AI.

- A requirement marked Derived = true shall have at least one parent requirement link before acceptance.
- A requirement marked Derived = false may still have a source link, such as a customer or stakeholder requirement, but it is not marked as derived from a parent engineering requirement.
- Multiple parents shall be supported where decomposition/derivation rationale requires them.
- The author shall be able to record derivation rationale and parent relationships.

### 5.5 Terminal and Injection Level semantics

- Terminal = true means the requirement is at the lowest applicable engineering level and is directly implementable/verifiable.
- Injection Level identifies the next engineering requirement level at which the current requirement needs elaboration.
- Injection Level is not necessarily the current level of the requirement.
- A terminal requirement normally has no further Injection Level.
- A non-terminal requirement that requires further elaboration should have an Injection Level selected or explicitly dispositioned as not applicable according to project rules.
- The service shall validate consistency between Terminal and Injection Level and flag contradictions.

The engineering hierarchy and its labels/order shall be project-configurable. Initial examples may include SYS, SW, HW, MECH and CAL, but these are not a closed or mandatory enumeration. A project may use ASPICE-oriented levels or its own engineering decomposition.

### 5.6 Injection Level assignment — AI recommendation and human control

Both AI recommendation and manual selection shall be supported.

1. AI may recommend the next elaboration level using requirement text, parent context, project hierarchy and configured engineering rules.
2. An authorized engineer may select the Injection Level manually without an AI recommendation.
3. An engineer may accept or override an AI recommendation.
4. The final selected value shall be explicit; an AI recommendation alone shall not be treated as an approved assignment.
5. The system shall retain the recommendation, final selection, decision source, responsible user and timestamps.
6. Where an engineer overrides an AI recommendation, the original recommendation and final value shall remain available in history.
7. AI unavailability shall not prevent manual assignment.

## 6. Requirement lifecycle

### 6.1 Initial requirement states

| State | Meaning |
|---|---|
| Draft | Requirement is being authored or modified and is not submitted for formal review. |
| InReview | Requirement has been submitted and is undergoing the configured review process. |
| Accepted | Requirement has passed required gates and is formally accepted for use at its applicable level. |
| Rejected | Requirement has not been accepted; disposition and reason shall be recorded. |
| Obsolete | Requirement is no longer applicable, retained for history and traceability. |
| OnHold | Requirement is temporarily blocked by a dependency, decision or missing input. |

OnHold is an additional proposed state. Project workflow configuration may enable or disable it.

### 6.2 State transition principles

- Draft may be submitted to InReview.
- InReview may transition to Accepted or Rejected, subject to configured review and approval rules.
- Rejected may return to Draft after modification and resubmission.
- Accepted may transition to Obsolete through a controlled change/disposition process.
- OnHold may be entered from permitted states and exited through a configured transition.
- Changes to accepted requirements shall create a controlled new revision or change proposal; the accepted historical revision shall not be silently overwritten.
- State transitions shall be authorized, validated and audited.
- The service shall support project-configurable transition rules, required roles, mandatory fields and approval conditions.

### 6.3 Separate review and verification dimensions

Requirement State shall not be overloaded to represent quality review or verification progress.

Initial quality review statuses:
- NotStarted
- InProgress
- Passed
- Failed
- Waived (only where explicitly permitted and justified)

Initial verification statuses:
- NotPlanned
- Planned
- InProgress
- Passed
- Failed
- Blocked
- NotApplicable (with rationale where required)

These status sets shall be configurable. Verification status is a planning/tracking dimension; detailed test execution may be owned by a future Verification & Validation service.

## 7. Requirement quality review and analysis

### 7.1 Three analysis scopes

Req Man shall provide three analysis scopes using common quality criteria and context-aware rules.

#### A. Individual requirement analysis

Initial checks shall include:
- Clarity and unambiguous wording.
- Completeness and sufficient context.
- Atomicity (one requirement should express one principal obligation).
- Verifiability and testability.
- Objective and measurable wording where applicable.
- Consistent terminology.
- Feasibility or apparent technical plausibility where evidence is available.
- Appropriate rationale, verification criteria and method.
- Consistency of Terminal and Injection Level.
- Required attributes and traceability.
- Unresolved assumptions or undefined terms.

#### B. Related-requirement analysis

Analysis of selected parent/child, sibling, linked and potentially overlapping requirements. Initial checks shall include:
- Duplicate or near-duplicate requirements.
- Contradictory or conflicting statements.
- Inconsistent terminology or units.
- Parent/child consistency and derivation gaps.
- Missing or incorrect traceability.
- Overlap, unintended duplication or uncovered aspects.
- Inconsistent constraints or operating conditions.
- Potential gaps between related requirements.

#### C. Whole-project analysis

Initial checks shall include:
- Requirement completeness and distribution by level/type/state.
- Traceability coverage and orphan requirements.
- Unresolved OPL count, age, ownership and impact.
- Duplicate and conflict trends.
- Missing verification criteria/methods.
- Quality finding severity and closure trends.
- Requirements awaiting review or approval.
- Coverage across configured engineering levels.
- Change impact and affected requirement relationships.
- Requirement maturity and project-level quality indicators.

The system shall show the scope, inputs, execution time, rules/agent version and outcome for each analysis run.

### 7.2 Quality findings

Each quality finding shall be a recorded item, not merely transient AI text.

A finding shall support:
- Finding identifier.
- Linked requirement(s).
- Analysis scope and check/category.
- Description and supporting evidence/context.
- Severity.
- Proposed correction or recommendation.
- Origin (AI, human reviewer or configured rule).
- Status/disposition.
- Assigned owner, where applicable.
- Response, resolution evidence and timestamps.

Initial severity levels:
- Critical — fundamental defect; acceptance should be blocked.
- Major — significant defect requiring correction or approved disposition.
- Minor — limited defect or improvement.
- Observation — advisory note.

Projects may configure severity labels and gate behaviour. The system shall not assume that every finding has the same blocking effect across organizations.

### 7.3 AI and human review

- AI review and human review shall be separate, identifiable activities.
- Resp to Review identifies the human reviewer(s) responsible for review apart from AI.
- AI may identify findings, suggest corrections, recommend Injection Level and assist analysis.
- Human reviewers shall be able to accept, reject, edit, comment on or disposition findings according to permissions.
- AI findings shall not be represented as human approvals.
- AI passing a review shall not automatically satisfy a mandatory human review.
- Human and AI disagreement shall be visible and retained for disposition.
- Review completion shall be determined by configured review policy, not merely by the existence of an AI result.

## 8. OPL (Open Point List) management

### 8.1 Purpose and creation

OPLs shall capture missing, unclear, conflicting or undecided information discovered during customer/stakeholder requirement analysis and requirement derivation.

- OPLs shall be created at requirement level when an open point is identified.
- Each OPL shall initially receive a temporary identifier.
- Each OPL shall link to its originating requirement(s) and preserve context/evidence.
- OPL creation shall not require the author to invent an answer.
- OPLs may be created by a user, AI Agent or configured analysis rule; origin shall be recorded.

### 8.2 OPL attributes

| Attribute | Meaning |
|---|---|
| OPL ID | Temporary and subsequently permanent human-readable identifier. |
| Open Point | Clear statement of missing/uncertain information or decision. |
| Context | Explanation, evidence and relevant requirement context. |
| Source Requirement(s) | Requirement(s) from which the OPL originated. |
| Status | OPL lifecycle status. |
| Priority | Configurable urgency/impact. |
| Owner | Person/team responsible for follow-up. |
| Response / Answer | Clarification or decision received. |
| Answer Source | Customer, stakeholder, internal engineering decision, existing requirement or other configured source. |
| Resolution Evidence | Supporting reference or explanation. |
| Resolved By Requirement | Existing or updated requirement that answers the OPL, where applicable. |
| Duplicate Of | Canonical OPL reference when this record is a duplicate. |
| Created / Updated / Resolved Metadata | Audit and lifecycle history. |

### 8.3 Initial OPL states

- Open
- UnderReview
- AwaitingCustomer
- AwaitingInternalDecision
- Answered
- ResolvedByExistingRequirement
- Duplicate
- Rejected
- Closed

The project may configure state names and transitions. Duplicate shall reference a canonical OPL. ResolvedByExistingRequirement shall reference the requirement that provides the answer.

### 8.4 Duplicate detection and consolidation

The service shall check new OPLs against existing OPLs in the applicable project scope.

- Detection may use normalized text, semantic similarity, context, source requirement and other configured signals.
- AI similarity shall be treated as a candidate match, not conclusive proof where context or answer differs.
- Where a duplicate is confirmed, one canonical OPL shall be retained.
- If one candidate is already answered and another is unanswered, the answered OPL shall have priority to remain canonical, provided the answer is applicable to both contexts.
- If both are unanswered, one canonical OPL shall be selected and the other record linked as Duplicate.
- If both are answered, answers and source references shall be reconciled; incompatible answers require human disposition.
- OPLs with similar wording but materially different context shall not be automatically merged.
- Duplicate records shall not be physically deleted. Their duplicate relationship and history shall be retained.

### 8.5 Resolution by an existing requirement

When an existing requirement appears to answer an OPL:

1. The service shall identify and link the candidate requirement.
2. It shall record the basis/evidence for the match.
3. The OPL may be automatically transitioned to ResolvedByExistingRequirement when the configured matching rule is sufficiently deterministic; otherwise it shall be presented for confirmation.
4. The OPL record and history shall be retained rather than physically deleted.
5. The resolution shall be traceable to the answering requirement and originating requirement(s).

This preserves the intended automatic removal from the active open-point workload without destroying auditability or source context.

### 8.6 OPL resolution and downstream effects

- An OPL answer shall be recorded with its source, evidence, owner and timestamp.
- A resolution may require updates to one or more requirements.
- The service shall identify affected requirements and require the configured change/review process.
- Closing an OPL shall not silently modify an accepted requirement.
- OPLs shall be visible in requirement-level and project-level analysis.

## 9. Identifier management

### 9.1 Temporary identifiers

- Newly created requirements and OPLs shall receive temporary human-readable identifiers.
- Temporary identifiers shall be unique within their configured scope.
- Temporary identifiers shall support early discussion, review and traceability before content is stable.

### 9.2 Permanent identifiers

- A permanent ID shall be allocated when the item meets configured stabilization criteria and no longer requires uncontrolled structural/content changes.
- Permanent ID allocation shall be unique and atomic within the configured scope.
- ID patterns and scope shall be configurable (e.g. organization, project, artifact type or engineering level).
- The system shall prevent accidental reassignment or collision.

### 9.3 Identity continuity

The internal immutable artifact identity shall remain unchanged when a temporary ID is replaced by a permanent ID.

- The temporary ID shall remain searchable as an alias.
- References, comments, findings, review records, traceability and history shall continue to resolve.
- The permanent ID shall become the primary display identifier.
- ID allocation and promotion shall be audited.
- The same principles apply to OPL identifiers.

## 10. Traceability and change impact

Req Man shall support configurable requirement relationship types, including at minimum:
- Parent / derived-from.
- Child / decomposed-into.
- Related-to.
- Duplicate / duplicate-of, where applicable to requirement records.
- Satisfies / addressed-by, where the linked artifact type supports it.
- Verified-by / verification reference, when integrated with verification artifacts.
- OPL-origin / OPL-resolved-by.

The exact relationship vocabulary and directionality shall be defined in service data/API design and configuration.

The service shall:
- Display incoming and outgoing traceability.
- Detect missing required links and orphan requirements.
- Support navigation across linked requirements.
- Identify potentially affected requirements when a requirement, OPL answer or baseline changes.
- Preserve relationship history across revisions.
- Prevent cross-organization or unauthorized project links.

## 11. Verification information

Req Man shall capture verification planning information, not replace a dedicated verification execution service.

- Verification Criteria shall describe objective pass/fail conditions.
- Verification Method shall identify the planned method, initially including Test, Analysis, Inspection and Demonstration.
- Project configuration may add methods or restrict available methods.
- Verification Status shall be separate from Requirement State.
- A requirement may be Accepted while verification remains Planned or InProgress, according to project workflow.
- Verification results and detailed test artifacts may be linked from an integrated Verification & Validation service.

## 12. Versioning, baselines and change control

- Requirement content and controlled attributes shall be versioned.
- Accepted/baselined revisions shall not be silently overwritten.
- Changes to accepted requirements shall follow a controlled revision/change process.
- Review findings, review responses, OPLs, traceability and verification references shall remain associated with the relevant requirement revision or controlled artifact identity.
- The service shall support project requirement baselines.
- Baseline membership and metadata shall be immutable once approved, except through an explicit new baseline or controlled correction mechanism.
- Change impact shall identify linked requirements and affected OPLs/reviews where possible.
- Audit history shall record actor, action, timestamp and relevant before/after values.

The exact branching, revision numbering and baseline mechanics shall be defined in detailed design using Core versioning capabilities.

## 13. Configuration requirements

Req Man shall use the Core configuration hierarchy and support platform defaults with organization and project overrides.

The following shall be configurable where practical:

1. Requirement types and type-specific fields.
2. Custom attributes, data types, validation and display rules.
3. Mandatory-field profiles by source, type, level and lifecycle gate.
4. Engineering hierarchy and Injection Level values/order.
5. Terminal/Injection Level consistency rules.
6. Requirement and OPL ID formats and allocation scope.
7. Requirement and OPL lifecycle states and transitions.
8. Human review and approval policies.
9. AI analysis availability, applicable checks and execution policy.
10. Quality severity levels and blocking gates.
11. Traceability relationship types and required-link rules.
12. Verification methods and status values.
13. OPL duplicate thresholds and consolidation policies.
14. Dashboards, metrics and report layouts.
15. Notifications and escalation rules.

Configuration shall be schema-validated, versioned, audited and subject to activation/rollback controls provided by Core. Project configuration shall not weaken platform security or data-integrity invariants.

## 14. Reporting and user experience

Req Man shall provide, at minimum:
- Requirement list/table with configurable columns, filters, sorting and saved views.
- Requirement detail view with attributes, history, traceability, reviews, findings, OPLs and verification information.
- Requirement creation/editing and controlled state transition flows.
- Requirement hierarchy/decomposition navigation.
- Human review work queue and assignment visibility.
- OPL register with duplicate/canonical relationships and resolution tracking.
- Analysis results grouped by individual, related and project scope.
- Project dashboards for state distribution, quality findings, review progress, OPL status, traceability and verification planning.
- Clear distinction between AI recommendations, human decisions and system-generated results.

UI visibility shall not be treated as an authorization boundary; all operations must be authorized by backend services.

## 15. Functional requirements

The following IDs are specification identifiers, not runtime requirement IDs.

### 15.1 Requirement management

- **RM-FR-001:** The system shall allow authorized users to create, view, edit and search requirements within their permitted project scope.
- **RM-FR-002:** The system shall support the standard requirement attributes defined in Section 5.
- **RM-FR-003:** The system shall support configurable requirement types and custom attributes.
- **RM-FR-004:** The system shall distinguish source requirements from downstream/derived requirements for validation purposes.
- **RM-FR-005:** The system shall support multiple parent links for a derived requirement.
- **RM-FR-006:** The system shall validate that a requirement marked Derived has required parent traceability before acceptance.
- **RM-FR-007:** The system shall support Terminal and Injection Level consistency validation.
- **RM-FR-008:** The system shall support AI-recommended and manually selected Injection Level values.
- **RM-FR-009:** The system shall retain the AI recommendation and final human-confirmed/overridden Injection Level decision.
- **RM-FR-010:** The system shall support requirement list, detail and hierarchy views.

### 15.2 Lifecycle and review

- **RM-FR-011:** The system shall support the initial requirement states and configurable transitions defined in Section 6.
- **RM-FR-012:** The system shall enforce configured mandatory fields and quality gates at lifecycle transitions.
- **RM-FR-013:** The system shall support assignment of one or more human reviewers through Resp to Review.
- **RM-FR-014:** The system shall keep AI review and human review records distinct.
- **RM-FR-015:** The system shall record review findings, severity, evidence, response, disposition and ownership.
- **RM-FR-016:** The system shall prevent AI-only acceptance where human approval is required by project policy.
- **RM-FR-017:** The system shall preserve controlled history when an accepted requirement is changed.

### 15.3 Analysis

- **RM-FR-018:** The system shall support individual requirement analysis.
- **RM-FR-019:** The system shall support analysis across related requirements.
- **RM-FR-020:** The system shall support whole-project requirement analysis.
- **RM-FR-021:** The system shall record analysis scope, inputs, execution metadata, findings and outcome.
- **RM-FR-022:** The system shall allow authorized users to disposition findings and record resolution evidence.
- **RM-FR-023:** The system shall distinguish AI-generated findings from human/configuration-rule findings.

### 15.4 OPL

- **RM-FR-024:** The system shall allow an OPL to be created against an individual requirement.
- **RM-FR-025:** The system shall support OPLs originating from users, AI Agents and configured rules.
- **RM-FR-026:** The system shall detect candidate duplicate OPLs within the configured project scope.
- **RM-FR-027:** The system shall support canonical OPL selection and duplicate linking.
- **RM-FR-028:** The system shall prioritize an applicable answered OPL over an unanswered duplicate as the canonical record.
- **RM-FR-029:** The system shall identify candidate existing requirements that may resolve an OPL.
- **RM-FR-030:** The system shall retain OPL records and history when marked duplicate or resolved by an existing requirement.
- **RM-FR-031:** The system shall record OPL answer, source, evidence, owner and resolution metadata.
- **RM-FR-032:** The system shall identify requirements potentially affected by an OPL resolution.

### 15.5 Identity, traceability and governance

- **RM-FR-033:** The system shall allocate temporary identifiers to new requirements and OPLs.
- **RM-FR-034:** The system shall support controlled promotion to permanent identifiers.
- **RM-FR-035:** The system shall retain temporary identifiers as searchable aliases after promotion.
- **RM-FR-036:** The system shall support configurable requirement relationship types and traceability rules.
- **RM-FR-037:** The system shall identify missing required traceability and orphan requirements.
- **RM-FR-038:** The system shall support requirement version history and approved baselines.
- **RM-FR-039:** The system shall record auditable history for requirement, OPL, review and configuration changes.
- **RM-FR-040:** The system shall provide project-level reporting for requirement quality, lifecycle, OPL, traceability and verification planning.

## 16. Acceptance criteria

The Req Man functional baseline shall be considered implemented only when the following behaviours are demonstrated through verification:

1. A source customer/stakeholder requirement can be created without forcing all downstream engineering attributes.
2. A downstream requirement is validated against its configured profile before acceptance.
3. A derived requirement cannot be accepted without required parent traceability.
4. A non-terminal requirement can receive an AI Injection Level recommendation and an engineer can confirm or override it.
5. A manual Injection Level assignment works when AI is unavailable.
6. Terminal/Injection Level inconsistencies are detected and reported.
7. A human reviewer can be assigned independently of AI review.
8. AI findings and human review outcomes remain distinguishable and auditable.
9. Individual, related-requirement and project-level analysis can be initiated and findings recorded.
10. Duplicate OPL candidates can be detected, reviewed and consolidated without losing history.
11. An applicable answered OPL is preferred as canonical over an unanswered duplicate.
12. An OPL answered by an existing requirement can be marked resolved and linked to that requirement without deleting its record.
13. Temporary IDs can be promoted to permanent IDs without breaking references or history.
14. Requirement changes after acceptance preserve prior accepted revisions and follow controlled change rules.
15. Project configuration can modify supported fields, validation profiles, hierarchy values and workflows without changing Core Platform code.
16. All requirement and OPL access is restricted to authorized organization/project users.

## 17. Dependencies and implementation sequencing

| Core capability | Req Man usage |
|---|---|
| Engineering Data Management | Artifact persistence, retrieval and generic relationships. |
| Identity & Access | User identity, organization/project permissions and role checks. |
| Configuration Management | Field definitions, hierarchy, validation, workflows and ID policies. |
| Audit & Versioning | Requirement/OPL history, revisions and baseline support. |
| AI Integration | Provider-independent model/Agent execution. |
| Workflow Orchestration | Multi-step analysis/review/approval processes where required. |
| Files & Documents | Supporting documents and evidence attachments. |
| Events & Notifications | Review assignments, OPL follow-up and state notifications. |

Recommended implementation sequence after specification approval:

1. Detailed Req Man domain model and Core interface mapping.
2. Requirement and OPL persistence/API foundations.
3. Configurable attributes, ID management and validation.
4. Lifecycle, human review and traceability.
5. OPL lifecycle and consolidation.
6. AI analysis integration and result management.
7. Dashboards, reporting and baseline/change impact workflows.
8. End-to-end verification and security testing.

## 18. Open decisions for detailed design

These items do not prevent agreement on the functional scope, but shall be resolved in detailed design/configuration specifications:

1. Exact requirement and OPL permanent ID patterns and allocation scopes.
2. Exact engineering hierarchy values and whether projects can have multiple parallel hierarchies.
3. Default mandatory-field profiles for each requirement type and level.
4. Whether quality review is required at every edit, submission, acceptance or configurable combinations of gates.
5. Human approval quorum and reviewer separation-of-duty rules.
6. Exact OPL similarity thresholds and when automatic resolution by an existing requirement is safe.
7. Detailed environmental-impact schema (free text, categorical assessment, quantified attributes or configurable combination).
8. Revision numbering, branching and baseline mechanics.
9. Exact report metrics and dashboard layouts.
10. Import/export formats and external requirements-tool integrations.

## 19. Change control and status

This is **Req Man Functional Specification v0.1 — Proposed**.

It captures the currently agreed functional direction and recommendations. It is not yet a frozen or implementation-approved baseline.

Changes shall be reviewed and recorded in subsequent versions. Following stakeholder review, the document may be approved/frozen as the functional baseline. Detailed design and implementation shall be based on the approved version.

---

**End of specification**
