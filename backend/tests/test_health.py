from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_liveness():
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_is_explicitly_process_only():
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == "application-process-only"


def test_platform_info():
    response = client.get("/api/v1/platform/info")
    assert response.status_code == 200
    assert response.json()["architecture"] == "modular-monolith"