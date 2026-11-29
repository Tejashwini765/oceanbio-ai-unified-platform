"""Authentication and security utilities for the OceanBio AI Platform.

Provides:
- PBKDF2-HMAC-SHA256 password hashing with random salt and constant-time verification.
- Cryptographically signed URL-safe session and bearer tokens via itsdangerous.
- FastAPI dependency for resolving current authenticated user.
"""

import os
import hmac
import hashlib
from typing import Optional
from datetime import datetime, timezone
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import setup_logger
from app.db.session import get_db
from app.models.user import User

logger = setup_logger(__name__)

# Token serializers
_token_serializer = URLSafeTimedSerializer(
    secret_key=settings.AUTH_SECRET_KEY,
    salt="oceanbio-access-token",
)

_reset_serializer = URLSafeTimedSerializer(
    secret_key=settings.PASSWORD_RESET_SECRET_KEY,
    salt="oceanbio-password-reset",
)

# Optional Bearer HTTP scheme
security_bearer = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hashes a plain-text password using PBKDF2-HMAC-SHA256 with a unique random salt."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    salt = os.urandom(16)
    iterations = 100_000
    derived = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain-text password against a stored PBKDF2-HMAC-SHA256 hash using constant-time comparison."""
    if not plain_password or not hashed_password:
        return False
    try:
        parts = hashed_password.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
        computed = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(computed, expected)
    except Exception as exc:
        logger.warning("Password verification failed with exception: %s", exc)
        return False


def create_access_token(user_id: int, email: str, role: str) -> str:
    """Generates a cryptographically signed URL-safe bearer token."""
    payload = {
        "user_id": user_id,
        "email": email,
        "role": role,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return _token_serializer.dumps(payload)


def verify_access_token(token: str) -> Optional[dict]:
    """Validates and decodes an access token within the expiration window."""
    try:
        max_age_seconds = settings.AUTH_TOKEN_EXPIRE_HOURS * 3600
        payload = _token_serializer.loads(token, max_age=max_age_seconds)
        return payload
    except (SignatureExpired, BadSignature) as exc:
        logger.debug("Token validation failed: %s", exc)
        return None


def create_password_reset_token(email: str) -> str:
    """Creates a 1-hour valid token for password reset."""
    return _reset_serializer.dumps({"email": email})


def verify_password_reset_token(token: str, max_age_seconds: int = 3600) -> Optional[str]:
    """Verifies a password reset token and returns the associated email."""
    try:
        data = _reset_serializer.loads(token, max_age=max_age_seconds)
        return data.get("email")
    except (SignatureExpired, BadSignature):
        return None


def get_current_user_optional(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Retrieves authenticated User if a valid Bearer token is present, else None."""
    if not auth or not auth.credentials:
        return None

    payload = verify_access_token(auth.credentials)
    if not payload:
        return None

    user_id = payload.get("user_id")
    if not user_id:
        return None

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    return user


def get_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Strict dependency requiring an authenticated active user."""
    if not auth or not auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = verify_access_token(auth.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("user_id")
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first() if user_id else None

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account not found or deactivated.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user
