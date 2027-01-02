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
def opl_client() -> Generator[TestClient, None, None]:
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


def _setup(opl_client):
    client = opl_client
    org = client.post(
        "/api/v1/organizations", json={"name": "OPL Org", "slug": "opl-org"}
    ).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "OPL Project", "key": "OPL"},
    ).json()
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_subject": "engineer-1", "role": "member"},
    )
    assert client.post(
        f"/api/v1/organizations/{org['id']}/projects/{project['id']}/members",
        json={"user_subject": "engineer-1", "role": "engineer"},
    ).status_code == 201
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"
    policy = {
        "policy_id": "reqman.opl.default",
        "policy_version": "1.0",
        "categories": ["ambiguity", "missing_information"],
        "priorities": ["low", "medium", "high", "critical"],
        "create_roles": ["engineer", "project_manager", "project_owner"],
        "enabled_states": ["Open", "Answered", "Rejected", "Deferred", "Obsolete"],
        "editable_states": ["Open", "Deferred"],
        "transitions": [
            {"from_state": "Open", "to_state": "Answered", "command": "answer",
             "roles": ["engineer", "reviewer", "project_manager", "project_owner"]},
            {"from_state": "Deferred", "to_state": "Answered", "command": "answer",
             "roles": ["engineer", "reviewer", "project_manager", "project_owner"]},
            {"from_state": "Open", "to_state": "Rejected", "command": "reject",
             "roles": ["reviewer", "project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Open", "to_state": "Deferred", "command": "defer",
             "roles": ["engineer", "reviewer", "project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Deferred", "to_state": "Open", "command": "reopen",
             "roles": ["engineer", "reviewer", "project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Answered", "to_state": "Open", "command": "reopen",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Rejected", "to_state": "Open", "command": "reopen",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Open", "to_state": "Obsolete", "command": "obsolete",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
            {"from_state": "Deferred", "to_state": "Obsolete", "command": "obsolete",
             "roles": ["project_manager", "project_owner"], "require_reason": True},
        ],
    }
    configured = client.put(f"{base}/requirements/opl-policy", json=policy)
    assert configured.status_code == 200, configured.text
    requirement = client.post(
        f"{base}/requirements",
        json={
            "primary_identifier": "REQ-OPL-001",
            "requirement_type": "functional",
            "source_type": "customer",
            "engineering_level": "SYS",
            "text": "The system shall detect obstacles.",
            "derived": False,
            "terminal": False,
        },
    )
    assert requirement.status_code == 201, requirement.text
    return base, requirement.json()


def test_opl_api_create_update_answer_and_read_history(opl_client):
    client = opl_client
    base, requirement = _setup(client)
    created = client.post(
        f"{base}/requirements/opls",
        json={
            "origin_requirement_id": requirement["id"],
            "title": "Missing detection range",
            "question": "What is the minimum detection range?",
            "category": "missing_information",
            "priority": "high",
        },
    )
    assert created.status_code == 201, created.text
    opl = created.json()
    assert opl["state"] == "Open"
    assert created.headers["etag"] == '"1"'

    missing_etag = client.patch(
        f"{base}/requirements/opls/{opl['id']}", json={"priority": "critical"}
    )
    assert missing_etag.status_code == 428

    updated = client.patch(
        f"{base}/requirements/opls/{opl['id']}",
        json={"priority": "critical"},
        headers={"If-Match": created.headers["etag"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["priority"] == "critical"
    assert updated.headers["etag"] == '"2"'

    answered = client.post(
        f"{base}/requirements/opls/{opl['id']}/transition/answer",
        json={"rationale": "The range is specified by the system performance requirement."},
        headers={"If-Match": updated.headers["etag"]},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["state"] == "Answered"
    assert answered.headers["etag"] == '"3"'

    listed = client.get(f"{base}/requirements/opls?state=Answered")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    events = client.get(f"{base}/requirements/opls/{opl['id']}/events")
    assert events.status_code == 200
    assert [event["command"] for event in events.json()] == ["create", "answer"]


def test_opl_api_tenant_and_policy_validation(opl_client):
    client = opl_client
    base, requirement = _setup(client)
    bad_category = client.post(
        f"{base}/requirements/opls",
        json={
            "origin_requirement_id": requirement["id"],
            "title": "Invalid category",
            "question": "Question?",
            "category": "not-configured",
            "priority": "high",
        },
    )
    assert bad_category.status_code == 422

    client.current_subject["subject"] = "outsider"
    hidden = client.get(f"{base}/requirements/opls")
    assert hidden.status_code == 404


def test_opl_duplicate_api_requires_nomination_then_explicit_confirmation(opl_client):
    client = opl_client
    base, requirement = _setup(client)

    def create_opl(title):
        response = client.post(
            f"{base}/requirements/opls",
            json={
                "origin_requirement_id": requirement["id"],
                "title": title,
                "question": "What is the minimum obstacle detection range?",
                "category": "missing_information",
                "priority": "high",
            },
        )
        assert response.status_code == 201, response.text
        return response

    canonical_response = create_opl("Define minimum detection range")
    duplicate_response = create_opl("Clarify minimum detection range")
    canonical = canonical_response.json()
    duplicate = duplicate_response.json()

    nomination = client.post(
        f"{base}/requirements/opls/{duplicate['id']}/duplicate-candidates",
        json={
            "canonical_opl_id": canonical["id"],
            "rationale": "Both OPLs appear to ask the same question.",
        },
        headers={"If-Match": duplicate_response.headers["etag"]},
    )
    assert nomination.status_code == 201, nomination.text
    assert nomination.json()["status"] == "Pending"
    assert client.get(f"{base}/requirements/opls/{duplicate['id']}").json()["duplicate_of_id"] is None

    candidates = client.get(
        f"{base}/requirements/opls/{duplicate['id']}/duplicate-candidates"
    )
    assert candidates.status_code == 200
    assert len(candidates.json()) == 1

    confirmed = client.post(
        f"{base}/requirements/opl-duplicate-candidates/{nomination.json()['id']}/confirm",
        json={"rationale": "Human review confirms the two questions are equivalent."},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "Confirmed"

    refreshed = client.get(f"{base}/requirements/opls/{duplicate['id']}")
    assert refreshed.status_code == 200
    assert refreshed.json()["duplicate_of_id"] == canonical["id"]
    links = client.get(f"{base}/requirements/opls/{duplicate['id']}/duplicate-links")
    assert links.status_code == 200
    assert len(links.json()) == 1
    assert links.json()[0]["confirmed_by"] == "owner-1"


def test_opl_duplicate_api_requires_etag_and_rejects_self_duplicate(opl_client):
    client = opl_client
    base, requirement = _setup(client)
    created = client.post(
        f"{base}/requirements/opls",
        json={
            "origin_requirement_id": requirement["id"],
            "title": "Clarify operating range",
            "question": "What is the operating range?",
            "category": "missing_information",
            "priority": "high",
        },
    )
    opl = created.json()
    missing = client.post(
        f"{base}/requirements/opls/{opl['id']}/duplicate-candidates",
        json={"canonical_opl_id": opl["id"], "rationale": "Self link."},
    )
    assert missing.status_code == 428
    self_link = client.post(
        f"{base}/requirements/opls/{opl['id']}/duplicate-candidates",
        json={"canonical_opl_id": opl["id"], "rationale": "Self link."},
        headers={"If-Match": created.headers["etag"]},
    )
    assert self_link.status_code == 422
