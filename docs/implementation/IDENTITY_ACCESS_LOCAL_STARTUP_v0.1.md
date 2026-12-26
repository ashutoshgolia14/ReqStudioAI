# ReqStudio Identity, Access and Local Startup

**Artifact ID:** RS-IMP-02  
**Version:** 0.1  
**Status:** Implemented foundation; tenant provisioning and persistence pending

## Identity
- Keycloak is the OpenID Connect identity provider.
- The browser client uses Authorization Code Flow with PKCE (S256). No client secret is embedded in the frontend.
- The API validates RS256 access-token signatures using Keycloak JWKS, issuer, expiry, authorized party (azp), and bearer-token type.
- GET /api/v1/auth/me requires a valid bearer access token. Missing or invalid tokens return 401.

## Authorization contract
Keycloak group claims use these exact paths:
- Organization role: /orgs/{organization_id}/roles/{role}
- Project role: /orgs/{organization_id}/projects/{project_id}/roles/{role}

ReqStudio backend dependencies require_organization_role and require_project_role enforce exact tenant scope. The realm defines platform roles: platform_admin, org_admin, project_admin, engineer and viewer.

**Not yet implemented:** organization/project database entities, membership persistence and administration APIs, invitations, role assignment UI, audit history and migrations. Until then, administrators provision Keycloak groups manually. The helper dependencies are ready for protected service routes; health and platform metadata remain public.

## One-click local startup
Prerequisite: Docker Desktop on Windows/macOS or Docker Engine with Compose v2 on Linux.
- Windows: double-click start-reqstudio.bat.
- macOS/Linux: run ./start-reqstudio.sh.
- Stop: double-click stop-reqstudio.bat or run ./stop-reqstudio.sh.

The launcher creates .env from .env.example when missing, builds and starts the Compose stack, waits for API, UI and Keycloak, and opens the UI.

## Endpoints
| Component | URL |
|---|---|
| ReqStudio UI | http://localhost:8080 |
| Keycloak | http://localhost:8081 |
| Backend API docs | http://localhost:8000/docs |
| API readiness | http://localhost:8000/api/v1/health/ready |

Default local Keycloak bootstrap credentials are admin / change-me. Change them in .env before use beyond an isolated development machine.

## Verification
Backend tests cover bearer-token enforcement, principal mapping, invalid-token rejection and organization/project scope matching. CI runtime startup and browser checks remain in place. A full browser-to-Keycloak sign-in integration test is still pending.
