"""User registration, authentication, profile updates, and eval token creation."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User, UserProfile
from app.schemas.auth import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    SignupRequest,
    TokenResponse,
)
from app.schemas.user import UserOut, UserProfileOut, UserProfileUpdate
from app.services.delivery_service import resolve_coordinates


def to_user_out(user: User) -> UserOut:
    """Serialize a User + UserProfile ORM graph into UserOut."""
    profile_out = UserProfileOut.model_validate(user.profile) if user.profile is not None else None
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_eval_user=user.is_eval_user,
        profile=profile_out,
    )


def register_user(db: Session, payload: SignupRequest) -> TokenResponse:
    """Create a new user account with profile and return a bearer JWT."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    lat, lng = resolve_coordinates(payload.city, payload.lat, payload.lng)
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_eval_user=False,
    )
    profile = UserProfile(
        user=user,
        address=payload.address or f"City Center, {payload.city}",
        city=payload.city,
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
    )
    db.add_all([user, profile])
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    token = create_access_token(user_id=user.id, email=user.email, is_eval=False)
    return TokenResponse(access_token=token, user=to_user_out(user))


def authenticate_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Verify credentials and issue a bearer JWT."""
    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.email == payload.email)
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")

    token = create_access_token(user_id=user.id, email=user.email, is_eval=user.is_eval_user)
    return TokenResponse(access_token=token, user=to_user_out(user))


def update_user_profile(db: Session, user: User, payload: UserProfileUpdate) -> UserOut:
    """Update user name and profile fields, updating city centroid when city changes."""
    if payload.full_name is not None:
        user.full_name = payload.full_name

    profile = user.profile
    if profile is None:
        lat, lng = resolve_coordinates(payload.city or "Bengaluru", payload.lat, payload.lng)
        profile = UserProfile(user=user, city=payload.city or "Bengaluru", lat=lat, lng=lng)
        db.add(profile)

    city_changed = payload.city is not None and payload.city.strip().lower() != profile.city.strip().lower()
    if payload.city is not None:
        profile.city = payload.city
    if payload.address is not None:
        profile.address = payload.address
    if payload.lat is not None and payload.lng is not None:
        profile.lat = payload.lat
        profile.lng = payload.lng
    elif city_changed or profile.lat is None or profile.lng is None:
        profile.lat, profile.lng = resolve_coordinates(profile.city, None, None)

    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        profile.allergens = payload.allergens
    if payload.budget is not None:
        profile.budget = payload.budget

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return to_user_out(user)


def create_eval_user_token(db: Session, payload: EvalTokenRequest) -> EvalTokenResponse:
    """Provision a fresh isolated eval user for automated MCP/API test suites."""
    eval_hex = uuid.uuid4().hex
    lat, lng = resolve_coordinates(payload.city, None, None)
    user = User(
        email=f"eval-{eval_hex}@twiggy.local",
        password_hash=hash_password(eval_hex),
        full_name="Eval User",
        is_eval_user=True,
    )
    profile = UserProfile(
        user=user,
        address=payload.address or f"City Center, {payload.city}",
        city=payload.city,
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
    )
    db.add_all([user, profile])
    db.commit()

    token = create_access_token(user_id=user.id, email=user.email, is_eval=True)
    return EvalTokenResponse(
        token=token,
        user_id=user.id,
        city=profile.city,
        diet=profile.diet,
        allergens=profile.allergens,
        budget=profile.budget,
    )
