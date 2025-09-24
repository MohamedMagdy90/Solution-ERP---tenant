"""
Configuration management for the Tenant Management System.
Uses Pydantic Settings for environment variable management.
"""

import os
from typing import List, Optional, Union
from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field, validator

class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    API_TITLE: str = "ERP Tenant Management Platform"
    API_DESCRIPTION: str = "Multi-tenant ERP Platform Management System"
    API_VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(default="development", pattern="^(development|staging|production)$")
    DEBUG: bool = Field(default=False)

    # Server
    API_HOST: str = Field(default="0.0.0.0")
    API_PORT: int = Field(default=8000)
    API_WORKERS: int = Field(default=1)

    # Security
    SECRET_KEY: str = Field(default="development-secret-key-change-in-production")
    JWT_SECRET_KEY: str = Field(default="jwt-secret-key-change-in-production")
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30)
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7)

    # Database
    DATABASE_URL: Optional[str] = Field(default=None)
    MASTER_DATABASE_URL: Optional[str] = Field(default=None)

    # Database configuration
    MASTER_DB_POOL_SIZE: int = Field(default=20)
    MASTER_DB_MAX_OVERFLOW: int = Field(default=40)
    MASTER_DB_ECHO: bool = Field(default=False)

    # CORS
    CORS_ENABLED: bool = Field(default=True)
    CORS_ALLOW_ORIGINS: List[str] = Field(default=["*"])
    CORS_ALLOW_CREDENTIALS: bool = Field(default=True)
    CORS_ALLOW_METHODS: List[str] = Field(default=["*"])
    CORS_ALLOW_HEADERS: List[str] = Field(default=["*"])

    # First Superuser
    FIRST_SUPERUSER_EMAIL: str = Field(default="admin@erp-platform.com")
    FIRST_SUPERUSER_PASSWORD: str = Field(default="SuperAdmin@2025#Secure")

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = Field(default=True)
    RATE_LIMIT_PER_MINUTE: int = Field(default=60)

    # Monitoring
    PROMETHEUS_ENABLED: bool = Field(default=False)
    PROMETHEUS_PORT: int = Field(default=9090)

    # Logging
    LOG_LEVEL: str = Field(default="INFO")

    @validator("MASTER_DATABASE_URL", pre=True)
    def get_database_url(cls, v: Optional[str], values: dict) -> str:
        """Get database URL from DATABASE_URL if MASTER_DATABASE_URL is not set."""
        if v:
            return v

        # Use DATABASE_URL from Railway if available
        database_url = os.getenv("DATABASE_URL")
        if database_url:
            # Railway provides DATABASE_URL in the format we need
            return database_url

        # Fall back to SQLite for development
        return "sqlite:///./erp_tenant.db"

    @validator("CORS_ALLOW_ORIGINS", pre=True)
    def parse_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        """Parse CORS origins from string or list."""
        if isinstance(v, str):
            # Handle JSON-like string
            if v.startswith("["):
                import json
                try:
                    return json.loads(v)
                except:
                    pass
            # Handle comma-separated string
            return [origin.strip() for origin in v.split(",")]
        return v or ["*"]

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.ENVIRONMENT == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development."""
        return self.ENVIRONMENT == "development"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Create a global settings instance
settings = get_settings()
