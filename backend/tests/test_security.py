from fastapi.testclient import TestClient
from app.core import security
from app.core.security import Principal, has_organization_role, has_project_role
from app.main import app
client = TestClient(app)

def test_auth_me_requires_bearer_token():
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"

def test_auth_me_returns_principal(monkeypatch):
    claims = {"sub": "user-123", "preferred_username": "engineer", "email": "e@example.com",
              "realm_access": {"roles": ["engineer"]},
              "groups": ["/orgs/acme/roles/member", "/orgs/acme/projects/radar/roles/editor"]}
    monkeypatch.setattr(security, "decode_access_token", lambda token: claims)
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 200
    assert response.json()["subject"] == "user-123"
    assert response.json()["roles"] == ["engineer"]

def test_invalid_token_returns_401(monkeypatch):
    def reject(_token):
        raise ValueError("invalid")
    monkeypatch.setattr(security, "decode_access_token", reject)
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer bad"}).status_code == 401

def test_tenant_roles_are_scoped_to_exact_org_and_project():
    user = Principal("u", "eng", None, frozenset(), frozenset({
        "/orgs/acme/roles/member", "/orgs/acme/projects/radar/roles/editor"}))
    assert has_organization_role(user, "acme", {"member"})
    assert not has_organization_role(user, "other", {"member"})
    assert has_project_role(user, "acme", "radar", {"editor"})
    assert not has_project_role(user, "acme", "camera", {"editor"})
    assert not has_project_role(user, "other", "radar", {"editor"})
