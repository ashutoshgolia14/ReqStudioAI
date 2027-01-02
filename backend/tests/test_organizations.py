from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.core.security import Principal, get_current_user
from app.db import Base, get_db
from app.main import app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db():
        session: Session = testing_session()
        try:
            yield session
        finally:
            session.close()

    current = {"subject": "user-owner"}

    def override_user():
        return Principal(current["subject"], current["subject"], None, frozenset(), frozenset())

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    with TestClient(app) as test_client:
        test_client.current_subject = current
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_organization_creates_owner_membership(client):
    response = client.post("/api/v1/organizations", json={"name": "Acme Systems", "slug": "acme-systems"})
    assert response.status_code == 201
    organization = response.json()
    assert organization["slug"] == "acme-systems"

    listed = client.get("/api/v1/organizations")
    assert listed.status_code == 200
    assert listed.json()[0]["role"] == "owner"


def test_organization_isolation_hides_other_tenants(client):
    created = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"})
    organization_id = created.json()["id"]
    client.current_subject["subject"] = "unrelated-user"

    response = client.get(f"/api/v1/organizations/{organization_id}")
    assert response.status_code == 404


def test_org_admin_can_create_project_and_becomes_project_owner(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Radar Gen 6", "key": "radar6", "description": "Radar project"},
    )
    assert project.status_code == 201
    assert project.json()["key"] == "RADAR6"

    members = client.get(f"/api/v1/organizations/{org['id']}/projects/{project.json()['id']}/members")
    assert members.status_code == 200
    assert members.json()[0]["role"] == "project_owner"


def test_org_member_cannot_create_project(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "user-member", "role": "member"},
    )
    client.current_subject["subject"] = "user-member"

    response = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Restricted", "key": "restricted"},
    )
    assert response.status_code == 403


def test_admin_cannot_assign_or_modify_another_admin(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "user-admin", "role": "admin"},
    )
    client.current_subject["subject"] = "user-admin"

    assign = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "user-escalated", "role": "admin"},
    )
    assert assign.status_code == 403

    modify = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "user-owner", "role": "viewer"},
    )
    assert modify.status_code == 403


def test_project_membership_requires_organization_membership(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Radar", "key": "radar"},
    ).json()

    response = client.post(
        f"/api/v1/organizations/{org['id']}/projects/{project['id']}/members",
        json={"user_subject": "outsider", "role": "engineer"},
    )
    assert response.status_code == 422


def test_organization_viewer_cannot_receive_engineering_role(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Radar", "key": "radar"},
    ).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "org-viewer", "role": "viewer"},
    )

    response = client.post(
        f"/api/v1/organizations/{org['id']}/projects/{project['id']}/members",
        json={"user_subject": "org-viewer", "role": "engineer"},
    )
    assert response.status_code == 422


def test_duplicate_project_key_is_scoped_to_organization(client):
    first = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    second = client.post("/api/v1/organizations", json={"name": "Beta", "slug": "beta"}).json()

    assert client.post(
        f"/api/v1/organizations/{first['id']}/projects", json={"name": "Radar", "key": "radar"}
    ).status_code == 201
    assert client.post(
        f"/api/v1/organizations/{second['id']}/projects", json={"name": "Radar", "key": "radar"}
    ).status_code == 201


def test_project_is_not_visible_to_another_org_member_without_project_membership(client):
    org = client.post("/api/v1/organizations", json={"name": "Acme", "slug": "acme"}).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Radar", "key": "radar"},
    ).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "org-member", "role": "member"},
    )
    client.current_subject["subject"] = "org-member"

    response = client.get(f"/api/v1/organizations/{org['id']}/projects/{project['id']}")
    assert response.status_code == 404
