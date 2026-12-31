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
    RequirementOut, RequirementRevisionCreate, RequirementRevisionOut, RequirementUpdate,
)
from app.reqman.service import (
    InvalidRevisionHistory, RequirementNotFoundError, RequirementVersionConflict,
    create_requirement, create_revision, get_requirement, list_identifiers, list_revisions,
    promote_requirement_identifier, update_requirement,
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
