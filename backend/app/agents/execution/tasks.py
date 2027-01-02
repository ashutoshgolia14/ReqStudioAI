"""Celery task entry points for Agent execution."""
from uuid import UUID
from app.agents.execution.engine import DAGOrchestrator
from app.agents.execution.manager import ExecutionManager
from app.agents.execution.celery_app import celery_app
from app.agents.runtime.invoker import LLMJsonAgentInvoker
from app.ai.model_profiles import get_model_profiles
from app.core.config import get_settings
from app.db import SessionLocal
@celery_app.task(name="reqstudio.agents.execute_run")
def execute_agent_run(run_id: str) -> None:
    settings = get_settings()
    # Execute only the persisted immutable manifest; do not reload the mutable catalogue.
    manager = ExecutionManager(registry=None, orchestrator=DAGOrchestrator(settings.agent_max_parallel_nodes))
    profiles = get_model_profiles(settings.ai_model_profiles_path)
    invoker = LLMJsonAgentInvoker(profiles)
    with SessionLocal() as db:
        manager.execute_run(db, UUID(run_id), invoker)
