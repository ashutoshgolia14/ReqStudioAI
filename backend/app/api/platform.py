from fastapi import APIRouter
from app.core.config import get_settings

router = APIRouter(prefix="/platform", tags=["Platform"])


@router.get("/info", summary="Platform identity and API version")
def platform_info() -> dict[str, str]:
    settings = get_settings()
    return {
        "name": settings.app_name,
        "environment": settings.app_env,
        "api_version": "v1",
        "architecture": "modular-monolith",
    }