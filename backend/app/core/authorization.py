from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import Principal
from app.models import OrganizationMembership, Project, ProjectMembership


def organization_role(db: Session, user: Principal, organization_id: UUID) -> str | None:
    return db.scalar(
        select(OrganizationMembership.role).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_subject == user.subject,
        )
    )


def require_organization_role(
    db: Session, user: Principal, organization_id: UUID, allowed_roles: set[str] | None = None
) -> str:
    role = organization_role(db, user, organization_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    if allowed_roles is not None and role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Organization permission denied")
    return role


def require_project_role(
    db: Session,
    user: Principal,
    organization_id: UUID,
    project_id: UUID,
    allowed_roles: set[str] | None = None,
) -> str:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.organization_id == organization_id)
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    org_role = organization_role(db, user, organization_id)
    if org_role is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if org_role in {"owner", "admin"}:
        effective_role = "org_admin"
    else:
        project_role = db.scalar(
            select(ProjectMembership.role).where(
                ProjectMembership.project_id == project_id,
                ProjectMembership.user_subject == user.subject,
            )
        )
        if project_role is None:
            raise HTTPException(status_code=404, detail="Project not found")
        # Organization-level viewer restrictions cannot be elevated by a project role.
        effective_role = "viewer" if org_role == "viewer" else project_role

    if allowed_roles is not None and effective_role not in allowed_roles and effective_role != "org_admin":
        raise HTTPException(status_code=403, detail="Project permission denied")
    return effective_role
