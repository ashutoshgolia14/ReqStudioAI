# Context Manager and Requirement Context Design

**Artifact ID:** RS-AI-05  
**Version:** 0.1  
**Status:** Draft — architecture baseline for implementation  
**Related:** ReqStudio Technical Architecture v1.0; RS-AI-01; RS-AI-02; RS-AI-03; RS-AI-04

## 1. Purpose

Define a shared Context Manager for Task execution. The Context Manager assembles requirement-specific context once, records an immutable snapshot, and makes that snapshot available to every Agent assigned to the requirement.

Simple Agents and LangGraph-based Agents use the same context contract. They differ in execution strategy, not in how the initial requirement context is assembled.

The Context Manager also provides a controlled interface through which an Agent Runtime may request additional context. Agents do not receive direct database access and cannot bypass organization/project authorization.

## 2. Design principles

1. **Assemble once, reuse:** A requirement context is assembled once for a given requirement work item and Task execution. All Agents assigned to that work item use the same snapshot.
2. **Requirement-centric execution:** A Task may process one requirement or a collection of requirements. Each requirement is an independent work item with its own context snapshot.
3. **Immutable evidence:** A snapshot is immutable after creation. Any additional context creates a new, linked snapshot; it does not silently mutate the original.
4. **Scoped context:** Requirement, related-requirement and project context are distinct scopes and are assembled only when required by the Task/Agent contract.
5. **Authorization outside the model:** Organization/project access is enforced by the Context Manager and its data providers, never by prompt instructions alone.
6. **Provider independence:** Context retrieval is exposed through ReqStudio-owned interfaces. Engineering Services remain authoritative for domain data.
7. **Configuration-first:** Context scope requirements, limits and permitted retrieval capabilities are declared in versioned Task/Agent configuration where practical.
8. **Provenance:** Context items retain source identity and revision/version information where available.

## 3. Component responsibilities

### 3.1 Context Manager

- Assemble initial context for a requirement work item.
- Resolve the requested context scopes.
- Enforce the run's organization/project authorization boundary.
- Create a deterministic content hash and immutable snapshot identifier.
- Record source references and retrieval metadata.
- Enforce context-size and retrieval limits.
- Handle controlled context-expansion requests.
- Create linked child snapshots when additional context is granted.
- Prevent stale snapshots from being silently reused in a new execution.

### 3.2 Context Source / Provider

A Context Source is an adapter to an authoritative ReqStudio service or approved data source. Examples include Req Man, project configuration, architecture management, standards/knowledge services and traceability services.

A provider must:
- accept an explicit authorization scope;
- return only data visible within that scope;
- identify source artifacts and revisions where available;
- return structured data, not executable instructions;
- avoid exposing unrestricted database sessions to Agents.

The Context Manager does not own engineering-domain data and does not replace Engineering Service APIs.

### 3.3 Agent Runtime

- Receives a context snapshot reference and the authorized snapshot content required for its execution.
- Passes the same initial snapshot to simple and LangGraph execution strategies.
- May request additional context through the Context Manager interface when the runtime's tool/capability contract permits it.
- Cannot select arbitrary organization/project identifiers or widen its authorization scope.
- Treats retrieved requirement text, documents and other source content as untrusted data.

### 3.4 DAG Orchestrator

- Schedules requirement work items and their Agent workflows.
- Ensures Agents assigned to the same requirement work item receive the same initial context snapshot.
- Routes the resulting findings to consolidation.
- Does not assemble context or implement domain-specific retrieval rules.

## 4. Context scopes

The Context Manager supports three independently selectable scopes.

| Scope | Contents | Typical use |
|---|---|---|
| Requirement | Selected requirement, attributes, rationale, verification information, comments, OPL references and its available revision metadata | Clarity, completeness, atomicity, testability |
| Related requirements | Parent/child requirements, linked requirements, relevant interfaces, traceability relations, potential duplicates/conflicts | Consistency, traceability, duplication and conflict analysis |
| Project | Approved project constraints, architecture context, project configuration, applicable standards/editions and project-level engineering decisions | Project consistency and domain-aware assessment |

A Task/Agent requests only the scopes needed for its purpose. The Context Manager may apply relevance filters and configured limits. It must not assume that all requirements in a project are relevant to every requirement assessment.

## 5. Requirement work-item execution

A Task may receive one requirement or a collection of requirement references.

For a collection, the execution model is:

1. Resolve the authorized requirement work-item list.
2. Create one requirement context snapshot for each work item.
3. Execute the configured requirement-level Agent workflow for each work item.
4. Give every Agent assigned to a work item the same initial snapshot.
5. Consolidate findings for that requirement.
6. Run related-requirement analysis over the selected relationship set when configured.
7. Run project-level analysis over the project context and consolidated findings when configured.

Requirement-level execution must not be implemented as two independent full passes (one for simple Agents and another for LangGraph Agents). Both Agent types participate in the same work-item workflow and reuse the same snapshot.

The execution manager now supports bounded, configuration-defined requirement work-item fan-out. Work items are currently processed sequentially; the configured DAG may still run independent nodes in parallel within each work item. Each work item receives one persisted immutable snapshot shared by all its Agents.

## 6. Snapshot contract

A context snapshot is an immutable, versioned execution artifact. The logical contract includes:

- snapshot ID;
- parent snapshot ID, when created through context expansion;
- execution run ID and requirement work-item ID;
- organization and project scope;
- creation timestamp;
- requested and granted context scopes;
- structured context payload;
- source artifact references and source revision/version identifiers;
- retrieval policy/version;
- content hash;
- schema version.

The initial snapshot is created before Agent execution for the work item. Its content and provenance are retained with execution evidence or in a dedicated immutable snapshot store referenced by the execution record.

A snapshot must not be updated in place. If an Agent is granted additional context, the Context Manager creates a child snapshot containing the original snapshot reference plus the granted additions. The original remains available for audit and reproducibility.

## 7. Controlled context expansion

Context expansion is a server-side capability, not unrestricted Agent tool access.

A request contains:
- the current snapshot ID;
- the requested scope or approved retrieval operation;
- the target artifact/reference or bounded query criteria;
- the reason/capability associated with the request.

The Context Manager:
1. verifies the snapshot belongs to the active run;
2. derives organization/project scope from the persisted execution context, not from Agent-supplied identifiers;
3. checks the Agent/Task capability and scope allowlist;
4. applies authorization and retrieval limits;
5. fetches data through an approved Context Source;
6. records provenance and the decision;
7. creates a linked immutable child snapshot or returns a bounded result associated with that snapshot.

Requests outside the run's authorized scope are rejected and audited. An Agent cannot use context expansion to access another organization or project.

The first implementation should expose a typed in-process interface. API/tool exposure to Agents is introduced only when Agent tool calling and permission enforcement are implemented.

## 8. Context consistency and freshness

- A run uses the exact source revisions captured in its context snapshot wherever source systems support revision identifiers.
- If a source does not support immutable revisions, the snapshot stores the retrieved content and retrieval timestamp.
- New Task executions assemble fresh context; they do not reuse a previous run's snapshot by default.
- Within one Task execution, Agents share the same initial snapshot.
- Context expansion creates a child snapshot and records the parent relationship.
- If source data changes during a run, the current snapshot remains unchanged. The run may continue against its captured evidence or be explicitly restarted according to Task policy; it must not silently mix revisions.

## 9. Context size and relevance controls

The Context Manager applies configured limits for:
- maximum requirement count per Task execution;
- maximum related requirements retrieved;
- maximum project-context items;
- maximum payload size/token budget;
- maximum context-expansion requests per Agent/run;
- maximum retrieval depth and query breadth.

Limits are configuration-driven with safe platform defaults. Truncation or relevance filtering must be explicit in snapshot metadata so Agents and reviewers can understand what was omitted. The Context Manager must not silently drop required evidence.

## 10.1 Req Man context provider implementation status

The first authoritative Req Man context integration is implemented for requirement and one-hop related-requirement scopes:

- Requirement scope reads current working content by default and supports exact immutable revision references without fallback.
- Requirement context includes a bounded set of OPLs originating from that requirement, with OPL identity, question, category, priority, state, responsibility, due date, resolution and version.
- Related-requirement scope retrieves active direct relationship neighbours only, using the project's registered relationship types and a configured direction (upstream, downstream or both).
- Related requirement content is read through the same tenant/project membership checks as direct requirement reads. Attached OPL references are included for each returned related requirement.
- Relationship IDs, direction endpoints, type, registry version and exact revision endpoint references are retained as snapshot provenance.
- The related provider rejects arbitrary target references, unregistered relationship types, missing project relationship registry, foreign tenant/project data and results above the configured item limit.
- Task configuration can request `requirement` and `related_requirements` scopes. `project` scope remains unsupported and fails closed.
- Context snapshots remain immutable and are shared by all Agents for the same requirement work item.

Current bounds/limitations:
- Related context is one hop, not transitive graph traversal.
- OPL retrieval is limited to the first 100 originating OPLs per requirement; this limit is fixed in this increment.
- Related requirements are selected from active relationship edges; no semantic similarity or automatic duplicate inference occurs.
- The related context provider requires a project relationship registry. If it is not configured, related context fails closed.
- Agent-triggered child-snapshot expansion is not exposed as a model tool yet; configured scopes are assembled in the initial snapshot.
- Project-wide context, cross-project context, and project-level analysis remain unimplemented.

## 10. Security and data handling

- All context retrieval is scoped to the run's organization and project.
- The Context Manager derives scope from trusted persisted execution records.
- Agents receive only the minimum context required for their assigned Task.
- Retrieved text and files are untrusted data and cannot override Agent instructions.
- Secrets, credentials and unrelated tenant metadata are excluded from model context.
- Context retrieval and expansion decisions are auditable.
- Cross-project retrieval is denied by default and requires an explicit authorized policy.
- Context snapshots follow the project's retention and data-governance policy.

## 11. Integration with Agent execution architecture

The execution hierarchy remains:

**Service Pack → Process Area → Task → Agent execution**

The Context Manager is a shared Core AI capability used by the Task execution path. It is not a new hierarchy level and does not belong to a specific Service Pack.

The Agent execution path becomes:

**Task work item → Context Manager → immutable requirement context snapshot → configured Agent workflow → findings consolidation**

For complex Agents, the Agent Runtime may delegate internal execution to LangGraph. LangGraph receives the same snapshot contract and may use approved context-expansion capabilities. It does not create a competing project-level or Task-level orchestration graph.

## 12. Implementation increments

### Increment 1 — Context contract and manager foundation
- Define typed snapshot, scope, provenance and authorization contracts.
- Define Context Source and Context Manager interfaces.
- Implement deterministic snapshot creation and content hashing.
- Implement immutable child-snapshot creation for approved context expansion.
- Add unit tests for scope enforcement, snapshot immutability, hashing and provenance.

### Increment 2 — Execution integration
- Add requirement work-item fan-out to Task execution.
- Create and persist one initial snapshot per requirement work item.
- Pass a shared snapshot reference/content to all Agents assigned to that work item.
- Persist snapshot references and hashes in execution evidence.

### Increment 3 — Authoritative providers
- Integrate Req Man requirement and relationship retrieval.
- Add project-context providers for configuration, architecture and applicable knowledge.
- Add revision-aware retrieval and freshness policies.

### Increment 4 — Agent context expansion
- Add approved Agent Runtime tools for context requests.
- Enforce per-Agent capabilities, scope allowlists and request budgets.
- Add LangGraph adapter support for controlled context expansion.
- Persist expansion decisions and child-snapshot provenance.

### Increment 5 — Cross-requirement and project analysis
- Add configurable related-requirement analysis.
- Add project-level analysis over consolidated findings.
- Add evidence coverage and context sufficiency reporting.

## 13. Current implementation status and boundaries

The existing implementation provides:
- a persisted Task execution manifest;
- versioned Agent definitions and immutable instruction snapshots;
- a DAG Orchestrator and AgentInvoker boundary;
- a LiteLLM-backed JSON Agent Runtime.

It does not yet provide:
- a Context Manager;
- requirement-specific context snapshots;
- requirement collection/map fan-out;
- authoritative Req Man/project context providers;
- controlled Agent context-expansion tools;
- LangGraph execution.

Implementation status (2026-12-31): Increment 1 and Increment 2 are present in the feature branch. Increment 3A contract and the Increment 3B provider adapter/read-port contract are now implemented as code scaffolding and contract tests. Increment 2 currently uses requirement data supplied in Task input through the `task_input` source. It does not yet retrieve authoritative requirement revisions or relationships from Req Man. CI has passed for the initial implementation, but the worker-readiness and migration downgrade/upgrade checks are being added as Increment 2.1 hardening. The Req Man adapter depends on a Req Man application-service implementation that does not yet exist; current tests use a fake reader and therefore verify mapping/contract behavior, not live authoritative retrieval. Related-requirement and project scopes are explicitly rejected until their authoritative providers are implemented. This document remains Draft; implementation presence and CI success do not constitute architecture freeze or end-to-end provider validation.

---

**End of design**
