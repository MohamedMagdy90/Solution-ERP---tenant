"""
Common dependencies for API endpoints.
Provides database sessions, authentication, and authorization.
"""

from typing import AsyncGenerator, Optional, Dict, Any
from datetime import datetime, timedelta
import logging

from fastapi import Depends, HTTPException, status, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import db_manager
from app.models.tenant import SuperAdmin, TenantAPIKey
from app.utils.security import verify_password, verify_api_key
import hashlib

logger = logging.getLogger(__name__)
settings = get_settings()

# Security scheme for JWT Bearer tokens
security = HTTPBearer()


async def get_master_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get master database session.
    Yields an async SQLAlchemy session and ensures cleanup.
    """
    async with db_manager.get_master_session() as session:
        try:
            yield session
        except Exception as e:
            await session.rollback()
            logger.error(f"Database error in request: {e}")
            raise
        finally:
            await session.close()


async def get_tenant_db(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get tenant-specific database session.

    Args:
        tenant_id: The tenant identifier

    Yields:
        AsyncSession for the tenant's database
    """
    async with db_manager.get_tenant_session(tenant_id) as session:
        try:
            yield session
        except Exception as e:
            await session.rollback()
            logger.error(f"Tenant database error for {tenant_id}: {e}")
            raise
        finally:
            await session.close()


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token.

    Args:
        data: The payload data
        expires_delta: Optional expiration time delta

    Returns:
        Encoded JWT token
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "access"
    })

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )
    return encoded_jwt


def create_refresh_token(data: Dict[str, Any]) -> str:
    """
    Create a JWT refresh token with longer expiration.

    Args:
        data: The payload data

    Returns:
        Encoded JWT refresh token
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "refresh"
    })

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )
    return encoded_jwt


async def decode_token(token: str) -> Dict[str, Any]:
    """
    Decode and validate a JWT token.

    Args:
        token: The JWT token string

    Returns:
        Decoded token payload

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError as e:
        logger.error(f"JWT decode error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_master_db)
) -> SuperAdmin:
    """
    Get the current authenticated user from JWT token.

    Args:
        credentials: The authorization credentials containing the token
        db: Database session

    Returns:
        Current authenticated SuperAdmin user

    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials

    try:
        payload = await decode_token(token)

        # Check token type
        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type"
            )

        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )

        # Get user from database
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

        return user

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Authentication error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )


async def get_current_super_admin(
    current_user: SuperAdmin = Depends(get_current_user)
) -> SuperAdmin:
    """
    Verify that the current user is a super admin.

    Args:
        current_user: The authenticated user

    Returns:
        The super admin user

    Raises:
        HTTPException: If user is not a super admin
    """
    if not current_user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin access required"
        )

    return current_user


async def verify_api_key_header(
    x_api_key: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_master_db)
) -> Optional[TenantAPIKey]:
    """
    Verify API key from request header.

    Args:
        x_api_key: API key from X-API-Key header
        db: Database session

    Returns:
        TenantAPIKey object if valid, None otherwise
    """
    if not x_api_key:
        return None

    try:
        # Hash the provided API key for comparison
        key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()

        # Find the API key in database
        result = await db.execute(
            select(TenantAPIKey).where(
                TenantAPIKey.key_hash == key_hash,
                TenantAPIKey.is_active == True
            )
        )
        api_key_obj = result.scalar_one_or_none()

        if api_key_obj:
            # Check if key has expired
            if api_key_obj.expires_at and api_key_obj.expires_at < datetime.utcnow():
                api_key_obj.is_active = False
                await db.commit()
                return None

            # Update last used timestamp
            api_key_obj.last_used_at = datetime.utcnow()
            api_key_obj.usage_count += 1
            await db.commit()

            return api_key_obj

        return None

    except Exception as e:
        logger.error(f"API key verification error: {e}")
        return None


async def get_current_tenant_from_api_key(
    api_key: Optional[TenantAPIKey] = Depends(verify_api_key_header)
) -> Optional[str]:
    """
    Get tenant ID from API key authentication.

    Args:
        api_key: Verified API key object

    Returns:
        Tenant ID if authenticated via API key
    """
    if api_key:
        return str(api_key.tenant_id)
    return None


class RateLimitDep:
    """
    Rate limiting dependency.
    Implements token bucket algorithm for rate limiting.
    """

    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.request_times: Dict[str, list] = {}

    async def __call__(self, request: Request) -> None:
        """
        Check if request should be rate limited.

        Args:
            request: The incoming request

        Raises:
            HTTPException: If rate limit exceeded
        """
        if not settings.RATE_LIMIT_ENABLED:
            return

        # Get client identifier (IP address)
        client_ip = request.client.host if request.client else "unknown"
        current_time = datetime.utcnow()

        # Initialize or get request times for this client
        if client_ip not in self.request_times:
            self.request_times[client_ip] = []

        # Remove requests older than 1 minute
        cutoff_time = current_time - timedelta(minutes=1)
        self.request_times[client_ip] = [
            t for t in self.request_times[client_ip]
            if t > cutoff_time
        ]

        # Check if limit exceeded
        if len(self.request_times[client_ip]) >= self.requests_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later."
            )

        # Add current request time
        self.request_times[client_ip].append(current_time)


# Create rate limiter instance
rate_limiter = RateLimitDep(requests_per_minute=settings.RATE_LIMIT_REQUESTS_PER_MINUTE)


class TenantContext:
    """
    Dependency to extract and validate tenant context from requests.
    """

    def __init__(self, require_tenant: bool = True):
        self.require_tenant = require_tenant

    async def __call__(
        self,
        request: Request,
        x_tenant_id: Optional[str] = Header(None),
        api_key: Optional[TenantAPIKey] = Depends(verify_api_key_header)
    ) -> Optional[str]:
        """
        Extract tenant ID from various sources.

        Priority:
        1. API key (if present)
        2. X-Tenant-ID header
        3. Subdomain from host

        Args:
            request: The incoming request
            x_tenant_id: Tenant ID from header
            api_key: Verified API key

        Returns:
            Tenant ID or None

        Raises:
            HTTPException: If tenant is required but not found
        """
        tenant_id = None

        # Check API key first (highest priority)
        if api_key:
            tenant_id = str(api_key.tenant_id)

        # Check header
        elif x_tenant_id:
            tenant_id = x_tenant_id

        # Check subdomain
        elif request.headers.get("host"):
            host = request.headers["host"]
            # Extract subdomain (e.g., "tenant1" from "tenant1.example.com")
            parts = host.split(".")
            if len(parts) > 2:
                tenant_id = parts[0]

        # Validate tenant exists (TODO: implement tenant validation)

        if self.require_tenant and not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tenant identification required"
            )

        return tenant_id


def get_tenant_context(require_tenant: bool = True) -> TenantContext:
    """
    Factory function to create tenant context dependency.

    Args:
        require_tenant: Whether tenant ID is required

    Returns:
        TenantContext dependency
    """
    return TenantContext(require_tenant=require_tenant)


class PaginationParams:
    """
    Common pagination parameters for list endpoints.
    """

    def __init__(
        self,
        page: int = 1,
        page_size: int = 50,
        sort_by: Optional[str] = None,
        sort_order: str = "asc"
    ):
        self.page = max(1, page)
        self.page_size = min(max(1, page_size), 100)  # Max 100 items per page
        self.sort_by = sort_by
        self.sort_order = sort_order.lower() if sort_order in ["asc", "desc"] else "asc"

        # Calculate offset
        self.offset = (self.page - 1) * self.page_size
        self.limit = self.page_size
