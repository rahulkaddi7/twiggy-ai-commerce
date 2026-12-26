from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token
from app.db.models import User
from app.db.session import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def resolve_user_from_token(token: str | None, db: Session) -> User:
    """Validate a bearer token string and load the owning User with its profile."""
    if not token:
        raise AuthenticationError("Missing bearer token.")

    payload = decode_access_token(token)
    user_id = str(payload["sub"])

    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.id == user_id)
    )
    if user is None:
        raise AuthenticationError("User associated with token no longer exists.")
    return user


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency returning the authenticated user and profile."""
    return resolve_user_from_token(token, db)


def get_optional_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return authenticated user if Bearer token is provided, else None."""
    if not token:
        return None
    return resolve_user_from_token(token, db)
