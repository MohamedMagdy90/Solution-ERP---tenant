"""
Pydantic schemas for authentication API.
Provides request/response validation for auth endpoints.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, EmailStr, Field, constr, validator


# === LOGIN SCHEMAS ===

class LoginRequest(BaseModel):
    """Schema for login request."""

    email: EmailStr = Field(
        ...,
        description="User email address"
    )
    password: constr(min_length=1) = Field(
        ...,
        description="User password"
    )
    remember_me: bool = Field(
        False,
        description="Whether to extend token expiration"
    )


class LoginResponse(BaseModel):
    """Schema for login response."""

    access_token: str = Field(
        ...,
        description="JWT access token"
    )
    refresh_token: str = Field(
        ...,
        description="JWT refresh token"
    )
    token_type: str = Field(
        "bearer",
        description="Token type (always 'bearer')"
    )
    expires_in: int = Field(
        ...,
        description="Access token expiration time in seconds"
    )
    user: "UserResponse" = Field(
        ...,
        description="Current user information"
    )


# === TOKEN SCHEMAS ===

class RefreshTokenRequest(BaseModel):
    """Schema for refresh token request."""

    refresh_token: str = Field(
        ...,
        description="Valid refresh token"
    )


class RefreshTokenResponse(BaseModel):
    """Schema for refresh token response."""

    access_token: str = Field(
        ...,
        description="New JWT access token"
    )
    token_type: str = Field(
        "bearer",
        description="Token type (always 'bearer')"
    )
    expires_in: int = Field(
        ...,
        description="Access token expiration time in seconds"
    )


# === USER SCHEMAS ===

class UserResponse(BaseModel):
    """Schema for user information response."""

    id: str = Field(
        ...,
        description="User ID"
    )
    email: EmailStr = Field(
        ...,
        description="User email"
    )
    username: str = Field(
        ...,
        description="Username"
    )
    full_name: str = Field(
        ...,
        description="User full name"
    )
    is_super_admin: bool = Field(
        ...,
        description="Whether user is a super admin"
    )
    is_active: bool = Field(
        ...,
        description="Whether user account is active"
    )
    last_login_at: Optional[datetime] = Field(
        None,
        description="Last login timestamp"
    )
    permissions: Optional[Dict[str, bool]] = Field(
        None,
        description="User permissions"
    )

    class Config:
        orm_mode = True


# === PASSWORD SCHEMAS ===

class ChangePasswordRequest(BaseModel):
    """Schema for password change request."""

    current_password: constr(min_length=1) = Field(
        ...,
        description="Current password for verification"
    )
    new_password: constr(min_length=8) = Field(
        ...,
        description="New password (minimum 8 characters)"
    )
    confirm_password: constr(min_length=8) = Field(
        ...,
        description="Password confirmation"
    )

    @validator("confirm_password")
    def passwords_match(cls, v, values):
        """Validate that passwords match."""
        if "new_password" in values and v != values["new_password"]:
            raise ValueError("Passwords do not match")
        return v

    @validator("new_password")
    def password_strength(cls, v):
        """Validate password strength."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")

        # Check for at least one uppercase letter
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")

        # Check for at least one lowercase letter
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")

        # Check for at least one digit
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one number")

        # Check for at least one special character
        special_chars = "!@#$%^&*()_+-=[]{}|;:,.<>?"
        if not any(c in special_chars for c in v):
            raise ValueError("Password must contain at least one special character")

        return v


class ResetPasswordRequest(BaseModel):
    """Schema for password reset request."""

    email: EmailStr = Field(
        ...,
        description="Email address for password reset"
    )


class ResetPasswordConfirm(BaseModel):
    """Schema for password reset confirmation."""

    token: str = Field(
        ...,
        description="Password reset token from email"
    )
    new_password: constr(min_length=8) = Field(
        ...,
        description="New password (minimum 8 characters)"
    )
    confirm_password: constr(min_length=8) = Field(
        ...,
        description="Password confirmation"
    )

    @validator("confirm_password")
    def passwords_match(cls, v, values):
        """Validate that passwords match."""
        if "new_password" in values and v != values["new_password"]:
            raise ValueError("Passwords do not match")
        return v


# === SESSION SCHEMAS ===

class SessionInfo(BaseModel):
    """Schema for session information."""

    session_id: str = Field(
        ...,
        description="Session ID"
    )
    user_id: str = Field(
        ...,
        description="User ID"
    )
    ip_address: Optional[str] = Field(
        None,
        description="IP address of session"
    )
    user_agent: Optional[str] = Field(
        None,
        description="User agent string"
    )
    created_at: datetime = Field(
        ...,
        description="Session creation time"
    )
    last_activity: datetime = Field(
        ...,
        description="Last activity time"
    )
    expires_at: datetime = Field(
        ...,
        description="Session expiration time"
    )


class ActiveSessionsResponse(BaseModel):
    """Schema for active sessions response."""

    total: int = Field(
        ...,
        description="Total number of active sessions"
    )
    sessions: list[SessionInfo] = Field(
        ...,
        description="List of active sessions"
    )


# === MFA SCHEMAS ===

class MFASetupRequest(BaseModel):
    """Schema for MFA setup request."""

    password: str = Field(
        ...,
        description="Password for verification"
    )


class MFASetupResponse(BaseModel):
    """Schema for MFA setup response."""

    secret: str = Field(
        ...,
        description="MFA secret key"
    )
    qr_code: str = Field(
        ...,
        description="QR code as base64 image"
    )
    backup_codes: list[str] = Field(
        ...,
        description="Backup codes for recovery"
    )


class MFAVerifyRequest(BaseModel):
    """Schema for MFA verification request."""

    code: constr(min_length=6, max_length=6, regex="^[0-9]{6}$") = Field(
        ...,
        description="6-digit MFA code"
    )


class MFADisableRequest(BaseModel):
    """Schema for MFA disable request."""

    password: str = Field(
        ...,
        description="Password for verification"
    )
    code: constr(min_length=6, max_length=6, regex="^[0-9]{6}$") = Field(
        ...,
        description="Current MFA code for verification"
    )


# Update forward references
LoginResponse.update_forward_refs()
