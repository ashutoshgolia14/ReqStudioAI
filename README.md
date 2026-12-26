# ReqStudio

AI-enabled Systems Engineering Platform. This repository starts the Core Platform foundation as a configurable, multi-tenant-ready modular monolith.

## Architecture baselines
- [Architecture Plan v0.1](docs/architecture/ReqStudio_Architecture_Plan_v0.1.md)
- [Technical Architecture v1.0](docs/architecture/ReqStudio_Technical_Architecture_v1.0.md)
- [Core Platform Foundation v0.2](docs/implementation/CORE_PLATFORM_FOUNDATION_v0.2.md)
- [Identity, Access and Local Startup v0.1](docs/implementation/IDENTITY_ACCESS_LOCAL_STARTUP_v0.1.md)
- [Core Platform Foundation v0.1 — historical](docs/implementation/CORE_PLATFORM_FOUNDATION_v0.1.md)

## Stack
React + TypeScript + Vite; Python + FastAPI; PostgreSQL; Redis; Keycloak; MinIO; Docker Compose.

## One-click local startup
Prerequisite: Docker Desktop on Windows/macOS or Docker Engine with Docker Compose v2 on Linux.
- **Windows:** double-click start-reqstudio.bat.
- **macOS/Linux:** run ./start-reqstudio.sh.
- **Stop:** double-click stop-reqstudio.bat or run ./stop-reqstudio.sh.

The launcher creates .env from .env.example if missing, builds and starts the complete stack, waits for API, UI and Keycloak, then opens http://localhost:8080.

Useful endpoints: UI http://localhost:8080 · Keycloak admin http://localhost:8081 · API docs http://localhost:8000/docs.

Default local Keycloak credentials are admin / change-me. Change them before use beyond local development.

## Manual startup
```bash
docker compose up --build -d
```
Stop with `docker compose down`; follow logs with `docker compose logs -f`.

## Implementation status
OIDC login and backend access-token validation are implemented. ReqStudio-owned organization/project authorization helpers enforce tenant-scoped group roles. Organization/project entities, membership persistence and administration, invitations, role assignment UI, audit history and migrations remain pending. Health and platform metadata endpoints are public; protected service routes must use authorization dependencies. Frontend visibility is not a security boundary.

Never commit secrets. Review .env and replace development credentials before using the stack beyond an isolated local environment.
