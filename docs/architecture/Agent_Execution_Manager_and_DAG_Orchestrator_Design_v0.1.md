# Agent Execution Manager and DAG Orchestrator Design

**Artifact ID:** RS-AI-03  
**Version:** 0.1  
**Status:** Draft — implementation baseline for review  
**Related:** RS-AI-01, RS-AI-02, ReqStudio Technical Architecture v1.0

## 1. Purpose

Define the generic execution control plane that turns a configuration-resolved Task into a durable, observable workflow run. The implementation follows the selected stack: FastAPI, SQLAlchemy/PostgreSQL, Celery and Redis. AI frameworks and providers remain behind ReqStudio-owned interfaces.

## 2. Scope and boundaries

The Execution Manager owns run creation, authorization context, lifecycle, cancellation requests, dispatch, status and evidence persistence. The DAG Orchestrator owns dependency scheduling, parallel-ready node execution, result routing and workflow completion.

The catalogue remains the source of Task, Workflow and Agent definitions. The execution service receives an immutable resolved manifest and must not perform domain-specific branching.

The Agent Runtime is represented by an interface. An unavailable runtime must fail clearly; the orchestration layer must not fabricate Agent results. Engineering Services remain the only authority for domain artifact mutation.

## 3. Runtime topology

- FastAPI accepts an authorized Task execution request.
- Execution Manager resolves the exact Service Pack and Task through CatalogueRegistry and checks that the Task is included in the selected pack.
- It persists an execution run, immutable definition snapshot, component content hashes and one node-run record per workflow node.
- Celery dispatches the run to the `agent-execution` queue using Redis as broker.
- A worker loads the persisted snapshot, executes the DAG and updates run/node evidence in PostgreSQL.
- API clients poll run and node status. Cancellation is cooperative and checked between scheduling waves and before node invocation.

PostgreSQL is the system of record. Celery result-backend state is not authoritative.

## 4. Persistence model

### AgentExecutionRun

Stores tenant/project scope, requesting user, Service Pack/Task/Workflow identity and versions, lifecycle state, cancellation request, input snapshot, resolved manifest, final result, error and timestamps.

### AgentExecutionNodeRun

Stores one row per workflow node and run: node/type, optional Agent identity/version, state, input/result, error, attempt and timestamps. The unique key (run_id, node_id) prevents duplicate node evidence within one run.

The immutable manifest includes serialized Service Pack, Process Area, Task, Workflow and only the Agents referenced by that Task's Workflow, plus content hashes and a schema version. Agent hashes include both the definition file and its referenced instruction asset; the instruction asset text itself is copied into the manifest. This makes an execution independent of later catalogue reloads or file changes.

## 5. Lifecycle

Run states: queued, running, waiting_for_human, completed, completed_with_findings, failed, cancelled, timed_out.

Node states: pending, running, succeeded, failed, skipped, cancelled.

The initial implementation supports queued → running → completed/failed/cancelled. Waiting-for-human and timed-out are reserved states; human-gate resumption and timeout supervision are subsequent increments. Terminal states are not restarted by duplicate Celery delivery.

## 6. DAG scheduling semantics

The workflow is a directed acyclic graph. Edges define dependencies. On each scheduling wave, all pending nodes whose predecessors have succeeded are eligible and may execute concurrently up to a bounded worker concurrency. A node executes once all incoming dependencies have completed. A merge node receives a stable mapping of predecessor node IDs to their JSON results.

A `parallel` node is a declarative fan-out marker/pass-through; the outgoing branches become independently ready. A `merge` node is the explicit fan-in point. The scheduler does not infer concurrency from Agent names or Service Pack identity.

The initial scheduler rejects conditional edges, arbitrary cycles, and unsupported node types at runtime. Bounded loops, conditional branches, human gates and distributed Celery fan-out require explicit later contracts. Node results must be JSON-serializable.

## 7. Agent Runtime boundary

`AgentInvoker` is a typed interface that receives a versioned Agent definition, validated node input, execution/run identifiers and authorized execution context. It returns JSON-compatible output or raises a typed execution error.

The initial default adapter is deliberately unavailable until Core AI Integration and Agent Runtime are connected. Tests use a fake adapter. The DAG engine must never synthesize a successful Agent response.

## 8. Security and tenant isolation

Execution creation and retrieval are scoped to organization and project authorization. The worker receives only a run identifier and reloads the tenant-scoped persisted run; it does not trust tenant IDs from broker payloads. Agent tools and context retrieval must enforce project scope independently. The worker never receives unrestricted database access on behalf of an Agent.

## 9. Failure and delivery semantics

Celery uses late acknowledgement and a low prefetch multiplier. Duplicate task delivery is safe: only a queued run may transition to running. Node evidence is persisted after each scheduling wave. A failed node marks downstream pending nodes skipped and the run failed. Cancellation is cooperative; an already running Agent call is not forcefully interrupted by the initial implementation.

The API commits the run before dispatch. If broker dispatch fails, the run is marked failed with a dispatch error. A transactional outbox is the preferred future hardening to eliminate the commit/dispatch gap.

## 10. Initial implementation and explicit limitations

Included:
- SQLAlchemy run and node evidence models plus Alembic migration.
- Generic DAG scheduling and parallel-ready execution within a worker.
- Celery worker integration.
- Tenant/project-authorized start, read and cancellation-request APIs.
- Fake-Agent tests for deterministic scheduling and persistence.

Not included:
- Real model/provider calls or LangGraph runtime.
- Input/output schema validation against schema references (the current execution API accepts JSON input and enforces JSON-object node outputs only).
- Project-level Service Pack activation/entitlement checks, pending Core Configuration and Platform Management implementation.
- Human-gate resume, timeout supervisor, retries, distributed per-node Celery tasks.
- Engineering Service result mutation, domain-specific validation or approval.
- Transactional outbox and production-grade worker heartbeat/recovery (a worker crash after the run enters running can require operational recovery).

## 11. Proposed decisions

| ID | Decision | Proposed default |
|---|---|---|
| AEX-D01 | Background execution | Celery with Redis broker |
| AEX-D02 | System of record | PostgreSQL execution and node-run rows |
| AEX-D03 | Workflow semantics | Versioned configuration DAG |
| AEX-D04 | Parallelism | Concurrent nodes in the same ready wave, bounded per worker |
| AEX-D05 | Runtime coupling | AgentInvoker interface; LangGraph remains behind adapter |
| AEX-D06 | Reproducibility | Persist full resolved definition snapshot and content hashes |
| AEX-D07 | Cancellation | Cooperative cancellation between node waves |
| AEX-D08 | Delivery | Idempotent queued-to-running transition; outbox deferred |

These decisions remain draft until formally reviewed and frozen.

---
**End of design**
