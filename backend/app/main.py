from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.agent_executions import router as agent_executions_router
from app.api.health import router as health_router
from app.api.organizations import router as organizations_router
from app.api.reqman import router as reqman_router
from app.api.platform import router as platform_router
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="ReqStudio Core Platform API",
    debug=settings.app_debug,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.app_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router, prefix=settings.app_api_prefix)
app.include_router(platform_router, prefix=settings.app_api_prefix)
app.include_router(auth_router, prefix=settings.app_api_prefix)
app.include_router(organizations_router, prefix=settings.app_api_prefix)
app.include_router(agent_executions_router, prefix=settings.app_api_prefix)
app.include_router(reqman_router, prefix=settings.app_api_prefix)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"name": settings.app_name, "docs": f"{settings.app_api_prefix}/docs"}
