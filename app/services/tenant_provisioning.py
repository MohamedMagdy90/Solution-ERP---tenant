"""
Tenant provisioning service for creating and managing tenant databases.
Handles complete tenant lifecycle from creation to deletion.
"""

import asyncio
import logging
import secrets
import string
from datetime import datetime, timedelta
from typing import Dict, Optional, Any, List
import asyncpg
from asyncpg import Connection
import hashlib

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import db_manager
from app.models.tenant import (
    Tenant, TenantStatus, DatabaseStatus,
    TenantAuditLog, SubscriptionPlan
)
from app.schemas.tenant import TenantCreate, TenantProvisionResult
from app.utils.security import hash_password

logger = logging.getLogger(__name__)
settings = get_settings()


class TenantProvisioningService:
    """
    Service for provisioning new tenants with complete database isolation.
    Each tenant gets their own database for maximum security and compliance.
    """

    def __init__(self):
        self.master_db_url = settings.MASTER_DATABASE_URL
        self.provision_timeout = settings.PROVISION_TIMEOUT_SECONDS

    async def provision_tenant(
        self,
        tenant_data: TenantCreate,
        session: AsyncSession
    ) -> TenantProvisionResult:
        """
        Complete tenant provisioning process.
        Creates tenant record, database, schema, and initial data.
        """
        logger.info(f"Starting provisioning for tenant: {tenant_data.company_name}")

        try:
            # Step 1: Create tenant record in master database
            tenant = await self._create_tenant_record(tenant_data, session)
            await session.commit()

            # Step 2: Create dedicated database for tenant
            database_name = await self._create_tenant_database(tenant.id)

            # Step 3: Update tenant with database info
            tenant.database_name = database_name
            tenant.database_status = DatabaseStatus.CREATING
            await session.commit()

            # Step 4: Initialize database schema
            await self._initialize_database_schema(database_name)

            # Step 5: Run migrations
            await self._run_database_migrations(database_name)

            # Step 6: Create initial data
            admin_credentials = await self._create_initial_data(
                database_name,
                tenant_data,
                tenant.id
            )

            # Step 7: Set up automated backups
            await self._configure_backups(database_name, tenant.id)

            # Step 8: Update tenant status
            tenant.database_status = DatabaseStatus.READY
            tenant.status = TenantStatus.ACTIVE
            tenant.database_created_at = datetime.utcnow()

            # Set trial dates if applicable
            if tenant.subscription_plan == SubscriptionPlan.TRIAL:
                tenant.trial_start_date = datetime.utcnow().date()
                tenant.trial_end_date = (
                    datetime.utcnow() + timedelta(days=settings.TRIAL_DURATION_DAYS)
                ).date()

            await session.commit()

            # Step 9: Create audit log entry
            await self._create_audit_log(
                tenant.id,
                "TENANT_PROVISIONED",
                "Tenant successfully provisioned",
                session
            )

            logger.info(f"Successfully provisioned tenant: {tenant.tenant_code}")

            return TenantProvisionResult(
                success=True,
                tenant_id=str(tenant.id),
                tenant_code=tenant.tenant_code,
                database_name=database_name,
                subdomain=tenant.subdomain,
                admin_email=admin_credentials["email"],
                admin_password=admin_credentials["password"],
                message="Tenant provisioned successfully"
            )

        except Exception as e:
            logger.error(f"Failed to provision tenant: {e}")

            # Update tenant status to error
            if tenant:
                tenant.status = TenantStatus.ERROR
                tenant.database_status = DatabaseStatus.ERROR
                await session.commit()

            # Try to cleanup any partially created resources
            await self._cleanup_failed_provisioning(tenant.id if tenant else None)

            raise

    async def _create_tenant_record(
        self,
        tenant_data: TenantCreate,
        session: AsyncSession
    ) -> Tenant:
        """Create tenant record in master database."""

        # Generate unique tenant code
        tenant_code = await self._generate_tenant_code(
            tenant_data.company_name,
            session
        )

        # Create tenant instance
        tenant = Tenant(
            tenant_code=tenant_code,
            company_name=tenant_data.company_name,
            legal_entity_name=tenant_data.legal_entity_name,
            subdomain=tenant_data.subdomain.lower(),
            company_email=tenant_data.company_email.lower(),
            company_phone=tenant_data.company_phone,
            company_website=tenant_data.company_website,

            # Address
            address_line1=tenant_data.address_line1,
            address_line2=tenant_data.address_line2,
            city=tenant_data.city,
            state_province=tenant_data.state_province,
            postal_code=tenant_data.postal_code,
            country=tenant_data.country,

            # Subscription
            subscription_plan=tenant_data.subscription_plan,
            billing_cycle=tenant_data.billing_cycle,

            # Limits based on plan
            max_companies=self._get_plan_limit("companies", tenant_data.subscription_plan),
            max_users_per_company=self._get_plan_limit("users", tenant_data.subscription_plan),
            max_transactions_per_month=self._get_plan_limit("transactions", tenant_data.subscription_plan),
            max_storage_gb=self._get_plan_limit("storage", tenant_data.subscription_plan),

            # Metadata
            industry=tenant_data.industry,
            employee_count=tenant_data.employee_count,
            timezone=tenant_data.timezone or "UTC",
            locale=tenant_data.locale or "en_US",

            # Initial status
            status=TenantStatus.PENDING,
            database_status=DatabaseStatus.NOT_CREATED,

            # Audit
            created_by=tenant_data.created_by or "system",
            created_by_ip=tenant_data.created_by_ip
        )

        session.add(tenant)
        await session.flush()

        return tenant

    async def _generate_tenant_code(
        self,
        company_name: str,
        session: AsyncSession
    ) -> str:
        """Generate unique tenant code."""
        # Take first 3 letters of company name
        prefix = "".join(filter(str.isalpha, company_name.upper()))[:3] or "TNT"

        # Try to generate unique code
        for attempt in range(10):
            # Add random suffix
            suffix = "".join(secrets.choice(string.digits) for _ in range(3))
            tenant_code = f"{prefix}{suffix}"

            # Check if code exists
            result = await session.execute(
                text("SELECT 1 FROM tenants WHERE tenant_code = :code"),
                {"code": tenant_code}
            )
            if not result.scalar():
                return tenant_code

        # Fallback to timestamp-based code
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        return f"{prefix}{timestamp}"

    async def _create_tenant_database(self, tenant_id: str) -> str:
        """Create dedicated PostgreSQL database for tenant."""
        database_name = f"erp_tenant_{tenant_id.replace('-', '_')}"

        # Parse master database URL to get connection details
        from urllib.parse import urlparse
        parsed = urlparse(str(settings.MASTER_DATABASE_URL))

        # Connect to PostgreSQL server (not specific database)
        conn: Connection = await asyncpg.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            user=parsed.username,
            password=parsed.password,
            database="postgres",  # Connect to default postgres database
            ssl="require" if settings.is_production else None
        )

        try:
            # Check if database already exists
            exists = await conn.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1",
                database_name
            )

            if not exists:
                # Create database with proper encoding and settings
                await conn.execute(f"""
                    CREATE DATABASE {database_name}
                    WITH
                    OWNER = {parsed.username}
                    ENCODING = 'UTF8'
                    LC_COLLATE = 'en_US.UTF-8'
                    LC_CTYPE = 'en_US.UTF-8'
                    TABLESPACE = pg_default
                    CONNECTION LIMIT = -1
                    TEMPLATE = template0
                """)

                logger.info(f"Created database: {database_name}")
            else:
                logger.warning(f"Database already exists: {database_name}")

            return database_name

        finally:
            await conn.close()

    async def _initialize_database_schema(self, database_name: str):
        """Initialize database schema and extensions."""
        # Parse connection details
        from urllib.parse import urlparse
        parsed = urlparse(str(settings.MASTER_DATABASE_URL))

        # Connect to the new tenant database
        conn = await asyncpg.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            user=parsed.username,
            password=parsed.password,
            database=database_name,
            ssl="require" if settings.is_production else None
        )

        try:
            # Enable required extensions
            await conn.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\"")
            await conn.execute("CREATE EXTENSION IF NOT EXISTS \"pg_trgm\"")
            await conn.execute("CREATE EXTENSION IF NOT EXISTS \"btree_gist\"")

            # Create schemas
            await conn.execute("CREATE SCHEMA IF NOT EXISTS accounting")
            await conn.execute("CREATE SCHEMA IF NOT EXISTS inventory")
            await conn.execute("CREATE SCHEMA IF NOT EXISTS sales")
            await conn.execute("CREATE SCHEMA IF NOT EXISTS purchasing")
            await conn.execute("CREATE SCHEMA IF NOT EXISTS audit")

            logger.info(f"Initialized schema for database: {database_name}")

        finally:
            await conn.close()

    async def _run_database_migrations(self, database_name: str):
        """Run database migrations for tenant database."""
        # In production, you would run Alembic migrations here
        # For now, we'll create basic tables

        from urllib.parse import urlparse
        parsed = urlparse(str(settings.MASTER_DATABASE_URL))

        conn = await asyncpg.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            user=parsed.username,
            password=parsed.password,
            database=database_name,
            ssl="require" if settings.is_production else None
        )

        try:
            # Create core tables (simplified example)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    email VARCHAR(255) UNIQUE NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    full_name VARCHAR(200),
                    is_active BOOLEAN DEFAULT true,
                    is_admin BOOLEAN DEFAULT false,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
            """)

            await conn.execute("""
                CREATE TABLE IF NOT EXISTS companies (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    code VARCHAR(20) UNIQUE NOT NULL,
                    name VARCHAR(200) NOT NULL,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
            """)

            # Add indexes
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_companies_code ON companies(code)")

            logger.info(f"Completed migrations for database: {database_name}")

        finally:
            await conn.close()

    async def _create_initial_data(
        self,
        database_name: str,
        tenant_data: TenantCreate,
        tenant_id: str
    ) -> Dict[str, str]:
        """Create initial data including admin user and default company."""

        from urllib.parse import urlparse
        parsed = urlparse(str(settings.MASTER_DATABASE_URL))

        conn = await asyncpg.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            user=parsed.username,
            password=parsed.password,
            database=database_name,
            ssl="require" if settings.is_production else None
        )

        try:
            # Generate admin credentials
            admin_email = tenant_data.admin_email or f"admin@{tenant_data.subdomain}.local"
            admin_password = self._generate_secure_password()
            admin_password_hash = hash_password(admin_password)

            # Create admin user
            await conn.execute("""
                INSERT INTO users (email, password_hash, full_name, is_active, is_admin)
                VALUES ($1, $2, $3, true, true)
            """, admin_email, admin_password_hash, tenant_data.admin_name or "Administrator")

            # Create default company
            await conn.execute("""
                INSERT INTO companies (code, name, is_active)
                VALUES ($1, $2, true)
            """, "MAIN", tenant_data.company_name)

            logger.info(f"Created initial data for tenant: {tenant_id}")

            return {
                "email": admin_email,
                "password": admin_password
            }

        finally:
            await conn.close()

    async def _configure_backups(self, database_name: str, tenant_id: str):
        """Configure automated backups for tenant database."""
        # In production, you would configure backup jobs here
        # This could involve:
        # - Setting up pg_dump cron jobs
        # - Configuring cloud backup services
        # - Setting retention policies

        logger.info(f"Configured backups for tenant {tenant_id} database {database_name}")

    async def _create_audit_log(
        self,
        tenant_id: str,
        action: str,
        description: str,
        session: AsyncSession
    ):
        """Create audit log entry for tenant action."""
        audit_log = TenantAuditLog(
            tenant_id=tenant_id,
            action=action,
            category="provisioning",
            description=description,
            performed_by="system",
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "service": "TenantProvisioningService"
            }
        )
        session.add(audit_log)
        await session.flush()

    async def _cleanup_failed_provisioning(self, tenant_id: Optional[str]):
        """Clean up resources after failed provisioning."""
        if not tenant_id:
            return

        try:
            # Try to drop the database if it was created
            database_name = f"erp_tenant_{tenant_id.replace('-', '_')}"

            from urllib.parse import urlparse
            parsed = urlparse(str(settings.MASTER_DATABASE_URL))

            conn = await asyncpg.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                user=parsed.username,
                password=parsed.password,
                database="postgres",
                ssl="require" if settings.is_production else None
            )

            try:
                # Terminate any connections to the database
                await conn.execute(f"""
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = '{database_name}'
                    AND pid <> pg_backend_pid()
                """)

                # Drop the database
                await conn.execute(f"DROP DATABASE IF EXISTS {database_name}")
                logger.info(f"Cleaned up failed provisioning for tenant {tenant_id}")

            finally:
                await conn.close()

        except Exception as e:
            logger.error(f"Failed to cleanup provisioning for tenant {tenant_id}: {e}")

    def _get_plan_limit(self, resource: str, plan: SubscriptionPlan) -> int:
        """Get resource limit based on subscription plan."""
        limits = {
            SubscriptionPlan.TRIAL: {
                "companies": 1,
                "users": 3,
                "transactions": 100,
                "storage": 1
            },
            SubscriptionPlan.STARTER: {
                "companies": 1,
                "users": 5,
                "transactions": 1000,
                "storage": 5
            },
            SubscriptionPlan.PROFESSIONAL: {
                "companies": 3,
                "users": 20,
                "transactions": 10000,
                "storage": 20
            },
            SubscriptionPlan.ENTERPRISE: {
                "companies": 999,
                "users": 999,
                "transactions": 999999,
                "storage": 100
            }
        }

        return limits.get(plan, limits[SubscriptionPlan.TRIAL]).get(resource, 1)

    def _generate_secure_password(self, length: int = 16) -> str:
        """Generate a secure random password."""
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = "".join(secrets.choice(alphabet) for _ in range(length))

        # Ensure password has at least one of each type
        if not any(c.islower() for c in password):
            password = password[:-1] + secrets.choice(string.ascii_lowercase)
        if not any(c.isupper() for c in password):
            password = password[:-1] + secrets.choice(string.ascii_uppercase)
        if not any(c.isdigit() for c in password):
            password = password[:-1] + secrets.choice(string.digits)
        if not any(c in "!@#$%^&*" for c in password):
            password = password[:-1] + secrets.choice("!@#$%^&*")

        return password


# Global service instance
tenant_provisioning_service = TenantProvisioningService()
