from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError, PyJWTError
from app.core.config import get_settings

bearer_scheme = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class Principal:
    subject: str
    username: str | None
    email: str | None
    roles: frozenset[str]
    groups: frozenset[str]

@lru_cache
def get_jwks_client() -> PyJWKClient:
    return PyJWKClient(get_settings().keycloak_jwks_url, cache_keys=True, lifespan=300)

def decode_access_token(token: str) -> dict:
    settings = get_settings()
    key = get_jwks_client().get_signing_key_from_jwt(token)
    claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=settings.keycloak_issuer,
                        options={"verify_aud": False}, leeway=30)
    if claims.get("azp") != settings.keycloak_client_id or claims.get("typ") != "Bearer":
        raise jwt.InvalidTokenError("Token is not an authorized ReqStudio access token")
    return claims

def principal_from_claims(claims: dict) -> Principal:
    return Principal(subject=claims["sub"], username=claims.get("preferred_username"),
        email=claims.get("email"),
        roles=frozenset(str(x) for x in claims.get("realm_access", {}).get("roles", [])),
        groups=frozenset(str(x) for x in claims.get("groups", [])))

def get_current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]) -> Principal:
    if credentials is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        return principal_from_claims(decode_access_token(credentials.credentials))
    except (PyJWTError, PyJWKClientError, KeyError, ValueError) as exc:
        raise HTTPException(401, "Invalid or expired access token",
                            headers={"WWW-Authenticate": "Bearer"}) from exc

CurrentUser = Annotated[Principal, Depends(get_current_user)]

def has_organization_role(user: Principal, org_id: str, allowed: set[str]) -> bool:
    prefix = f"/orgs/{org_id}/roles/"
    return any(g.startswith(prefix) and g.removeprefix(prefix) in allowed for g in user.groups)

def has_project_role(user: Principal, org_id: str, project_id: str, allowed: set[str]) -> bool:
    prefix = f"/orgs/{org_id}/projects/{project_id}/roles/"
    return any(g.startswith(prefix) and g.removeprefix(prefix) in allowed for g in user.groups)

def require_organization_role(org_id: str, allowed: set[str]):
    def check(user: CurrentUser) -> Principal:
        if not has_organization_role(user, org_id, allowed):
            raise HTTPException(403, "Organization access denied")
        return user
    return check

def require_project_role(org_id: str, project_id: str, allowed: set[str]):
    def check(user: CurrentUser) -> Principal:
        if not has_project_role(user, org_id, project_id, allowed):
            raise HTTPException(403, "Project access denied")
        return user
    return check
