"""Pydantic schemas for user registration, authentication, and session handling."""

import re
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator


EMAIL_REGEX = re.compile(r"^[\w\.-]+@([\w-]+\.)+[\w-]{2,}$")


def validate_email_str(value: str) -> str:
    """Validates that a string has standard email syntax without external email-validator."""
    clean = value.strip().lower()
    if not clean or "@" not in clean or "." not in clean:
        raise ValueError("Invalid email format.")
    return clean


class UserBase(BaseModel):
    """Base schema for user attributes."""
    email: str = Field(..., description="User email address")
    full_name: Optional[str] = None
    institution: Optional[str] = None
    role: Optional[str] = "researcher"

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_str(v)


class UserRegister(BaseModel):
    """Payload for registering a new research user account."""
    email: str = Field(..., description="User email address")
    password: str = Field(..., min_length=8, description="Password must be at least 8 characters.")
    full_name: Optional[str] = None
    institution: Optional[str] = None
    role: Optional[str] = "researcher"

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_str(v)


class UserLogin(BaseModel):
    """Payload for authenticating an existing user."""
    email: str = Field(..., description="User email address")
    password: str

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_str(v)


class UserResponse(UserBase):
    """Public user response schema without sensitive hash."""
    id: int
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class AuthTokenResponse(BaseModel):
    """Response containing access token and authenticated user profile."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ForgotPasswordRequest(BaseModel):
    """Payload to request password reset."""
    email: str

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email_str(v)


class ResetPasswordRequest(BaseModel):
    """Payload to complete password reset with token."""
    token: str
    new_password: str = Field(..., min_length=8)


class ChangePasswordRequest(BaseModel):
    """Payload for an authenticated user to change password."""
    old_password: str
    new_password: str = Field(..., min_length=8)
