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
def relationship_client() -> Generator[TestClient, None, None]:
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
    with TestClient(app) as client:
        client.current_subject = current
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _setup(client):
    org = client.post(
        "/api/v1/organizations", json={"name": "Trace Org", "slug": "trace-org"}
    ).json()
    project = client.post(
        f"/api/v1/organizations/{org['id']}/projects",
        json={"name": "Trace Project", "key": "TRACE"},
    ).json()
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"
    registry = client.put(
        f"{base}/requirements/relationship-registry",
        json={
            "registry_id": "reqman.relationships",
            "registry_version": "1.0",
            "definitions": [
                {"key": "derives_from", "label": "Derives from", "direction": "directed"},
                {"key": "conflicts_with", "label": "Conflicts with", "direction": "symmetric"},
            ],
        },
    )
    assert registry.status_code == 200, registry.text
    first = client.post(
        f"{base}/requirements",
        json={
            "primary_identifier": "REQ-TRACE-001",
            "requirement_type": "functional",
            "source_type": "customer",
            "engineering_level": "SYS",
            "text": "The system shall detect obstacles.",
            "derived": False,
            "terminal": False,
        },
    )
    second = client.post(
        f"{base}/requirements",
        json={
            "primary_identifier": "REQ-TRACE-002",
            "requirement_type": "functional",
            "source_type": "derived",
            "engineering_level": "SW",
            "text": "The software shall process obstacle detections.",
            "derived": True,
            "terminal": True,
        },
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    return base, first.json(), second.json()


def test_relationship_api_create_list_and_deactivate(relationship_client):
    client = relationship_client
    base, source, target = _setup(client)
    created = client.post(
        f"{base}/requirements/{source['id']}/relationships",
        json={
            "source_requirement_id": source["id"],
            "target_requirement_id": target["id"],
            "relationship_type": "derives_from",
            "rationale": "Derived software requirement.",
        },
    )
    assert created.status_code == 201, created.text
    edge = created.json()
    assert edge["relationship_type"] == "derives_from"

    listed = client.get(f"{base}/requirements/{source['id']}/relationships")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    deactivated = client.post(
        f"{base}/requirements/relationships/{edge['id']}/deactivate",
        json={"reason": "Relationship was entered in the wrong direction."},
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["active"] is False

    active = client.get(f"{base}/requirements/{source['id']}/relationships")
    all_edges = client.get(
        f"{base}/requirements/{source['id']}/relationships?include_inactive=true"
    )
    assert active.json() == []
    assert len(all_edges.json()) == 1


def test_relationship_api_rejects_path_source_mismatch_and_unknown_type(relationship_client):
    client = relationship_client
    base, source, target = _setup(client)
    mismatch = client.post(
        f"{base}/requirements/{source['id']}/relationships",
        json={
            "source_requirement_id": target["id"],
            "target_requirement_id": source["id"],
            "relationship_type": "derives_from",
        },
    )
    assert mismatch.status_code == 422

    unknown = client.post(
        f"{base}/requirements/{source['id']}/relationships",
        json={
            "source_requirement_id": source["id"],
            "target_requirement_id": target["id"],
            "relationship_type": "not_registered",
        },
    )
    assert unknown.status_code == 422


def test_traceability_api_traversal_matrix_orphans_and_impact(relationship_client):
    client = relationship_client
    base, source, target = _setup(client)
    created = client.post(
        f"{base}/requirements/{source['id']}/relationships",
        json={
            "source_requirement_id": source["id"],
            "target_requirement_id": target["id"],
            "relationship_type": "derives_from",
        },
    )
    assert created.status_code == 201, created.text

    traversal = client.get(
        f"{base}/requirements/{source['id']}/traceability"
        "?direction=downstream&max_depth=2&max_nodes=10"
    )
    assert traversal.status_code == 200, traversal.text
    assert traversal.json()["nodes"][0]["requirement_id"] == target["id"]
    assert len(traversal.json()["edges"]) == 1

    matrix = client.post(
        f"{base}/requirements/traceability/matrix",
        json={
            "requirement_ids": [source["id"], target["id"]],
            "relationship_types": ["derives_from"],
        },
    )
    assert matrix.status_code == 200, matrix.text
    assert len(matrix.json()["cells"]) == 1

    orphans = client.post(
        f"{base}/requirements/traceability/orphans",
        json={"direction": "downstream", "relationship_types": ["derives_from"]},
    )
    assert orphans.status_code == 200, orphans.text
    assert orphans.json()["examined_count"] == 2

    impact = client.get(
        f"{base}/requirements/{source['id']}/impact?max_depth=2&max_nodes=10"
    )
    assert impact.status_code == 200, impact.text
    assert impact.json()["impacted_requirements"][0]["requirement_id"] == target["id"]


def test_traceability_api_rejects_unknown_relationship_type(relationship_client):
    client = relationship_client
    base, source, target = _setup(client)
    result = client.get(
        f"{base}/requirements/{source['id']}/traceability"
        "?relationship_types=not_registered"
    )
    assert result.status_code == 422
