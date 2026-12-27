"""Typed contracts for configuration-driven engineering catalogue definitions."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DefinitionBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = Field(min_length=1)
    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,199}$")
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(pattern=r"^\\d+\\.\\d+\\.\\d+(?:-[0-9A-Za-z.-]+)?(?:\\+[0-9A-Za-z.-]+)?$")
    status: Literal["draft", "published", "deprecated"]
    publisher: str = Field(min_length=1, max_length=100)
    description: str | None = None


class VersionReference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=3)
    version: str = Field(pattern=r"^\\d+\\.\\d+\\.\\d+(?:-[0-9A-Za-z.-]+)?(?:\\+[0-9A-Za-z.-]+)?$")
    required: bool = True


class ServicePackDefinition(DefinitionBase):
    kind: Literal["service_pack"]
    domain: str = Field(min_length=1)
    standards: list[dict[str, Any]] = Field(default_factory=list)
    process_areas: list[VersionReference] = Field(default_factory=list)
    execution_profile: dict[str, Any] = Field(default_factory=dict)


class ProcessAreaDefinition(DefinitionBase):
    kind: Literal["process_area"]
    objectives: list[str] = Field(default_factory=list)
    tasks: list[VersionReference] = Field(default_factory=list)


class TaskDefinition(DefinitionBase):
    kind: Literal["task"]
    service: str = Field(min_length=1)
    input_schema_ref: str = Field(min_length=3)
    output_schema_ref: str = Field(min_length=3)
    workflow: VersionReference
    acceptance: dict[str, Any] = Field(default_factory=dict)
    execution_policy: dict[str, Any] = Field(default_factory=dict)


class AgentInstructions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    asset: str = Field(min_length=1)
    version: str = Field(min_length=1)


class AgentDefinition(DefinitionBase):
    kind: Literal["agent"]
    capabilities: list[str] = Field(default_factory=list)
    input_schema_ref: str = Field(min_length=3)
    output_schema_ref: str = Field(min_length=3)
    instructions: AgentInstructions
    model_requirements: dict[str, Any] = Field(default_factory=dict)
    tool_policy: dict[str, Any] = Field(default_factory=dict)
    resource_limits: dict[str, Any] = Field(default_factory=dict)


class WorkflowNode(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    type: Literal[
        "agent", "context", "parallel", "merge", "validator",
        "human_gate", "engineering_service", "conditional", "end"
    ]
    agent_ref: VersionReference | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    condition: str | None = None


class WorkflowDefinition(DefinitionBase):
    kind: Literal["workflow"]
    entry_node: str = Field(min_length=1)
    nodes: list[WorkflowNode] = Field(min_length=1)
    edges: list[WorkflowEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_graph(self) -> "WorkflowDefinition":
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("workflow node IDs must be unique")
        node_set = set(node_ids)
        if self.entry_node not in node_set:
            raise ValueError("entry_node must reference an existing node")
        for node in self.nodes:
            if node.type == "agent" and node.agent_ref is None:
                raise ValueError(f"agent node '{node.id}' requires agent_ref")
            if node.type != "agent" and node.agent_ref is not None:
                raise ValueError(f"non-agent node '{node.id}' cannot declare agent_ref")
        adjacency: dict[str, list[str]] = {node_id: [] for node_id in node_ids}
        indegree = {node_id: 0 for node_id in node_ids}
        for edge in self.edges:
            if edge.source not in node_set or edge.target not in node_set:
                raise ValueError("workflow edge references an unknown node")
            adjacency[edge.source].append(edge.target)
            indegree[edge.target] += 1
        reachable = {self.entry_node}
        pending = [self.entry_node]
        while pending:
            current = pending.pop()
            for target in adjacency[current]:
                if target not in reachable:
                    reachable.add(target)
                    pending.append(target)
        if reachable != node_set:
            missing = ", ".join(sorted(node_set - reachable))
            raise ValueError(f"workflow contains unreachable nodes: {missing}")
        queue = [node_id for node_id, degree in indegree.items() if degree == 0]
        visited = 0
        while queue:
            current = queue.pop()
            visited += 1
            for target in adjacency[current]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if visited != len(node_ids):
            raise ValueError("workflow cycles are not supported in catalogue v1")
        return self


Definition = (
    ServicePackDefinition | ProcessAreaDefinition | TaskDefinition |
    AgentDefinition | WorkflowDefinition
)

DEFINITION_MODELS: dict[str, type[DefinitionBase]] = {
    "service_pack": ServicePackDefinition,
    "process_area": ProcessAreaDefinition,
    "task": TaskDefinition,
    "agent": AgentDefinition,
    "workflow": WorkflowDefinition,
}
