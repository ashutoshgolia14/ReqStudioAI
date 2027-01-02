from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Organization, Project
from app.reqman.service import (
    OPLNotFoundError,
    OPLVersionConflict,
    create_opl,
    create_requirement,
    get_opl,
    list_opl_events,
    list_opls,
    set_opl_policy,
    transition_opl,
    update_opl, nominate_opl_duplicate, decide_opl_duplicate,
    list_opl_duplicate_candidates, list_opl_duplicate_links, OPLDuplicateConflict,
)


@pytest.fixture
def opl_db():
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


def _policy(db, org, project):
    return set_opl_policy(
        db, organization_id=org.id, project_id=project.id, actor="manager",
        values={
            "policy_id": "reqman.opl.default",
            "policy_version": "1.0",
            "categories": ["ambiguity", "missing_information", "interface"],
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
        },
    )


def _requirement(db, org, project, identifier="REQ-001"):
    return create_requirement(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "primary_identifier": identifier,
            "requirement_type": "functional",
            "source_type": "customer",
            "engineering_level": "SYS",
            "text": "The system shall detect obstacles.",
            "derived": False,
            "terminal": False,
            "extension_attributes": {},
        },
    )


def _create_opl(db, org, project, requirement, title="Missing threshold"):
    return create_opl(
        db, organization_id=org.id, project_id=project.id,
        actor="engineer", actor_role="engineer",
        values={
            "origin_requirement_id": requirement.id,
            "title": title,
            "question": "What is the minimum obstacle detection range?",
            "category": "missing_information",
            "priority": "high",
        },
    )


def test_opl_creation_requires_project_policy(opl_db):
    db, org, project = opl_db
    requirement = _requirement(db, org, project)
    with pytest.raises(ValueError, match="OPL policy is not configured"):
        _create_opl(db, org, project, requirement)


def test_opl_creation_is_project_scoped_and_records_event(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    requirement = _requirement(db, org, project)
    row = _create_opl(db, org, project, requirement)

    assert row.state == "Open"
    assert row.version == 1
    assert row.origin_requirement_id == requirement.id
    assert [event.command for event in list_opl_events(
        db, organization_id=org.id, project_id=project.id, opl_id=row.id
    )] == ["create"]
    assert len(list_opls(db, organization_id=org.id, project_id=project.id)) == 1

    with pytest.raises(OPLNotFoundError):
        get_opl(db, organization_id=uuid4(), project_id=project.id, opl_id=row.id)


def test_opl_creation_rejects_cross_project_origin_and_invalid_policy_values(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    other = Project(
        organization_id=org.id, name="Other", key="OTH", created_by_subject="owner"
    )
    db.add(other)
    db.commit()
    foreign_requirement = _requirement(db, org, other, "REQ-OTHER")

    with pytest.raises(Exception, match="Requirement not found"):
        _create_opl(db, org, project, foreign_requirement)

    requirement = _requirement(db, org, project)
    with pytest.raises(ValueError, match="category is not enabled"):
        create_opl(
            db, organization_id=org.id, project_id=project.id,
            actor="engineer", actor_role="engineer",
            values={
                "origin_requirement_id": requirement.id, "title": "Unknown category",
                "question": "Question?", "category": "other", "priority": "high",
            },
        )


def test_opl_update_uses_optimistic_version_and_policy_editable_states(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    requirement = _requirement(db, org, project)
    row = _create_opl(db, org, project, requirement)

    updated = update_opl(
        db, organization_id=org.id, project_id=project.id, opl_id=row.id,
        actor="engineer", expected_version=1, values={"priority": "critical"},
    )
    assert updated.version == 2
    assert updated.priority == "critical"
    with pytest.raises(OPLVersionConflict):
        update_opl(
            db, organization_id=org.id, project_id=project.id, opl_id=row.id,
            actor="engineer", expected_version=1, values={"title": "Stale"},
        )


def test_opl_answer_requires_resolution_and_can_link_same_project_requirement(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    origin = _requirement(db, org, project)
    resolving = _requirement(db, org, project, "REQ-002")
    row = _create_opl(db, org, project, origin)

    with pytest.raises(ValueError, match="non-blank resolution"):
        transition_opl(
            db, organization_id=org.id, project_id=project.id, opl_id=row.id,
            actor="engineer", actor_role="engineer", expected_version=1,
            command="answer", rationale="  ",
        )
    answered = transition_opl(
        db, organization_id=org.id, project_id=project.id, opl_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=1,
        command="answer", rationale="REQ-002 specifies the required detection range.",
        resolving_requirement_id=resolving.id,
    )
    assert answered.state == "Answered"
    assert answered.resolving_requirement_id == resolving.id
    assert answered.resolved_by_subject == "engineer"
    assert answered.version == 2


def test_opl_transition_enforces_role_reason_and_stale_version(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    requirement = _requirement(db, org, project)
    row = _create_opl(db, org, project, requirement)

    with pytest.raises(PermissionError):
        transition_opl(
            db, organization_id=org.id, project_id=project.id, opl_id=row.id,
            actor="engineer", actor_role="engineer", expected_version=1,
            command="reject", rationale="Not relevant",
        )
    with pytest.raises(ValueError, match="rationale is required"):
        transition_opl(
            db, organization_id=org.id, project_id=project.id, opl_id=row.id,
            actor="manager", actor_role="project_manager", expected_version=1,
            command="reject",
        )
    deferred = transition_opl(
        db, organization_id=org.id, project_id=project.id, opl_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=1,
        command="defer", rationale="Awaiting customer response.",
    )
    assert deferred.state == "Deferred"
    with pytest.raises(OPLVersionConflict):
        transition_opl(
            db, organization_id=org.id, project_id=project.id, opl_id=row.id,
            actor="engineer", actor_role="engineer", expected_version=1,
            command="reopen", rationale="Stale reopen",
        )


def test_opl_duplicate_nomination_requires_human_confirmation_and_is_audited(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    requirement = _requirement(db, org, project)
    canonical = _create_opl(db, org, project, requirement, "Define detection range")
    duplicate = _create_opl(db, org, project, requirement, "Clarify detection range")

    nomination = nominate_opl_duplicate(
        db, organization_id=org.id, project_id=project.id,
        candidate_opl_id=duplicate.id, canonical_opl_id=canonical.id,
        actor="engineer", actor_role="engineer",
        expected_candidate_version=duplicate.version,
        rationale="Both questions ask for the same minimum detection range.",
    )
    assert nomination.status == "Pending"
    assert duplicate.duplicate_of_id is None
    assert [event.command for event in list_opl_events(
        db, organization_id=org.id, project_id=project.id, opl_id=duplicate.id
    )] == ["create", "duplicate_nominated"]

    confirmed = decide_opl_duplicate(
        db, organization_id=org.id, project_id=project.id,
        candidate_id=nomination.id, actor="reviewer",
        actor_role="reviewer", decision="confirm",
        rationale="Reviewed both OPLs; they represent the same unresolved question.",
    )
    db.refresh(duplicate)
    assert confirmed.status == "Confirmed"
    assert duplicate.duplicate_of_id == canonical.id
    assert duplicate.version == 2
    links = list_opl_duplicate_links(
        db, organization_id=org.id, project_id=project.id, opl_id=duplicate.id
    )
    assert len(links) == 1
    assert links[0].canonical_opl_id == canonical.id
    assert links[0].duplicate_version_before == 1
    assert links[0].duplicate_version_after == 2
    assert [event.command for event in list_opl_events(
        db, organization_id=org.id, project_id=project.id, opl_id=duplicate.id
    )] == ["create", "duplicate_nominated", "duplicate_confirmed"]
    with pytest.raises(OPLDuplicateConflict, match="already been decided"):
        decide_opl_duplicate(
            db, organization_id=org.id, project_id=project.id,
            candidate_id=nomination.id, actor="reviewer",
            actor_role="reviewer", decision="confirm", rationale="Second decision.",
        )


def test_opl_duplicate_rejection_and_stale_nominations_are_fail_closed(opl_db):
    db, org, project = opl_db
    _policy(db, org, project)
    requirement = _requirement(db, org, project)
    canonical = _create_opl(db, org, project, requirement, "Define range")
    duplicate = _create_opl(db, org, project, requirement, "Clarify range")
    nomination = nominate_opl_duplicate(
        db, organization_id=org.id, project_id=project.id,
        candidate_opl_id=duplicate.id, canonical_opl_id=canonical.id,
        actor="engineer", actor_role="engineer",
        expected_candidate_version=duplicate.version,
        rationale="Potential duplicate.",
    )
    update_opl(
        db, organization_id=org.id, project_id=project.id,
        opl_id=canonical.id, actor="engineer", actor_role="engineer",
        expected_version=canonical.version, values={"priority": "critical"},
    )
    with pytest.raises(OPLDuplicateConflict, match="changed after nomination"):
        decide_opl_duplicate(
            db, organization_id=org.id, project_id=project.id,
            candidate_id=nomination.id, actor="reviewer",
            actor_role="reviewer", decision="confirm", rationale="Confirm duplicate.",
        )
    assert duplicate.duplicate_of_id is None

    second_canonical = _create_opl(db, org, project, requirement, "Define response time")
    second_duplicate = _create_opl(db, org, project, requirement, "Clarify response time")
    fresh = nominate_opl_duplicate(
        db, organization_id=org.id, project_id=project.id,
        candidate_opl_id=second_duplicate.id, canonical_opl_id=second_canonical.id,
        actor="engineer", actor_role="engineer",
        expected_candidate_version=second_duplicate.version,
        rationale="Potential duplicate.",
    )
    rejected = decide_opl_duplicate(
        db, organization_id=org.id, project_id=project.id,
        candidate_id=fresh.id, actor="reviewer", actor_role="reviewer",
        decision="reject", rationale="The two questions have different scope.",
    )
    assert rejected.status == "Rejected"
    assert second_duplicate.duplicate_of_id is None
