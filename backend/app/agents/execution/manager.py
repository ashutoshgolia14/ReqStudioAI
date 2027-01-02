"""Execution lifecycle, requirement work-item fan-out and evidence persistence."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.catalogue.models import AgentDefinition, TaskDefinition, WorkflowDefinition
from app.agents.catalogue.registry import CatalogueRegistry
from app.agents.context.manager import ContextManager
from app.agents.context.reqman import (
    ReqManContextSource, ReqManRelatedContextSource, SqlAlchemyReqManContextReader,
)
from app.agents.context.models import ContextPolicy, ExecutionAuthorization
from app.agents.context.store import SqlAlchemyContextSnapshotStore
from app.agents.execution.engine import AgentExecutionContext, AgentInvoker, DAGOrchestrator
from app.models import AgentExecutionNodeRun, AgentExecutionRun


class ExecutionDefinitionError(ValueError):
    pass


class ExecutionManager:
    def __init__(self, registry: CatalogueRegistry | None, orchestrator: DAGOrchestrator):
        self.registry, self.orchestrator = registry, orchestrator

    def create_run(self, db: Session, *, organization_id: UUID, project_id: UUID,
                   requested_by_subject: str, service_pack_id: str,
                   service_pack_version: str, task_id: str, task_version: str,
                   input_data: dict[str, Any]) -> AgentExecutionRun:
        if self.registry is None:
            raise RuntimeError("Catalogue registry is required to create an execution run")
        composition = self.registry.resolve_service_pack(service_pack_id, service_pack_version)
        task = next((x for x in composition["tasks"] if x.id == task_id and x.version == task_version), None)
        if not isinstance(task, TaskDefinition):
            raise ExecutionDefinitionError(f"Task {task_id}@{task_version} is not included in Service Pack {service_pack_id}@{service_pack_version}")
        workflow = self.registry.get("workflow", task.workflow.id, task.workflow.version)
        if not isinstance(workflow, WorkflowDefinition):
            raise ExecutionDefinitionError("Resolved Task workflow has an invalid definition type")

        work_items = self._resolve_work_items(task, input_data)
        required = {(n.agent_ref.id, n.agent_ref.version) for n in workflow.nodes if n.agent_ref}
        agents = [a for a in composition["agents"] if (a.id, a.version) in required]
        definitions = {
            "service_pack": composition["service_pack"].model_dump(mode="json"),
            "process_areas": [x.model_dump(mode="json") for x in composition["process_areas"]],
            "task": task.model_dump(mode="json"), "workflow": workflow.model_dump(mode="json"),
            "agents": [x.model_dump(mode="json") for x in agents],
        }
        hashes = {
            "service_pack": self.registry.content_hash("service_pack", service_pack_id, service_pack_version),
            "process_areas": {x.id: self.registry.content_hash("process_area", x.id, x.version) for x in composition["process_areas"]},
            "task": self.registry.content_hash("task", task.id, task.version),
            "workflow": self.registry.content_hash("workflow", workflow.id, workflow.version),
            "agents": {x.id: self.registry.content_hash("agent", x.id, x.version) for x in agents},
        }
        assets = {f"{a.id}@{a.version}": {"path": a.instructions.asset, "content": self.registry.read_agent_instructions(a.id, a.version)} for a in agents}
        manifest = {
            "manifest_schema_version": "1.1", "resolved_at": datetime.now(timezone.utc).isoformat(),
            "definitions": definitions, "instruction_assets": assets, "component_hashes": hashes,
            "work_items": [{"work_item_id": wid, "requirement_id": rid, "input": item} for wid, rid, item in work_items],
            "work_item_policy": task.execution_policy.get("work_items", {}),
            "context_policy": task.execution_policy.get("context", {}),
        }
        run = AgentExecutionRun(
            organization_id=organization_id, project_id=project_id,
            requested_by_subject=requested_by_subject, service_pack_id=service_pack_id,
            service_pack_version=service_pack_version, task_id=task_id, task_version=task_version,
            workflow_id=workflow.id, workflow_version=workflow.version, status="queued",
            input_data=input_data, resolved_manifest=manifest,
        )
        db.add(run)
        db.flush()
        for wid, _, _ in work_items:
            for node in workflow.nodes:
                db.add(AgentExecutionNodeRun(
                    run_id=run.id, work_item_id=wid, node_id=node.id, node_type=node.type,
                    agent_id=node.agent_ref.id if node.agent_ref else None,
                    agent_version=node.agent_ref.version if node.agent_ref else None, status="pending",
                ))
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def _resolve_work_items(task: TaskDefinition, input_data: dict[str, Any]):
        cfg = task.execution_policy.get("work_items", {})
        if not isinstance(cfg, dict):
            raise ExecutionDefinitionError("Task execution_policy.work_items must be an object")
        enabled = cfg.get("enabled", False)
        if enabled:
            input_key, id_key = cfg.get("input_key", "requirements"), cfg.get("id_key", "requirement_id")
            items = input_data.get(input_key)
            if not isinstance(items, list) or not items:
                raise ExecutionDefinitionError(f"Task input '{input_key}' must be a non-empty array")
            maximum = cfg.get("max_items", 100)
            if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1 or len(items) > maximum:
                raise ExecutionDefinitionError(f"Task work-item count exceeds configured maximum ({maximum})")
        else:
            items, id_key = [input_data], cfg.get("id_key", "requirement_id")
        result, seen = [], set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ExecutionDefinitionError("Each requirement work item must be a JSON object")
            rid = item.get(id_key)
            if rid is None:
                raise ExecutionDefinitionError(f"Each work item must contain a non-empty '{id_key}'")
            if not isinstance(rid, str) or not rid.strip():
                raise ExecutionDefinitionError(f"Each work item must contain a non-empty '{id_key}'")
            if rid in seen:
                raise ExecutionDefinitionError(f"Duplicate requirement work-item ID: {rid}")
            seen.add(rid)
            parameters = item.get("parameters", {})
            if not isinstance(parameters, dict):
                raise ExecutionDefinitionError("work-item 'parameters' must be a JSON object")
            result.append((rid, rid, {"requirement_id": rid, "parameters": parameters}))
        return result

    def execute_run(self, db: Session, run_id: UUID, agent_invoker: AgentInvoker) -> None:
        run = db.scalar(select(AgentExecutionRun).where(AgentExecutionRun.id == run_id).with_for_update())
        if run is None or run.status != "queued":
            return
        if run.cancel_requested:
            self._finish_cancelled(db, run)
            return
        run.status, run.started_at = "running", datetime.now(timezone.utc)
        db.commit()
        try:
            defs = run.resolved_manifest["definitions"]
            workflow = WorkflowDefinition.model_validate(defs["workflow"])
            agents = {(x["id"], x["version"]): AgentDefinition.model_validate(x) for x in defs["agents"]}
            instruction_assets = {
                (agent_id, version): asset["content"]
                for key, asset in run.resolved_manifest.get("instruction_assets", {}).items()
                for agent_id, version in [key.rsplit("@", 1)]
            }
            outcomes = []
            for work in run.resolved_manifest["work_items"]:
                if self._is_cancelled(db, run):
                    raise InterruptedError("Execution cancellation requested")
                item_id, requirement_id, item_input = work["work_item_id"], work["requirement_id"], work["input"]
                policy_cfg = run.resolved_manifest.get("context_policy", {})
                configured_scopes = policy_cfg.get("scopes", ["requirement"])
                if (not isinstance(configured_scopes, (list, tuple))
                        or not configured_scopes
                        or any(scope not in {"requirement", "related_requirements"}
                               for scope in configured_scopes)):
                    raise ExecutionDefinitionError(
                        "Supported Task context scopes are 'requirement' and "
                        "'related_requirements'; project scope is not implemented"
                    )
                scopes = tuple(dict.fromkeys(configured_scopes))
                auth = ExecutionAuthorization(
                    run_id=run.id, organization_id=run.organization_id, project_id=run.project_id,
                    subject=run.requested_by_subject, allowed_scopes=frozenset(scopes),
                    allowed_source_ids=frozenset({"reqman", "reqman_related"}),
                )
                policy = ContextPolicy(
                    policy_id=policy_cfg.get("policy_id", "reqstudio.context.reqman"),
                    version=policy_cfg.get("version", "1.0.0"),
                    allowed_scopes=frozenset(scopes),
                    allowed_expansion_scopes=frozenset(
                        scope for scope in policy_cfg.get("expansion_scopes", [])
                        if scope in {"related_requirements"}
                    ),
                    max_items=policy_cfg.get("max_items", 100),
                    max_payload_bytes=policy_cfg.get("max_payload_bytes", 256000),
                    max_expansions=policy_cfg.get("max_expansions", 0),
                )
                parameters = item_input.get("parameters", {})
                if not isinstance(parameters, dict):
                    raise ExecutionDefinitionError("work-item 'parameters' must be a JSON object")
                # Req Man is the sole authoritative requirement-content source.
                agent_input = {"requirement_id": requirement_id, "parameters": parameters}
                cm = ContextManager(
                    sources={
                        "reqman": ReqManContextSource(SqlAlchemyReqManContextReader(db)),
                        "reqman_related": ReqManRelatedContextSource(
                            SqlAlchemyReqManContextReader(db)
                        ),
                    },
                    store=SqlAlchemyContextSnapshotStore(db),
                )
                snapshot = cm.create_requirement_snapshot(
                    authorization=auth, requirement_id=requirement_id, policy=policy, scopes=scopes,
                )
                db.commit()
                context = AgentExecutionContext(
                    run_id=run.id, organization_id=run.organization_id, project_id=run.project_id,
                    requested_by_subject=run.requested_by_subject,
                    instruction_assets=instruction_assets, context_snapshot=snapshot,
                )
                def started(node_id, node_input):
                    row = self._get_node_run(db, run.id, item_id, node_id)
                    row.status, row.input_data = "running", node_input
                    row.context_snapshot_id, row.context_content_hash = snapshot.snapshot_id, snapshot.content_hash
                    row.started_at = datetime.now(timezone.utc)
                    db.commit()
                def succeeded(node_id, value):
                    row = self._get_node_run(db, run.id, item_id, node_id)
                    row.status, row.result_data = "succeeded", value
                    row.context_snapshot_id, row.context_content_hash = snapshot.snapshot_id, snapshot.content_hash
                    row.completed_at = datetime.now(timezone.utc)
                    db.commit()
                def failed(node_id, message):
                    db.rollback()
                    row = self._get_node_run(db, run.id, item_id, node_id)
                    row.status, row.error_message = "failed", message
                    row.context_snapshot_id, row.context_content_hash = snapshot.snapshot_id, snapshot.content_hash
                    row.completed_at = datetime.now(timezone.utc)
                    db.commit()
                result = self.orchestrator.execute(
                    workflow=workflow, agents=agents, input_data=agent_input, context=context,
                    agent_invoker=agent_invoker, is_cancelled=lambda: self._is_cancelled(db, run),
                    on_node_started=started, on_node_succeeded=succeeded, on_node_failed=failed,
                )
                outcomes.append({"requirement_id": requirement_id, "context_snapshot_id": str(snapshot.snapshot_id),
                                 "context_content_hash": snapshot.content_hash, "result": result})
            db.refresh(run)
            if run.cancel_requested:
                self._finish_cancelled(db, run)
            else:
                run.status = "completed"
                run.result_data = (outcomes[0]["result"] if len(outcomes) == 1 else {"work_items": outcomes})
                run.completed_at = datetime.now(timezone.utc)
                db.commit()
        except InterruptedError:
            db.refresh(run)
            self._finish_cancelled(db, run)
        except Exception as exc:
            db.rollback()
            db.refresh(run)
            pending = db.scalars(select(AgentExecutionNodeRun).where(
                AgentExecutionNodeRun.run_id == run.id, AgentExecutionNodeRun.status == "pending")).all()
            running = db.scalars(select(AgentExecutionNodeRun).where(
                AgentExecutionNodeRun.run_id == run.id, AgentExecutionNodeRun.status == "running")).all()
            for row in pending:
                row.status, row.completed_at = "skipped", datetime.now(timezone.utc)
            for row in running:
                row.status, row.error_message = "failed", f"{type(exc).__name__}: {exc}"[:4000]
                row.completed_at = datetime.now(timezone.utc)
            run.status, run.error_message = "failed", f"{type(exc).__name__}: {exc}"[:4000]
            run.completed_at = datetime.now(timezone.utc)
            db.commit()

    @staticmethod
    def _is_cancelled(db: Session, run: AgentExecutionRun) -> bool:
        db.refresh(run)
        return run.cancel_requested

    @staticmethod
    def _get_node_run(db: Session, run_id: UUID, work_item_id: str, node_id: str):
        row = db.scalar(select(AgentExecutionNodeRun).where(
            AgentExecutionNodeRun.run_id == run_id,
            AgentExecutionNodeRun.work_item_id == work_item_id,
            AgentExecutionNodeRun.node_id == node_id))
        if row is None:
            raise RuntimeError(f"Execution node record is missing: {work_item_id}/{node_id}")
        return row

    @staticmethod
    def _finish_cancelled(db: Session, run: AgentExecutionRun) -> None:
        pending = db.scalars(select(AgentExecutionNodeRun).where(
            AgentExecutionNodeRun.run_id == run.id, AgentExecutionNodeRun.status == "pending")).all()
        for row in pending:
            row.status, row.completed_at = "cancelled", datetime.now(timezone.utc)
        run.status, run.completed_at = "cancelled", datetime.now(timezone.utc)
        db.commit()

    @staticmethod
    def request_cancel(db: Session, run: AgentExecutionRun) -> AgentExecutionRun:
        if run.status in {"queued", "running"}:
            run.cancel_requested = True
            if run.status == "queued":
                run.status, run.completed_at = "cancelled", datetime.now(timezone.utc)
                pending = db.scalars(select(AgentExecutionNodeRun).where(
                    AgentExecutionNodeRun.run_id == run.id, AgentExecutionNodeRun.status == "pending")).all()
                for row in pending:
                    row.status, row.completed_at = "cancelled", run.completed_at
            db.commit()
            db.refresh(run)
        return run
