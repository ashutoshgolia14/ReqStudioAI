"""Generic in-memory registry for versioned YAML engineering definitions."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.agents.catalogue.loader import CatalogueLoadError, load_yaml, resolve_asset_path
from app.agents.catalogue.models import (
    AgentDefinition,
    DefinitionBase,
    DEFINITION_MODELS,
    ProcessAreaDefinition,
    ServicePackDefinition,
    TaskDefinition,
    VersionReference,
    WorkflowDefinition,
)


class CatalogueValidationError(ValueError):
    pass


@dataclass(frozen=True)
class RegisteredDefinition:
    definition: DefinitionBase
    source_file: Path
    content_hash: str


class CatalogueRegistry:
    """Loads and resolves definitions without embedding domain-specific mappings."""

    def __init__(self, catalogue_root: Path | str):
        self.catalogue_root = Path(catalogue_root).resolve()
        self._definitions: dict[str, dict[tuple[str, str], RegisteredDefinition]] = {}
        self.reload()

    def reload(self) -> None:
        if not self.catalogue_root.is_dir():
            raise CatalogueLoadError(f"catalogue root does not exist: {self.catalogue_root}")
        candidate: dict[str, dict[tuple[str, str], RegisteredDefinition]] = {
            kind: {} for kind in DEFINITION_MODELS
        }
        files = sorted([*self.catalogue_root.rglob("*.yaml"), *self.catalogue_root.rglob("*.yml")])
        for path in files:
            raw = load_yaml(path)
            schema_version = raw.get("schema_version")
            if schema_version != "1.0":
                raise CatalogueValidationError(
                    f"{path}: unsupported schema_version {schema_version!r}; expected '1.0'"
                )
            kind = raw.get("kind")
            if not isinstance(kind, str):
                raise CatalogueValidationError(f"{path}: definition kind must be a string")
            model = DEFINITION_MODELS.get(kind)
            if model is None:
                raise CatalogueValidationError(f"{path}: unsupported or missing definition kind: {kind}")
            try:
                definition = model.model_validate(raw)
            except ValidationError as exc:
                raise CatalogueValidationError(f"{path}: {exc}") from exc
            key = (definition.id, definition.version)
            if key in candidate[kind]:
                other = candidate[kind][key].source_file
                raise CatalogueValidationError(
                    f"duplicate {kind} definition {definition.id}@{definition.version}: {other} and {path}"
                )
            if isinstance(definition, AgentDefinition):
                resolve_asset_path(path, self.catalogue_root, definition.instructions.asset)
            digest_builder = hashlib.sha256(path.read_bytes())
            if isinstance(definition, AgentDefinition):
                asset_path = resolve_asset_path(path, self.catalogue_root, definition.instructions.asset)
                digest_builder.update(definition.instructions.asset.encode("utf-8"))
                digest_builder.update(asset_path.read_bytes())
            digest = digest_builder.hexdigest()
            candidate[kind][key] = RegisteredDefinition(definition, path, digest)
        self._validate_references(candidate)
        # Swap only after every file and reference validates: reload is atomic.
        self._definitions = candidate

    @staticmethod
    def _require_ref(
        definitions: dict[str, dict[tuple[str, str], RegisteredDefinition]],
        kind: str,
        reference: VersionReference,
        source: str,
    ) -> RegisteredDefinition:
        record = definitions[kind].get((reference.id, reference.version))
        if record is None:
            raise CatalogueValidationError(
                f"{source}: unresolved {kind} reference {reference.id}@{reference.version}"
            )
        if record.definition.status != "published":
            raise CatalogueValidationError(
                f"{source}: {kind} reference {reference.id}@{reference.version} "
                f"is {record.definition.status}, expected published"
            )
        return record

    @classmethod
    def _validate_references(
        cls, definitions: dict[str, dict[tuple[str, str], RegisteredDefinition]]
    ) -> None:
        for record in definitions["service_pack"].values():
            pack = record.definition
            assert isinstance(pack, ServicePackDefinition)
            if pack.status == "published":
                for reference in pack.process_areas:
                    cls._require_ref(definitions, "process_area", reference, pack.id)
        for record in definitions["process_area"].values():
            area = record.definition
            assert isinstance(area, ProcessAreaDefinition)
            if area.status == "published":
                for reference in area.tasks:
                    cls._require_ref(definitions, "task", reference, area.id)
        for record in definitions["task"].values():
            task = record.definition
            assert isinstance(task, TaskDefinition)
            if task.status == "published":
                cls._require_ref(definitions, "workflow", task.workflow, task.id)
        for record in definitions["workflow"].values():
            workflow = record.definition
            assert isinstance(workflow, WorkflowDefinition)
            if workflow.status == "published":
                for node in workflow.nodes:
                    if node.agent_ref is not None:
                        cls._require_ref(definitions, "agent", node.agent_ref, workflow.id)

    def get(self, kind: str, definition_id: str, version: str) -> DefinitionBase:
        try:
            return self._definitions[kind][(definition_id, version)].definition
        except KeyError as exc:
            raise KeyError(f"definition not found: {kind} {definition_id}@{version}") from exc

    def list(self, kind: str) -> list[DefinitionBase]:
        if kind not in self._definitions:
            raise KeyError(f"unknown definition kind: {kind}")
        return [record.definition for _, record in sorted(self._definitions[kind].items())]

    def resolve_service_pack(self, definition_id: str, version: str) -> dict[str, Any]:
        pack = self.get("service_pack", definition_id, version)
        assert isinstance(pack, ServicePackDefinition)
        if pack.status != "published":
            raise CatalogueValidationError(
                f"Service Pack {definition_id}@{version} is {pack.status}; only published packs can resolve"
            )
        process_areas: list[ProcessAreaDefinition] = []
        tasks: list[TaskDefinition] = []
        workflows: list[WorkflowDefinition] = []
        agents: list[AgentDefinition] = []
        seen: set[tuple[str, str, str]] = set()
        for area_ref in pack.process_areas:
            area = self.get("process_area", area_ref.id, area_ref.version)
            assert isinstance(area, ProcessAreaDefinition)
            process_areas.append(area)
            for task_ref in area.tasks:
                task = self.get("task", task_ref.id, task_ref.version)
                assert isinstance(task, TaskDefinition)
                tasks.append(task)
                workflow = self.get("workflow", task.workflow.id, task.workflow.version)
                assert isinstance(workflow, WorkflowDefinition)
                workflows.append(workflow)
                for node in workflow.nodes:
                    if node.agent_ref is not None:
                        agent = self.get("agent", node.agent_ref.id, node.agent_ref.version)
                        assert isinstance(agent, AgentDefinition)
                        key = (agent.id, agent.version, "agent")
                        if key not in seen:
                            agents.append(agent)
                            seen.add(key)
        return {
            "service_pack": pack,
            "process_areas": self._unique(process_areas),
            "tasks": self._unique(tasks),
            "workflows": self._unique(workflows),
            "agents": agents,
        }

    @staticmethod
    def _unique(items: list[DefinitionBase]) -> list[DefinitionBase]:
        unique: dict[tuple[str, str], DefinitionBase] = {}
        for item in items:
            unique[(item.id, item.version)] = item
        return list(unique.values())

    def content_hash(self, kind: str, definition_id: str, version: str) -> str:
        return self._definitions[kind][(definition_id, version)].content_hash

    def read_agent_instructions(self, definition_id: str, version: str) -> str:
        record = self._definitions["agent"][(definition_id, version)]
        if not isinstance(record.definition, AgentDefinition):
            raise CatalogueValidationError(
                f"definition is not an Agent: {definition_id}@{version}"
            )
        asset_path = resolve_asset_path(
            record.source_file, self.catalogue_root, record.definition.instructions.asset
        )
        return asset_path.read_text(encoding="utf-8")
