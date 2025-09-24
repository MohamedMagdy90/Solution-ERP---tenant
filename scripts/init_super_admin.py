#!/usr/bin/env python3
"""
Initialize the database and create the first super admin user.
This script must be run before the system can be used.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import select
import logging

from app.db.base import Base
from app.models.tenant import SuperAdmin, Tenant, TenantUsage, TenantAuditLog, TenantAPIKey
from app.utils.security import get_password_hash
from app.core.config import get_settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_tables(engine):
    """Create all database tables."""
    logger.info("Creating database tables...")

    async with engine.begin() as conn:
        # Create all tables
        await conn.run_sync(Base.metadata.create_all)

    logger.info("✅ Database tables created successfully")


async def create_super_admin(engine, settings):
    """Create the first super admin user if it doesn't exist."""
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker

    AsyncSessionLocal = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async with AsyncSessionLocal() as session:
        # Check if super admin already exists
        result = await session.execute(
            select(SuperAdmin).where(
                SuperAdmin.email == settings.SUPER_ADMIN_EMAIL
            )
        )
        existing_admin = result.scalar_one_or_none()

        if existing_admin:
            logger.info(f"✅ Super admin already exists: {existing_admin.email}")
            return existing_admin

        # Create new super admin
        logger.info(f"Creating super admin: {settings.SUPER_ADMIN_EMAIL}")

        super_admin = SuperAdmin(
            email=settings.SUPER_ADMIN_EMAIL,
            username=settings.SUPER_ADMIN_EMAIL.split('@')[0],
            full_name=settings.SUPER_ADMIN_FULL_NAME,
            password_hash=get_password_hash(settings.SUPER_ADMIN_PASSWORD),
            is_super_admin=True,
            is_active=True,
            can_create_tenants=True,
            can_delete_tenants=True,
            can_access_billing=True,
            can_access_all_tenants=True
        )

        session.add(super_admin)
        await session.commit()
        await session.refresh(super_admin)

        logger.info(f"✅ Super admin created successfully: {super_admin.email}")
        logger.info(f"   Username: {super_admin.username}")
        logger.info(f"   Password: [Hidden - check your .env file]")

        return super_admin


async def create_demo_tenant(engine, super_admin):
    """Optionally create a demo tenant for testing."""
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker
    from datetime import datetime, timedelta

    AsyncSessionLocal = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async with AsyncSessionLocal() as session:
        # Check if demo tenant exists
        result = await session.execute(
            select(Tenant).where(
                Tenant.subdomain == "demo"
            )
        )
        existing_tenant = result.scalar_one_or_none()

        if existing_tenant:
            logger.info(f"✅ Demo tenant already exists: {existing_tenant.company_name}")
            return existing_tenant

        # Create demo tenant
        logger.info("Creating demo tenant for testing...")

        demo_tenant = Tenant(
            tenant_code="DEMO001",
            company_name="Demo Company",
            subdomain="demo",
            company_email="demo@example.com",
            company_phone="+1-555-0100",
            admin_name="Demo Admin",
            admin_email="admin@demo.example.com",
            subscription_plan="trial",
            billing_cycle="monthly",
            status="active",
            trial_ends_at=datetime.utcnow() + timedelta(days=14),
            max_companies=1,
            max_users_per_company=5,
            max_transactions_per_month=1000,
            max_storage_gb=5.0,
            max_api_calls_per_day=1000,
            database_name="erp_tenant_demo",
            database_status="pending",
            currency="USD",
            timezone="UTC",
            country="US",
            is_active=True,
            is_verified=True
        )

        session.add(demo_tenant)

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=demo_tenant.id,
            action="tenant_created",
            category="system",
            description="Demo tenant created for testing",
            performed_by=super_admin.email
        )
        session.add(audit_log)

        await session.commit()
        await session.refresh(demo_tenant)

        logger.info(f"✅ Demo tenant created successfully")
        logger.info(f"   Company: {demo_tenant.company_name}")
        logger.info(f"   Subdomain: {demo_tenant.subdomain}")
        logger.info(f"   Plan: {demo_tenant.subscription_plan}")

        return demo_tenant


async def main():
    """Main initialization function."""
    try:
        logger.info("=" * 50)
        logger.info("ERP Tenant Management System - Database Initialization")
        logger.info("=" * 50)

        # Load settings
        settings = get_settings()
        logger.info(f"Environment: {settings.ENVIRONMENT}")

        # Create database URL
        if settings.MASTER_DATABASE_URL:
            database_url = str(settings.MASTER_DATABASE_URL).replace(
                'postgresql://', 'postgresql+asyncpg://'
            )
        else:
            # Build URL from components
            database_url = (
                f"postgresql+asyncpg://{settings.TENANT_DB_USER}:"
                f"{settings.TENANT_DB_PASSWORD.get_secret_value()}@"
                f"{settings.TENANT_DB_HOST}:{settings.TENANT_DB_PORT}/erp_master"
            )

        logger.info(f"Connecting to database...")

        # Create engine
        engine = create_async_engine(
            database_url,
            echo=False,
            pool_pre_ping=True
        )

        try:
            # Test connection
            async with engine.connect() as conn:
                await conn.execute(select(1))
            logger.info("✅ Database connection successful")

            # Create tables
            await create_tables(engine)

            # Create super admin
            super_admin = await create_super_admin(engine, settings)

            # Ask if user wants to create demo tenant
            response = input("\nCreate a demo tenant for testing? (y/n): ").lower()
            if response == 'y':
                await create_demo_tenant(engine, super_admin)

            logger.info("\n" + "=" * 50)
            logger.info("✅ Initialization Complete!")
            logger.info("=" * 50)
            logger.info("\n📝 Next Steps:")
            logger.info("1. Start the API: docker-compose up api")
            logger.info("2. Access API docs: http://localhost:8000/docs")
            logger.info(f"3. Login with: {settings.SUPER_ADMIN_EMAIL}")
            logger.info("\n💡 Test login with:")
            logger.info(f'curl -X POST http://localhost:8000/api/v1/auth/login \\')
            logger.info(f'  -H "Content-Type: application/x-www-form-urlencoded" \\')
            logger.info(f'  -d "username={settings.SUPER_ADMIN_EMAIL}&password=YOUR_PASSWORD"')

        finally:
            await engine.dispose()

    except Exception as e:
        logger.error(f"❌ Initialization failed: {e}")
        logger.error("\n🔍 Troubleshooting:")
        logger.error("1. Make sure PostgreSQL is running: docker-compose up postgres")
        logger.error("2. Check your .env file has correct database credentials")
        logger.error("3. Verify DATABASE_URL or TENANT_DB_* variables are set")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
