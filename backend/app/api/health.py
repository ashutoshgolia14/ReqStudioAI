from fastapi import APIRouter, HTTPException
from redis import Redis
from sqlalchemy import create_engine, text

from app.core.config import get_settings

router = APIRouter(prefix="/health", tags=["Platform health"])


@router.get("/live", summary="Liveness probe")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


def check_database() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def check_redis() -> None:
    settings = get_settings()
    client = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
    try:
        client.ping()
    finally:
        client.close()


@router.get("/ready", summary="Dependency readiness probe")
def readiness() -> dict[str, object]:
    checks: dict[str, str] = {}
    for name, check in (("database", check_database), ("redis", check_redis)):
        try:
            check()
            checks[name] = "ok"
        except Exception:
            checks[name] = "unavailable"

    if any(result != "ok" for result in checks.values()):
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})

    return {"status": "ready", "checks": checks}
