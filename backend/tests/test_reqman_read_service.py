from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    Organization, OrganizationMembership, Project, ProjectMembership,
    ReqManRequirement, ReqManRequirementIdentifier, ReqManRequirementRevision,
    ReqManOPL, ReqManRequirementRelationship, ReqManRelationshipTypeRegistry,
)
from app.agents.context.reqman import (
    RequirementAccessDenied, RequirementNotFound, RequirementRevisionNotFound,
    SqlAlchemyReqManContextReader, ReqManContextSource, ReqManRelatedContextSource,
)
from app.agents.context.models import ExecutionAuthorization, ContextSourceRequest


@pytest.fixture
def reqman_db():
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
        db.flush()
        db.add(OrganizationMembership(
            organization_id=org.id, user_subject="engineer", role="member"
        ))
        db.add(ProjectMembership(
            project_id=project.id, user_subject="engineer", role="engineer"
        ))
        requirement = ReqManRequirement(
            organization_id=org.id, project_id=project.id,
            primary_identifier="REQ-001", requirement_type="functional",
            source_type="customer", engineering_level="SYS",
            lifecycle_state="Draft", terminal=False, injection_level="SW",
            derived=False, text="The system shall detect obstacles.",
            rationale="Safety objective", verification_criteria="Obstacle detected",
            verification_method="test", verification_status="planned",
            quality_review_status="pending", extension_attributes={"priority": "high"},
            version=4, created_by="engineer", updated_by="engineer",
        )
        db.add(requirement)
        db.flush()
        revision = ReqManRequirementRevision(
            requirement_id=requirement.id, revision_number="1.0",
            content_snapshot={
                "requirement_type": "functional", "source_type": "customer",
                "engineering_level": "SYS", "text": "The system shall detect objects.",
                "derived": False, "terminal": False, "injection_level": "SW",
                "lifecycle_state": "Accepted", "rationale": None,
                "verification_criteria": "Object detected", "verification_method": "test",
                "verification_status": "planned", "quality_review_status": "passed",
                "extension_attributes": {},
            },
            revision_state="Accepted", created_by="engineer",
            accepted_by="reviewer", accepted_at=datetime.now(timezone.utc),
        )
        db.add(revision)
        db.commit()
        yield db, org, project, requirement, revision
    engine.dispose()


def _read(db, org, project, requirement_ref="REQ-001", revision_ref=None, subject="engineer"):
    return SqlAlchemyReqManContextReader(db).read_requirement_context(
        organization_id=org.id, project_id=project.id, subject=subject,
        requirement_ref=requirement_ref, revision_ref=revision_ref,
        revision_selection="explicit" if revision_ref else "current_working",
        include_opl_references=True,
    )


def test_current_working_read_returns_live_content_and_etag(reqman_db):
    db, org, project, requirement, _ = reqman_db
    record = _read(db, org, project)

    assert record.requirement_id == requirement.id
    assert record.text == "The system shall detect obstacles."
    assert record.lifecycle_state == "Draft"
    assert record.revision_id is None
    assert record.content_etag == '"4"'


def test_explicit_revision_read_returns_immutable_snapshot(reqman_db):
    db, org, project, requirement, revision = reqman_db
    record = _read(db, org, project, str(requirement.id), str(revision.id))

    assert record.revision_id == revision.id
    assert record.revision_number == "1.0"
    assert record.revision_state == "Accepted"
    assert record.text == "The system shall detect objects."


def test_missing_requirement_and_revision_fail_closed(reqman_db):
    db, org, project, requirement, _ = reqman_db
    with pytest.raises(RequirementNotFound):
        _read(db, org, project, "REQ-MISSING")
    with pytest.raises(RequirementRevisionNotFound):
        _read(db, org, project, str(requirement.id), str(uuid4()))


def test_reader_enforces_project_membership(reqman_db):
    db, org, project, _, _ = reqman_db
    with pytest.raises(RequirementAccessDenied):
        _read(db, org, project, subject="not-a-member")


def test_requirement_lookup_is_project_scoped(reqman_db):
    db, org, project, requirement, _ = reqman_db
    other = Project(organization_id=org.id, name="Other", key="OTH", created_by_subject="owner")
    db.add(other)
    db.flush()
    db.add(ReqManRequirement(
        organization_id=org.id, project_id=other.id, primary_identifier="REQ-001",
        requirement_type="functional", source_type="customer", engineering_level="SYS",
        text="Different project requirement.", created_by="owner", updated_by="owner",
    ))
    db.commit()

    record = _read(db, org, project, "REQ-001")
    assert record.requirement_id == requirement.id
    assert record.project_id == project.id



def test_reader_rejects_requirement_with_mismatched_tenant_and_project(reqman_db):
    db, org, project, _, _ = reqman_db
    other_org = Organization(name="Other Org", slug="other-org", created_by_subject="owner")
    db.add(other_org)
    db.flush()
    malformed = ReqManRequirement(
        organization_id=other_org.id, project_id=project.id,
        primary_identifier="REQ-CROSS-TENANT", requirement_type="functional",
        source_type="customer", engineering_level="SYS",
        text="This row has a tenant/project mismatch.",
        created_by="engineer", updated_by="engineer",
    )
    db.add(malformed)
    db.commit()

    with pytest.raises(RequirementNotFound):
        _read(db, org, project, "REQ-CROSS-TENANT")


def test_reader_rejects_malformed_explicit_revision_snapshot(reqman_db):
    db, org, project, requirement, _ = reqman_db
    malformed = ReqManRequirementRevision(
        requirement_id=requirement.id, revision_number="2.0",
        content_snapshot={"text": "Incomplete revision"},
        revision_state="Accepted", created_by="engineer",
    )
    db.add(malformed)
    db.commit()

    with pytest.raises(Exception, match="revision snapshot is incomplete"):
        _read(db, org, project, str(requirement.id), str(malformed.id))


def test_reader_resolves_temporary_alias_after_permanent_promotion(reqman_db):
    db, org, project, requirement, _ = reqman_db
    db.add_all([
        ReqManRequirementIdentifier(
            organization_id=org.id, project_id=project.id,
            requirement_id=requirement.id, identifier="TMP-REQ-001",
            identifier_type="temporary", is_primary=False, created_by="engineer",
        ),
        ReqManRequirementIdentifier(
            organization_id=org.id, project_id=project.id,
            requirement_id=requirement.id, identifier="SYS-REQ-0042",
            identifier_type="permanent", is_primary=True, created_by="manager",
        ),
    ])
    requirement.primary_identifier = "SYS-REQ-0042"
    db.commit()

    record = _read(db, org, project, "TMP-REQ-001")
    assert record.requirement_id == requirement.id
    assert record.primary_identifier == "SYS-REQ-0042"


def test_requirement_context_includes_originating_opls(reqman_db):
    db, org, project, requirement, _ = reqman_db
    opl = ReqManOPL(
        organization_id=org.id, project_id=project.id,
        origin_requirement_id=requirement.id, title="Define operating range",
        question="What is the supported operating range?",
        category="clarification", priority="high", state="Open",
        created_by="engineer", updated_by="engineer",
    )
    db.add(opl)
    db.commit()

    record = _read(db, org, project)
    assert len(record.related_opl_references) == 1
    assert record.related_opl_references[0]["opl_id"] == str(opl.id)
    assert record.related_opl_references[0]["question"] == "What is the supported operating range?"


def test_related_context_returns_only_authorized_one_hop_requirements_and_opls(reqman_db):
    db, org, project, root, _ = reqman_db
    related = ReqManRequirement(
        organization_id=org.id, project_id=project.id,
        primary_identifier="REQ-002", requirement_type="functional",
        source_type="derived", engineering_level="SW", lifecycle_state="Draft",
        terminal=True, derived=True, text="The software shall classify obstacles.",
        rationale="Derived from SYS requirement.", created_by="engineer",
        updated_by="engineer",
    )
    unrelated = ReqManRequirement(
        organization_id=org.id, project_id=project.id,
        primary_identifier="REQ-003", requirement_type="functional",
        source_type="customer", engineering_level="SYS", lifecycle_state="Draft",
        terminal=True, derived=False, text="Unrelated project requirement.",
        created_by="engineer", updated_by="engineer",
    )
    db.add_all([related, unrelated])
    db.flush()
    registry = ReqManRelationshipTypeRegistry(
        organization_id=org.id, project_id=project.id,
        registry_id="reqman.relationships", registry_version="1.0",
        definitions=[{"key": "derives_from", "label": "Derives from", "direction": "directed"}],
        updated_by="engineer",
    )
    edge = ReqManRequirementRelationship(
        organization_id=org.id, project_id=project.id,
        source_requirement_id=related.id, target_requirement_id=root.id,
        relationship_type="derives_from", registry_version="1.0",
        rationale="SW elaborates SYS.", created_by="engineer", active=True,
    )
    opl = ReqManOPL(
        organization_id=org.id, project_id=project.id,
        origin_requirement_id=related.id, title="Clarify classifier threshold",
        question="What threshold is used?", category="clarification",
        priority="medium", state="Open", created_by="engineer", updated_by="engineer",
    )
    db.add_all([registry, edge, opl])
    db.commit()

    auth = ExecutionAuthorization(
        run_id=uuid4(), organization_id=org.id, project_id=project.id,
        subject="engineer",
        allowed_scopes=frozenset({"related_requirements"}),
        allowed_source_ids=frozenset({"reqman_related"}),
    )
    request = ContextSourceRequest(
        run_id=auth.run_id, organization_id=org.id, project_id=project.id,
        requirement_id=str(root.id), scope="related_requirements", limit=10,
    )
    result = ReqManRelatedContextSource(
        SqlAlchemyReqManContextReader(db)
    ).retrieve(request, auth)

    assert len(result.items) == 1
    item = result.items[0]
    assert item.artifact_id == str(related.id)
    assert item.content["requirement"]["text"] == "The software shall classify obstacles."
    assert item.content["related_opl_references"][0]["opl_id"] == str(opl.id)
    assert result.provenance[0]["relationship_id"] == str(edge.id)
    assert result.provenance[0]["relationship_type"] == "derives_from"


def test_related_context_rejects_unregistered_or_foreign_scope(reqman_db):
    db, org, project, root, _ = reqman_db
    auth = ExecutionAuthorization(
        run_id=uuid4(), organization_id=org.id, project_id=project.id,
        subject="engineer",
        allowed_scopes=frozenset({"related_requirements"}),
        allowed_source_ids=frozenset({"reqman_related"}),
    )
    request = ContextSourceRequest(
        run_id=auth.run_id, organization_id=org.id, project_id=project.id,
        requirement_id=str(root.id), scope="related_requirements", limit=10,
        query={"relationship_types": ["unknown_type"]},
    )
    result = ReqManRelatedContextSource(
        SqlAlchemyReqManContextReader(db)
    )
    with pytest.raises(Exception, match="registry is not configured"):
        result.retrieve(request, auth)
    foreign = auth.model_copy(update={"project_id": uuid4()})
    with pytest.raises(Exception, match="trusted authorization"):
        result.retrieve(request, foreign)
