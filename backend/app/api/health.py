from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["Platform health"])


@router.get("/live", summary="Liveness probe")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/ready", summary="Readiness probe")
def readiness() -> dict[str, str]:
    # Database/cache connectivity checks will be added with the persistence slice.
    return {"status": "ready", "checks": "application-process-only"}