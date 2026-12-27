"""Celery application for durable background Agent execution."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "reqstudio",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.agents.execution.tasks"],
)
celery_app.conf.update(
    task_default_queue="agent-execution",
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    result_expires=3600,
)
