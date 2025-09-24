"""
Authentication API endpoints.
Handles super admin login, token refresh, and session management.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import secrets

from fastapi import APIRouter, Depends, HTTPException, status, Body, Response, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from pydantic import BaseModel, EmailStr, Field

from app.api.v1.deps import (
    get_master_db,
    get_current_user,
    create_access_token,
    create_refresh_token,
    decode_token,
    rate_limiter
)
from app.core.config import get_settings
from app.models.tenant import SuperAdmin, TenantAuditLog
from app.utils.security import verify_password, get_password_hash
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RefreshTokenRequest,
    RefreshTokenResponse,
    UserResponse,
    ChangePasswordRequest,
    ResetPasswordRequest,
    ResetPasswordConfirm
)

logger = logging.getLogger(__name__)
settings = get_settings()

# Create router
router = APIRouter()


# === TOKEN BLACKLIST (In production, use Redis) ===
# This is a simple in-memory blacklist for development
token_blacklist = set()


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Login as super admin",
    dependencies=[Depends(rate_limiter)]
)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    request: Request = None,
    db: AsyncSession = Depends(get_master_db)
) -> LoginResponse:
    """
    Authenticate super admin and receive access tokens.

    The endpoint accepts standard OAuth2 password flow:
    - username: Email address
    - password: User password

    Returns:
    - access_token: JWT token for API access (expires in 30 minutes)
    - refresh_token: JWT token for refreshing access (expires in 7 days)
    - token_type: Always "bearer"
    """
    try:
        # Find user by email (username field contains email)
        result = await db.execute(
            select(SuperAdmin).where(
                SuperAdmin.email == form_data.username.lower()
            )
        )
        user = result.scalar_one_or_none()

        # Check if user exists and is active
        if not user:
            # Log failed attempt for security monitoring
            logger.warning(f"Failed login attempt for non-existent user: {form_data.username}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check if account is locked
        if user.is_locked:
            logger.warning(f"Login attempt for locked account: {user.email}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is locked. Please contact support.",
            )

        # Check if user is active
        if not user.is_active:
            logger.warning(f"Login attempt for inactive account: {user.email}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive. Please contact support.",
            )

        # Verify password
        if not verify_password(form_data.password, user.password_hash):
            # Increment failed login attempts
            user.failed_login_attempts += 1

            # Lock account after 5 failed attempts
            if user.failed_login_attempts >= 5:
                user.locked_until = datetime.utcnow() + timedelta(hours=1)
                user.is_active = False
                logger.warning(f"Account locked due to failed attempts: {user.email}")

            await db.commit()

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Reset failed login attempts on successful login
        user.failed_login_attempts = 0
        user.locked_until = None

        # Update last login information
        user.last_login_at = datetime.utcnow()
        if request and request.client:
            user.last_login_ip = request.client.host

        # Create tokens
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": str(user.id), "email": user.email},
            expires_delta=access_token_expires
        )

        refresh_token = create_refresh_token(
            data={"sub": str(user.id), "email": user.email}
        )

        # Create audit log for login
        audit_log = TenantAuditLog(
            tenant_id=None,  # System-level audit
            action="super_admin_login",
            category="security",
            description=f"Super admin {user.email} logged in",
            performed_by=user.email,
            ip_address=request.client.host if request and request.client else None,
            metadata={
                "user_id": str(user.id),
                "login_time": datetime.utcnow().isoformat()
            }
        )
        db.add(audit_log)

        # Commit changes
        await db.commit()

        # Return tokens
        return LoginResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Convert to seconds
            user=UserResponse(
                id=str(user.id),
                email=user.email,
                username=user.username,
                full_name=user.full_name,
                is_super_admin=user.is_super_admin,
                is_active=user.is_active,
                last_login_at=user.last_login_at
            )
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed due to server error"
        )


@router.post(
    "/refresh",
    response_model=RefreshTokenResponse,
    summary="Refresh access token",
    dependencies=[Depends(rate_limiter)]
)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_master_db)
) -> RefreshTokenResponse:
    """
    Refresh an expired access token using a refresh token.

    Requires:
    - refresh_token: Valid refresh token

    Returns:
    - access_token: New JWT access token
    - token_type: Always "bearer"
    """
    try:
        # Decode refresh token
        payload = await decode_token(refresh_data.refresh_token)

        # Verify token type
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type"
            )

        # Check if token is blacklisted
        if refresh_data.refresh_token in token_blacklist:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked"
            )

        # Get user
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )

        # Verify user still exists and is active
        result = await db.execute(
            select(SuperAdmin).where(
                SuperAdmin.id == user_id,
                SuperAdmin.is_active == True
            )
        )
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive"
            )

        # Create new access token
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        new_access_token = create_access_token(
            data={"sub": str(user.id), "email": user.email},
            expires_delta=access_token_expires
        )

        return RefreshTokenResponse(
            access_token=new_access_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token refresh error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Logout and invalidate tokens",
    dependencies=[Depends(rate_limiter)]
)
async def logout(
    refresh_token: Optional[str] = Body(None, embed=True),
    current_user: SuperAdmin = Depends(get_current_user),
    db: AsyncSession = Depends(get_master_db)
) -> None:
    """
    Logout the current user and invalidate tokens.

    Options:
    - Provide refresh_token to blacklist it
    - Access token is invalidated by expiration

    Note: In production, use Redis for token blacklist
    """
    try:
        # Add refresh token to blacklist if provided
        if refresh_token:
            token_blacklist.add(refresh_token)

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=None,
            action="super_admin_logout",
            category="security",
            description=f"Super admin {current_user.email} logged out",
            performed_by=current_user.email,
            metadata={
                "user_id": str(current_user.id),
                "logout_time": datetime.utcnow().isoformat()
            }
        )
        db.add(audit_log)
        await db.commit()

        # TODO: In production, invalidate all user sessions in cache

    except Exception as e:
        logger.error(f"Logout error: {e}")
        # Don't raise error on logout - always succeed


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user info",
    dependencies=[Depends(rate_limiter)]
)
async def get_current_user_info(
    current_user: SuperAdmin = Depends(get_current_user)
) -> UserResponse:
    """
    Get information about the currently authenticated user.

    Returns user profile and permissions.
    """
    return UserResponse(
        id=str(current_user.id),
        email=current_user.email,
        username=current_user.username,
        full_name=current_user.full_name,
        is_super_admin=current_user.is_super_admin,
        is_active=current_user.is_active,
        last_login_at=current_user.last_login_at,
        permissions={
            "can_create_tenants": current_user.can_create_tenants,
            "can_delete_tenants": current_user.can_delete_tenants,
            "can_access_billing": current_user.can_access_billing,
            "can_access_all_tenants": current_user.can_access_all_tenants
        }
    )


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change password",
    dependencies=[Depends(rate_limiter)]
)
async def change_password(
    password_data: ChangePasswordRequest,
    current_user: SuperAdmin = Depends(get_current_user),
    db: AsyncSession = Depends(get_master_db)
) -> None:
    """
    Change the password for the current user.

    Requires:
    - current_password: Current password for verification
    - new_password: New password (min 8 characters)
    """
    try:
        # Verify current password
        if not verify_password(password_data.current_password, current_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect"
            )

        # Validate new password strength
        if len(password_data.new_password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 8 characters long"
            )

        # Check if new password is different
        if password_data.current_password == password_data.new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must be different from current password"
            )

        # Update password
        current_user.password_hash = get_password_hash(password_data.new_password)
        current_user.updated_at = datetime.utcnow()

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=None,
            action="password_changed",
            category="security",
            description=f"Password changed for {current_user.email}",
            performed_by=current_user.email,
            metadata={
                "user_id": str(current_user.id),
                "change_time": datetime.utcnow().isoformat()
            }
        )
        db.add(audit_log)

        # Commit changes
        await db.commit()

        # TODO: Invalidate all existing sessions for security

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Password change error: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to change password"
        )


@router.post(
    "/reset-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Request password reset",
    dependencies=[Depends(rate_limiter)]
)
async def request_password_reset(
    reset_data: ResetPasswordRequest,
    request: Request = None,
    db: AsyncSession = Depends(get_master_db)
) -> None:
    """
    Request a password reset token.

    A reset link will be sent to the email if it exists.
    Always returns success to prevent email enumeration.
    """
    try:
        # Find user by email
        result = await db.execute(
            select(SuperAdmin).where(
                SuperAdmin.email == reset_data.email.lower()
            )
        )
        user = result.scalar_one_or_none()

        if user and user.is_active:
            # Generate reset token
            reset_token = secrets.token_urlsafe(32)
            reset_token_hash = get_password_hash(reset_token)

            # Store token hash and expiration
            user.reset_token_hash = reset_token_hash
            user.reset_token_expires_at = datetime.utcnow() + timedelta(hours=1)

            # Create audit log
            audit_log = TenantAuditLog(
                tenant_id=None,
                action="password_reset_requested",
                category="security",
                description=f"Password reset requested for {user.email}",
                performed_by=user.email,
                ip_address=request.client.host if request and request.client else None,
                metadata={
                    "user_id": str(user.id),
                    "request_time": datetime.utcnow().isoformat()
                }
            )
            db.add(audit_log)

            await db.commit()

            # TODO: Send reset email with token
            # reset_url = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
            logger.info(f"Password reset token generated for {user.email}")

        # Always return success to prevent email enumeration

    except Exception as e:
        logger.error(f"Password reset request error: {e}")
        # Don't expose errors to prevent information leakage


@router.post(
    "/reset-password/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Confirm password reset",
    dependencies=[Depends(rate_limiter)]
)
async def confirm_password_reset(
    confirm_data: ResetPasswordConfirm,
    db: AsyncSession = Depends(get_master_db)
) -> None:
    """
    Confirm password reset with token and set new password.

    Requires:
    - token: Reset token from email
    - new_password: New password (min 8 characters)
    """
    try:
        # Find user with matching token (we need to check all users)
        result = await db.execute(
            select(SuperAdmin).where(
                SuperAdmin.reset_token_hash.isnot(None),
                SuperAdmin.reset_token_expires_at > datetime.utcnow()
            )
        )
        users = result.scalars().all()

        # Find matching user by verifying token
        matching_user = None
        for user in users:
            if verify_password(confirm_data.token, user.reset_token_hash):
                matching_user = user
                break

        if not matching_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )

        # Validate new password
        if len(confirm_data.new_password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 8 characters long"
            )

        # Update password and clear reset token
        matching_user.password_hash = get_password_hash(confirm_data.new_password)
        matching_user.reset_token_hash = None
        matching_user.reset_token_expires_at = None
        matching_user.failed_login_attempts = 0
        matching_user.locked_until = None
        matching_user.updated_at = datetime.utcnow()

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=None,
            action="password_reset_completed",
            category="security",
            description=f"Password reset completed for {matching_user.email}",
            performed_by=matching_user.email,
            metadata={
                "user_id": str(matching_user.id),
                "reset_time": datetime.utcnow().isoformat()
            }
        )
        db.add(audit_log)

        await db.commit()

        # TODO: Send confirmation email
        # TODO: Invalidate all existing sessions

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Password reset confirmation error: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset password"
        )
