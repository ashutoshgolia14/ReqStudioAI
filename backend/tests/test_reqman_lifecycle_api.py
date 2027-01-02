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
def lifecycle_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db():
        session: Session = testing_session()
        try:
            yield session
        finally:
            session.close()

    current = {"subject": "owner-1"}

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


def _setup_project(client):
    org = client.post(
        "/api/v1/organizations", json={"name": "Lifecycle Org", "slug": "lifecycle-org"}
    ).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Lifecycle Project", "key": "LIFE"},
    ).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "engineer-1", "role": "member"},
    )
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "reviewer-1", "role": "member"},
    )
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"
    assert client.post(
        f"{base}/members", json={"user_subject": "engineer-1", "role": "engineer"}
    ).status_code == 201
    assert client.post(
        f"{base}/members", json={"user_subject": "reviewer-1", "role": "reviewer"}
    ).status_code == 201
    policy = {
        "policy_id": "reqman.lifecycle.default",
        "policy_version": "1.0",
        "enabled_states": ["Draft", "InReview", "Accepted", "Rejected", "Obsolete"],
        "transitions": [
            {"from_state": "Draft", "to_state": "InReview", "command": "submit",
             "roles": ["engineer"], "require_assigned_reviewer": True},
            {"from_state": "Rejected", "to_state": "InReview", "command": "resubmit",
             "roles": ["engineer"], "require_assigned_reviewer": True},
            {"from_state": "InReview", "to_state": "Accepted", "command": "accept",
             "roles": ["reviewer", "project_manager", "project_owner"]},
            {"from_state": "InReview", "to_state": "Rejected", "command": "reject",
             "roles": ["reviewer", "project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Draft", "to_state": "Obsolete", "command": "obsolete",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Rejected", "to_state": "Obsolete", "command": "obsolete",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Accepted", "to_state": "Obsolete", "command": "obsolete",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
        ],
        "allow_self_review": False,
        "editable_states": ["Draft", "Rejected"],
        "reviewer_roles": ["reviewer", "project_manager", "project_owner"],
    }
    response = client.put(f"{base}/requirements/lifecycle-policy", json=policy)
    assert response.status_code == 200, response.text
    return org, project, base


def _create_requirement(client, base):
    response = client.post(
        f"{base}/requirements",
        json={
            "primary_identifier": "REQ-LIFE-001",
            "requirement_type": "functional",
            "source_type": "customer",
            "engineering_level": "SYS",
            "text": "The system shall detect obstacles.",
            "derived": False,
            "terminal": False,
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), response.headers["etag"]


def test_lifecycle_api_submit_accept_and_history(lifecycle_client):
    client = lifecycle_client
    _, _, base = _setup_project(client)
    requirement, etag = _create_requirement(client, base)
    requirement_id = requirement["id"]

    missing_etag = client.put(
        f"{base}/requirements/{requirement_id}/reviewer",
        json={"reviewer_subject": "reviewer-1"},
    )
    assert missing_etag.status_code == 428

    assigned = client.put(
        f"{base}/requirements/{requirement_id}/reviewer",
        json={"reviewer_subject": "reviewer-1"},
        headers={"If-Match": etag},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.headers["etag"] == '"2"'

    client.current_subject["subject"] = "engineer-1"
    submitted = client.post(
        f"{base}/requirements/{requirement_id}/submit-review",
        headers={"If-Match": assigned.headers["etag"]},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["lifecycle_state"] == "InReview"
    assert submitted.headers["etag"] == '"3"'
    revision_id = submitted.headers["x-reqman-review-revision"]

    client.current_subject["subject"] = "reviewer-1"
    accepted = client.post(
        f"{base}/requirements/{requirement_id}/review-decision",
        json={"revision_id": revision_id, "decision": "Accepted"},
        headers={"If-Match": submitted.headers["etag"]},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["lifecycle_state"] == "Accepted"
    assert accepted.headers["etag"] == '"4"'

    events = client.get(f"{base}/requirements/{requirement_id}/lifecycle-events")
    decisions = client.get(f"{base}/requirements/{requirement_id}/review-decisions")
    assert events.status_code == 200
    assert [item["command"] for item in events.json()] == ["submit", "accept"]
    assert decisions.status_code == 200
    assert decisions.json()[0]["decision"] == "Accepted"
    assert decisions.json()[0]["revision_id"] == revision_id


def test_lifecycle_api_rejects_ineligible_reviewer_and_role(lifecycle_client):
    client = lifecycle_client
    org, project, base = _setup_project(client)
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "viewer-1", "role": "member"},
    )
    client.post(
        f"{base}/members", json={"user_subject": "viewer-1", "role": "viewer"}
    )
    requirement, etag = _create_requirement(client, base)

    invalid_reviewer = client.put(
        f"{base}/requirements/{requirement['id']}/reviewer",
        json={"reviewer_subject": "viewer-1"},
        headers={"If-Match": etag},
    )
    assert invalid_reviewer.status_code == 422

    client.current_subject["subject"] = "engineer-1"
    forbidden_assignment = client.put(
        f"{base}/requirements/{requirement['id']}/reviewer",
        json={"reviewer_subject": "reviewer-1"},
        headers={"If-Match": etag},
    )
    assert forbidden_assignment.status_code == 403


def test_lifecycle_api_rejects_stale_etag_and_wrong_active_revision(lifecycle_client):
    client = lifecycle_client
    _, _, base = _setup_project(client)
    requirement, etag = _create_requirement(client, base)
    assigned = client.put(
        f"{base}/requirements/{requirement['id']}/reviewer",
        json={"reviewer_subject": "reviewer-1"},
        headers={"If-Match": etag},
    )
    assert assigned.status_code == 200

    client.current_subject["subject"] = "engineer-1"
    stale = client.post(
        f"{base}/requirements/{requirement['id']}/submit-review",
        headers={"If-Match": etag},
    )
    assert stale.status_code == 409

    submitted = client.post(
        f"{base}/requirements/{requirement['id']}/submit-review",
        headers={"If-Match": assigned.headers["etag"]},
    )
    assert submitted.status_code == 200
    client.current_subject["subject"] = "reviewer-1"
    wrong_revision = client.post(
        f"{base}/requirements/{requirement['id']}/review-decision",
        json={"revision_id": "00000000-0000-0000-0000-000000000001", "decision": "Accepted"},
        headers={"If-Match": submitted.headers["etag"]},
    )
    assert wrong_revision.status_code == 422
