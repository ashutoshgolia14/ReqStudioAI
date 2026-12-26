from fastapi import APIRouter
from app.core.security import CurrentUser
router = APIRouter(prefix="/auth", tags=["Identity and access"])

@router.get("/me", summary="Current authenticated user")
def current_user(user: CurrentUser) -> dict[str, object]:
    return {"subject": user.subject, "username": user.username, "email": user.email,
            "roles": sorted(user.roles), "groups": sorted(user.groups)}
