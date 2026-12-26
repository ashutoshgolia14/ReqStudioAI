from fastapi.testclient import TestClient

from app.api import health
from app.main import app

client = TestClient(app)


def test_liveness():
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_checks_database_and_redis(monkeypatch):
    monkeypatch.setattr(health, "check_database", lambda: None)
    monkeypatch.setattr(health, "check_redis", lambda: None)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_readiness_fails_when_a_dependency_is_unavailable(monkeypatch):
    monkeypatch.setattr(health, "check_database", lambda: None)

    def unavailable():
        raise ConnectionError("Redis unavailable")

    monkeypatch.setattr(health, "check_redis", unavailable)
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "status": "not_ready",
        "checks": {"database": "ok", "redis": "unavailable"},
    }


def test_platform_info():
    response = client.get("/api/v1/platform/info")
    assert response.status_code == 200
    assert response.json()["architecture"] == "modular-monolith"
