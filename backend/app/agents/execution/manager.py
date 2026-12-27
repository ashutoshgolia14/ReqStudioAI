"""Execution lifecycle and persistence manager."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.catalogue.models import AgentDefinition, TaskDefinition, WorkflowDefinition
from app.agents.catalogue.registry import CatalogueRegistry
from app.agents.execution.engine import (
    AgentExecutionContext,
    AgentInvoker,
    DAGOrchestrator,
)
from app.models import AgentExecutionNodeRun, AgentExecutionRun


class ExecutionDefinitionError(ValueError):
    pass


class ExecutionManager:
    def __init__(
        self, registry: CatalogueRegistry | None, orchestrator: DAGOrchestrator
    ):
        self.registry = registry
        self.orchestrator = orchestrator

    def create_run(
        self,
        db: Session,
        *,
        organization_id: UUID,
        project_id: UUID,
        requested_by_subject: str,
        service_pack_id: str,
        service_pack_version: str,
        task_id: str,
        task_version: str,
        input_data: dict[str, Any],
    ) -> AgentExecutionRun:
        if self.registry is None:
            raise RuntimeError("Catalogue registry is required to create an execution run")
        composition = self.registry.resolve_service_pack(service_pack_id, service_pack_version)
        task = next(
            (
                item for item in composition["tasks"]
                if item.id == task_id and item.version == task_version
            ),
            None,
        )
        if not isinstance(task, TaskDefinition):
            raise ExecutionDefinitionError(
                f"Task {task_id}@{task_version} is not included in "
                f"Service Pack {service_pack_id}@{service_pack_version}"
            )
        workflow = self.registry.get("workflow", task.workflow.id, task.workflow.version)
        if not isinstance(workflow, WorkflowDefinition):
            raise ExecutionDefinitionError("Resolved Task workflow has an invalid definition type")

        required_agent_refs = {
            (node.agent_ref.id, node.agent_ref.version)
            for node in workflow.nodes if node.agent_ref is not None
        }
        agents: list[AgentDefinition] = [
            agent for agent in composition["agents"]
            if (agent.id, agent.version) in required_agent_refs
        ]
        definitions = {
            "service_pack": composition["service_pack"].model_dump(mode="json"),
            "process_areas": [item.model_dump(mode="json") for item in composition["process_areas"]],
            "task": task.model_dump(mode="json"),
            "workflow": workflow.model_dump(mode="json"),
            "agents": [item.model_dump(mode="json") for item in agents],
        }
        component_hashes = {
            "service_pack": self.registry.content_hash(
                "service_pack", service_pack_id, service_pack_version
            ),
            "process_areas": {
                item.id: self.registry.content_hash("process_area", item.id, item.version)
                for item in composition["process_areas"]
            },
            "task": self.registry.content_hash("task", task.id, task.version),
            "workflow": self.registry.content_hash("workflow", workflow.id, workflow.version),
            "agents": {
                item.id: self.registry.content_hash("agent", item.id, item.version)
                for item in agents
            },
        }
        instruction_assets = {
            f"{agent.id}@{agent.version}": {
                "path": agent.instructions.asset,
                "content": self.registry.read_agent_instructions(agent.id, agent.version),
            }
            for agent in agents
        }
        manifest = {
            "manifest_schema_version": "1.0",
            "resolved_at": datetime.now(timezone.utc).isoformat(),
            "definitions": definitions,
            "instruction_assets": instruction_assets,
            "component_hashes": component_hashes,
        }
        run = AgentExecutionRun(
            organization_id=organization_id,
            project_id=project_id,
            requested_by_subject=requested_by_subject,
            service_pack_id=service_pack_id,
            service_pack_version=service_pack_version,
            task_id=task_id,
            task_version=task_version,
            workflow_id=workflow.id,
            workflow_version=workflow.version,
            status="queued",
            input_data=input_data,
            resolved_manifest=manifest,
        )
        db.add(run)
        db.flush()
        for node in workflow.nodes:
            db.add(
                AgentExecutionNodeRun(
                    run_id=run.id,
                    node_id=node.id,
                    node_type=node.type,
                    agent_id=node.agent_ref.id if node.agent_ref else None,
                    agent_version=node.agent_ref.version if node.agent_ref else None,
                    status="pending",
                )
            )
        db.commit()
        db.refresh(run)
        return run

    def execute_run(self, db: Session, run_id: UUID, agent_invoker: AgentInvoker) -> None:
        run = db.scalar(
            select(AgentExecutionRun)
            .where(AgentExecutionRun.id == run_id)
            .with_for_update()
        )
        if run is None or run.status != "queued":
            return
        if run.cancel_requested:
            self._finish_cancelled(db, run)
            return

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        definitions = run.resolved_manifest["definitions"]
        workflow = WorkflowDefinition.model_validate(definitions["workflow"])
        agents = {
            (item["id"], item["version"]): AgentDefinition.model_validate(item)
            for item in definitions["agents"]
        }
        context = AgentExecutionContext(
            run_id=run.id,
            organization_id=run.organization_id,
            project_id=run.project_id,
            requested_by_subject=run.requested_by_subject,
            instruction_assets={
                (agent_id, version): asset["content"]
                for key, asset in run.resolved_manifest.get("instruction_assets", {}).items()
                for agent_id, version in [key.rsplit("@", 1)]
            },
        )

        def node_started(node_id: str, node_input: dict[str, Any]) -> None:
            node_run = self._get_node_run(db, run.id, node_id)
            node_run.status = "running"
            node_run.input_data = node_input
            node_run.started_at = datetime.now(timezone.utc)
            db.commit()

        def node_succeeded(node_id: str, result: dict[str, Any]) -> None:
            node_run = self._get_node_run(db, run.id, node_id)
            node_run.status = "succeeded"
            node_run.result_data = result
            node_run.completed_at = datetime.now(timezone.utc)
            db.commit()

        def node_failed(node_id: str, message: str) -> None:
            db.rollback()
            node_run = self._get_node_run(db, run.id, node_id)
            node_run.status = "failed"
            node_run.error_message = message
            node_run.completed_at = datetime.now(timezone.utc)
            db.commit()

        def is_cancelled() -> bool:
            db.expire(run)
            db.refresh(run)
            return run.cancel_requested

        try:
            result = self.orchestrator.execute(
                workflow=workflow,
                agents=agents,
                input_data=run.input_data,
                context=context,
                agent_invoker=agent_invoker,
                is_cancelled=is_cancelled,
                on_node_started=node_started,
                on_node_succeeded=node_succeeded,
                on_node_failed=node_failed,
            )
            db.refresh(run)
            if run.cancel_requested:
                self._finish_cancelled(db, run)
            else:
                run.status = "completed"
                run.result_data = result
                run.completed_at = datetime.now(timezone.utc)
                db.commit()
        except InterruptedError:
            db.refresh(run)
            self._finish_cancelled(db, run)
        except Exception as exc:  # noqa: BLE001 - persist workflow failure evidence
            db.rollback()
            db.refresh(run)
            pending = db.scalars(
                select(AgentExecutionNodeRun).where(
                    AgentExecutionNodeRun.run_id == run.id,
                    AgentExecutionNodeRun.status == "pending",
                )
            ).all()
            running = db.scalars(
                select(AgentExecutionNodeRun).where(
                    AgentExecutionNodeRun.run_id == run.id,
                    AgentExecutionNodeRun.status == "running",
                )
            ).all()
            for node_run in pending:
                node_run.status = "skipped"
                node_run.completed_at = datetime.now(timezone.utc)
            for node_run in running:
                node_run.status = "failed"
                node_run.error_message = f"{type(exc).__name__}: {exc}"[:4000]
                node_run.completed_at = datetime.now(timezone.utc)
            run.status = "failed"
            run.error_message = f"{type(exc).__name__}: {exc}"[:4000]
            run.completed_at = datetime.now(timezone.utc)
            db.commit()

    @staticmethod
    def _get_node_run(db: Session, run_id: UUID, node_id: str) -> AgentExecutionNodeRun:
        node_run = db.scalar(
            select(AgentExecutionNodeRun).where(
                AgentExecutionNodeRun.run_id == run_id,
                AgentExecutionNodeRun.node_id == node_id,
            )
        )
        if node_run is None:
            raise RuntimeError(f"Execution node record is missing: {node_id}")
        return node_run

    @staticmethod
    def _finish_cancelled(db: Session, run: AgentExecutionRun) -> None:
        pending = db.scalars(
            select(AgentExecutionNodeRun).where(
                AgentExecutionNodeRun.run_id == run.id,
                AgentExecutionNodeRun.status == "pending",
            )
        ).all()
        for node_run in pending:
            node_run.status = "cancelled"
            node_run.completed_at = datetime.now(timezone.utc)
        run.status = "cancelled"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()

    @staticmethod
    def request_cancel(db: Session, run: AgentExecutionRun) -> AgentExecutionRun:
        if run.status in {"queued", "running"}:
            run.cancel_requested = True
            if run.status == "queued":
                run.status = "cancelled"
                run.completed_at = datetime.now(timezone.utc)
                pending = db.scalars(
                    select(AgentExecutionNodeRun).where(
                        AgentExecutionNodeRun.run_id == run.id,
                        AgentExecutionNodeRun.status == "pending",
                    )
                ).all()
                for node_run in pending:
                    node_run.status = "cancelled"
                    node_run.completed_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(run)
        return run
