# Tenant and Project Data Model

**Artifact:** ReqStudio Core Platform — Tenant Data Model  
**Version:** 0.1  
**Status:** Initial implementation design  
**Baseline:** ReqStudio Technical Architecture v1.0

## 1. Purpose and boundary

This design establishes the first persisted multi-tenant foundation. Keycloak remains the identity provider and owns authentication credentials and user lifecycle. ReqStudio stores the Keycloak subject identifier as the external user reference and owns organization/project memberships and authorization decisions.

The model intentionally does not create a duplicate local user/password table.

## 2. Entities

| Entity | Purpose | Key constraints |
|---|---|---|
| Organization | Tenant boundary | Globally unique slug; active/suspended status |
| OrganizationMembership | User-to-organization role assignment | Unique organization + Keycloak subject |
| Project | Project owned by exactly one organization | Unique organization + project key |
| ProjectMembership | User-to-project role assignment | Unique project + Keycloak subject |

All primary identifiers are UUIDs. Organization-owned projects and memberships use foreign keys with cascading deletion at the database level. Organization/project deletion APIs are not included in this implementation slice.

## 3. Role sets

### Organization roles

- `owner`: full organization administration, including role assignment.
- `admin`: manage organization members and projects; cannot grant or modify owner/admin memberships.
- `member`: organization membership; project access requires an explicit project membership.
- `viewer`: organization membership; project access requires an explicit project membership and is capped at read-only regardless of any stale project role.

### Project roles

- `project_owner`: full project administration and project role assignment.
- `project_manager`: manage project team and project-level operations; cannot assign or modify project-owner/project-manager memberships.
- `engineer`: engineering authoring permissions, to be enforced by the Requirements/Engineering services.
- `reviewer`: review/comment permissions, to be enforced by the relevant services.
- `viewer`: read-only permissions, to be enforced by the relevant services.

Organization `owner` and `admin` have administrative access to all projects in their organization. Other organization members see only projects for which they have a project membership.

The role names are persisted as strings with database check constraints. This keeps the initial model readable while making role changes an explicit schema/API evolution.

## 4. Authorization invariants

1. A user must be an organization member before receiving a project membership.
2. Every project lookup is scoped by both `organization_id` and `project_id`.
3. Cross-organization access is denied by default.
4. Organization admins can administer projects in their organization; organization members cannot create projects.
5. Project access for non-admin organization members requires a project membership.
6. Only an organization owner can grant or modify organization owner/admin roles.
7. Only an organization admin or project owner can assign project-owner/project-manager roles.
8. Organization-level viewer restrictions cap project access at viewer.
9. Frontend visibility is not an authorization boundary; backend APIs enforce every access decision.

## 5. API surface introduced

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/organizations` | List organizations for the authenticated subject |
| POST | `/api/v1/organizations` | Create an organization and assign creator as owner |
| GET | `/api/v1/organizations/{organization_id}` | Read an organization subject to membership |
| GET/POST | `/api/v1/organizations/{organization_id}/members` | List and manage organization membership |
| GET/POST | `/api/v1/organizations/{organization_id}/projects` | List accessible projects and create projects |
| GET | `/api/v1/organizations/{organization_id}/projects/{project_id}` | Read a project subject to project access |
| GET/POST | `/api/v1/organizations/{organization_id}/projects/{project_id}/members` | List and manage project membership |

Membership management currently uses the Keycloak `sub` value (`user_subject`). Email invitations and user discovery/provisioning are intentionally deferred.

## 6. Persistence and migration

- SQLAlchemy 2.x models define the runtime persistence model.
- Alembic owns versioned database schema changes.
- The first migration creates the four entities and their unique/check/index constraints.
- The backend container applies `alembic upgrade head` before starting FastAPI.
- API tests use isolated in-memory SQLite databases; deployment remains PostgreSQL.

## 7. Deferred decisions and limitations

- Audit event schema and immutable audit history.
- PostgreSQL Row-Level Security as defence in depth.
- User invitation and provisioning workflow.
- Organization ownership transfer and safe organization/project archival APIs.
- Configurable/custom roles and permission mappings.
- Fine-grained permission matrix for engineering artifact operations.
- Membership change notifications and approval policies.

These items are not implied to be implemented by this version.
