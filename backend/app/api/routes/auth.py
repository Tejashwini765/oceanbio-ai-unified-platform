"""Authentication and session management API routes for OceanBio.AI platform."""

from datetime import datetime, timezone
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import (
    UserRegister,
    UserLogin,
    UserResponse,
    AuthTokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
)
from app.core.auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_password_reset_token,
    verify_password_reset_token,
    get_current_user,
)

logger = setup_logger(__name__)

router = APIRouter()


@router.get("/status", response_model=Dict[str, Any], summary="Check platform authentication state")
def auth_status(db: Session = Depends(get_db)):
    """Reports whether any accounts currently exist on the platform."""
    user_count = db.query(User).count()
    return {
        "has_users": user_count > 0,
        "total_users": user_count,
        "auth_enabled": True,
    }


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new research or administrator account",
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    """Registers a new platform user with securely hashed credentials.
    
    If no users exist yet in the database, the first user is granted 'admin' privileges.
    """
    clean_email = payload.email.lower().strip()

    # Check for existing user
    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address is already registered.",
        )

    # First user gets admin, otherwise default to researcher
    total_users = db.query(User).count()
    assigned_role = "admin" if total_users == 0 else (payload.role or "researcher")

    new_user = User(
        email=clean_email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name or clean_email.split("@")[0].capitalize(),
        institution=payload.institution,
        role=assigned_role,
        is_active=True,
        created_at=datetime.now(timezone.utc),
        last_login_at=datetime.now(timezone.utc),
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    logger.info("Created user account ID=%d (%s) with role=%s", new_user.id, new_user.email, new_user.role)

    token = create_access_token(user_id=new_user.id, email=new_user.email, role=new_user.role)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(new_user),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Authenticate user and obtain bearer access token",
)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    """Validates user credentials against PBKDF2 hash and issues an access token."""
    clean_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == clean_email).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Retrieve authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)):
    """Returns the authenticated profile of the bearer token holder."""
    return UserResponse.model_validate(current_user)


@router.post(
    "/logout",
    summary="Terminate platform session",
)
def logout(current_user: User = Depends(get_current_user)):
    """Confirms user logout and informs client to clear token."""
    return {
        "status": "ok",
        "message": f"Successfully logged out user {current_user.email}",
    }


@router.post(
    "/forgot-password",
    summary="Initiate password recovery",
)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Generates a secure password reset token for the specified user."""
    clean_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == clean_email).first()

    # Generic response for security to avoid email enumeration
    if not user:
        return {
            "status": "ok",
            "message": "If this email is registered, password reset instructions have been generated.",
        }

    reset_token = create_password_reset_token(clean_email)
    logger.info("Password reset token generated for %s", clean_email)

    return {
        "status": "ok",
        "message": "Password reset token generated successfully.",
        "reset_token": reset_token,
    }


@router.post(
    "/reset-password",
    summary="Complete password reset with verification token",
)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Verifies reset token and updates the user's password."""
    email = verify_password_reset_token(payload.token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid or has expired.",
        )

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated user account not found.",
        )

    user.hashed_password = hash_password(payload.new_password)
    db.commit()

    logger.info("Password successfully reset for user %s", email)
    return {
        "status": "ok",
        "message": "Password has been successfully updated. You may now log in.",
    }


@router.post(
    "/change-password",
    summary="Change password for authenticated user",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allows an authenticated user to change their current password."""
    if not verify_password(payload.old_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password verification failed.",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()

    return {
        "status": "ok",
        "message": "Password updated successfully.",
    }
