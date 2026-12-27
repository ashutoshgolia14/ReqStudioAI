"""Generic DAG scheduler for configuration-defined Agent workflows."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol
from uuid import UUID

from app.agents.catalogue.models import AgentDefinition, WorkflowDefinition, WorkflowNode


class AgentRuntimeUnavailable(RuntimeError):
    """Raised until a real Agent Runtime adapter is configured."""


class UnsupportedWorkflowNode(RuntimeError):
    """Raised when a workflow node has no registered execution handler."""


class AgentInvoker(Protocol):
    def invoke(
        self,
        agent: AgentDefinition,
        node_input: dict[str, Any],
        context: "AgentExecutionContext",
    ) -> dict[str, Any]:
        """Invoke an Agent through the provider-independent runtime boundary."""


@dataclass(frozen=True)
class AgentExecutionContext:
    run_id: UUID
    organization_id: UUID
    project_id: UUID
    requested_by_subject: str
    instruction_assets: dict[tuple[str, str], str] = field(default_factory=dict)
    context_snapshot: Any | None = None


NodeStarted = Callable[[str, dict[str, Any]], None]
NodeSucceeded = Callable[[str, dict[str, Any]], None]
NodeFailed = Callable[[str, str], None]
CancellationCheck = Callable[[], bool]


class DAGOrchestrator:
    """Execute ready DAG nodes in bounded parallel waves."""

    def __init__(self, max_parallel_nodes: int = 4):
        if max_parallel_nodes < 1:
            raise ValueError("max_parallel_nodes must be >= 1")
        self.max_parallel_nodes = max_parallel_nodes

    def execute(
        self,
        workflow: WorkflowDefinition,
        agents: dict[tuple[str, str], AgentDefinition],
        input_data: dict[str, Any],
        context: AgentExecutionContext,
        agent_invoker: AgentInvoker,
        is_cancelled: CancellationCheck,
        on_node_started: NodeStarted,
        on_node_succeeded: NodeSucceeded,
        on_node_failed: NodeFailed,
    ) -> dict[str, Any]:
        nodes = {node.id: node for node in workflow.nodes}
        predecessors: dict[str, list[str]] = {node_id: [] for node_id in nodes}
        successors: dict[str, list[str]] = {node_id: [] for node_id in nodes}
        for edge in workflow.edges:
            if edge.condition is not None:
                raise UnsupportedWorkflowNode(
                    "conditional workflow edges are not supported by scheduler v1"
                )
            predecessors[edge.target].append(edge.source)
            successors[edge.source].append(edge.target)

        pending = set(nodes)
        results: dict[str, dict[str, Any]] = {}

        while pending:
            if is_cancelled():
                raise InterruptedError("Execution cancellation requested")

            ready = sorted(
                node_id for node_id in pending
                if all(parent in results for parent in predecessors[node_id])
            )
            if not ready:
                raise RuntimeError("Workflow scheduler made no progress; graph is invalid")

            inputs: dict[str, dict[str, Any]] = {}
            for node_id in ready:
                node_input = {
                    "run_id": str(context.run_id),
                    "input": input_data,
                    "upstream": {parent: results[parent] for parent in predecessors[node_id]},
                    "config": node_config(nodes[node_id]),
                    "context_snapshot": ({
                        "snapshot_id": str(context.context_snapshot.snapshot_id),
                        "requirement_id": context.context_snapshot.requirement_id,
                        "content_hash": context.context_snapshot.content_hash,
                        "schema_version": context.context_snapshot.schema_version,
                        "granted_scopes": list(context.context_snapshot.granted_scopes),
                        "created_at": context.context_snapshot.created_at.isoformat(),
                        "payload": context.context_snapshot.payload,
                        "provenance": context.context_snapshot.provenance,
                    } if context.context_snapshot else None),
                }
                inputs[node_id] = node_input
                on_node_started(node_id, node_input)

            failures: list[tuple[str, Exception]] = []
            with ThreadPoolExecutor(
                max_workers=min(self.max_parallel_nodes, len(ready)),
                thread_name_prefix="reqstudio-agent-node",
            ) as pool:
                futures = {
                    pool.submit(
                        self._execute_node,
                        nodes[node_id],
                        inputs[node_id],
                        results,
                        successors,
                        agents,
                        context,
                        agent_invoker,
                    ): node_id
                    for node_id in ready
                }
                wave_results: dict[str, dict[str, Any]] = {}
                for future in as_completed(futures):
                    node_id = futures[future]
                    try:
                        value = future.result()
                        if not isinstance(value, dict):
                            raise TypeError("workflow node output must be a JSON object")
                        # Normalize and validate before persisting or passing to downstream nodes.
                        value = json.loads(json.dumps(value, allow_nan=False))
                        wave_results[node_id] = value
                        on_node_succeeded(node_id, value)
                    except Exception as exc:  # noqa: BLE001 - node failure is persisted by caller
                        failures.append((node_id, exc))
                        on_node_failed(node_id, f"{type(exc).__name__}: {exc}"[:4000])

            for node_id, value in wave_results.items():
                results[node_id] = value
                pending.remove(node_id)

            if failures:
                node_id, error = failures[0]
                message = f"{type(error).__name__}: {error}"[:4000]
                raise RuntimeError(f"Workflow node '{node_id}' failed: {message}") from error

        terminal_nodes = sorted(node_id for node_id, targets in successors.items() if not targets)
        if len(terminal_nodes) == 1:
            return results[terminal_nodes[0]]
        return {node_id: results[node_id] for node_id in terminal_nodes}

    @staticmethod
    def _execute_node(
        node: WorkflowNode,
        node_input: dict[str, Any],
        prior_results: dict[str, dict[str, Any]],
        successors: dict[str, list[str]],
        agents: dict[tuple[str, str], AgentDefinition],
        context: AgentExecutionContext,
        agent_invoker: AgentInvoker,
    ) -> dict[str, Any]:
        if node.type == "agent":
            assert node.agent_ref is not None
            key = (node.agent_ref.id, node.agent_ref.version)
            agent = agents.get(key)
            if agent is None:
                raise RuntimeError(f"Agent definition not found in execution snapshot: {key}")
            return agent_invoker.invoke(agent, node_input, context)
        if node.type == "parallel":
            return {"fan_out": successors[node.id], "input": node_input["input"]}
        if node.type == "merge":
            return {"merged": node_input["upstream"], "input": node_input["input"]}
        if node.type == "end":
            upstream = node_input["upstream"]
            return next(iter(upstream.values())) if len(upstream) == 1 else {"results": upstream}
        raise UnsupportedWorkflowNode(f"workflow node type '{node.type}' is not implemented")


def node_config(node: WorkflowNode) -> dict[str, Any]:
    return dict(node.config)


class UnavailableAgentInvoker:
    """Safe default: never pretend an Agent ran when no runtime adapter exists."""

    def invoke(
        self,
        agent: AgentDefinition,
        node_input: dict[str, Any],
        context: AgentExecutionContext,
    ) -> dict[str, Any]:
        raise AgentRuntimeUnavailable(
            f"Agent Runtime is not configured; cannot execute {agent.id}@{agent.version}"
        )
