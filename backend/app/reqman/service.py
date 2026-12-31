"""Transactional Req Man requirement commands and scoped queries."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update\nfrom sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Project, ReqManIdentifierPolicy, ReqManIdentifierSequence, ReqManRequirement,\n    ReqManRequirementIdentifier, ReqManRequirementRevision,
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


def _scoped_requirement(db: Session, organization_id: UUID, project_id: UUID,
                        requirement_id: UUID) -> ReqManRequirement:
    row = db.scalar(select(ReqManRequirement).where(
        ReqManRequirement.id == requirement_id,
        ReqManRequirement.organization_id == organization_id,
        ReqManRequirement.project_id == project_id,
    ))
    if row is None:
        raise RequirementNotFoundError("Requirement not found")
    return row


def _snapshot(row: ReqManRequirement) -> dict:
    return {
        "requirement_type": row.requirement_type,
        "source_type": row.source_type,
        "engineering_level": row.engineering_level,
        "text": row.text,
        "derived": row.derived,
        "terminal": row.terminal,
        "injection_level": row.injection_level,
        "lifecycle_state": row.lifecycle_state,
        "rationale": row.rationale,
        "verification_criteria": row.verification_criteria,
        "verification_method": row.verification_method,
        "verification_status": row.verification_status,
        "quality_review_status": row.quality_review_status,
        "extension_attributes": row.extension_attributes or {},
    }


def create_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                       actor: str, values: dict) -> ReqManRequirement:
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.organization_id == organization_id
    ))
    if project is None:
        raise RequirementNotFoundError("Project not found")
    identifier = values["primary_identifier"].strip()
    requirement_text = values["text"].strip()
    if not identifier or not requirement_text:
        raise ValueError("Requirement identifier and text must not be blank")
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
        organization_id=organization_id,
        project_id=project_id,
        requirement_id=row.id,
        identifier=identifier,
        identifier_type=values.get("identifier_type", "temporary"),
        is_primary=True,
        created_by=actor,
    ))
    db.commit()
    db.refresh(row)
    return row


def get_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                    requirement_id: UUID) -> ReqManRequirement:
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def update_requirement(db: Session, *, organization_id: UUID, project_id: UUID,
                       requirement_id: UUID, actor: str, expected_version: int,
                       values: dict) -> ReqManRequirement:
    changes = {key: value for key, value in values.items() if key in MUTABLE_FIELDS}
    non_nullable = {
        "requirement_type", "source_type", "engineering_level", "text",
        "derived", "terminal", "extension_attributes",
    }
    if any(key in non_nullable and value is None for key, value in changes.items()):
        raise ValueError("Non-nullable requirement fields cannot be set to null")
    if "text" in changes:
        changes["text"] = changes["text"].strip()
        if not changes["text"]:
            raise ValueError("Requirement text must not be blank")
    if not changes:
        raise ValueError("At least one mutable requirement field must be supplied")
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(ReqManRequirement)
        .where(
            ReqManRequirement.id == requirement_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
            ReqManRequirement.version == expected_version,
        )
        .values(**changes, version=expected_version + 1, updated_by=actor, updated_at=now)
    )
    if result.rowcount != 1:
        exists = db.scalar(select(ReqManRequirement.id).where(
            ReqManRequirement.id == requirement_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
        ))
        db.rollback()
        if exists is None:
            raise RequirementNotFoundError("Requirement not found")
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    db.commit()
    return _scoped_requirement(db, organization_id, project_id, requirement_id)


def create_revision(db: Session, *, organization_id: UUID, project_id: UUID,
                    requirement_id: UUID, actor: str, expected_version: int,
                    change_summary: str) -> ReqManRequirementRevision:
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.version != expected_version:
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    # The version compare-and-swap serializes revision commits for a requirement.
    result = db.execute(
        update(ReqManRequirement)
        .where(
            ReqManRequirement.id == requirement_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
            ReqManRequirement.version == expected_version,
        )
        .values(version=expected_version + 1, updated_by=actor,
                updated_at=datetime.now(timezone.utc))
    )
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    previous = db.scalar(
        select(ReqManRequirementRevision.revision_number)
        .where(ReqManRequirementRevision.requirement_id == requirement_id)
        .order_by(ReqManRequirementRevision.created_at.desc())
        .limit(1)
    )
    try:
        next_major = int(previous.split(".", 1)[0]) + 1 if previous else 1
    except (ValueError, AttributeError) as exc:
        db.rollback()
        raise InvalidRevisionHistory("Existing revision numbering is not supported") from exc
    revision = ReqManRequirementRevision(
        requirement_id=requirement_id,
        revision_number=f"{next_major}.0",
        content_snapshot=_snapshot(row),
        change_summary=change_summary.strip(),
        revision_state="Draft",
        created_by=actor,
    )
    db.add(revision)
    db.commit()
    db.refresh(revision)
    return revision


def list_revisions(db: Session, *, organization_id: UUID, project_id: UUID,
                   requirement_id: UUID) -> list[ReqManRequirementRevision]:
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(
        select(ReqManRequirementRevision)
        .join(ReqManRequirement, ReqManRequirement.id == ReqManRequirementRevision.requirement_id)
        .where(
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
            ReqManRequirement.id == requirement_id,
        )
        .order_by(ReqManRequirementRevision.created_at, ReqManRequirementRevision.revision_number)
    ).all()


def list_identifiers(db: Session, *, organization_id: UUID, project_id: UUID,
                     requirement_id: UUID) -> list[ReqManRequirementIdentifier]:
    _scoped_requirement(db, organization_id, project_id, requirement_id)
    return db.scalars(
        select(ReqManRequirementIdentifier)
        .where(
            ReqManRequirementIdentifier.organization_id == organization_id,
            ReqManRequirementIdentifier.project_id == project_id,
            ReqManRequirementIdentifier.requirement_id == requirement_id,
        )
        .order_by(ReqManRequirementIdentifier.created_at, ReqManRequirementIdentifier.identifier)
    ).all()


def promote_requirement_identifier(
    db: Session, *, organization_id: UUID, project_id: UUID, requirement_id: UUID,
    actor: str, expected_version: int, permanent_identifier: str,
) -> ReqManRequirement:
    identifier = permanent_identifier.strip()
    if not identifier:
        raise ValueError("Permanent requirement identifier must not be blank")
    row = _scoped_requirement(db, organization_id, project_id, requirement_id)
    if row.version != expected_version:
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    if identifier == row.primary_identifier:
        raise ValueError("Permanent identifier is already the primary identifier")
    # The identifier table's project-scoped unique constraint prevents collisions,
    # while the requirement row's version compare-and-swap serializes promotion.
    result = db.execute(
        update(ReqManRequirement)
        .where(
            ReqManRequirement.id == requirement_id,
            ReqManRequirement.organization_id == organization_id,
            ReqManRequirement.project_id == project_id,
            ReqManRequirement.version == expected_version,
        )
        .values(
            primary_identifier=identifier,
            version=expected_version + 1,
            updated_by=actor,
            updated_at=datetime.now(timezone.utc),
        )
    )
    if result.rowcount != 1:
        db.rollback()
        raise RequirementVersionConflict("Requirement was modified by another user; reload before retrying")
    try:
        db.add(ReqManRequirementIdentifier(
            organization_id=organization_id,
            project_id=project_id,
            requirement_id=requirement_id,
            identifier=identifier,
            identifier_type="permanent",
            is_primary=True,
            created_by=actor,
        ))
        current_primary = db.scalars(
            select(ReqManRequirementIdentifier).where(
                ReqManRequirementIdentifier.requirement_id == requirement_id,
                ReqManRequirementIdentifier.is_primary.is_(True),
            )
        ).all()
        for alias in current_primary:
            alias.is_primary = alias.identifier == identifier
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _scoped_requirement(db, organization_id, project_id, requirement_id)
