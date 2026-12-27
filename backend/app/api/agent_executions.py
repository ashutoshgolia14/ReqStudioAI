"""Tenant/project-scoped APIs for starting and observing Agent executions."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.dependencies import get_catalogue_registry
from app.agents.catalogue.registry import CatalogueRegistry
from app.agents.execution.manager import ExecutionDefinitionError, ExecutionManager
from app.agents.execution.engine import DAGOrchestrator
from app.agents.execution.schemas import (
    AgentExecutionCreate,
    AgentExecutionDetailOut,
    AgentExecutionNodeOut,
    AgentExecutionRunOut,
)
from app.agents.execution.tasks import execute_agent_run
from datetime import datetime, timezone
from app.core.authorization import require_project_role
from app.core.config import get_settings
from app.core.security import CurrentUser
from app.db import get_db
from app.models import AgentExecutionNodeRun, AgentExecutionRun

router = APIRouter(
    prefix="/organizations/{organization_id}/projects/{project_id}/agent-executions",
    tags=["Agent executions"],
)
EXECUTION_ROLES = {"project_owner", "project_manager", "engineer"}


def _manager(registry: CatalogueRegistry) -> ExecutionManager:
    return ExecutionManager(
        registry=registry,
        orchestrator=DAGOrchestrator(get_settings().agent_max_parallel_nodes),
    )


def _get_scoped_run(
    db: Session, organization_id: UUID, project_id: UUID, run_id: UUID
) -> AgentExecutionRun:
    run = db.scalar(
        select(AgentExecutionRun).where(
            AgentExecutionRun.id == run_id,
            AgentExecutionRun.organization_id == organization_id,
            AgentExecutionRun.project_id == project_id,
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Agent execution not found")
    return run


@router.post("", response_model=AgentExecutionRunOut, status_code=status.HTTP_202_ACCEPTED)
def create_agent_execution(
    organization_id: UUID,
    project_id: UUID,
    payload: AgentExecutionCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
    registry: CatalogueRegistry = Depends(get_catalogue_registry),
):
    require_project_role(db, user, organization_id, project_id, EXECUTION_ROLES)
    try:
        run = _manager(registry).create_run(
            db,
            organization_id=organization_id,
            project_id=project_id,
            requested_by_subject=user.subject,
            service_pack_id=payload.service_pack_id,
            service_pack_version=payload.service_pack_version,
            task_id=payload.task_id,
            task_version=payload.task_version,
            input_data=payload.input_data,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        execute_agent_run.delay(str(run.id))
    except Exception as exc:  # noqa: BLE001 - preserve a visible dispatch failure
        run.status = "failed"
        run.error_message = f"Celery dispatch failed: {type(exc).__name__}: {exc}"[:4000]
        run.completed_at = datetime.now(timezone.utc)
        pending = db.scalars(
            select(AgentExecutionNodeRun).where(
                AgentExecutionNodeRun.run_id == run.id,
                AgentExecutionNodeRun.status == "pending",
            )
        ).all()
        for node in pending:
            node.status = "skipped"
            node.error_message = "Celery dispatch failed"
            node.completed_at = run.completed_at
        db.commit()
        db.refresh(run)
    return run


@router.get("/{run_id}", response_model=AgentExecutionDetailOut)
def get_agent_execution(
    organization_id: UUID,
    project_id: UUID,
    run_id: UUID,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    run = _get_scoped_run(db, organization_id, project_id, run_id)
    nodes = db.scalars(
        select(AgentExecutionNodeRun)
        .where(AgentExecutionNodeRun.run_id == run.id)
        .order_by(AgentExecutionNodeRun.created_at, AgentExecutionNodeRun.node_id)
    ).all()
    return {**AgentExecutionRunOut.model_validate(run).model_dump(), "nodes": nodes}


@router.post("/{run_id}/cancel", response_model=AgentExecutionRunOut)
def cancel_agent_execution(
    organization_id: UUID,
    project_id: UUID,
    run_id: UUID,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, EXECUTION_ROLES)
    run = _get_scoped_run(db, organization_id, project_id, run_id)
    return ExecutionManager.request_cancel(db, run)
