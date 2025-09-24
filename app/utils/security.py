"""
Security utilities for authentication and authorization.
Handles password hashing, JWT tokens, and API key management.
"""

import secrets
import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Union
import logging

from jose import JWTError, jwt
from passlib.context import CryptContext
from passlib.hash import argon2, bcrypt

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Password hashing context
pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    default="argon2",
    argon2__rounds=4,
    argon2__memory_cost=65536,
    argon2__parallelism=2,
    bcrypt__rounds=settings.BCRYPT_ROUNDS
)


# === PASSWORD HASHING ===

def hash_password(password: str) -> str:
    """
    Hash a password using Argon2 (preferred) with bcrypt fallback.
    Argon2 is more secure against GPU attacks.
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash.
    Supports both Argon2 and bcrypt for backward compatibility.
    """
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception as e:
        logger.error(f"Password verification failed: {e}")
        return False


def needs_rehash(hashed_password: str) -> bool:
    """
    Check if password hash needs to be updated.
    Used to migrate from older hashing algorithms.
    """
    return pwd_context.needs_update(hashed_password)


# === JWT TOKEN MANAGEMENT ===

def create_access_token(
    subject: Union[str, Dict[str, Any]],
    expires_delta: Optional[timedelta] = None,
    additional_claims: Optional[Dict[str, Any]] = None
) -> str:
    """
    Create a JWT access token.

    Args:
        subject: Token subject (usually user ID or email)
        expires_delta: Token expiration time
        additional_claims: Additional claims to include in token

    Returns:
        Encoded JWT token
    """
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + settings.access_token_expire_timedelta

    to_encode = {
        "exp": expire,
        "iat": datetime.utcnow(),
        "sub": str(subject),
        "type": "access"
    }

    if additional_claims:
        to_encode.update(additional_claims)

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )

    return encoded_jwt


def create_refresh_token(
    subject: Union[str, Dict[str, Any]],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT refresh token.

    Args:
        subject: Token subject (usually user ID)
        expires_delta: Token expiration time

    Returns:
        Encoded JWT refresh token
    """
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + settings.refresh_token_expire_timedelta

    to_encode = {
        "exp": expire,
        "iat": datetime.utcnow(),
        "sub": str(subject),
        "type": "refresh"
    }

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )

    return encoded_jwt


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Decode and validate a JWT token.

    Args:
        token: JWT token to decode

    Returns:
        Token payload if valid, None otherwise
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
        return None
    except Exception as e:
        logger.error(f"Unexpected error decoding token: {e}")
        return None


def verify_token(token: str, token_type: str = "access") -> Optional[str]:
    """
    Verify a JWT token and return the subject.

    Args:
        token: JWT token to verify
        token_type: Expected token type (access or refresh)

    Returns:
        Token subject if valid, None otherwise
    """
    payload = decode_token(token)

    if not payload:
        return None

    # Check token type
    if payload.get("type") != token_type:
        logger.warning(f"Invalid token type: expected {token_type}, got {payload.get('type')}")
        return None

    # Check expiration
    exp = payload.get("exp")
    if exp and datetime.fromtimestamp(exp) < datetime.utcnow():
        logger.warning("Token has expired")
        return None

    return payload.get("sub")


# === API KEY MANAGEMENT ===

def generate_api_key(prefix: str = "sk") -> tuple[str, str]:
    """
    Generate a secure API key.

    Args:
        prefix: Key prefix for identification

    Returns:
        Tuple of (full_key, key_hash)
    """
    # Generate random key
    random_bytes = secrets.token_bytes(32)
    key_suffix = secrets.token_urlsafe(32)

    # Create full key with prefix
    full_key = f"{prefix}_{key_suffix}"

    # Hash the key for storage
    key_hash = hash_api_key(full_key)

    return full_key, key_hash


def hash_api_key(api_key: str) -> str:
    """
    Hash an API key for secure storage.
    Uses SHA-256 with a salt derived from the secret key.

    Args:
        api_key: Plain API key

    Returns:
        Hashed API key
    """
    # Use HMAC for additional security
    key_hash = hmac.new(
        settings.SECRET_KEY.encode(),
        api_key.encode(),
        hashlib.sha256
    ).hexdigest()

    return key_hash


def verify_api_key(api_key: str, stored_hash: str) -> bool:
    """
    Verify an API key against its stored hash.

    Args:
        api_key: Plain API key
        stored_hash: Stored hash of the key

    Returns:
        True if key is valid, False otherwise
    """
    try:
        computed_hash = hash_api_key(api_key)
        return hmac.compare_digest(computed_hash, stored_hash)
    except Exception as e:
        logger.error(f"API key verification failed: {e}")
        return False


# === SECURE RANDOM GENERATORS ===

def generate_secure_token(length: int = 32) -> str:
    """
    Generate a secure random token.

    Args:
        length: Token length in bytes

    Returns:
        URL-safe token string
    """
    return secrets.token_urlsafe(length)


def generate_otp(length: int = 6) -> str:
    """
    Generate a numeric OTP (One-Time Password).

    Args:
        length: OTP length

    Returns:
        Numeric OTP string
    """
    return "".join([str(secrets.randbelow(10)) for _ in range(length)])


def generate_tenant_secret() -> str:
    """
    Generate a unique secret for a tenant.
    Used for tenant-specific encryption or signing.

    Returns:
        Hex-encoded secret
    """
    return secrets.token_hex(32)


# === PERMISSION CHECKING ===

def check_permission(
    user_permissions: list[str],
    required_permission: str
) -> bool:
    """
    Check if user has required permission.
    Supports wildcard permissions (e.g., "admin.*" matches "admin.users").

    Args:
        user_permissions: List of user's permissions
        required_permission: Required permission

    Returns:
        True if user has permission, False otherwise
    """
    # Check for exact match
    if required_permission in user_permissions:
        return True

    # Check for wildcard permissions
    for perm in user_permissions:
        if perm.endswith(".*"):
            prefix = perm[:-2]
            if required_permission.startswith(prefix + "."):
                return True

        # Check for super admin
        if perm == "*" or perm == "admin.*":
            return True

    return False


def check_tenant_access(
    user_tenant_id: str,
    resource_tenant_id: str,
    is_super_admin: bool = False
) -> bool:
    """
    Check if user has access to a tenant's resources.

    Args:
        user_tenant_id: User's tenant ID
        resource_tenant_id: Resource's tenant ID
        is_super_admin: Whether user is a super admin

    Returns:
        True if user has access, False otherwise
    """
    # Super admins have access to all tenants
    if is_super_admin:
        return True

    # Regular users can only access their own tenant
    return user_tenant_id == resource_tenant_id


# === IP ADDRESS VALIDATION ===

def is_ip_allowed(
    client_ip: str,
    allowed_ips: Optional[list[str]] = None,
    allowed_ranges: Optional[list[str]] = None
) -> bool:
    """
    Check if client IP is allowed.

    Args:
        client_ip: Client's IP address
        allowed_ips: List of allowed IP addresses
        allowed_ranges: List of allowed IP ranges (CIDR notation)

    Returns:
        True if IP is allowed, False otherwise
    """
    # If no restrictions, allow all
    if not allowed_ips and not allowed_ranges:
        return True

    # Check exact IP match
    if allowed_ips and client_ip in allowed_ips:
        return True

    # Check IP ranges (simplified - in production use ipaddress module)
    if allowed_ranges:
        import ipaddress
        try:
            client = ipaddress.ip_address(client_ip)
            for range_str in allowed_ranges:
                if "/" in range_str:
                    network = ipaddress.ip_network(range_str, strict=False)
                    if client in network:
                        return True
        except ValueError:
            logger.error(f"Invalid IP address or range: {client_ip}")

    return False


# === DATA ENCRYPTION ===

def encrypt_sensitive_data(data: str, tenant_id: Optional[str] = None) -> str:
    """
    Encrypt sensitive data (simplified - use Fernet in production).

    Args:
        data: Data to encrypt
        tenant_id: Optional tenant ID for tenant-specific encryption

    Returns:
        Encrypted data
    """
    # In production, use cryptography.fernet or similar
    # This is a placeholder
    from cryptography.fernet import Fernet

    # Generate key from secret + tenant_id
    key_source = settings.SECRET_KEY + (tenant_id or "")
    key = hashlib.sha256(key_source.encode()).digest()
    key_b64 = hashlib.sha256(key).digest()[:32]

    # This is simplified - use proper key derivation in production
    # fernet = Fernet(base64.urlsafe_b64encode(key_b64))
    # return fernet.encrypt(data.encode()).decode()

    # For now, return base64 encoded (NOT SECURE - placeholder only)
    import base64
    return base64.b64encode(data.encode()).decode()


def decrypt_sensitive_data(encrypted_data: str, tenant_id: Optional[str] = None) -> str:
    """
    Decrypt sensitive data.

    Args:
        encrypted_data: Encrypted data
        tenant_id: Optional tenant ID for tenant-specific decryption

    Returns:
        Decrypted data
    """
    # In production, use proper decryption
    # This is a placeholder
    import base64
    return base64.b64decode(encrypted_data.encode()).decode()
