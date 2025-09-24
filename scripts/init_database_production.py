#!/usr/bin/env python3
"""
Production-Ready Database Initialization Script
This script initializes the database with proper security, error handling, and production checks.
"""

import asyncio
import sys
import os
import secrets
import string
from pathlib import Path
from datetime import datetime, timedelta
import logging
from typing import Optional

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, text
import structlog

from app.db.base import Base
from app.models.tenant import SuperAdmin, Tenant, TenantUsage, TenantAuditLog, TenantAPIKey
from app.utils.security import get_password_hash
from app.core.config import get_settings

# Configure structured logging for production
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.dev.ConsoleRenderer() if os.getenv("ENVIRONMENT") != "production" else structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


class DatabaseInitializer:
    """Production-ready database initializer with proper error handling and retry logic."""

    def __init__(self):
        self.settings = get_settings()
        self.engine = None
        self.max_retries = 3
        self.retry_delay = 2  # seconds

    async def validate_environment(self) -> bool:
        """Validate that all required environment variables are set for production."""
        errors = []

        # Critical security checks
        if not self.settings.SECRET_KEY or len(self.settings.SECRET_KEY) < 32:
            errors.append("SECRET_KEY must be at least 32 characters long")

        if self.settings.ENVIRONMENT == "production":
            if not self.settings.MASTER_DB_SSL_MODE or self.settings.MASTER_DB_SSL_MODE != "require":
                errors.append("SSL must be required for production database connections")

            if not self.settings.SENTRY_DSN:
                errors.append("Sentry DSN is required for production monitoring")

            if not self.settings.REDIS_PASSWORD:
                errors.append("Redis password is required for production")

            if self.settings.DEBUG:
                errors.append("DEBUG must be False in production")

        # Check database credentials
        if not self.settings.MASTER_DATABASE_URL and not all([
            self.settings.TENANT_DB_HOST,
            self.settings.TENANT_DB_USER,
            self.settings.TENANT_DB_PASSWORD
        ]):
            errors.append("Database connection parameters are not properly configured")

        if errors:
            for error in errors:
                logger.error(f"Configuration Error: {error}")
            return False

        logger.info("✅ Environment validation passed", environment=self.settings.ENVIRONMENT)
        return True

    async def create_engine_with_retry(self) -> create_async_engine:
        """Create database engine with retry logic and proper SSL configuration."""
        database_url = self._get_database_url()

        # Configure SSL for production
        connect_args = {}
        if self.settings.ENVIRONMENT == "production":
            connect_args = {
                "ssl": "require",
                "server_settings": {
                    "application_name": "erp_tenant_management"
                }
            }

        for attempt in range(self.max_retries):
            try:
                logger.info(f"Attempting database connection (attempt {attempt + 1}/{self.max_retries})")

                engine = create_async_engine(
                    database_url,
                    echo=False,
                    pool_size=self.settings.MASTER_DB_POOL_SIZE,
                    max_overflow=self.settings.MASTER_DB_MAX_OVERFLOW,
                    pool_pre_ping=True,
                    pool_recycle=3600,  # Recycle connections after 1 hour
                    connect_args=connect_args
                )

                # Test connection
                async with engine.connect() as conn:
                    result = await conn.execute(text("SELECT version()"))
                    version = result.scalar()
                    logger.info(f"✅ Connected to PostgreSQL", version=version)

                return engine

            except Exception as e:
                logger.error(f"Database connection failed", error=str(e), attempt=attempt + 1)
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(self.retry_delay * (2 ** attempt))  # Exponential backoff

    def _get_database_url(self) -> str:
        """Build database URL with proper encoding and SSL support."""
        if self.settings.MASTER_DATABASE_URL:
            url = str(self.settings.MASTER_DATABASE_URL)
            # Ensure asyncpg driver
            if 'postgresql://' in url and 'asyncpg' not in url:
                url = url.replace('postgresql://', 'postgresql+asyncpg://')
        else:
            # Build URL from components with proper encoding
            from urllib.parse import quote_plus

            password = self.settings.TENANT_DB_PASSWORD.get_secret_value()
            encoded_password = quote_plus(password)

            url = (
                f"postgresql+asyncpg://{self.settings.TENANT_DB_USER}:"
                f"{encoded_password}@"
                f"{self.settings.TENANT_DB_HOST}:{self.settings.TENANT_DB_PORT}/erp_master"
            )

        # Add SSL mode for production
        if self.settings.ENVIRONMENT == "production" and "sslmode" not in url:
            separator = "&" if "?" in url else "?"
            url += f"{separator}sslmode=require"

        return url

    async def create_database_if_not_exists(self):
        """Create the master database if it doesn't exist."""
        # Connect to postgres database to create erp_master
        temp_url = self._get_database_url().replace('/erp_master', '/postgres')

        try:
            engine = create_async_engine(temp_url, isolation_level="AUTOCOMMIT")
            async with engine.connect() as conn:
                # Check if database exists
                result = await conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = 'erp_master'")
                )
                if not result.scalar():
                    await conn.execute(text("CREATE DATABASE erp_master"))
                    logger.info("✅ Created database: erp_master")
                else:
                    logger.info("Database erp_master already exists")
            await engine.dispose()
        except Exception as e:
            logger.warning(f"Could not check/create database: {e}")

    async def run_migrations(self):
        """Run Alembic migrations in production mode."""
        try:
            from alembic import command
            from alembic.config import Config

            alembic_cfg = Config("alembic.ini")

            # Run migrations
            logger.info("Running database migrations...")
            command.upgrade(alembic_cfg, "head")
            logger.info("✅ Migrations completed successfully")

        except ImportError:
            logger.warning("Alembic not found, creating tables directly")
            await self.create_tables()

    async def create_tables(self):
        """Create all database tables with proper error handling."""
        try:
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("✅ Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            raise

    async def create_super_admin(self) -> Optional[SuperAdmin]:
        """Create super admin with secure password and audit logging."""
        AsyncSessionLocal = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

        async with AsyncSessionLocal() as session:
            try:
                # Check if super admin exists
                result = await session.execute(
                    select(SuperAdmin).where(
                        SuperAdmin.email == self.settings.SUPER_ADMIN_EMAIL
                    )
                )
                existing_admin = result.scalar_one_or_none()

                if existing_admin:
                    logger.info("Super admin already exists", email=existing_admin.email)
                    return existing_admin

                # Generate secure password if not provided
                password = self.settings.SUPER_ADMIN_PASSWORD
                if not password or password == "changeme":
                    password = self.generate_secure_password()
                    logger.warning(
                        "Generated new secure password for super admin",
                        password=password if self.settings.ENVIRONMENT != "production" else "[HIDDEN]"
                    )

                # Create super admin
                super_admin = SuperAdmin(
                    email=self.settings.SUPER_ADMIN_EMAIL,
                    username=self.settings.SUPER_ADMIN_EMAIL.split('@')[0],
                    full_name=self.settings.SUPER_ADMIN_FULL_NAME,
                    password_hash=get_password_hash(password),
                    is_super_admin=True,
                    is_active=True,
                    can_create_tenants=True,
                    can_delete_tenants=True,
                    can_access_billing=True,
                    can_access_all_tenants=True,
                    password_changed_at=datetime.utcnow(),
                    last_login_at=None,
                    failed_login_attempts=0,
                    account_locked_until=None,
                    mfa_enabled=self.settings.ENVIRONMENT == "production",
                    api_key_hash=None
                )

                session.add(super_admin)

                # Create audit log
                audit_log = TenantAuditLog(
                    action="super_admin_created",
                    category="security",
                    description=f"Super admin account created: {super_admin.email}",
                    performed_by="system",
                    ip_address="127.0.0.1",
                    user_agent="Database Initializer",
                    metadata_json={"environment": self.settings.ENVIRONMENT}
                )
                session.add(audit_log)

                await session.commit()
                await session.refresh(super_admin)

                logger.info(
                    "✅ Super admin created successfully",
                    email=super_admin.email,
                    mfa_enabled=super_admin.mfa_enabled
                )

                return super_admin

            except Exception as e:
                await session.rollback()
                logger.error(f"Failed to create super admin: {e}")
                raise

    def generate_secure_password(self, length: int = 24) -> str:
        """Generate a cryptographically secure password."""
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        return password

    async def verify_installation(self) -> bool:
        """Verify that the installation is complete and working."""
        checks = []

        AsyncSessionLocal = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

        async with AsyncSessionLocal() as session:
            # Check tables exist
            try:
                await session.execute(select(SuperAdmin).limit(1))
                checks.append(("SuperAdmin table", True))
            except:
                checks.append(("SuperAdmin table", False))

            try:
                await session.execute(select(Tenant).limit(1))
                checks.append(("Tenant table", True))
            except:
                checks.append(("Tenant table", False))

            # Check super admin exists
            result = await session.execute(
                select(SuperAdmin).where(SuperAdmin.is_super_admin == True)
            )
            admin_exists = result.scalar_one_or_none() is not None
            checks.append(("Super admin account", admin_exists))

        # Print verification results
        logger.info("=" * 50)
        logger.info("Installation Verification")
        logger.info("=" * 50)

        all_passed = True
        for check_name, passed in checks:
            status = "✅" if passed else "❌"
            logger.info(f"{status} {check_name}: {'PASSED' if passed else 'FAILED'}")
            if not passed:
                all_passed = False

        return all_passed

    async def initialize(self):
        """Main initialization process with proper cleanup."""
        try:
            # Validate environment
            if not await self.validate_environment():
                logger.error("Environment validation failed. Please check your configuration.")
                sys.exit(1)

            # Create database if needed
            await self.create_database_if_not_exists()

            # Create engine with retry
            self.engine = await self.create_engine_with_retry()

            # Run migrations or create tables
            await self.run_migrations()

            # Create super admin
            await self.create_super_admin()

            # Verify installation
            if await self.verify_installation():
                logger.info("=" * 50)
                logger.info("✅ Database initialization completed successfully!")
                logger.info("=" * 50)
                logger.info("\n📝 Next Steps:")
                logger.info("1. Start the API server: uvicorn app.main:app --reload")
                logger.info("2. Access API documentation: http://localhost:8000/docs")
                logger.info(f"3. Login with: {self.settings.SUPER_ADMIN_EMAIL}")

                if self.settings.ENVIRONMENT == "production":
                    logger.info("\n⚠️  Production Reminders:")
                    logger.info("- Ensure SSL certificates are configured")
                    logger.info("- Set up regular database backups")
                    logger.info("- Configure monitoring and alerting")
                    logger.info("- Review and rotate all secrets")
            else:
                logger.error("Installation verification failed")
                sys.exit(1)

        except Exception as e:
            logger.error(f"Initialization failed: {e}", exc_info=True)
            sys.exit(1)
        finally:
            if self.engine:
                await self.engine.dispose()


async def main():
    """Entry point for the initialization script."""
    initializer = DatabaseInitializer()
    await initializer.initialize()


if __name__ == "__main__":
    asyncio.run(main())
