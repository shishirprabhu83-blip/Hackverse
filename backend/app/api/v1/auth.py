from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    RefreshTokenRequest,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_tokens_for_user(user: User, app_settings: Settings) -> TokenResponse:
    access_token = create_access_token(
        subject=user.id,
        extra_claims={"username": user.username, "email": user.email},
    )
    refresh_token = create_refresh_token(subject=user.id)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=app_settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


def _authenticate_user(db: Session, identifier: str, password: str) -> User:
    normalized = identifier.strip()
    user = (
        db.query(User)
        .filter(
            or_(
                User.email == normalized.lower(),
                User.username == normalized,
            )
        )
        .first()
    )
    if user is None or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )
    return user


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: UserRegister,
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> TokenResponse:
    email_lower = str(payload.email).strip().lower()
    existing_email = db.query(User).filter(User.email == email_lower).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    existing_username = db.query(User).filter(User.username == payload.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This username is already taken.",
        )

    user = User(
        email=email_lower,
        username=payload.username,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        ) from exc
    db.refresh(user)
    return _issue_tokens_for_user(user, app_settings)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate via JSON credentials and obtain JWT tokens",
)
def login(
    payload: UserLogin,
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = _authenticate_user(db, payload.username_or_email, payload.password)
    return _issue_tokens_for_user(user, app_settings)


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="OAuth2 password flow login for Swagger UI Authorize button",
)
def login_oauth2_form(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = _authenticate_user(db, form_data.username, form_data.password)
    return _issue_tokens_for_user(user, app_settings)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access and refresh JWT tokens",
)
def refresh_tokens(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> TokenResponse:
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    user = db.query(User).filter(User.id == decoded["sub"]).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token subject.",
        )
    return _issue_tokens_for_user(user, app_settings)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user's profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
