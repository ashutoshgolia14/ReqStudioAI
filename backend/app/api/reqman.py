"""Tenant- and project-scoped Req Man requirement APIs."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import require_project_role
from app.core.security import CurrentUser
from app.db import get_db
from app.reqman.schemas import (
    RequirementCreate, RequirementIdentifierOut, RequirementIdentifierPromotion,
    RequirementIdentifierPolicyOut, RequirementIdentifierPolicyUpsert,
    RequirementLifecyclePolicyOut, RequirementLifecyclePolicyUpsert,
    RequirementOut, RequirementRevisionCreate, RequirementRevisionOut, RequirementUpdate,
    RequirementReviewerAssignment, RequirementReviewDecisionCreate, RequirementObsoleteCommand,
    RequirementLifecycleEventOut, RequirementReviewDecisionOut,
)
from app.reqman.service import (
    InvalidRevisionHistory, RequirementNotFoundError, RequirementVersionConflict,
    create_requirement, create_revision, get_requirement, list_identifiers, list_revisions,
    get_identifier_policy, get_lifecycle_policy, promote_requirement_identifier,
    set_identifier_policy, set_lifecycle_policy, update_requirement,
    assign_requirement_reviewer, submit_requirement_for_review, decide_requirement_review,
    obsolete_requirement, list_lifecycle_events, list_review_decisions,
)

router = APIRouter(
    prefix="/organizations/{organization_id}/projects/{project_id}/requirements",
    tags=["Requirements"],
)
READ_ROLES = None
WRITE_ROLES = {"project_owner", "project_manager", "engineer"}


def _expected_version(value: str | None) -> int:
    if value is None:
        raise HTTPException(status_code=428, detail="If-Match header is required")
    token = value.strip()
    if token.startswith("W/"):
        raise HTTPException(status_code=400, detail="Weak ETags are not supported")
    token = token.strip('"')
    try:
        version = int(token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="If-Match must contain the requirement version ETag") from exc
    if version < 1:
        raise HTTPException(status_code=400, detail="If-Match version must be positive")
    return version


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, RequirementNotFoundError):
        return HTTPException(status_code=404, detail="Requirement not found")
    if isinstance(exc, RequirementVersionConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, InvalidRevisionHistory):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=422, detail=str(exc))


@router.post("", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def create_requirement_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementCreate,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    try:
        row = create_requirement(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Requirement identifier already exists in this project") from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row




@router.get("/identifier-policy", response_model=RequirementIdentifierPolicyOut)
def get_requirement_identifier_policy_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    namespace: str = "requirement", db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    policy = get_identifier_policy(
        db, organization_id=organization_id, project_id=project_id, namespace=namespace
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Identifier allocation policy not configured")
    return policy


@router.put("/identifier-policy", response_model=RequirementIdentifierPolicyOut)
def set_requirement_identifier_policy_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementIdentifierPolicyUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, {"project_owner", "project_manager"})
    values = payload.model_dump()
    for field in ("prefix", "suffix"):
        if values[field] is not None and (not values[field].strip() or any(ord(c) < 32 for c in values[field])):
            raise HTTPException(status_code=422, detail=f"{field} must be non-blank and contain no control characters")
        if values[field] is not None:
            values[field] = values[field].strip()
    try:
        return set_identifier_policy(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=values,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/lifecycle-policy", response_model=RequirementLifecyclePolicyOut)
def get_requirement_lifecycle_policy_endpoint(
    organization_id: UUID, project_id: UUID, user: CurrentUser,
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    policy = get_lifecycle_policy(
        db, organization_id=organization_id, project_id=project_id
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Lifecycle policy not configured")
    return policy


@router.put("/lifecycle-policy", response_model=RequirementLifecyclePolicyOut)
def set_requirement_lifecycle_policy_endpoint(
    organization_id: UUID, project_id: UUID, payload: RequirementLifecyclePolicyUpsert,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    try:
        return set_lifecycle_policy(
            db, organization_id=organization_id, project_id=project_id,
            actor=user.subject, values=payload.model_dump(),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}", response_model=RequirementOut)
def get_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    response: Response, user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        row = get_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.patch("/{requirement_id}", response_model=RequirementOut)
def update_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementUpdate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row = update_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, expected_version=expected,
            values=payload.model_dump(exclude_unset=True),
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/revisions", response_model=RequirementRevisionOut,
             status_code=status.HTTP_201_CREATED)
def create_requirement_revision_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementRevisionCreate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        revision = create_revision(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, expected_version=expected,
            change_summary=payload.change_summary,
        )
        response.headers["ETag"] = f'"{expected + 1}"'
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    return revision


@router.get("/{requirement_id}/revisions", response_model=list[RequirementRevisionOut])
def list_requirement_revisions_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_revisions(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/identifiers", response_model=list[RequirementIdentifierOut])
def list_requirement_identifiers_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_identifiers(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.post("/{requirement_id}/identifiers/promote", response_model=RequirementOut)
def promote_requirement_identifier_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementIdentifierPromotion, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row = promote_requirement_identifier(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject,
            expected_version=expected, permanent_identifier=payload.permanent_identifier,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Permanent requirement identifier already exists in this project",
        ) from exc
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row



@router.put("/{requirement_id}/reviewer", response_model=RequirementOut)
def assign_requirement_reviewer_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementReviewerAssignment, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    expected = _expected_version(if_match)
    try:
        row = assign_requirement_reviewer(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, reviewer_subject=payload.reviewer_subject,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/submit-review", response_model=RequirementOut,
             status_code=status.HTTP_200_OK)
def submit_requirement_for_review_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(db, user, organization_id, project_id, WRITE_ROLES)
    expected = _expected_version(if_match)
    try:
        row, revision = submit_requirement_for_review(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    response.headers["X-ReqMan-Review-Revision"] = str(revision.id)
    return row


@router.post("/{requirement_id}/review-decision", response_model=RequirementOut)
def decide_requirement_review_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementReviewDecisionCreate, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id,
        {"reviewer", "project_manager", "project_owner"},
    )
    expected = _expected_version(if_match)
    try:
        row = decide_requirement_review(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, revision_id=payload.revision_id,
            decision=payload.decision, rationale=payload.rationale,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.post("/{requirement_id}/obsolete", response_model=RequirementOut)
def obsolete_requirement_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    payload: RequirementObsoleteCommand, response: Response, user: CurrentUser,
    if_match: str | None = Header(default=None, alias="If-Match"),
    db: Session = Depends(get_db),
):
    role = require_project_role(
        db, user, organization_id, project_id, {"project_owner", "project_manager"}
    )
    expected = _expected_version(if_match)
    try:
        row = obsolete_requirement(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id, actor=user.subject, actor_role=role,
            expected_version=expected, rationale=payload.rationale,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
    response.headers["ETag"] = f'"{row.version}"'
    return row


@router.get("/{requirement_id}/lifecycle-events",
            response_model=list[RequirementLifecycleEventOut])
def list_requirement_lifecycle_events_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_lifecycle_events(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc


@router.get("/{requirement_id}/review-decisions",
            response_model=list[RequirementReviewDecisionOut])
def list_requirement_review_decisions_endpoint(
    organization_id: UUID, project_id: UUID, requirement_id: UUID,
    user: CurrentUser, db: Session = Depends(get_db),
):
    require_project_role(db, user, organization_id, project_id)
    try:
        return list_review_decisions(
            db, organization_id=organization_id, project_id=project_id,
            requirement_id=requirement_id,
        )
    except Exception as exc:
        raise _handle_service_error(exc) from exc
