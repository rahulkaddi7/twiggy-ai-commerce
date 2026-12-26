from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.dependencies import get_current_user
from app.schemas.user import UserOut, UserProfileUpdate
from app.services.auth_service import to_user_out, update_user_profile

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Retrieve the authenticated user's account and dietary profile."""
    return to_user_out(current_user)


@router.patch("/me", response_model=UserOut)
@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Update the authenticated user's delivery address, diet, allergens, or budget."""
    return update_user_profile(db, current_user, payload)
