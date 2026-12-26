#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Docker is not installed."; exit 1; }
docker compose version >/dev/null || { echo "Docker Compose v2 is unavailable."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Start Docker Engine/Desktop and retry."; exit 1; }
[[ -f .env ]] || cp .env.example .env
echo "Building and starting ReqStudio..."
docker compose up --build -d
echo "Waiting for API, web UI and Keycloak..."
for attempt in $(seq 1 100); do
  api=0; web=0; identity=0
  curl -fsS http://localhost:8000/api/v1/health/ready >/dev/null && api=1 || true
  curl -fsS http://localhost:8080/ >/dev/null && web=1 || true
  curl -fsS http://localhost:8081/realms/reqstudio/.well-known/openid-configuration >/dev/null && identity=1 || true
  if [[ $api == 1 && $web == 1 && $identity == 1 ]]; then
    echo "ReqStudio ready: http://localhost:8080"
    echo "Keycloak admin: http://localhost:8081"
    echo "API docs: http://localhost:8000/docs"
    if command -v xdg-open >/dev/null; then xdg-open http://localhost:8080 >/dev/null 2>&1 || true
    elif command -v open >/dev/null; then open http://localhost:8080 || true; fi
    exit 0
  fi
  sleep 3
done
echo "Startup timed out. Inspect docker compose ps and docker compose logs."
exit 1
