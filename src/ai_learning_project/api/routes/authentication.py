from typing import Annotated

from fastapi import APIRouter, Depends

from ai_learning_project.api.auth import AuthenticatedUser, require_user

router = APIRouter(tags=["authentication"])


@router.get("/me", response_model=AuthenticatedUser)
def me(user: Annotated[AuthenticatedUser, Depends(require_user)]) -> AuthenticatedUser:
    """Show the verified identity used by the API."""
    return user
