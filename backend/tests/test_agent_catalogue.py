from pathlib import Path

import pytest

from app.agents.catalogue.loader import CatalogueLoadError, load_yaml, resolve_asset_path
from app.agents.catalogue.registry import CatalogueRegistry, CatalogueValidationError


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_registry_loads_and_resolves_reusable_definitions(tmp_path):
    root = tmp_path / "catalogue"
    _write(root / "agents" / "clarity" / "agent.yaml", """schema_version: '1.0'
kind: agent
id: reqstudio.agent.requirements.clarity
name: Clarity Agent
version: 1.0.0
status: published
publisher: reqstudio
capabilities: [clarity]
input_schema_ref: reqstudio.schema.requirement
output_schema_ref: reqstudio.schema.findings
instructions: {asset: instructions.md, version: 1.0.0}
""")
    _write(root / "agents" / "clarity" / "instructions.md", "Assess clarity.")
    _write(root / "workflows" / "quality" / "workflow.yaml", """schema_version: '1.0'
kind: workflow
id: reqstudio.workflow.quality
name: Quality workflow
version: 1.0.0
status: published
publisher: reqstudio
entry_node: check
nodes:
  - id: check
    type: agent
    agent_ref: {id: reqstudio.agent.requirements.clarity, version: 1.0.0}
""")
    _write(root / "tasks" / "quality" / "task.yaml", """schema_version: '1.0'
kind: task
id: reqstudio.task.quality
name: Quality task
version: 1.0.0
status: published
publisher: reqstudio
service: reqman
input_schema_ref: reqstudio.schema.requirement
output_schema_ref: reqstudio.schema.findings
workflow: {id: reqstudio.workflow.quality, version: 1.0.0}
""")
    _write(root / "process-areas" / "quality" / "area.yaml", """schema_version: '1.0'
kind: process_area
id: reqstudio.process_area.quality
name: Quality
version: 1.0.0
status: published
publisher: reqstudio
tasks:
  - {id: reqstudio.task.quality, version: 1.0.0}
""")
    _write(root / "service-packs" / "automotive.yaml", """schema_version: '1.0'
kind: service_pack
id: reqstudio.service_pack.automotive
name: Automotive
version: 1.0.0
status: published
publisher: reqstudio
domain: automotive
process_areas:
  - {id: reqstudio.process_area.quality, version: 1.0.0}
""")

    registry = CatalogueRegistry(root)
    resolved = registry.resolve_service_pack("reqstudio.service_pack.automotive", "1.0.0")

    assert len(resolved["process_areas"]) == 1
    assert len(resolved["tasks"]) == 1
    assert len(resolved["workflows"]) == 1
    assert [agent.id for agent in resolved["agents"]] == ["reqstudio.agent.requirements.clarity"]


def test_registry_rejects_unresolved_reference(tmp_path):
    root = tmp_path / "catalogue"
    _write(root / "service-pack.yaml", """schema_version: '1.0'
kind: service_pack
id: reqstudio.service_pack.invalid
name: Invalid
version: 1.0.0
status: published
publisher: reqstudio
domain: test
process_areas:
  - {id: reqstudio.process_area.missing, version: 1.0.0}
""")

    with pytest.raises(CatalogueValidationError, match="unresolved process_area reference"):
        CatalogueRegistry(root)


def test_yaml_loader_rejects_duplicate_keys(tmp_path):
    path = tmp_path / "duplicate.yaml"
    _write(path, "kind: agent\nkind: task\n")

    with pytest.raises(CatalogueLoadError, match="duplicate key"):
        load_yaml(path)


def test_asset_path_cannot_escape_catalogue_root(tmp_path):
    root = tmp_path / "catalogue"
    root.mkdir()
    definition_file = root / "agent.yaml"
    outside = tmp_path / "outside.md"
    _write(outside, "not allowed")

    with pytest.raises(CatalogueLoadError, match="escapes catalogue root"):
        resolve_asset_path(definition_file, root, "../outside.md")
