from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import organization_role, require_organization_role, require_project_role
from app.core.security import CurrentUser
from app.db import get_db
from app.models import Organization, OrganizationMembership, Project, ProjectMembership
from app.schemas import (
    OrganizationCreate,
    OrganizationListItem,
    OrganizationMemberCreate,
    OrganizationMemberOut,
    OrganizationOut,
    ProjectCreate,
    ProjectListItem,
    ProjectMemberCreate,
    ProjectMemberOut,
    ProjectOut,
)

router = APIRouter(prefix="/organizations", tags=["Organizations and projects"])
ORG_ADMINS = {"owner", "admin"}
PROJECT_MANAGERS = {"project_owner", "project_manager"}


@router.get("", response_model=list[OrganizationListItem], summary="List organizations for the current user")
def list_organizations(user: CurrentUser, db: Session = Depends(get_db)):
    rows = db.execute(
        select(Organization, OrganizationMembership.role)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(OrganizationMembership.user_subject == user.subject)
        .order_by(Organization.name)
    ).all()
    return [{**OrganizationOut.model_validate(org).model_dump(), "role": role} for org, role in rows]


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED, summary="Create an organization")
def create_organization(payload: OrganizationCreate, user: CurrentUser, db: Session = Depends(get_db)):
    organization = Organization(
        name=payload.name.strip(),
        slug=payload.slug,
        created_by_subject=user.subject,
    )
    db.add(organization)
    try:
        db.flush()
        db.add(OrganizationMembership(
            organization_id=organization.id, user_subject=user.subject, role="owner"
        ))
        db.commit()
        db.refresh(organization)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Organization slug already exists") from exc
    return organization


@router.get("/{organization_id}", response_model=OrganizationOut, summary="Get an organization")
def get_organization(organization_id: UUID, user: CurrentUser, db: Session = Depends(get_db)):
    require_organization_role(db, user, organization_id)
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization


@router.get("/{organization_id}/members", response_model=list[OrganizationMemberOut], summary="List organization members")
def list_organization_members(organization_id: UUID, user: CurrentUser, db: Session = Depends(get_db)):
    require_organization_role(db, user, organization_id, ORG_ADMINS)
    return db.scalars(
        select(OrganizationMembership)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.user_subject)
    ).all()


@router.post("/{organization_id}/members", response_model=OrganizationMemberOut, status_code=201, summary="Add or update an organization member")
def upsert_organization_member(
    organization_id: UUID, payload: OrganizationMemberCreate, user: CurrentUser, db: Session = Depends(get_db)
):
    actor_role = require_organization_role(db, user, organization_id, ORG_ADMINS)
    if actor_role != "owner" and payload.role in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Only an organization owner can assign owner or admin roles")
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_subject == payload.user_subject,
        )
    )
    if membership is not None and membership.role in {"owner", "admin"} and actor_role != "owner":
        raise HTTPException(status_code=403, detail="Only an organization owner can change owner/admin memberships")
    if membership is None:
        membership = OrganizationMembership(
            organization_id=organization_id, user_subject=payload.user_subject, role=payload.role
        )
        db.add(membership)
    else:
        membership.role = payload.role
    db.commit()
    db.refresh(membership)
    return membership


@router.get("/{organization_id}/projects", response_model=list[ProjectListItem], summary="List accessible projects")
def list_projects(organization_id: UUID, user: CurrentUser, db: Session = Depends(get_db)):
    org_role = require_organization_role(db, user, organization_id)
    if org_role in ORG_ADMINS:
        projects = db.scalars(
            select(Project).where(Project.organization_id == organization_id).order_by(Project.name)
        ).all()
        return [{**ProjectOut.model_validate(project).model_dump(), "role": "org_admin"} for project in projects]

    rows = db.execute(
        select(Project, ProjectMembership.role)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(
            Project.organization_id == organization_id,
            ProjectMembership.user_subject == user.subject,
        )
        .order_by(Project.name)
    ).all()
    return [
        {**ProjectOut.model_validate(project).model_dump(), "role": "viewer" if org_role == "viewer" else role}
        for project, role in rows
    ]


@router.post("/{organization_id}/projects", response_model=ProjectOut, status_code=201, summary="Create a project")
def create_project(
    organization_id: UUID, payload: ProjectCreate, user: CurrentUser, db: Session = Depends(get_db)
):
    require_organization_role(db, user, organization_id, ORG_ADMINS)
    project = Project(
        organization_id=organization_id,
        name=payload.name.strip(),
        key=payload.key,
        description=payload.description,
        created_by_subject=user.subject,
    )
    db.add(project)
    try:
        db.flush()
        db.add(ProjectMembership(project_id=project.id, user_subject=user.subject, role="project_owner"))
        db.commit()
        db.refresh(project)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Project key already exists in this organization") from exc
    return project


@router.get("/{organization_id}/projects/{project_id}", response_model=ProjectOut, summary="Get a project")
def get_project(
    organization_id: UUID, project_id: UUID, user: CurrentUser, db: Session = Depends(get_db)
):
    require_project_role(db, user, organization_id, project_id)
    return db.get(Project, project_id)


@router.get("/{organization_id}/projects/{project_id}/members", response_model=list[ProjectMemberOut], summary="List project members")
def list_project_members(
    organization_id: UUID, project_id: UUID, user: CurrentUser, db: Session = Depends(get_db)
):
    require_project_role(db, user, organization_id, project_id, PROJECT_MANAGERS)
    return db.scalars(
        select(ProjectMembership)
        .where(ProjectMembership.project_id == project_id)
        .order_by(ProjectMembership.user_subject)
    ).all()


@router.post("/{organization_id}/projects/{project_id}/members", response_model=ProjectMemberOut, status_code=201, summary="Add or update a project member")
def upsert_project_member(
    organization_id: UUID,
    project_id: UUID,
    payload: ProjectMemberCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    actor_role = require_project_role(db, user, organization_id, project_id, PROJECT_MANAGERS)
    target_org_role = db.scalar(
        select(OrganizationMembership.role).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_subject == payload.user_subject,
        )
    )
    if target_org_role is None:
        raise HTTPException(status_code=422, detail="Project members must first belong to the organization")
    if target_org_role == "viewer" and payload.role != "viewer":
        raise HTTPException(status_code=422, detail="Organization viewers cannot receive elevated project roles")
    if payload.role in {"project_owner", "project_manager"} and actor_role not in {"org_admin", "project_owner"}:
        raise HTTPException(status_code=403, detail="Only an organization admin or project owner can assign manager roles")

    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_subject == payload.user_subject,
        )
    )
    if membership is not None and membership.role in {"project_owner", "project_manager"} and actor_role not in {"org_admin", "project_owner"}:
        raise HTTPException(status_code=403, detail="Only an organization admin or project owner can change manager memberships")
    if membership is None:
        membership = ProjectMembership(
            project_id=project_id, user_subject=payload.user_subject, role=payload.role
        )
        db.add(membership)
    else:
        membership.role = payload.role
    db.commit()
    db.refresh(membership)
    return membership
