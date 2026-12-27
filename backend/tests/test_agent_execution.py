from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.catalogue.registry import CatalogueRegistry
from app.agents.execution.engine import AgentExecutionContext, DAGOrchestrator
from app.agents.execution.manager import ExecutionManager
from app.db import Base
from app.models import (
    AgentExecutionNodeRun,
    AgentExecutionRun,
    Organization,
    Project,
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _catalogue(root: Path) -> CatalogueRegistry:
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
    _write(root / "agents" / "traceability" / "agent.yaml", """schema_version: '1.0'
kind: agent
id: reqstudio.agent.requirements.traceability
name: Traceability Agent
version: 1.0.0
status: published
publisher: reqstudio
capabilities: [traceability]
input_schema_ref: reqstudio.schema.requirement
output_schema_ref: reqstudio.schema.findings
instructions: {asset: instructions.md, version: 1.0.0}
""")
    _write(root / "agents" / "traceability" / "instructions.md", "Assess traceability.")
    _write(root / "workflows" / "quality" / "workflow.yaml", """schema_version: '1.0'
kind: workflow
id: reqstudio.workflow.quality
name: Quality workflow
version: 1.0.0
status: published
publisher: reqstudio
entry_node: fanout
nodes:
  - {id: fanout, type: parallel}
  - id: clarity
    type: agent
    agent_ref: {id: reqstudio.agent.requirements.clarity, version: 1.0.0}
  - id: traceability
    type: agent
    agent_ref: {id: reqstudio.agent.requirements.traceability, version: 1.0.0}
  - {id: consolidate, type: merge}
edges:
  - {source: fanout, target: clarity}
  - {source: fanout, target: traceability}
  - {source: clarity, target: consolidate}
  - {source: traceability, target: consolidate}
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
    return CatalogueRegistry(root)


class FakeAgentInvoker:
    def __init__(self, fail_agent: str | None = None):
        self.fail_agent = fail_agent
        self.invoked: list[str] = []

    def invoke(self, agent, node_input, context):
        self.invoked.append(agent.id)
        if agent.id == self.fail_agent:
            raise RuntimeError("simulated Agent failure")
        return {
            "agent_id": agent.id,
            "instructions": context.instruction_assets[(agent.id, agent.version)],
            "received_input": node_input["input"],
        }


@pytest.fixture()
def execution_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        org = Organization(
            id=uuid4(), name="Test Org", slug="test-org", created_by_subject="owner"
        )
        db.add(org)
        db.flush()
        project = Project(
            id=uuid4(), organization_id=org.id, name="Test Project",
            key="TEST", created_by_subject="owner"
        )
        db.add(project)
        db.commit()
        yield db, org, project
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_orchestrator_runs_independent_agents_and_merges_results(tmp_path):
    registry = _catalogue(tmp_path / "catalogue")
    composition = registry.resolve_service_pack("reqstudio.service_pack.automotive", "1.0.0")
    workflow = registry.get("workflow", "reqstudio.workflow.quality", "1.0.0")
    agents = {(agent.id, agent.version): agent for agent in composition["agents"]}
    invoker = FakeAgentInvoker()
    succeeded = []
    context = AgentExecutionContext(
        uuid4(),
        uuid4(),
        uuid4(),
        "owner",
        {
            (agent.id, agent.version): registry.read_agent_instructions(agent.id, agent.version)
            for agent in composition["agents"]
        },
    )

    result = DAGOrchestrator(max_parallel_nodes=2).execute(
        workflow=workflow,
        agents=agents,
        input_data={"requirement_id": "REQ-1"},
        context=context,
        agent_invoker=invoker,
        is_cancelled=lambda: False,
        on_node_started=lambda node_id, node_input: None,
        on_node_succeeded=lambda node_id, output: succeeded.append(node_id),
        on_node_failed=lambda node_id, message: pytest.fail(message),
    )

    assert set(invoker.invoked) == {
        "reqstudio.agent.requirements.clarity",
        "reqstudio.agent.requirements.traceability",
    }
    assert set(result["merged"]) == {"clarity", "traceability"}
    assert set(succeeded) == {"fanout", "clarity", "traceability", "consolidate"}


def test_execution_manager_persists_manifest_and_node_evidence(tmp_path, execution_db):
    db, org, project = execution_db
    registry = _catalogue(tmp_path / "catalogue")
    manager = ExecutionManager(registry, DAGOrchestrator(max_parallel_nodes=2))
    run = manager.create_run(
        db,
        organization_id=org.id,
        project_id=project.id,
        requested_by_subject="owner",
        service_pack_id="reqstudio.service_pack.automotive",
        service_pack_version="1.0.0",
        task_id="reqstudio.task.quality",
        task_version="1.0.0",
        input_data={"requirement_id": "REQ-1"},
    )

    assert run.status == "queued"
    assert run.resolved_manifest["definitions"]["workflow"]["id"] == "reqstudio.workflow.quality"
    assert run.resolved_manifest["component_hashes"]["agents"]
    assert run.resolved_manifest["instruction_assets"][
        "reqstudio.agent.requirements.clarity@1.0.0"
    ]["content"] == "Assess clarity."
    assert len(db.scalars(
        select(AgentExecutionNodeRun).where(AgentExecutionNodeRun.run_id == run.id)
    ).all()) == 4

    invoker = FakeAgentInvoker()
    manager.execute_run(db, run.id, invoker)
    db.refresh(run)

    assert run.status == "completed"
    assert run.result_data["merged"]
    assert all(
        result["instructions"] in {"Assess clarity.", "Assess traceability."}
        for result in run.result_data["merged"].values()
    )
    manager.execute_run(db, run.id, invoker)
    db.refresh(run)
    assert run.status == "completed"
    assert len(invoker.invoked) == 2
    node_runs = db.scalars(
        select(AgentExecutionNodeRun).where(AgentExecutionNodeRun.run_id == run.id)
    ).all()
    assert {node.status for node in node_runs} == {"succeeded"}


def test_execution_manager_records_agent_failure_and_skips_downstream(tmp_path, execution_db):
    db, org, project = execution_db
    registry = _catalogue(tmp_path / "catalogue")
    manager = ExecutionManager(registry, DAGOrchestrator(max_parallel_nodes=2))
    run = manager.create_run(
        db,
        organization_id=org.id,
        project_id=project.id,
        requested_by_subject="owner",
        service_pack_id="reqstudio.service_pack.automotive",
        service_pack_version="1.0.0",
        task_id="reqstudio.task.quality",
        task_version="1.0.0",
        input_data={"requirement_id": "REQ-2"},
    )

    manager.execute_run(
        db, run.id, FakeAgentInvoker(fail_agent="reqstudio.agent.requirements.clarity")
    )
    db.refresh(run)

    assert run.status == "failed"
    assert "simulated Agent failure" in run.error_message
    node_runs = {
        node.node_id: node
        for node in db.scalars(
            select(AgentExecutionNodeRun).where(AgentExecutionNodeRun.run_id == run.id)
        ).all()
    }
    assert node_runs["clarity"].status == "failed"
    assert node_runs["consolidate"].status == "skipped"


def test_cancel_queued_execution_prevents_agent_invocation(tmp_path, execution_db):
    db, org, project = execution_db
    registry = _catalogue(tmp_path / "catalogue")
    manager = ExecutionManager(registry, DAGOrchestrator())
    run = manager.create_run(
        db,
        organization_id=org.id,
        project_id=project.id,
        requested_by_subject="owner",
        service_pack_id="reqstudio.service_pack.automotive",
        service_pack_version="1.0.0",
        task_id="reqstudio.task.quality",
        task_version="1.0.0",
        input_data={},
    )
    manager.request_cancel(db, run)
    invoker = FakeAgentInvoker()

    manager.execute_run(db, run.id, invoker)
    db.refresh(run)

    assert run.status == "cancelled"
    assert invoker.invoked == []
