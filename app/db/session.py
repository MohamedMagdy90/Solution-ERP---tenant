"""
Database session management with connection pooling and retry logic.
Handles both master database and tenant database connections.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Dict, Optional
from urllib.parse import urlparse, urlunparse
import time

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker
)
from sqlalchemy.pool import NullPool, QueuePool
from sqlalchemy import event, pool
from sqlalchemy.exc import OperationalError, TimeoutError, DBAPIError

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class DatabaseManager:
    """
    Manages database connections with proper pooling and error handling.
    Implements separate connection pools for master and tenant databases.
    """

    def __init__(self):
        self._master_engine: Optional[AsyncEngine] = None
        self._tenant_engines: Dict[str, AsyncEngine] = {}
        self._master_session_factory: Optional[async_sessionmaker] = None
        self._tenant_session_factories: Dict[str, async_sessionmaker] = {}
        self._lock = asyncio.Lock()
        self._retry_count = 3
        self._retry_delay = 1.0  # seconds

    async def initialize(self):
        """Initialize database connections with retry logic."""
        await self._init_master_database()
        logger.info("Database manager initialized successfully")

    async def _init_master_database(self):
        """Initialize master database connection with retries."""
        for attempt in range(self._retry_count):
            try:
                # Create engine with production settings
                self._master_engine = create_async_engine(
                    settings.MASTER_DATABASE_URL,
                    pool_size=settings.MASTER_DB_POOL_SIZE,
                    max_overflow=settings.MASTER_DB_MAX_OVERFLOW,
                    pool_pre_ping=settings.MASTER_DB_POOL_PRE_PING,
                    pool_recycle=3600,  # Recycle connections after 1 hour
                    pool_timeout=30,  # Timeout for getting connection from pool
                    echo=settings.MASTER_DB_ECHO,
                    future=True,
                    connect_args={
                        "server_settings": {"jit": "off"},
                        "command_timeout": 60,
                        "timeout": 30,
                        **settings.database_ssl_args
                    }
                )

                # Add event listeners for connection lifecycle
                self._setup_engine_events(self._master_engine, "master")

                # Test connection
                async with self._master_engine.begin() as conn:
                    await conn.execute("SELECT 1")

                # Create session factory
                self._master_session_factory = async_sessionmaker(
                    self._master_engine,
                    class_=AsyncSession,
                    expire_on_commit=False,
                    autoflush=False,
                    autocommit=False
                )

                logger.info("Master database connection established")
                return

            except (OperationalError, TimeoutError, DBAPIError) as e:
                logger.error(f"Failed to connect to master database (attempt {attempt + 1}/{self._retry_count}): {e}")
                if attempt < self._retry_count - 1:
                    await asyncio.sleep(self._retry_delay * (2 ** attempt))  # Exponential backoff
                else:
                    raise RuntimeError(f"Failed to connect to master database after {self._retry_count} attempts") from e

    async def get_tenant_engine(self, tenant_id: str) -> AsyncEngine:
        """
        Get or create engine for tenant database.
        Implements connection pooling per tenant.
        """
        if tenant_id not in self._tenant_engines:
            async with self._lock:
                # Double-check pattern
                if tenant_id not in self._tenant_engines:
                    await self._create_tenant_engine(tenant_id)

        return self._tenant_engines[tenant_id]

    async def _create_tenant_engine(self, tenant_id: str):
        """Create engine for tenant database with proper configuration."""
        try:
            db_url = settings.get_tenant_database_url(tenant_id)

            # Create engine with tenant-specific settings
            engine = create_async_engine(
                db_url,
                pool_size=settings.TENANT_DB_POOL_SIZE,
                max_overflow=settings.TENANT_DB_MAX_OVERFLOW,
                pool_pre_ping=True,
                pool_recycle=3600,
                pool_timeout=30,
                echo=False,  # Never echo in production for tenants
                future=True,
                poolclass=QueuePool,  # Use QueuePool for better performance
                connect_args={
                    "server_settings": {"jit": "off"},
                    "command_timeout": 60,
                    **settings.database_ssl_args
                }
            )

            # Add event listeners
            self._setup_engine_events(engine, f"tenant_{tenant_id}")

            # Test connection
            async with engine.begin() as conn:
                await conn.execute("SELECT 1")

            # Store engine and create session factory
            self._tenant_engines[tenant_id] = engine
            self._tenant_session_factories[tenant_id] = async_sessionmaker(
                engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
                autocommit=False
            )

            logger.info(f"Tenant database connection established for {tenant_id}")

        except Exception as e:
            logger.error(f"Failed to create tenant engine for {tenant_id}: {e}")
            raise

    def _setup_engine_events(self, engine: AsyncEngine, name: str):
        """Setup event listeners for connection monitoring."""

        @event.listens_for(engine.sync_engine, "connect")
        def receive_connect(dbapi_conn, connection_record):
            """Log new connections."""
            connection_record.info["connect_time"] = time.time()
            logger.debug(f"New {name} database connection established")

        @event.listens_for(engine.sync_engine, "checkout")
        def receive_checkout(dbapi_conn, connection_record, connection_proxy):
            """Monitor connection checkouts."""
            checkout_time = time.time()
            connection_record.info["checkout_time"] = checkout_time

            # Log if connection is old
            connect_time = connection_record.info.get("connect_time", checkout_time)
            age = checkout_time - connect_time
            if age > 3600:  # 1 hour
                logger.warning(f"{name} connection is {age:.0f} seconds old")

        @event.listens_for(engine.sync_engine, "checkin")
        def receive_checkin(dbapi_conn, connection_record):
            """Monitor connection returns."""
            if "checkout_time" in connection_record.info:
                duration = time.time() - connection_record.info["checkout_time"]
                if duration > 10:  # Log slow operations
                    logger.warning(f"{name} connection was checked out for {duration:.2f} seconds")
                del connection_record.info["checkout_time"]

    @asynccontextmanager
    async def get_master_session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get master database session with automatic cleanup.
        Usage:
            async with db_manager.get_master_session() as session:
                # Use session
        """
        if not self._master_session_factory:
            await self.initialize()

        async with self._master_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    @asynccontextmanager
    async def get_tenant_session(self, tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
        """
        Get tenant database session with automatic cleanup.
        Usage:
            async with db_manager.get_tenant_session(tenant_id) as session:
                # Use session
        """
        if tenant_id not in self._tenant_session_factories:
            await self.get_tenant_engine(tenant_id)

        session_factory = self._tenant_session_factories[tenant_id]

        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    async def close_tenant_connection(self, tenant_id: str):
        """Close and remove tenant database connection."""
        if tenant_id in self._tenant_engines:
            engine = self._tenant_engines[tenant_id]
            await engine.dispose()
            del self._tenant_engines[tenant_id]

            if tenant_id in self._tenant_session_factories:
                del self._tenant_session_factories[tenant_id]

            logger.info(f"Closed database connection for tenant {tenant_id}")

    async def close_all(self):
        """Close all database connections."""
        # Close tenant connections
        tenant_ids = list(self._tenant_engines.keys())
        for tenant_id in tenant_ids:
            await self.close_tenant_connection(tenant_id)

        # Close master connection
        if self._master_engine:
            await self._master_engine.dispose()
            self._master_engine = None
            self._master_session_factory = None

        logger.info("All database connections closed")

    async def health_check(self) -> Dict[str, bool]:
        """Check health of database connections."""
        health = {"master": False, "tenants": {}}

        # Check master database
        try:
            async with self.get_master_session() as session:
                await session.execute("SELECT 1")
                health["master"] = True
        except Exception as e:
            logger.error(f"Master database health check failed: {e}")

        # Check tenant databases
        for tenant_id in self._tenant_engines.keys():
            try:
                async with self.get_tenant_session(tenant_id) as session:
                    await session.execute("SELECT 1")
                    health["tenants"][tenant_id] = True
            except Exception as e:
                logger.error(f"Tenant {tenant_id} database health check failed: {e}")
                health["tenants"][tenant_id] = False

        return health

    def get_pool_status(self) -> Dict[str, Dict[str, int]]:
        """Get connection pool statistics."""
        status = {}

        if self._master_engine:
            pool = self._master_engine.pool
            status["master"] = {
                "size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "total": pool.size() + pool.overflow(),
                "overflow": pool.overflow()
            }

        for tenant_id, engine in self._tenant_engines.items():
            pool = engine.pool
            status[f"tenant_{tenant_id}"] = {
                "size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "total": pool.size() + pool.overflow(),
                "overflow": pool.overflow()
            }

        return status


# Global database manager instance
db_manager = DatabaseManager()


# Dependency for FastAPI
async def get_master_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get master database session.
    Usage in FastAPI:
        @app.get("/endpoint")
        async def endpoint(db: AsyncSession = Depends(get_master_db)):
            # Use db session
    """
    async with db_manager.get_master_session() as session:
        yield session


async def get_tenant_db(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get tenant database session.
    Usage in FastAPI:
        @app.get("/endpoint")
        async def endpoint(
            tenant_id: str,
            db: AsyncSession = Depends(lambda: get_tenant_db(tenant_id))
        ):
            # Use db session
    """
    async with db_manager.get_tenant_session(tenant_id) as session:
        yield session
