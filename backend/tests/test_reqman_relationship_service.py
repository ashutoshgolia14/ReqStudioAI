from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Organization, Project
from app.reqman.service import (
    RequirementNotFoundError,
    create_requirement,
    create_requirement_relationship,
    deactivate_requirement_relationship,
    list_requirement_relationships,
    set_relationship_registry,
)


@pytest.fixture
def relationship_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org = Organization(name="Org", slug="org", created_by_subject="owner")
        db.add(org)
        db.flush()
        project = Project(
            organization_id=org.id, name="Project", key="PRJ",
            created_by_subject="owner",
        )
        db.add(project)
        db.commit()
        yield db, org, project
    engine.dispose()


def _requirement(db, org, project, identifier, level="SYS"):
    return create_requirement(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "primary_identifier": identifier,
            "requirement_type": "functional",
            "source_type": "customer",
            "engineering_level": level,
            "text": f"Requirement {identifier}",
            "derived": False,
            "terminal": False,
            "extension_attributes": {},
        },
    )


def _registry(db, org, project):
    return set_relationship_registry(
        db, organization_id=org.id, project_id=project.id, actor="manager",
        values={
            "registry_id": "reqman.relationships",
            "registry_version": "1.0",
            "definitions": [
                {"key": "derives_from", "label": "Derives from", "direction": "directed"},
                {"key": "conflicts_with", "label": "Conflicts with", "direction": "symmetric"},
                {"key": "revision_trace", "label": "Revision trace", "direction": "directed",
                 "require_source_revision": True, "require_target_revision": True},
            ],
        },
    )


def test_relationship_registry_and_directed_edge(relationship_db):
    db, org, project = relationship_db
    registry = _registry(db, org, project)
    source = _requirement(db, org, project, "REQ-001", "SW")
    target = _requirement(db, org, project, "REQ-002", "SYS")

    edge = create_requirement_relationship(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "source_requirement_id": source.id,
            "target_requirement_id": target.id,
            "relationship_type": "derives_from",
            "rationale": "SW requirement derives from SYS requirement.",
        },
    )
    assert edge.registry_version == registry.registry_version
    assert edge.source_requirement_id == source.id
    assert edge.target_requirement_id == target.id
    assert edge.active is True
    assert len(list_requirement_relationships(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=source.id,
    )) == 1


def test_relationship_rejects_missing_registry_self_link_and_unknown_type(relationship_db):
    db, org, project = relationship_db
    source = _requirement(db, org, project, "REQ-001")
    target = _requirement(db, org, project, "REQ-002")
    with pytest.raises(ValueError, match="registry is not configured"):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": source.id, "target_requirement_id": target.id,
                "relationship_type": "derives_from",
            },
        )
    _registry(db, org, project)
    with pytest.raises(ValueError, match="cannot relate to itself"):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": source.id, "target_requirement_id": source.id,
                "relationship_type": "derives_from",
            },
        )
    with pytest.raises(ValueError, match="not registered"):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": source.id, "target_requirement_id": target.id,
                "relationship_type": "not_registered",
            },
        )


def test_symmetric_relationship_is_canonicalized_and_duplicate_rejected(relationship_db):
    db, org, project = relationship_db
    _registry(db, org, project)
    left = _requirement(db, org, project, "REQ-001")
    right = _requirement(db, org, project, "REQ-002")

    first = create_requirement_relationship(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "source_requirement_id": left.id, "target_requirement_id": right.id,
            "relationship_type": "conflicts_with",
        },
    )
    assert str(first.source_requirement_id) < str(first.target_requirement_id)
    with pytest.raises(ValueError, match="same endpoints and type"):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": right.id, "target_requirement_id": left.id,
                "relationship_type": "conflicts_with",
            },
        )


def test_relationship_revision_endpoints_must_match_requirements(relationship_db):
    db, org, project = relationship_db
    _registry(db, org, project)
    source = _requirement(db, org, project, "REQ-001")
    target = _requirement(db, org, project, "REQ-002")
    revision = db.query(__import__("app.models", fromlist=["ReqManRequirementRevision"]).ReqManRequirementRevision).filter_by(
        requirement_id=source.id
    ).first()
    # No revision is created by requirement creation; a required-revision type fails closed.
    with pytest.raises(ValueError, match="requires a source revision"):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": source.id, "target_requirement_id": target.id,
                "relationship_type": "revision_trace",
            },
        )
    assert revision is None


def test_relationship_deactivation_is_auditable_and_rejects_repeat(relationship_db):
    db, org, project = relationship_db
    _registry(db, org, project)
    source = _requirement(db, org, project, "REQ-001")
    target = _requirement(db, org, project, "REQ-002")
    edge = create_requirement_relationship(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "source_requirement_id": source.id, "target_requirement_id": target.id,
            "relationship_type": "derives_from",
        },
    )
    inactive = deactivate_requirement_relationship(
        db, organization_id=org.id, project_id=project.id,
        relationship_id=edge.id, actor="manager", reason="Incorrect direction.",
    )
    assert inactive.active is False
    assert inactive.deactivated_by == "manager"
    assert inactive.deactivation_reason == "Incorrect direction."
    assert list_requirement_relationships(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=source.id,
    ) == []
    with pytest.raises(ValueError, match="already inactive"):
        deactivate_requirement_relationship(
            db, organization_id=org.id, project_id=project.id,
            relationship_id=edge.id, actor="manager", reason="Again.",
        )


def test_relationship_rejects_cross_project_endpoint(relationship_db):
    db, org, project = relationship_db
    _registry(db, org, project)
    other_project = Project(
        organization_id=org.id, name="Other", key="OTH", created_by_subject="owner"
    )
    db.add(other_project)
    db.commit()
    source = _requirement(db, org, project, "REQ-001")
    foreign = _requirement(db, org, other_project, "REQ-X")
    with pytest.raises(RequirementNotFoundError):
        create_requirement_relationship(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "source_requirement_id": source.id, "target_requirement_id": foreign.id,
                "relationship_type": "derives_from",
            },
        )
