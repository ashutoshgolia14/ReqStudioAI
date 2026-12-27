"""Celery task entry points for Agent execution."""

from uuid import UUID

from app.agents.execution.engine import DAGOrchestrator, UnavailableAgentInvoker
from app.agents.execution.manager import ExecutionManager
from app.agents.execution.celery_app import celery_app
from app.core.config import get_settings
from app.db import SessionLocal


@celery_app.task(name="reqstudio.agents.execute_run")
def execute_agent_run(run_id: str) -> None:
    settings = get_settings()
    # The worker executes only the persisted immutable manifest; it must not
    # reload the mutable catalogue to resolve a run that has already started.
    manager = ExecutionManager(
        registry=None,
        orchestrator=DAGOrchestrator(settings.agent_max_parallel_nodes),
    )
    with SessionLocal() as db:
        manager.execute_run(db, UUID(run_id), UnavailableAgentInvoker())
