from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Organization, Project, ProjectMembership
from app.reqman.service import (
    RequirementNotFoundError, RequirementVersionConflict,
    create_requirement, create_revision, get_requirement, list_revisions,
    update_requirement, list_identifiers, promote_requirement_identifier,
)


@pytest.fixture
def db_scope():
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


def _configure_lifecycle(db, org, project):
    from app.reqman.service import set_lifecycle_policy
    set_lifecycle_policy(
        db, organization_id=org.id, project_id=project.id, actor="manager",
        values={
            "policy_id": "reqman.lifecycle.default", "policy_version": "1.0",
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
            "allow_self_review": False, "editable_states": ["Draft", "Rejected"],
            "reviewer_roles": ["reviewer", "project_manager", "project_owner"],
        },
    )


def _create(db, org, project, identifier="REQ-001"):
    _configure_lifecycle(db, org, project)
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
            "extension_attributes": {"priority": "high"},
        },
    )


def test_create_requirement_assigns_stable_uuid_and_initial_working_version(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)

    assert row.id is not None
    assert row.primary_identifier == "REQ-001"
    assert row.lifecycle_state == "Draft"
    assert row.version == 1
    assert row.created_by == "engineer"


def test_update_requires_matching_version_and_increments_etag(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)

    updated = update_requirement(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="engineer", expected_version=1,
        values={"text": "The system shall detect and classify obstacles."},
    )
    assert updated.version == 2
    assert updated.text == "The system shall detect and classify obstacles."

    with pytest.raises(RequirementVersionConflict):
        update_requirement(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=row.id, actor="other", expected_version=1,
            values={"text": "Stale update."},
        )


def test_revision_is_immutable_snapshot_of_current_working_content(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)
    update_requirement(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="engineer", expected_version=1,
        values={"text": "Updated working requirement."},
    )

    revision = create_revision(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="reviewer", expected_version=2,
        change_summary="Capture reviewed working content",
    )
    assert revision.revision_number == "1.0"
    assert revision.revision_state == "Draft"
    assert revision.content_snapshot["text"] == "Updated working requirement."

    update_requirement(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="engineer", expected_version=3,
        values={"text": "Changed after revision."},
    )
    fetched = list_revisions(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert len(fetched) == 1
    assert fetched[0].content_snapshot["text"] == "Updated working requirement."


def test_revision_creation_checks_expected_version_and_advances_version(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)

    with pytest.raises(RequirementVersionConflict):
        create_revision(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=row.id, actor="reviewer", expected_version=9,
            change_summary="Stale revision request",
        )

    revision = create_revision(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="reviewer", expected_version=1,
        change_summary="First snapshot",
    )
    current = get_requirement(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert revision.revision_number == "1.0"
    assert current.version == 2


def test_requirement_lookup_is_scoped_to_organization_and_project(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)
    with pytest.raises(RequirementNotFoundError):
        get_requirement(
            db, organization_id=uuid4(), project_id=project.id, requirement_id=row.id
        )
    with pytest.raises(RequirementNotFoundError):
        get_requirement(
            db, organization_id=org.id, project_id=uuid4(), requirement_id=row.id
        )



def test_update_rejects_null_non_nullable_and_blank_requirement_text(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project)

    with pytest.raises(ValueError, match="cannot be set to null"):
        update_requirement(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=row.id, actor="engineer", expected_version=1,
            values={"text": None},
        )
    with pytest.raises(ValueError, match="must not be blank"):
        update_requirement(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=row.id, actor="engineer", expected_version=1,
            values={"text": "   "},
        )


def test_create_registers_initial_temporary_identifier(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project, "TMP-REQ-001")
    aliases = list_identifiers(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert len(aliases) == 1
    assert aliases[0].identifier == "TMP-REQ-001"
    assert aliases[0].identifier_type == "temporary"
    assert aliases[0].is_primary is True


def test_promotion_preserves_temporary_alias_and_changes_primary_identifier(db_scope):
    db, org, project = db_scope
    row = _create(db, org, project, "TMP-REQ-001")

    promoted = promote_requirement_identifier(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=row.id, actor="project_manager", expected_version=1,
        permanent_identifier="SYS-REQ-0042",
    )
    aliases = list_identifiers(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    by_value = {alias.identifier: alias for alias in aliases}

    assert promoted.primary_identifier == "SYS-REQ-0042"
    assert promoted.version == 2
    assert by_value["TMP-REQ-001"].is_primary is False
    assert by_value["TMP-REQ-001"].identifier_type == "temporary"
    assert by_value["SYS-REQ-0042"].is_primary is True
    assert by_value["SYS-REQ-0042"].identifier_type == "permanent"


def test_promotion_rejects_stale_version_and_duplicate_project_identifier(db_scope):
    db, org, project = db_scope
    first = _create(db, org, project, "TMP-REQ-001")
    second = _create(db, org, project, "TMP-REQ-002")

    with pytest.raises(RequirementVersionConflict):
        promote_requirement_identifier(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=first.id, actor="manager", expected_version=4,
            permanent_identifier="SYS-REQ-1",
        )
    promote_requirement_identifier(
        db, organization_id=org.id, project_id=project.id,
        requirement_id=first.id, actor="manager", expected_version=1,
        permanent_identifier="SYS-REQ-1",
    )
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        promote_requirement_identifier(
            db, organization_id=org.id, project_id=project.id,
            requirement_id=second.id, actor="manager", expected_version=1,
            permanent_identifier="SYS-REQ-1",
        )
    db.rollback()


def test_configured_identifier_policy_generates_project_scoped_identifier(db_scope):
    from app.reqman.service import set_identifier_policy, allocate_requirement_identifier
    db, org, project = db_scope
    policy = set_identifier_policy(
        db, organization_id=org.id, project_id=project.id, actor="manager",
        values={
            "namespace": "requirement", "prefix": "SYS-REQ", "separator": "-",
            "suffix": "", "start_at": 42, "padding_width": 5,
            "identifier_type": "permanent", "enabled": True,
        },
    )
    assert policy.namespace == "requirement"
    identifier, identifier_type = allocate_requirement_identifier(
        db, organization_id=org.id, project_id=project.id
    )
    assert identifier == "SYS-REQ-00042"
    assert identifier_type == "permanent"
    second, _ = allocate_requirement_identifier(
        db, organization_id=org.id, project_id=project.id
    )
    assert second == "SYS-REQ-00043"


def test_identifier_policy_namespaces_have_independent_sequences(db_scope):
    from app.reqman.service import set_identifier_policy, allocate_requirement_identifier
    db, org, project = db_scope
    for namespace, prefix in (("requirement", "REQ"), ("interface", "IF")):
        set_identifier_policy(
            db, organization_id=org.id, project_id=project.id, actor="manager",
            values={
                "namespace": namespace, "prefix": prefix, "separator": "-",
                "suffix": None, "start_at": 1, "padding_width": 3,
                "identifier_type": "temporary", "enabled": True,
            },
        )
    req, _ = allocate_requirement_identifier(db, organization_id=org.id, project_id=project.id)
    interface, _ = allocate_requirement_identifier(
        db, organization_id=org.id, project_id=project.id, namespace="interface"
    )
    assert req == "REQ-001"
    assert interface == "IF-001"


def test_generated_identifier_can_be_used_for_requirement_creation(db_scope):
    from app.reqman.service import set_identifier_policy
    db, org, project = db_scope
    set_identifier_policy(
        db, organization_id=org.id, project_id=project.id, actor="manager",
        values={
            "namespace": "requirement", "prefix": "TMP", "separator": "-",
            "suffix": None, "start_at": 7, "padding_width": 3,
            "identifier_type": "temporary", "enabled": True,
        },
    )
    row = create_requirement(
        db, organization_id=org.id, project_id=project.id, actor="engineer",
        values={
            "generate_identifier": True, "requirement_type": "functional",
            "source_type": "internal", "engineering_level": "SYS",
            "text": "The system shall monitor its state.",
        },
    )
    assert row.primary_identifier == "TMP-007"
    aliases = list_identifiers(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert aliases[0].identifier_type == "temporary"


def test_generated_identifier_requires_enabled_policy(db_scope):
    db, org, project = db_scope
    with pytest.raises(ValueError, match="No enabled identifier allocation policy"):
        create_requirement(
            db, organization_id=org.id, project_id=project.id, actor="engineer",
            values={
                "generate_identifier": True, "requirement_type": "functional",
                "source_type": "internal", "engineering_level": "SYS",
                "text": "The system shall monitor its state.",
            },
        )


def test_lifecycle_policy_is_project_scoped_and_persisted(db_scope):
    from app.reqman.service import get_lifecycle_policy, set_lifecycle_policy

    db, org, project = db_scope
    values = {
        "policy_id": "reqman.lifecycle.default",
        "policy_version": "1.0",
        "enabled_states": ["Draft", "InReview", "Accepted", "Rejected", "Obsolete"],
        "transitions": [
            {
                "from_state": "Draft", "to_state": "InReview",
                "command": "submit", "roles": ["engineer"],
                "require_assigned_reviewer": True, "require_reason": False,
            },
            {
                "from_state": "InReview", "to_state": "Accepted",
                "command": "accept", "roles": ["reviewer"],
                "require_assigned_reviewer": False, "require_reason": False,
            },
        ],
        "allow_self_review": False,
        "editable_states": ["Draft", "Rejected"],
        "reviewer_roles": ["reviewer", "project_manager", "project_owner"],
    }
    policy = set_lifecycle_policy(
        db, organization_id=org.id, project_id=project.id,
        actor="manager", values=values,
    )
    fetched = get_lifecycle_policy(
        db, organization_id=org.id, project_id=project.id
    )
    assert fetched.id == policy.id
    assert fetched.policy_id == "reqman.lifecycle.default"
    assert fetched.policy_data["allow_self_review"] is False
    assert len(fetched.policy_data["transitions"]) == 2


def test_lifecycle_policy_schema_rejects_duplicate_and_disabled_transitions():
    from pydantic import ValidationError
    from app.reqman.schemas import RequirementLifecyclePolicyUpsert

    base = {
        "transitions": [
            {"from_state": "Draft", "to_state": "InReview",
             "command": "submit", "roles": ["engineer"], "require_assigned_reviewer": True},
        ]
    }
    RequirementLifecyclePolicyUpsert.model_validate(base)
    with pytest.raises(ValidationError):
        RequirementLifecyclePolicyUpsert.model_validate({
            **base,
            "transitions": base["transitions"] * 2,
        })
    with pytest.raises(ValidationError):
        RequirementLifecyclePolicyUpsert.model_validate({
            **base, "enabled_states": ["Draft", "Rejected"],
        })



def test_submit_review_creates_immutable_active_revision_and_event(db_scope):
    from app.reqman.service import assign_requirement_reviewer, submit_requirement_for_review
    db, org, project = db_scope
    reviewer = ProjectMembership(project_id=project.id, user_subject="reviewer-1", role="reviewer")
    db.add(reviewer)
    db.commit()
    row = _create(db, org, project)
    row = assign_requirement_reviewer(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="manager", expected_version=1, reviewer_subject="reviewer-1",
    )
    submitted, revision = submit_requirement_for_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=row.version,
    )
    assert submitted.lifecycle_state == "InReview"
    assert submitted.active_review_revision_id == revision.id
    assert submitted.version == 3
    assert revision.revision_state == "InReview"
    assert revision.content_snapshot["text"] == row.text


def test_review_acceptance_targets_exact_active_revision_and_is_audited(db_scope):
    from app.reqman.service import (
        assign_requirement_reviewer, submit_requirement_for_review,
        decide_requirement_review, list_lifecycle_events, list_review_decisions,
    )
    db, org, project = db_scope
    db.add(ProjectMembership(project_id=project.id, user_subject="reviewer-1", role="reviewer"))
    db.commit()
    row = _create(db, org, project)
    row = assign_requirement_reviewer(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="manager", expected_version=1, reviewer_subject="reviewer-1",
    )
    row, revision = submit_requirement_for_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=row.version,
    )
    version_before_decision = row.version
    accepted = decide_requirement_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="reviewer-1", actor_role="reviewer", expected_version=row.version,
        revision_id=revision.id, decision="Accepted",
    )
    assert accepted.lifecycle_state == "Accepted"
    assert accepted.version == version_before_decision + 1
    assert revision.revision_state == "Accepted"
    assert revision.accepted_by == "reviewer-1"
    assert len(list_review_decisions(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )) == 1
    events = list_lifecycle_events(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert [event.command for event in events] == ["submit", "accept"]


def test_review_rejection_requires_rationale_and_allows_edit_and_resubmit(db_scope):
    from app.reqman.service import (
        assign_requirement_reviewer, submit_requirement_for_review,
        decide_requirement_review, update_requirement,
    )
    db, org, project = db_scope
    db.add(ProjectMembership(project_id=project.id, user_subject="reviewer-1", role="reviewer"))
    db.commit()
    row = _create(db, org, project)
    row = assign_requirement_reviewer(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="manager", expected_version=1, reviewer_subject="reviewer-1",
    )
    row, revision = submit_requirement_for_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=row.version,
    )
    with pytest.raises(ValueError, match="rationale"):
        decide_requirement_review(
            db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
            actor="reviewer-1", actor_role="reviewer", expected_version=row.version,
            revision_id=revision.id, decision="Rejected",
        )
    version_before_rejection = row.version
    row = decide_requirement_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="reviewer-1", actor_role="reviewer", expected_version=version_before_rejection,
        revision_id=revision.id, decision="Rejected", rationale="Insufficient verification criteria",
    )
    assert row.lifecycle_state == "Rejected"
    version_before_update = row.version
    updated = update_requirement(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="engineer", expected_version=version_before_update, values={"text": "Revised requirement."},
    )
    assert updated.version == version_before_update + 1
    assert updated.text == "Revised requirement."


def test_stale_review_decision_and_wrong_revision_are_rejected(db_scope):
    from app.reqman.service import (
        assign_requirement_reviewer, submit_requirement_for_review, decide_requirement_review,
        RequirementVersionConflict,
    )
    db, org, project = db_scope
    db.add(ProjectMembership(project_id=project.id, user_subject="reviewer-1", role="reviewer"))
    db.commit()
    row = _create(db, org, project)
    row = assign_requirement_reviewer(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="manager", expected_version=1, reviewer_subject="reviewer-1",
    )
    row, revision = submit_requirement_for_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="engineer", actor_role="engineer", expected_version=row.version,
    )
    with pytest.raises(ValueError, match="active revision"):
        decide_requirement_review(
            db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
            actor="reviewer-1", actor_role="reviewer", expected_version=row.version,
            revision_id=uuid4(), decision="Accepted",
        )
    decide_requirement_review(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="reviewer-1", actor_role="reviewer", expected_version=row.version,
        revision_id=revision.id, decision="Accepted",
    )
    with pytest.raises(ValueError, match="active revision"):
        decide_requirement_review(
            db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
            actor="reviewer-1", actor_role="reviewer", expected_version=row.version,
            revision_id=revision.id, decision="Accepted",
        )


def test_reviewer_assignment_rejects_non_reviewer_project_member(db_scope):
    from app.reqman.service import assign_requirement_reviewer
    db, org, project = db_scope
    db.add(ProjectMembership(project_id=project.id, user_subject="viewer-1", role="viewer"))
    db.commit()
    row = _create(db, org, project)
    with pytest.raises(ValueError, match="eligible project member"):
        assign_requirement_reviewer(
            db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
            actor="manager", expected_version=row.version, reviewer_subject="viewer-1",
        )


def test_obsolete_command_uses_policy_and_records_reason(db_scope):
    from app.reqman.service import obsolete_requirement, list_lifecycle_events
    db, org, project = db_scope
    row = _create(db, org, project)
    obsolete = obsolete_requirement(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id,
        actor="manager", actor_role="project_manager", expected_version=row.version,
        rationale="Superseded by a consolidated system requirement",
    )
    assert obsolete.lifecycle_state == "Obsolete"
    events = list_lifecycle_events(
        db, organization_id=org.id, project_id=project.id, requirement_id=row.id
    )
    assert len(events) == 1
    assert events[0].rationale.startswith("Superseded")



def test_lifecycle_policy_rejects_semantically_unsafe_transitions():
    from pydantic import ValidationError
    from app.reqman.schemas import RequirementLifecyclePolicyUpsert

    with pytest.raises(ValidationError, match="command semantics"):
        RequirementLifecyclePolicyUpsert.model_validate({
            "transitions": [
                {"from_state": "Accepted", "to_state": "InReview",
                 "command": "resubmit", "roles": ["engineer"],
                 "require_assigned_reviewer": True}
            ]
        })
    with pytest.raises(ValidationError, match="rationale"):
        RequirementLifecyclePolicyUpsert.model_validate({
            "transitions": [
                {"from_state": "Draft", "to_state": "Obsolete",
                 "command": "obsolete", "roles": ["project_manager"]}
            ]
        })
