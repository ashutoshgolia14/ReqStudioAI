"""Transactional Req Man requirement commands and scoped queries."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Project, ProjectMembership, ReqManIdentifierPolicy, ReqManIdentifierSequence,
    ReqManLifecyclePolicy, ReqManRequirement, ReqManRequirementIdentifier,
    ReqManRequirementRevision, ReqManRequirementLifecycleEvent,
    ReqManRequirementReviewDecision, ReqManOPLPolicy, ReqManOPL, ReqManOPLEvent,
    ReqManOPLDuplicateCandidate, ReqManOPLDuplicateLink,
    ReqManRelationshipTypeRegistry, ReqManRequirementRelationship,
)


class RequirementNotFoundError(LookupError):
    pass


class RequirementVersionConflict(RuntimeError):
    pass


class InvalidRevisionHistory(RuntimeError):
    pass


class RequirementIdentifierConflict(RuntimeError):
    pass


MUTABLE_FIELDS = {
    "requirement_type", "source_type", "engineering_level", "text", "derived",
    "terminal", "injection_level", "rationale", "verification_criteria",
    "verification_method", "verification_status", "quality_review_status",
    "extension_attributes",
}


def _scoped_requirement(db, organization_id, project_id, requirement_id):
    row = db.scalar(select(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
    ))
    if row is None:
        raise RequirementNotFoundError("Requirement not found")
    return row


def _snapshot(row):
    return {
        "requirement_type": row.requirement_type, "source_type": row.source_type,
        "engineering_level": row.engineering_level, "text": row.text,
        "derived": row.derived, "terminal": row.terminal,
        "injection_level": row.injection_level, "lifecycle_state": row.lifecycle_state,
        "rationale": row.rationale, "verification_criteria": row.verification_criteria,
        "verification_method": row.verification_method,
        "verification_status": row.verification_status,
        "quality_review_status": row.quality_review_status,
        "extension_attributes": row.extension_attributes or {},
    }


def set_identifier_policy(db: Session, *, organization_id: UUID, project_id: UUID,
                          actor: str, values: dict) -> ReqManIdentifierPolicy:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    namespace = values.get("namespace", "requirement")
    if not namespace or len(namespace) > 80 or not all(c.isalnum() or c in "_-" for c in namespace):
        raise ValueError("Invalid identifier namespace")
    prefix, suffix = values.get("prefix"), values.get("suffix")
    separator = values.get("separator", "-")
    for name, value in (("prefix", prefix), ("suffix", suffix), ("separator", separator)):
        if value is not None and any(ord(c) < 32 for c in value):
            raise ValueError(f"{name} cannot contain control characters")
    if len((prefix or "") + separator + (suffix or "") + ("9" * values.get("padding_width", 4))) > 200:
        raise ValueError("Formatted identifier can exceed 200 characters")
    row = db.scalar(select(ReqManIdentifierPolicy).where(
        ReqManIdentifierPolicy.organization_id == organization_id,
        ReqManIdentifierPolicy.project_id == project_id,
        ReqManIdentifierPolicy.namespace == namespace,
    ).with_for_update())
    if row is None:
        row = ReqManIdentifierPolicy(
            organization_id=organization_id, project_id=project_id,
            namespace=namespace, updated_by=actor,
        )
        db.add(row)
    for field in ("prefix", "separator", "suffix", "start_at", "padding_width", "identifier_type", "enabled"):
        if field in values:
            setattr(row, field, values[field])
    row.updated_by = actor
    db.commit()
    db.refresh(row)
    return row


def get_identifier_policy(db: Session, *, organization_id: UUID, project_id: UUID,
                          namespace: str = "requirement"):
    return db.scalar(select(ReqManIdentifierPolicy).where(
        ReqManIdentifierPolicy.organization_id == organization_id,
        ReqManIdentifierPolicy.project_id == project_id,
        ReqManIdentifierPolicy.namespace == namespace,
    ))


def allocate_requirement_identifier(db: Session, *, organization_id: UUID,
                                    project_id: UUID, namespace: str = "requirement"):
    policy = get_identifier_policy(db, organization_id=organization_id,
                                   project_id=project_id, namespace=namespace)
    if policy is None or not policy.enabled:
        raise ValueError("No enabled identifier allocation policy is configured")
    sequence = db.scalar(select(ReqManIdentifierSequence).where(
        ReqManIdentifierSequence.organization_id == organization_id,
        ReqManIdentifierSequence.project_id == project_id,
        ReqManIdentifierSequence.namespace == namespace,
    ).with_for_update())
    if sequence is None:
        sequence = ReqManIdentifierSequence(
            organization_id=organization_id, project_id=project_id,
            namespace=namespace, next_value=policy.start_at,
        )
        db.add(sequence)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            sequence = db.scalar(select(ReqManIdentifierSequence).where(
                ReqManIdentifierSequence.organization_id == organization_id,
                ReqManIdentifierSequence.project_id == project_id,
                ReqManIdentifierSequence.namespace == namespace,
            ).with_for_update())
            if sequence is None:
                raise
    number = sequence.next_value
    sequence.next_value = number + 1
    db.commit()
    parts = []
    if policy.prefix:
        parts.append(policy.prefix)
    parts.append(str(number).zfill(policy.padding_width))
    if policy.suffix:
        parts.append(policy.suffix)
    identifier = policy.separator.join(parts)
    if len(identifier) > 200:
        raise ValueError("Generated identifier exceeds 200 characters")
    return identifier, policy.identifier_type


def create_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                       actor: str, values: dict) -> ReqManRequirement:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    explicit = values.get("primary_identifier")
    generated = values.get("generate_identifier", False)
    if bool(explicit) == bool(generated):
        raise ValueError("Provide exactly one of primary_identifier or generate_identifier")
    if generated:
        identifier, identifier_type = allocate_requirement_identifier(
            db, organization_id=organization_id, project_id=project_id,
            namespace=values.get("identifier_namespace", "requirement"),
        )
    else:
        identifier = explicit.strip()
        identifier_type = values.get("identifier_type", "temporary")
    requirement_text = values["text"].strip()
    if not identifier or len(identifier) > 200 or not requirement_text:
        raise ValueError("Requirement identifier and text must be non-blank and identifier <= 200 characters")
    row = ReqManRequirement(
        organization_id=organization_id, project_id=project_id,
        primary_identifier=identifier,
        requirement_type=values["requirement_type"], source_type=values["source_type"],
        engineering_level=values["engineering_level"], text=requirement_text,
        derived=values.get("derived", False), terminal=values.get("terminal", False),
        injection_level=values.get("injection_level"), rationale=values.get("rationale"),
        verification_criteria=values.get("verification_criteria"),
        verification_method=values.get("verification_method"),
        verification_status=values.get("verification_status"),
        quality_review_status=values.get("quality_review_status"),
        extension_attributes=values.get("extension_attributes") or {},
        lifecycle_state="Draft", version=1, created_by=actor, updated_by=actor,
    )
    db.add(row)
    db.flush()
    db.add(ReqManRequirementIdentifier(
        organization_id=organization_id, project_id=project_id,
        requirement_id=row.id, identifier=identifier,
        identifier_type=identifier_type, is_primary=True, created_by=actor,
    ))
    db.commit()
    db.refresh(row)
    return row


def get_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                    requirement_id: UUID):
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def update_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                       requirement_id: UUID, actor: str, expected_version: int,
                       values: dict):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.lifecycle_state not in _editable_states(db, organization_id, project_id):
        raise ValueError("Requirement content is not editable in its current lifecycle state")
    changes = {k: v for k, v in values.items() if k in MUTABLE_FIELDS}
    non_nullable = {"requirement_type", "source_type", "engineering_level", "text",
                    "derived", "terminal", "extension_attributes"}
    if any(k in non_nullable and v is None for k, v in changes.items()):
        raise ValueError("Non-nullable requirement fields cannot be set to null")
    if "text" in changes:
        changes["text"] = changes["text"].strip()
        if not changes["text"]:
            raise ValueError("Requirement text must not be blank")
    if not changes:
        raise ValueError("At least one mutable requirement field must be supplied")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
    ).values(**changes, version=expected_version + 1, updated_by=actor,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        exists = db.scalar(select(ReqManRequirement.id).where(
            ReqManRequirement.id == requirement_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id))
        db.rollback()
        if exists is None:
            raise RequirementNotFoundError("Requirement not found")
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    db.commit()
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def create_revision(db: Session, *, organization_id: UUID, project_id: UUID,
                    requirement_id: UUID, actor: str, expected_version: int,
                    change_summary: str):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.lifecycle_state not in _editable_states(db, organization_id, project_id):
        raise ValueError("A revision can only be created from an editable lifecycle state")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
    ).values(version=expected_version + 1, updated_by=actor,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    previous = db.scalar(select(ReqManRequirementRevision.revision_number).where(
        ReqManRequirementRevision.requirement_id == requirement_id
    ).order_by(ReqManRequirementRevision.created_at.desc()).limit(1))
    try:
        next_major = int(previous.split(".", 1)[0]) + 1 if previous else 1
    except (ValueError, AttributeError) as exc:
        db.rollback()
        raise InvalidRevisionHistory("Existing revision numbering is not supported") from exc
    revision = ReqManRequirementRevision(
        requirement_id=requirement_id, revision_number=f"{next_major}.0",
        content_snapshot=_snapshot(row), change_summary=change_summary.strip(),
        revision_state="Draft", created_by=actor,
    )
    db.add(revision)
    db.commit()
    db.refresh(revision)
    return revision


def list_revisions(db: Session, *, organization_id: UUID, project_id: UUID,
                   requirement_id: UUID):
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(select(ReqManRequirementRevision).join(
        ReqManRequirement, ReqManRequirement.id == ReqManRequirementRevision.requirement_id
    ).where(
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.id == requirement_id,
    ).order_by(ReqManRequirementRevision.created_at,
               ReqManRequirementRevision.revision_number)).all()


def list_identifiers(db: Session, *, organization_id: UUID, project_id: UUID,
                     requirement_id: UUID):
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(select(ReqManRequirementIdentifier).where(
        ReqManRequirementIdentifier.organization_id == organization_id,
        ReqManRequirementIdentifier.project_id == project_id,
        ReqManRequirementIdentifier.requirement_id == requirement_id,
    ).order_by(ReqManRequirementIdentifier.created_at,
               ReqManRequirementIdentifier.identifier)).all()


def promote_requirement_identifier(db: Session, *, organization_id: UUID, project_id: UUID,
                                   requirement_id: UUID, actor: str, expected_version: int,
                                   permanent_identifier: str):
    identifier = permanent_identifier.strip()
    if not identifier or len(identifier) > 200:
        raise ValueError("Permanent requirement identifier must be non-blank and <= 200 characters")
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.lifecycle_state not in _editable_states(db, organization_id, project_id):
        raise ValueError("Identifier promotion is only allowed in an editable lifecycle state")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
    ).values(primary_identifier=identifier, version=expected_version + 1,
             updated_by=actor, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    try:
        db.add(ReqManRequirementIdentifier(
            organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, identifier=identifier,
            identifier_type="permanent", is_primary=True, created_by=actor,
        ))
        aliases = db.scalars(select(ReqManRequirementIdentifier).where(
            ReqManRequirementIdentifier.requirement_id == requirement_id,
            ReqManRequirementIdentifier.is_primary.is_(True))).all()
        for alias in aliases:
            alias.is_primary = alias.identifier == identifier
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def get_lifecycle_policy(db: Session, *, organization_id: UUID, project_id: UUID):
    return db.scalar(select(ReqManLifecyclePolicy).where(
        ReqManLifecyclePolicy.organization_id == organization_id,
        ReqManLifecyclePolicy.project_id == project_id,
    ))


def set_lifecycle_policy(db: Session, *, organization_id: UUID, project_id: UUID,
                         actor: str, values: dict) -> ReqManLifecyclePolicy:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    row = db.scalar(select(ReqManLifecyclePolicy).where(
        ReqManLifecyclePolicy.organization_id == organization_id,
        ReqManLifecyclePolicy.project_id == project_id,
    ).with_for_update())
    policy_data = {
        "enabled_states": values["enabled_states"],
        "transitions": values["transitions"],
        "allow_self_review": values["allow_self_review"],
        "editable_states": values["editable_states"],
        "reviewer_roles": values["reviewer_roles"],
    }
    if row is None:
        row = ReqManLifecyclePolicy(
            organization_id=organization_id, project_id=project_id,
            policy_id=values["policy_id"], policy_version=values["policy_version"],
            policy_data=policy_data, updated_by=actor,
        )
        db.add(row)
    else:
        row.policy_id = values["policy_id"]
        row.policy_version = values["policy_version"]
        row.policy_data = policy_data
        row.updated_by = actor
    db.commit()
    db.refresh(row)
    return row

def _lifecycle_policy_data(db, organization_id, project_id):
    policy = get_lifecycle_policy(db, organization_id=organization_id, project_id=project_id)
    if policy is None:
        raise ValueError("Lifecycle policy is not configured for this project")
    return policy, policy.policy_data or {}


def _editable_states(db, organization_id, project_id):
    _, data = _lifecycle_policy_data(db, organization_id, project_id)
    return set(data.get("editable_states", []))


def _transition(db, organization_id, project_id, from_state, command):
    policy, data = _lifecycle_policy_data(db, organization_id, project_id)
    matches = [item for item in data.get("transitions", [])
               if item.get("from_state") == from_state and item.get("command") == command]
    if len(matches) != 1:
        raise ValueError(f"Lifecycle command '{command}' is not configured from state '{from_state}'")
    transition = matches[0]
    if transition.get("to_state") not in set(data.get("enabled_states", [])):
        raise ValueError("Lifecycle policy references a disabled target state")
    return policy, data, transition


def _require_transition_role(transition, actor_role):
    if actor_role not in set(transition.get("roles", [])) and actor_role != "org_admin":
        raise PermissionError("Role is not authorized for this lifecycle command")


def _next_revision_number(db, requirement_id):
    previous = db.scalar(select(ReqManRequirementRevision.revision_number).where(
        ReqManRequirementRevision.requirement_id == requirement_id
    ).order_by(ReqManRequirementRevision.created_at.desc()).limit(1))
    try:
        major = int(previous.split(".", 1)[0]) + 1 if previous else 1
    except (ValueError, AttributeError) as exc:
        raise InvalidRevisionHistory("Existing revision numbering is not supported") from exc
    return f"{major}.0"


def _append_lifecycle_event(db, *, row, command, from_state, to_state, actor,
                            reviewer, rationale, policy, version_before, revision_id=None):
    event = ReqManRequirementLifecycleEvent(
        organization_id=row.organization_id, project_id=row.project_id,
        requirement_id=row.id, revision_id=revision_id, command=command,
        from_state=from_state, to_state=to_state, actor_subject=actor,
        reviewer_subject=reviewer, rationale=rationale,
        policy_id=policy.policy_id, policy_version=policy.policy_version,
        version_before=version_before, version_after=version_before + 1,
    )
    db.add(event)
    return event


def assign_requirement_reviewer(db: Session, *, organization_id: UUID, project_id: UUID,
                                requirement_id: UUID, actor: str, expected_version: int,
                                reviewer_subject: str | None, actor_role: str | None = None):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    editable = _editable_states(db, organization_id, project_id)
    if row.lifecycle_state not in editable:
        raise ValueError("Reviewer assignment can only change in an editable lifecycle state")
    _, policy_data = _lifecycle_policy_data(db, organization_id, project_id)
    eligible_roles = set(policy_data.get("reviewer_roles", []))
    if reviewer_subject:
        member = db.scalar(select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_subject == reviewer_subject,
        ))
        if member is None or member.role not in eligible_roles:
            raise ValueError("Assigned reviewer must be an eligible project member")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
        ReqManRequirement.lifecycle_state.in_(editable),
    ).values(review_responsible_subject=reviewer_subject,
             version=expected_version + 1, updated_by=actor,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified or is no longer editable")
    db.commit()
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def submit_requirement_for_review(db: Session, *, organization_id: UUID, project_id: UUID,
                                  requirement_id: UUID, actor: str, actor_role: str,
                                  expected_version: int, change_summary: str | None = None):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    from_state = row.lifecycle_state
    content_snapshot = _snapshot(row)
    command = "submit" if from_state == "Draft" else "resubmit"
    policy, data, transition = _transition(db, organization_id, project_id, from_state, command)
    _require_transition_role(transition, actor_role)
    reviewer = row.review_responsible_subject
    if transition.get("require_assigned_reviewer", True) and not reviewer:
        raise ValueError("A reviewer must be assigned before submission")
    if reviewer == actor and not data.get("allow_self_review", False):
        raise PermissionError("Self-review is not permitted by the project policy")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
        ReqManRequirement.lifecycle_state == from_state,
    ).values(lifecycle_state=transition["to_state"], version=expected_version + 1,
             updated_by=actor, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    revision = ReqManRequirementRevision(
        requirement_id=requirement_id, revision_number=_next_revision_number(db, requirement_id),
        content_snapshot=content_snapshot,
        change_summary=(change_summary or f"Submitted for review by {actor}").strip(),
        revision_state="InReview", created_by=actor,
    )
    db.add(revision)
    db.flush()
    db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id
    ).values(active_review_revision_id=revision.id))
    _append_lifecycle_event(
        db, row=row, command=command, from_state=from_state,
        to_state=transition["to_state"], actor=actor, reviewer=reviewer,
        rationale=change_summary, policy=policy, version_before=expected_version,
        revision_id=revision.id,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(revision)
    return _scoped_requirement(db, organization_id, project_id, requirement_id), revision


def decide_requirement_review(db: Session, *, organization_id: UUID, project_id: UUID,
                              requirement_id: UUID, actor: str, actor_role: str,
                              expected_version: int, revision_id: UUID,
                              decision: str, rationale: str | None = None):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.lifecycle_state != "InReview" or row.active_review_revision_id != revision_id:
        raise ValueError("Decision must target the active revision of an InReview requirement")
    if decision not in {"Accepted", "Rejected"}:
        raise ValueError("Review decision must be Accepted or Rejected")
    command = "accept" if decision == "Accepted" else "reject"
    policy, data, transition = _transition(db, organization_id, project_id, "InReview", command)
    reviewer = row.review_responsible_subject
    if actor != reviewer:
        _require_transition_role(transition, actor_role)
    if actor == row.created_by and not data.get("allow_self_review", False):
        raise PermissionError("Self-review is not permitted by the project policy")
    if transition.get("require_assigned_reviewer", False) and actor != reviewer:
        raise PermissionError("Only the assigned reviewer may decide this review")
    if transition.get("require_reason", decision == "Rejected") and not (rationale or "").strip():
        raise ValueError("A non-blank rationale is required")
    revision = db.scalar(select(ReqManRequirementRevision).where(
        ReqManRequirementRevision.id == revision_id,
        ReqManRequirementRevision.requirement_id == requirement_id,
    ))
    if revision is None or revision.revision_state != "InReview":
        raise ValueError("Active review revision is unavailable or already decided")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
        ReqManRequirement.lifecycle_state == "InReview",
        ReqManRequirement.active_review_revision_id == revision_id,
    ).values(lifecycle_state=transition["to_state"], version=expected_version + 1,
             updated_by=actor, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    now = datetime.now(timezone.utc)
    revision.revision_state = decision
    if decision == "Accepted":
        revision.accepted_by = actor
        revision.accepted_at = now
    db.add(ReqManRequirementReviewDecision(
        organization_id=organization_id, project_id=project_id,
        requirement_id=requirement_id, revision_id=revision_id,
        decision=decision, reviewer_subject=actor,
        rationale=(rationale or "").strip() or None,
        policy_id=policy.policy_id, policy_version=policy.policy_version,
        version_before=expected_version, version_after=expected_version + 1,
    ))
    _append_lifecycle_event(
        db, row=row, command=command, from_state="InReview",
        to_state=transition["to_state"], actor=actor, reviewer=reviewer,
        rationale=rationale, policy=policy, version_before=expected_version,
        revision_id=revision_id,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RequirementVersionConflict("A review decision already exists for this revision") from exc
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def obsolete_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                         requirement_id: UUID, actor: str, actor_role: str,
                         expected_version: int, rationale: str):
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    from_state = row.lifecycle_state
    policy, _, transition = _transition(db, organization_id, project_id, from_state, "obsolete")
    _require_transition_role(transition, actor_role)
    if transition.get("require_reason", True) and not rationale.strip():
        raise ValueError("A non-blank obsolescence rationale is required")
    result = db.execute(update(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.version == expected_version,
        ReqManRequirement.lifecycle_state == from_state,
    ).values(lifecycle_state=transition["to_state"], version=expected_version + 1,
             updated_by=actor, updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    _append_lifecycle_event(
        db, row=row, command="obsolete", from_state=from_state,
        to_state=transition["to_state"], actor=actor,
        reviewer=row.review_responsible_subject, rationale=rationale,
        policy=policy, version_before=expected_version,
    )
    db.commit()
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def list_lifecycle_events(db: Session, *, organization_id: UUID, project_id: UUID,
                          requirement_id: UUID):
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(select(ReqManRequirementLifecycleEvent).where(
        ReqManRequirementLifecycleEvent.organization_id == organization_id,
        ReqManRequirementLifecycleEvent.project_id == project_id,
        ReqManRequirementLifecycleEvent.requirement_id == requirement_id,
    ).order_by(ReqManRequirementLifecycleEvent.created_at,
               ReqManRequirementLifecycleEvent.id)).all()


def list_review_decisions(db: Session, *, organization_id: UUID, project_id: UUID,
                          requirement_id: UUID):
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(select(ReqManRequirementReviewDecision).where(
        ReqManRequirementReviewDecision.organization_id == organization_id,
        ReqManRequirementReviewDecision.project_id == project_id,
        ReqManRequirementReviewDecision.requirement_id == requirement_id,
    ).order_by(ReqManRequirementReviewDecision.created_at,
               ReqManRequirementReviewDecision.id)).all()


class OPLNotFoundError(LookupError):
    pass


class OPLVersionConflict(RuntimeError):
    pass


def _scoped_opl(db, organization_id, project_id, opl_id):
    row = db.scalar(select(ReqManOPL).where(
        ReqManOPL.id == opl_id,
        ReqManOPL.organization_id == organization_id,
        ReqManOPL.project_id == project_id,
    ))
    if row is None:
        raise OPLNotFoundError("OPL not found")
    return row


def get_opl_policy(db: Session, *, organization_id: UUID, project_id: UUID):
    return db.scalar(select(ReqManOPLPolicy).where(
        ReqManOPLPolicy.organization_id == organization_id,
        ReqManOPLPolicy.project_id == project_id,
    ))


def set_opl_policy(db: Session, *, organization_id: UUID, project_id: UUID,
                   actor: str, values: dict) -> ReqManOPLPolicy:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    row = db.scalar(select(ReqManOPLPolicy).where(
        ReqManOPLPolicy.organization_id == organization_id,
        ReqManOPLPolicy.project_id == project_id,
    ).with_for_update())
    policy_data = {
        "categories": values["categories"],
        "priorities": values["priorities"],
        "create_roles": values["create_roles"],
        "enabled_states": values["enabled_states"],
        "editable_states": values["editable_states"],
        "transitions": values["transitions"],
    }
    if row is None:
        row = ReqManOPLPolicy(
            organization_id=organization_id, project_id=project_id,
            policy_id=values["policy_id"], policy_version=values["policy_version"],
            policy_data=policy_data, updated_by=actor,
        )
        db.add(row)
    else:
        row.policy_id = values["policy_id"]
        row.policy_version = values["policy_version"]
        row.policy_data = policy_data
        row.updated_by = actor
    db.commit()
    db.refresh(row)
    return row


def _opl_policy_data(db, organization_id, project_id):
    policy = get_opl_policy(db, organization_id=organization_id, project_id=project_id)
    if policy is None:
        raise ValueError("OPL policy is not configured for this project")
    return policy, policy.policy_data or {}


def _validate_opl_responsible(db, project_id, responsible_subject):
    if responsible_subject is None:
        return
    member = db.scalar(select(ProjectMembership).where(
        ProjectMembership.project_id == project_id,
        ProjectMembership.user_subject == responsible_subject,
    ))
    if member is None:
        raise ValueError("OPL responsible subject must be an active project member")


def create_opl(db: Session, *, organization_id: UUID, project_id: UUID,
               actor: str, actor_role: str, values: dict) -> ReqManOPL:
    policy, data = _opl_policy_data(db, organization_id, project_id)
    if actor_role not in set(data.get("create_roles", [])) and actor_role != "org_admin":
        raise PermissionError("Role is not authorized to create OPL items")
    if values["category"] not in set(data.get("categories", [])):
        raise ValueError("OPL category is not enabled by the project policy")
    if values["priority"] not in set(data.get("priorities", [])):
        raise ValueError("OPL priority is not enabled by the project policy")
    if "Open" not in set(data.get("enabled_states", [])):
        raise ValueError("OPL Open state is not enabled by the project policy")
    origin = _scoped_requirement(
        db, organization_id, project_id, values["origin_requirement_id"]
    )
    revision_id = values.get("origin_revision_id")
    if revision_id is not None:
        revision = db.scalar(select(ReqManRequirementRevision).where(
            ReqManRequirementRevision.id == revision_id,
            ReqManRequirementRevision.requirement_id == origin.id,
        ))
        if revision is None:
            raise ValueError("Origin revision must belong to the origin requirement")
    _validate_opl_responsible(db, project_id, values.get("responsible_subject"))
    row = ReqManOPL(
        organization_id=organization_id, project_id=project_id,
        origin_requirement_id=origin.id, origin_revision_id=revision_id,
        title=values["title"].strip(), question=values["question"].strip(),
        category=values["category"], priority=values["priority"],
        state="Open", responsible_subject=values.get("responsible_subject"),
        due_at=values.get("due_at"), version=1,
        created_by=actor, updated_by=actor,
    )
    db.add(row)
    db.flush()
    db.add(ReqManOPLEvent(
        organization_id=organization_id, project_id=project_id, opl_id=row.id,
        command="create", from_state=None, to_state="Open", actor_subject=actor,
        rationale=None, version_before=0, version_after=1,
    ))
    db.commit()
    db.refresh(row)
    return row


def get_opl(db: Session, *, organization_id: UUID, project_id: UUID, opl_id: UUID):
    return _scoped_opl(db, organization_id, project_id, opl_id)


def list_opls(db: Session, *, organization_id: UUID, project_id: UUID,
              state: str | None = None, origin_requirement_id: UUID | None = None):
    query = select(ReqManOPL).where(
        ReqManOPL.organization_id == organization_id,
        ReqManOPL.project_id == project_id,
    )
    if state is not None:
        query = query.where(ReqManOPL.state == state)
    if origin_requirement_id is not None:
        query = query.where(ReqManOPL.origin_requirement_id == origin_requirement_id)
    return db.scalars(query.order_by(ReqManOPL.created_at, ReqManOPL.id)).all()


def update_opl(db: Session, *, organization_id: UUID, project_id: UUID, opl_id: UUID,
               actor: str, expected_version: int, values: dict,
               actor_role: str | None = None) -> ReqManOPL:
    row = _scoped_opl(db, organization_id, project_id, opl_id)
    _, data = _opl_policy_data(db, organization_id, project_id)
    edit_roles = set(data.get("edit_roles", data.get("create_roles", [])))
    if actor_role is not None and actor_role not in edit_roles and actor_role != "org_admin":
        raise PermissionError("Role is not authorized to edit OPL items")
    editable = set(data.get("editable_states", []))
    if row.state not in editable:
        raise ValueError("OPL can only be edited in a policy-configured editable state")
    allowed = {"title", "question", "category", "priority", "responsible_subject", "due_at"}
    if not values or not set(values).issubset(allowed):
        raise ValueError("At least one supported OPL field must be provided")
    if "category" in values and values["category"] not in set(data.get("categories", [])):
        raise ValueError("OPL category is not enabled by the project policy")
    if "priority" in values and values["priority"] not in set(data.get("priorities", [])):
        raise ValueError("OPL priority is not enabled by the project policy")
    if "responsible_subject" in values:
        _validate_opl_responsible(db, project_id, values["responsible_subject"])
    for field in ("title", "question"):
        if field in values:
            values[field] = values[field].strip()
            if not values[field]:
                raise ValueError(f"OPL {field} must not be blank")
    result = db.execute(update(ReqManOPL).where(
        ReqManOPL.id == opl_id,
        ReqManOPL.organization_id == organization_id,
        ReqManOPL.project_id == project_id,
        ReqManOPL.version == expected_version,
        ReqManOPL.state.in_(editable),
    ).values(**values, version=expected_version + 1, updated_by=actor,
             updated_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        db.rollback()
        raise OPLVersionConflict("OPL was modified or is no longer editable")
    db.commit()
    return _scoped_opl(db, organization_id, project_id, opl_id)


def transition_opl(db: Session, *, organization_id: UUID, project_id: UUID,
                   opl_id: UUID, actor: str, actor_role: str,
                   expected_version: int, command: str,
                   rationale: str | None = None,
                   resolving_requirement_id: UUID | None = None) -> ReqManOPL:
    row = _scoped_opl(db, organization_id, project_id, opl_id)
    policy, data = _opl_policy_data(db, organization_id, project_id)
    matches = [item for item in data.get("transitions", [])
               if item.get("from_state") == row.state and item.get("command") == command]
    if len(matches) != 1:
        raise ValueError(f"OPL command '{command}' is not configured from state '{row.state}'")
    transition = matches[0]
    if actor_role not in set(transition.get("roles", [])) and actor_role != "org_admin":
        raise PermissionError("Role is not authorized for this OPL command")
    reason = (rationale or "").strip()
    if transition.get("require_reason", False) and not reason:
        raise ValueError("A non-blank rationale is required")
    target_state = transition["to_state"]
    if target_state not in set(data.get("enabled_states", [])):
        raise ValueError("OPL policy references a disabled target state")
    if command == "answer":
        if not reason:
            raise ValueError("Answer command requires a non-blank resolution")
        if resolving_requirement_id is not None:
            _scoped_requirement(db, organization_id, project_id, resolving_requirement_id)
    elif resolving_requirement_id is not None:
        raise ValueError("Only an answer command may link a resolving requirement")
    result = db.execute(update(ReqManOPL).where(
        ReqManOPL.id == opl_id,
        ReqManOPL.organization_id == organization_id,
        ReqManOPL.project_id == project_id,
        ReqManOPL.version == expected_version,
        ReqManOPL.state == row.state,
    ).values(
        state=target_state,
        resolution=reason if command == "answer" else row.resolution,
        resolving_requirement_id=resolving_requirement_id if command == "answer" else row.resolving_requirement_id,
        resolved_by_subject=actor if command == "answer" else row.resolved_by_subject,
        resolved_at=datetime.now(timezone.utc) if command == "answer" else row.resolved_at,
        version=expected_version + 1, updated_by=actor,
        updated_at=datetime.now(timezone.utc),
    ))
    if result.rowcount != 1:
        db.rollback()
        raise OPLVersionConflict("OPL was modified by another user; reload before retrying")
    db.add(ReqManOPLEvent(
        organization_id=organization_id, project_id=project_id, opl_id=opl_id,
        command=command, from_state=row.state, to_state=target_state,
        actor_subject=actor, rationale=reason or None,
        version_before=expected_version, version_after=expected_version + 1,
    ))
    db.commit()
    return _scoped_opl(db, organization_id, project_id, opl_id)


def list_opl_events(db: Session, *, organization_id: UUID, project_id: UUID, opl_id: UUID):
    _scoped_opl(db, organization_id, project_id, opl_id)
    return db.scalars(select(ReqManOPLEvent).where(
        ReqManOPLEvent.organization_id == organization_id,
        ReqManOPLEvent.project_id == project_id,
        ReqManOPLEvent.opl_id == opl_id,
    ).order_by(ReqManOPLEvent.created_at, ReqManOPLEvent.id)).all()



class OPLDuplicateConflict(RuntimeError):
    pass


def nominate_opl_duplicate(
    db: Session, *, organization_id: UUID, project_id: UUID,
    candidate_opl_id: UUID, canonical_opl_id: UUID, actor: str,
    actor_role: str, expected_candidate_version: int, rationale: str,
) -> ReqManOPLDuplicateCandidate:
    if actor_role not in {"engineer", "reviewer", "project_manager", "project_owner", "org_admin"}:
        raise PermissionError("Role is not authorized to nominate OPL duplicates")
    reason = (rationale or "").strip()
    if not reason:
        raise ValueError("Duplicate nomination rationale must not be blank")
    if candidate_opl_id == canonical_opl_id:
        raise ValueError("An OPL cannot be nominated as a duplicate of itself")
    candidate = _scoped_opl(db, organization_id, project_id, candidate_opl_id)
    canonical = _scoped_opl(db, organization_id, project_id, canonical_opl_id)
    if candidate.version != expected_candidate_version:
        raise OPLDuplicateConflict("Candidate OPL changed; reload before nominating")
    if candidate.duplicate_of_id is not None:
        raise OPLDuplicateConflict("Candidate OPL is already linked as a duplicate")
    if candidate.state not in {"Open", "Deferred"} or canonical.state not in {"Open", "Deferred"}:
        raise ValueError("Only unresolved Open or Deferred OPLs can be nominated as duplicates")
    if canonical.duplicate_of_id is not None:
        raise ValueError("Canonical OPL cannot itself be a duplicate")
    existing = db.scalar(select(ReqManOPLDuplicateLink).where(
        ReqManOPLDuplicateLink.organization_id == organization_id,
        ReqManOPLDuplicateLink.project_id == project_id,
        ReqManOPLDuplicateLink.duplicate_opl_id == candidate_opl_id,
    ))
    if existing is not None:
        raise OPLDuplicateConflict("Candidate OPL already has a confirmed duplicate link")
    pending = db.scalar(select(ReqManOPLDuplicateCandidate).where(
        ReqManOPLDuplicateCandidate.organization_id == organization_id,
        ReqManOPLDuplicateCandidate.project_id == project_id,
        ReqManOPLDuplicateCandidate.candidate_opl_id == candidate_opl_id,
        ReqManOPLDuplicateCandidate.canonical_opl_id == canonical_opl_id,
        ReqManOPLDuplicateCandidate.status == "Pending",
    ))
    if pending is not None:
        raise OPLDuplicateConflict("A pending nomination already exists for this OPL pair")
    nomination = ReqManOPLDuplicateCandidate(
        organization_id=organization_id, project_id=project_id,
        candidate_opl_id=candidate_opl_id, canonical_opl_id=canonical_opl_id,
        status="Pending", rationale=reason, nominated_by=actor,
        candidate_version=candidate.version, canonical_version=canonical.version,
    )
    db.add(nomination)
    db.flush()
    db.add(ReqManOPLEvent(
        organization_id=organization_id, project_id=project_id,
        opl_id=candidate_opl_id, command="duplicate_nominated",
        from_state=candidate.state, to_state=candidate.state, actor_subject=actor,
        rationale=reason, version_before=candidate.version,
        version_after=candidate.version,
    ))
    db.commit()
    db.refresh(nomination)
    return nomination


def decide_opl_duplicate(
    db: Session, *, organization_id: UUID, project_id: UUID,
    candidate_id: UUID, actor: str, actor_role: str,
    decision: str, rationale: str,
) -> ReqManOPLDuplicateCandidate:
    if actor_role not in {"reviewer", "project_manager", "project_owner", "org_admin"}:
        raise PermissionError("Role is not authorized to confirm or reject OPL duplicates")
    if decision not in {"confirm", "reject"}:
        raise ValueError("Duplicate decision must be confirm or reject")
    reason = (rationale or "").strip()
    if not reason:
        raise ValueError("Duplicate decision rationale must not be blank")
    nomination = db.scalar(select(ReqManOPLDuplicateCandidate).where(
        ReqManOPLDuplicateCandidate.id == candidate_id,
        ReqManOPLDuplicateCandidate.organization_id == organization_id,
        ReqManOPLDuplicateCandidate.project_id == project_id,
    ).with_for_update())
    if nomination is None:
        raise OPLNotFoundError("OPL duplicate nomination not found")
    if nomination.status != "Pending":
        raise OPLDuplicateConflict("OPL duplicate nomination has already been decided")
    candidate = _scoped_opl(db, organization_id, project_id, nomination.candidate_opl_id)
    canonical = _scoped_opl(db, organization_id, project_id, nomination.canonical_opl_id)
    if candidate.version != nomination.candidate_version or canonical.version != nomination.canonical_version:
        raise OPLDuplicateConflict("One or both OPLs changed after nomination; create a fresh nomination")
    if candidate.duplicate_of_id is not None or canonical.duplicate_of_id is not None:
        raise OPLDuplicateConflict("Duplicate nomination no longer has a canonical OPL endpoint")
    if candidate.state not in {"Open", "Deferred"} or canonical.state not in {"Open", "Deferred"}:
        raise OPLDuplicateConflict("Only unresolved OPLs can be confirmed as duplicates")

    if decision == "confirm":
        link = ReqManOPLDuplicateLink(
            organization_id=organization_id, project_id=project_id,
            duplicate_opl_id=candidate.id, canonical_opl_id=canonical.id,
            candidate_id=nomination.id, confirmed_by=actor, rationale=reason,
            duplicate_version_before=candidate.version,
            duplicate_version_after=candidate.version + 1,
            canonical_version=canonical.version,
        )
        db.add(link)
        result = db.execute(update(ReqManOPL).where(
            ReqManOPL.id == candidate.id,
            ReqManOPL.organization_id == organization_id,
            ReqManOPL.project_id == project_id,
            ReqManOPL.version == nomination.candidate_version,
            ReqManOPL.duplicate_of_id.is_(None),
        ).values(
            duplicate_of_id=canonical.id, version=candidate.version + 1,
            updated_by=actor, updated_at=datetime.now(timezone.utc),
        ))
        if result.rowcount != 1:
            db.rollback()
            raise OPLDuplicateConflict("Candidate OPL changed during duplicate confirmation")
        db.add(ReqManOPLEvent(
            organization_id=organization_id, project_id=project_id,
            opl_id=candidate.id, command="duplicate_confirmed",
            from_state=candidate.state, to_state=candidate.state, actor_subject=actor,
            rationale=reason, version_before=candidate.version,
            version_after=candidate.version + 1,
        ))
        nomination.status = "Confirmed"
    else:
        db.add(ReqManOPLEvent(
            organization_id=organization_id, project_id=project_id,
            opl_id=candidate.id, command="duplicate_rejected",
            from_state=candidate.state, to_state=candidate.state, actor_subject=actor,
            rationale=reason, version_before=candidate.version,
            version_after=candidate.version,
        ))
        nomination.status = "Rejected"
    nomination.decided_by = actor
    nomination.decision_rationale = reason
    nomination.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(nomination)
    return nomination


def list_opl_duplicate_candidates(
    db: Session, *, organization_id: UUID, project_id: UUID, opl_id: UUID,
):
    _scoped_opl(db, organization_id, project_id, opl_id)
    return db.scalars(select(ReqManOPLDuplicateCandidate).where(
        ReqManOPLDuplicateCandidate.organization_id == organization_id,
        ReqManOPLDuplicateCandidate.project_id == project_id,
        (ReqManOPLDuplicateCandidate.candidate_opl_id == opl_id)
        | (ReqManOPLDuplicateCandidate.canonical_opl_id == opl_id),
    ).order_by(ReqManOPLDuplicateCandidate.created_at, ReqManOPLDuplicateCandidate.id)).all()


def list_opl_duplicate_links(
    db: Session, *, organization_id: UUID, project_id: UUID, opl_id: UUID,
):
    _scoped_opl(db, organization_id, project_id, opl_id)
    return db.scalars(select(ReqManOPLDuplicateLink).where(
        ReqManOPLDuplicateLink.organization_id == organization_id,
        ReqManOPLDuplicateLink.project_id == project_id,
        (ReqManOPLDuplicateLink.duplicate_opl_id == opl_id)
        | (ReqManOPLDuplicateLink.canonical_opl_id == opl_id),
    ).order_by(ReqManOPLDuplicateLink.created_at, ReqManOPLDuplicateLink.id)).all()


class RelationshipNotFoundError(LookupError):
    pass


def get_relationship_registry(db: Session, *, organization_id: UUID, project_id: UUID):
    return db.scalar(select(ReqManRelationshipTypeRegistry).where(
        ReqManRelationshipTypeRegistry.organization_id == organization_id,
        ReqManRelationshipTypeRegistry.project_id == project_id,
    ))


def set_relationship_registry(db: Session, *, organization_id: UUID, project_id: UUID,
                              actor: str, values: dict) -> ReqManRelationshipTypeRegistry:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    definitions = values["definitions"]
    keys = [item["key"] for item in definitions]
    if len(keys) != len(set(keys)):
        raise ValueError("Relationship type keys must be unique")
    row = db.scalar(select(ReqManRelationshipTypeRegistry).where(
        ReqManRelationshipTypeRegistry.organization_id == organization_id,
        ReqManRelationshipTypeRegistry.project_id == project_id,
    ).with_for_update())
    if row is None:
        row = ReqManRelationshipTypeRegistry(
            organization_id=organization_id, project_id=project_id,
            registry_id=values["registry_id"],
            registry_version=values["registry_version"],
            definitions=definitions, updated_by=actor,
        )
        db.add(row)
    else:
        row.registry_id = values["registry_id"]
        row.registry_version = values["registry_version"]
        row.definitions = definitions
        row.updated_by = actor
    db.commit()
    db.refresh(row)
    return row


def create_requirement_relationship(
    db: Session, *, organization_id: UUID, project_id: UUID,
    actor: str, values: dict,
) -> ReqManRequirementRelationship:
    registry = get_relationship_registry(
        db, organization_id=organization_id, project_id=project_id
    )
    if registry is None:
        raise ValueError("Requirement relationship registry is not configured")
    definitions = {
        item["key"]: item for item in (registry.definitions or [])
    }
    relationship_type = values["relationship_type"]
    definition = definitions.get(relationship_type)
    if definition is None:
        raise ValueError("Relationship type is not registered for this project")

    source_id = values["source_requirement_id"]
    target_id = values["target_requirement_id"]
    if source_id == target_id:
        raise ValueError("A requirement cannot relate to itself")
    source = _scoped_requirement(db, organization_id, project_id, source_id)
    target = _scoped_requirement(db, organization_id, project_id, target_id)

    source_revision_id = values.get("source_revision_id")
    target_revision_id = values.get("target_revision_id")
    if definition.get("require_source_revision") and source_revision_id is None:
        raise ValueError("Relationship type requires a source revision")
    if definition.get("require_target_revision") and target_revision_id is None:
        raise ValueError("Relationship type requires a target revision")
    for revision_id, requirement in (
        (source_revision_id, source), (target_revision_id, target)
    ):
        if revision_id is not None:
            revision = db.scalar(select(ReqManRequirementRevision).where(
                ReqManRequirementRevision.id == revision_id,
                ReqManRequirementRevision.requirement_id == requirement.id,
            ))
            if revision is None:
                raise ValueError("Relationship revision must belong to its endpoint requirement")
    if definition.get("allowed_source_levels") and source.engineering_level not in definition["allowed_source_levels"]:
        raise ValueError("Source requirement level is not allowed by relationship type")
    if definition.get("allowed_target_levels") and target.engineering_level not in definition["allowed_target_levels"]:
        raise ValueError("Target requirement level is not allowed by relationship type")
    if not definition.get("allow_same_level", True) and source.engineering_level == target.engineering_level:
        raise ValueError("Relationship type does not allow endpoints at the same engineering level")

    if definition.get("direction") == "symmetric":
        if str(source_id) > str(target_id):
            source_id, target_id = target_id, source_id
            source_revision_id, target_revision_id = target_revision_id, source_revision_id

    existing = db.scalar(select(ReqManRequirementRelationship).where(
        ReqManRequirementRelationship.organization_id == organization_id,
        ReqManRequirementRelationship.project_id == project_id,
        ReqManRequirementRelationship.relationship_type == relationship_type,
        ReqManRequirementRelationship.source_requirement_id == source_id,
        ReqManRequirementRelationship.target_requirement_id == target_id,
        ReqManRequirementRelationship.source_revision_id == source_revision_id
        if source_revision_id is not None else ReqManRequirementRelationship.source_revision_id.is_(None),
        ReqManRequirementRelationship.target_revision_id == target_revision_id
        if target_revision_id is not None else ReqManRequirementRelationship.target_revision_id.is_(None),
        ReqManRequirementRelationship.active.is_(True),
    ))
    if existing is not None:
        raise ValueError("An active relationship with the same endpoints and type already exists")

    row = ReqManRequirementRelationship(
        organization_id=organization_id, project_id=project_id,
        source_requirement_id=source_id, target_requirement_id=target_id,
        source_revision_id=source_revision_id, target_revision_id=target_revision_id,
        relationship_type=relationship_type, registry_version=registry.registry_version,
        rationale=values.get("rationale"), active=True, created_by=actor,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_requirement_relationships(
    db: Session, *, organization_id: UUID, project_id: UUID,
    requirement_id: UUID, include_inactive: bool = False,
):
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    query = select(ReqManRequirementRelationship).where(
        ReqManRequirementRelationship.organization_id == organization_id,
        ReqManRequirementRelationship.project_id == project_id,
        (ReqManRequirementRelationship.source_requirement_id == requirement_id)
        | (ReqManRequirementRelationship.target_requirement_id == requirement_id),
    )
    if not include_inactive:
        query = query.where(ReqManRequirementRelationship.active.is_(True))
    return db.scalars(query.order_by(
        ReqManRequirementRelationship.created_at, ReqManRequirementRelationship.id
    )).all()


def deactivate_requirement_relationship(
    db: Session, *, organization_id: UUID, project_id: UUID,
    relationship_id: UUID, actor: str, reason: str,
) -> ReqManRequirementRelationship:
    row = db.scalar(select(ReqManRequirementRelationship).where(
        ReqManRequirementRelationship.id == relationship_id,
        ReqManRequirementRelationship.organization_id == organization_id,
        ReqManRequirementRelationship.project_id == project_id,
    ).with_for_update())
    if row is None:
        raise RelationshipNotFoundError("Requirement relationship not found")
    if not row.active:
        raise ValueError("Requirement relationship is already inactive")
    reason = reason.strip()
    if not reason:
        raise ValueError("Relationship deactivation reason must not be blank")
    row.active = False
    row.deactivated_by = actor
    row.deactivated_at = datetime.now(timezone.utc)
    row.deactivation_reason = reason
    db.commit()
    db.refresh(row)
    return row


class TraceabilityAnalysisLimitError(ValueError):
    pass


def _traceability_scope(
    db: Session, *, organization_id: UUID, project_id: UUID,
    relationship_types: list[str],
):
    registry = get_relationship_registry(
        db, organization_id=organization_id, project_id=project_id
    )
    if registry is None:
        raise ValueError("Requirement relationship registry is not configured")
    definitions = {item["key"]: item for item in (registry.definitions or [])}
    selected = relationship_types or sorted(definitions)
    unknown = sorted(set(selected) - set(definitions))
    if unknown:
        raise ValueError(f"Unregistered relationship types: {', '.join(unknown)}")
    edges = db.scalars(select(ReqManRequirementRelationship).where(
        ReqManRequirementRelationship.organization_id == organization_id,
        ReqManRequirementRelationship.project_id == project_id,
        ReqManRequirementRelationship.active.is_(True),
        ReqManRequirementRelationship.relationship_type.in_(selected),
    ).order_by(
        ReqManRequirementRelationship.created_at,
        ReqManRequirementRelationship.id,
    ).limit(10001)).all()
    if len(edges) > 10000:
        raise TraceabilityAnalysisLimitError(
            "Project relationship graph exceeds the 10000-edge analysis limit"
        )
    return registry, selected, edges


def _traceability_requirement_map(
    db: Session, *, organization_id: UUID, project_id: UUID,
    requirement_ids: set[UUID],
):
    if not requirement_ids:
        return {}
    rows = db.scalars(select(ReqManRequirement).where(
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
        ReqManRequirement.id.in_(requirement_ids),
    )).all()
    return {row.id: row for row in rows}


def _traceability_node(row: ReqManRequirement, depth: int) -> dict:
    return {
        "requirement_id": row.id,
        "identifier": row.primary_identifier,
        "engineering_level": row.engineering_level,
        "lifecycle_state": row.lifecycle_state,
        "depth": depth,
    }


def _traceability_edge(edge: ReqManRequirementRelationship, depth: int) -> dict:
    return {
        "relationship_id": edge.id,
        "source_requirement_id": edge.source_requirement_id,
        "target_requirement_id": edge.target_requirement_id,
        "relationship_type": edge.relationship_type,
        "registry_version": edge.registry_version,
        "source_revision_id": edge.source_revision_id,
        "target_revision_id": edge.target_revision_id,
        "depth": depth,
    }


def traverse_requirement_traceability(
    db: Session, *, organization_id: UUID, project_id: UUID,
    requirement_id: UUID, direction: str = "both",
    relationship_types: list[str] | None = None,
    max_depth: int = 3, max_nodes: int = 200,
) -> dict:
    if direction not in {"upstream", "downstream", "both"}:
        raise ValueError("Unsupported traceability direction")
    if not 1 <= max_depth <= 10 or not 1 <= max_nodes <= 1000:
        raise ValueError("Traceability depth or node limit is outside supported bounds")
    root = _scoped_requirement(db, organization_id, project_id, requirement_id)
    _, selected, edges = _traceability_scope(
        db, organization_id=organization_id, project_id=project_id,
        relationship_types=relationship_types or [],
    )
    outgoing: dict[UUID, list[ReqManRequirementRelationship]] = {}
    incoming: dict[UUID, list[ReqManRequirementRelationship]] = {}
    for edge in edges:
        outgoing.setdefault(edge.source_requirement_id, []).append(edge)
        incoming.setdefault(edge.target_requirement_id, []).append(edge)

    queue: list[tuple[UUID, int, tuple[UUID, ...], tuple[UUID, ...]]] = [
        (root.id, 0, (root.id,), ())
    ]
    seen = {root.id}
    node_depth = {root.id: 0}
    result_edges: dict[UUID, tuple[ReqManRequirementRelationship, int]] = {}
    cycle_detected = False
    truncated = False
    cursor = 0
    while cursor < len(queue):
        current_id, depth, path, path_edge_ids = queue[cursor]
        cursor += 1
        if depth >= max_depth:
            if direction in {"downstream", "both"} and outgoing.get(current_id):
                truncated = True
            if direction in {"upstream", "both"} and incoming.get(current_id):
                truncated = True
            continue
        candidates = []
        if direction in {"downstream", "both"}:
            candidates.extend((edge, edge.target_requirement_id) for edge in outgoing.get(current_id, []))
        if direction in {"upstream", "both"}:
            candidates.extend((edge, edge.source_requirement_id) for edge in incoming.get(current_id, []))
        for edge, neighbor in candidates:
            result_edges[edge.id] = (edge, depth + 1)
            if neighbor in path:
                if edge.id not in path_edge_ids:
                    cycle_detected = True
                continue
            if neighbor in seen:
                continue
            if len(seen) >= max_nodes:
                truncated = True
                continue
            seen.add(neighbor)
            node_depth[neighbor] = depth + 1
            queue.append((
                neighbor, depth + 1, path + (neighbor,), path_edge_ids + (edge.id,)
            ))

    requirements = _traceability_requirement_map(
        db, organization_id=organization_id, project_id=project_id,
        requirement_ids=seen,
    )
    ordered_ids = sorted(
        (item for item in seen if item != root.id),
        key=lambda item: (node_depth[item], str(item)),
    )
    return {
        "root_requirement_id": root.id,
        "direction": direction,
        "max_depth": max_depth,
        "truncated": truncated,
        "cycle_detected": cycle_detected,
        "nodes": [
            _traceability_node(requirements[item], node_depth[item])
            for item in ordered_ids if item in requirements
        ],
        "edges": [
            _traceability_edge(edge, depth)
            for edge, depth in sorted(
                result_edges.values(), key=lambda pair: (pair[1], str(pair[0].id))
            )
        ],
    }


def build_traceability_matrix(
    db: Session, *, organization_id: UUID, project_id: UUID,
    requirement_ids: list[UUID], relationship_types: list[str] | None = None,
) -> dict:
    if not requirement_ids or len(requirement_ids) > 500:
        raise TraceabilityAnalysisLimitError(
            "Traceability matrix requires between 1 and 500 requirement IDs"
        )
    if len(requirement_ids) != len(set(requirement_ids)):
        raise ValueError("Traceability matrix requirement IDs must be unique")
    requirements = _traceability_requirement_map(
        db, organization_id=organization_id, project_id=project_id,
        requirement_ids=set(requirement_ids),
    )
    if len(requirements) != len(requirement_ids):
        raise RequirementNotFoundError("One or more requirements were not found in this project")
    _, selected, edges = _traceability_scope(
        db, organization_id=organization_id, project_id=project_id,
        relationship_types=relationship_types or [],
    )
    selected_ids = set(requirement_ids)
    cells: dict[tuple[UUID, UUID, str], dict] = {}
    truncated = False
    for edge in edges:
        if edge.source_requirement_id not in selected_ids or edge.target_requirement_id not in selected_ids:
            continue
        key = (edge.source_requirement_id, edge.target_requirement_id, edge.relationship_type)
        cell = cells.setdefault(key, {
            "source_requirement_id": edge.source_requirement_id,
            "target_requirement_id": edge.target_requirement_id,
            "relationship_type": edge.relationship_type,
            "relationship_ids": [],
            "registry_versions": [],
        })
        cell["relationship_ids"].append(edge.id)
        if edge.registry_version not in cell["registry_versions"]:
            cell["registry_versions"].append(edge.registry_version)
    return {
        "project_id": project_id,
        "requirement_ids": requirement_ids,
        "relationship_types": selected,
        "cells": list(cells.values()),
        "truncated": truncated,
    }


def detect_requirement_orphans(
    db: Session, *, organization_id: UUID, project_id: UUID,
    direction: str, relationship_types: list[str],
    requirement_ids: list[UUID] | None = None,
) -> dict:
    if direction not in {"upstream", "downstream"}:
        raise ValueError("Orphan direction must be upstream or downstream")
    _, selected, edges = _traceability_scope(
        db, organization_id=organization_id, project_id=project_id,
        relationship_types=relationship_types,
    )
    query = select(ReqManRequirement).where(
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
    ).order_by(ReqManRequirement.primary_identifier).limit(1001)
    if requirement_ids is not None:
        if len(requirement_ids) > 1000:
            raise TraceabilityAnalysisLimitError("Orphan analysis accepts at most 1000 requirement IDs")
        if len(requirement_ids) != len(set(requirement_ids)):
            raise ValueError("Orphan analysis requirement IDs must be unique")
        query = query.where(ReqManRequirement.id.in_(requirement_ids))
    rows = db.scalars(query).all()
    if len(rows) > 1000:
        raise TraceabilityAnalysisLimitError(
            "Project has more than 1000 requirements; provide a bounded requirement_ids selection"
        )
    if requirement_ids is not None and len(rows) != len(requirement_ids):
        raise RequirementNotFoundError(
            "One or more requirements were not found in this project"
        )
    connected = set()
    for edge in edges:
        connected.add(
            edge.target_requirement_id if direction == "upstream"
            else edge.source_requirement_id
        )
    orphans = [
        _traceability_node(row, 0)
        for row in rows if row.id not in connected
    ]
    return {
        "project_id": project_id,
        "direction": direction,
        "relationship_types": selected,
        "examined_count": len(rows),
        "orphans": orphans,
        "truncated": False,
    }


def analyze_requirement_impact(
    db: Session, *, organization_id: UUID, project_id: UUID,
    requirement_id: UUID, max_depth: int = 5, max_nodes: int = 200,
    relationship_types: list[str] | None = None,
) -> dict:
    result = traverse_requirement_traceability(
        db, organization_id=organization_id, project_id=project_id,
        requirement_id=requirement_id, direction="downstream",
        relationship_types=relationship_types or [],
        max_depth=max_depth, max_nodes=max_nodes,
    )
    return {
        "root_requirement_id": result["root_requirement_id"],
        "max_depth": max_depth,
        "truncated": result["truncated"],
        "cycle_detected": result["cycle_detected"],
        "impacted_requirements": result["nodes"],
        "paths": result["edges"],
    }
