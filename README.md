# ReqStudio

AI-enabled Systems Engineering Platform. This repository starts the Core Platform foundation as a configurable, multi-tenant-ready modular monolith.

## Architecture baselines
- [Architecture Plan v0.1](docs/architecture/ReqStudio_Architecture_Plan_v0.1.md)
- [Technical Architecture v1.0](docs/architecture/ReqStudio_Technical_Architecture_v1.0.md)
- [Core Platform Foundation v0.1](docs/implementation/CORE_PLATFORM_FOUNDATION_v0.1.md)

## Initial stack
React + TypeScript + Vite; Python + FastAPI + Pydantic; PostgreSQL; Redis; Keycloak; MinIO; Docker Compose.

## Local development
Prerequisites: Docker with Compose, Node.js 20+, Python 3.11+.

Start infrastructure:
```bash
docker compose up -d postgres redis keycloak minio
```

Start backend:
```bash
cd backend
python -m venv .venv
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Start frontend:
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Backend OpenAPI: `http://localhost:8000/docs`.

Start full stack:
```bash
docker compose up --build
```
Open `http://localhost:8080`.

## Scope and implementation status
This is a foundation slice, not a completed identity, authorization, configuration or engineering-data implementation. Keycloak is provisioned; OIDC integration is a later increment. Backend services must enforce authorization; frontend visibility is not a security boundary. PostgreSQL and Redis runtime checks, migrations, organization/project entities, RBAC and tenant isolation remain subsequent increments.

Never commit secrets. Copy `.env.example` to `.env` and replace development credentials before use.