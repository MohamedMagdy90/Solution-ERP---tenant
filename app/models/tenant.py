"""
Tenant management models for multi-tenant ERP system.
Implements complete tenant isolation with separate databases.
"""

from datetime import datetime, date
from typing import Optional, Dict, Any, List
from enum import Enum
import uuid

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Date,
    ForeignKey, Text, JSON, UniqueConstraint, Index, CheckConstraint,
    Numeric, BigInteger, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship, validates
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.sql import func

from app.db.base import Base, TimestampMixin, AuditMixin


class SubscriptionPlan(str, Enum):
    """Subscription plan types."""
    TRIAL = "trial"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
    CUSTOM = "custom"


class TenantStatus(str, Enum):
    """Tenant account status."""
    PENDING = "pending"  # Awaiting provisioning
    PROVISIONING = "provisioning"  # Being set up
    ACTIVE = "active"  # Fully operational
    SUSPENDED = "suspended"  # Temporarily disabled
    CANCELLED = "cancelled"  # Subscription cancelled
    EXPIRED = "expired"  # Trial/subscription expired
    ERROR = "error"  # Provisioning failed


class BillingCycle(str, Enum):
    """Billing cycle options."""
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUAL = "semi_annual"
    ANNUAL = "annual"
    CUSTOM = "custom"


class DatabaseStatus(str, Enum):
    """Database provisioning status."""
    NOT_CREATED = "not_created"
    CREATING = "creating"
    READY = "ready"
    MIGRATING = "migrating"
    ERROR = "error"
    DELETED = "deleted"


class Tenant(Base, TimestampMixin, AuditMixin):
    """
    Core tenant model representing a customer organization.
    Each tenant gets a completely separate database for data isolation.
    """
    __tablename__ = "tenants"
    __table_args__ = (
        UniqueConstraint("subdomain", name="uq_tenant_subdomain"),
        UniqueConstraint("company_email", name="uq_tenant_email"),
        Index("ix_tenant_status", "status"),
        Index("ix_tenant_plan", "subscription_plan"),
        Index("ix_tenant_created", "created_at"),
        {"schema": "public"}
    )

    # === PRIMARY KEY ===
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # === TENANT IDENTIFICATION ===
    tenant_code = Column(
        String(20),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique tenant identifier (e.g., ACME001)"
    )
    company_name = Column(String(200), nullable=False)
    legal_entity_name = Column(String(200), nullable=True)
    subdomain = Column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="Subdomain for tenant access (e.g., acme.erp.com)"
    )

    # === CONTACT INFORMATION ===
    company_email = Column(String(255), unique=True, nullable=False)
    company_phone = Column(String(50), nullable=True)
    company_website = Column(String(255), nullable=True)

    # === ADDRESS ===
    address_line1 = Column(String(255), nullable=True)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(100), nullable=True)
    state_province = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    country = Column(String(2), nullable=True, comment="ISO 3166-1 alpha-2 country code")

    # === SUBSCRIPTION ===
    subscription_plan = Column(
        SQLEnum(SubscriptionPlan),
        default=SubscriptionPlan.TRIAL,
        nullable=False
    )
    status = Column(
        SQLEnum(TenantStatus),
        default=TenantStatus.PENDING,
        nullable=False,
        index=True
    )
    billing_cycle = Column(
        SQLEnum(BillingCycle),
        default=BillingCycle.MONTHLY,
        nullable=False
    )

    # === SUBSCRIPTION DATES ===
    trial_start_date = Column(Date, nullable=True)
    trial_end_date = Column(Date, nullable=True)
    subscription_start_date = Column(Date, nullable=True)
    subscription_end_date = Column(Date, nullable=True)
    next_billing_date = Column(Date, nullable=True)
    cancellation_date = Column(Date, nullable=True)

    # === LIMITS (from subscription plan) ===
    max_companies = Column(Integer, default=1, nullable=False)
    max_users_per_company = Column(Integer, default=5, nullable=False)
    max_transactions_per_month = Column(Integer, default=1000, nullable=False)
    max_storage_gb = Column(Float, default=10.0, nullable=False)
    max_api_calls_per_day = Column(Integer, default=10000, nullable=False)

    # === DATABASE CONFIGURATION ===
    database_name = Column(
        String(100),
        unique=True,
        nullable=True,
        comment="Tenant's dedicated database name"
    )
    database_status = Column(
        SQLEnum(DatabaseStatus),
        default=DatabaseStatus.NOT_CREATED,
        nullable=False
    )
    database_size_mb = Column(Float, default=0.0, nullable=False)
    database_created_at = Column(DateTime(timezone=True), nullable=True)
    database_last_backup = Column(DateTime(timezone=True), nullable=True)

    # === BILLING ===
    monthly_rate = Column(Numeric(10, 2), default=0.00, nullable=False)
    annual_rate = Column(Numeric(10, 2), default=0.00, nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    tax_id = Column(String(50), nullable=True)
    billing_email = Column(String(255), nullable=True)
    payment_method = Column(String(50), nullable=True)
    stripe_customer_id = Column(String(100), nullable=True, unique=True)

    # === SETTINGS ===
    settings = Column(
        JSONB,
        default={},
        nullable=False,
        comment="Tenant-specific settings and preferences"
    )
    feature_flags = Column(
        JSONB,
        default={},
        nullable=False,
        comment="Enabled features for this tenant"
    )

    # === SECURITY ===
    allowed_ip_ranges = Column(ARRAY(String), default=[], nullable=False)
    two_factor_required = Column(Boolean, default=False, nullable=False)
    sso_enabled = Column(Boolean, default=False, nullable=False)
    sso_provider = Column(String(50), nullable=True)
    sso_config = Column(JSONB, nullable=True)

    # === METADATA ===
    industry = Column(String(100), nullable=True)
    employee_count = Column(String(50), nullable=True)
    annual_revenue = Column(String(50), nullable=True)
    timezone = Column(String(50), default="UTC", nullable=False)
    locale = Column(String(10), default="en_US", nullable=False)

    # === FLAGS ===
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    is_beta_tester = Column(Boolean, default=False, nullable=False)
    auto_renew = Column(Boolean, default=True, nullable=False)

    # === RELATIONSHIPS ===
    usage_records = relationship("TenantUsage", back_populates="tenant", cascade="all, delete-orphan")
    audit_logs = relationship("TenantAuditLog", back_populates="tenant", cascade="all, delete-orphan")
    api_keys = relationship("TenantAPIKey", back_populates="tenant", cascade="all, delete-orphan")

    # === VALIDATORS ===
    @validates("subdomain")
    def validate_subdomain(self, key, value):
        """Validate subdomain format."""
        if not value:
            raise ValueError("Subdomain is required")

        # Only allow lowercase letters, numbers, and hyphens
        import re
        if not re.match(r"^[a-z0-9-]+$", value):
            raise ValueError("Subdomain can only contain lowercase letters, numbers, and hyphens")

        # Reserved subdomains
        reserved = ["www", "api", "admin", "app", "portal", "dashboard", "help", "support"]
        if value in reserved:
            raise ValueError(f"Subdomain '{value}' is reserved")

        return value.lower()

    @validates("company_email")
    def validate_email(self, key, value):
        """Validate email format."""
        import re
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, value):
            raise ValueError("Invalid email format")
        return value.lower()

    # === HYBRID PROPERTIES ===
    @hybrid_property
    def is_trial(self) -> bool:
        """Check if tenant is on trial."""
        return self.subscription_plan == SubscriptionPlan.TRIAL

    @hybrid_property
    def is_paid(self) -> bool:
        """Check if tenant is on a paid plan."""
        return self.subscription_plan != SubscriptionPlan.TRIAL

    @hybrid_property
    def days_until_expiry(self) -> Optional[int]:
        """Calculate days until subscription expires."""
        if self.subscription_end_date:
            delta = self.subscription_end_date - date.today()
            return delta.days
        return None

    @hybrid_property
    def is_expired(self) -> bool:
        """Check if subscription has expired."""
        if self.subscription_end_date:
            return date.today() > self.subscription_end_date
        return False

    def __repr__(self):
        return f"<Tenant {self.tenant_code}: {self.company_name}>"


class TenantUsage(Base, TimestampMixin):
    """
    Track tenant resource usage for billing and limits enforcement.
    """
    __tablename__ = "tenant_usage"
    __table_args__ = (
        UniqueConstraint("tenant_id", "date", name="uq_tenant_usage_date"),
        Index("ix_tenant_usage_date", "date"),
        {"schema": "public"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    date = Column(Date, nullable=False, default=date.today)

    # === USAGE METRICS ===
    companies_count = Column(Integer, default=0, nullable=False)
    users_count = Column(Integer, default=0, nullable=False)
    active_users_count = Column(Integer, default=0, nullable=False)
    transactions_count = Column(Integer, default=0, nullable=False)
    api_calls_count = Column(Integer, default=0, nullable=False)
    storage_used_mb = Column(Float, default=0.0, nullable=False)
    database_size_mb = Column(Float, default=0.0, nullable=False)

    # === DETAILED METRICS ===
    invoices_created = Column(Integer, default=0, nullable=False)
    orders_processed = Column(Integer, default=0, nullable=False)
    reports_generated = Column(Integer, default=0, nullable=False)
    emails_sent = Column(Integer, default=0, nullable=False)
    login_count = Column(Integer, default=0, nullable=False)

    # === PERFORMANCE METRICS ===
    avg_response_time_ms = Column(Float, nullable=True)
    error_count = Column(Integer, default=0, nullable=False)
    uptime_percentage = Column(Float, default=100.0, nullable=False)

    # === RELATIONSHIPS ===
    tenant = relationship("Tenant", back_populates="usage_records")

    def __repr__(self):
        return f"<TenantUsage {self.tenant_id} on {self.date}>"


class TenantAuditLog(Base, TimestampMixin):
    """
    Audit log for tenant-level actions and changes.
    """
    __tablename__ = "tenant_audit_logs"
    __table_args__ = (
        Index("ix_audit_tenant_id", "tenant_id"),
        Index("ix_audit_created", "created_at"),
        Index("ix_audit_action", "action"),
        {"schema": "public"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)

    # === AUDIT DETAILS ===
    action = Column(String(100), nullable=False)
    category = Column(String(50), nullable=False)  # subscription, billing, security, etc.
    description = Column(Text, nullable=True)

    # === WHO ===
    performed_by = Column(String(255), nullable=True)  # Email or system
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)

    # === WHAT CHANGED ===
    old_value = Column(JSONB, nullable=True)
    new_value = Column(JSONB, nullable=True)
    metadata = Column(JSONB, nullable=True)

    # === RELATIONSHIPS ===
    tenant = relationship("Tenant", back_populates="audit_logs")

    def __repr__(self):
        return f"<TenantAuditLog {self.action} for {self.tenant_id}>"


class TenantAPIKey(Base, TimestampMixin):
    """
    API keys for programmatic tenant access.
    """
    __tablename__ = "tenant_api_keys"
    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_api_key_hash"),
        Index("ix_api_key_tenant", "tenant_id"),
        {"schema": "public"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)

    # === KEY DETAILS ===
    name = Column(String(100), nullable=False)
    key_hash = Column(String(255), nullable=False, unique=True)  # Store hash, not plain key
    key_prefix = Column(String(10), nullable=False)  # For identification (e.g., "sk_live_")

    # === PERMISSIONS ===
    scopes = Column(ARRAY(String), default=[], nullable=False)
    rate_limit_per_minute = Column(Integer, default=60, nullable=False)

    # === VALIDITY ===
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    usage_count = Column(Integer, default=0, nullable=False)

    # === METADATA ===
    created_by = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    allowed_ips = Column(ARRAY(String), default=[], nullable=True)

    # === RELATIONSHIPS ===
    tenant = relationship("Tenant", back_populates="api_keys")

    def __repr__(self):
        return f"<TenantAPIKey {self.name} for {self.tenant_id}>"


class SuperAdmin(Base, TimestampMixin, AuditMixin):
    """
    Super admin users who can manage all tenants.
    """
    __tablename__ = "super_admins"
    __table_args__ = (
        UniqueConstraint("email", name="uq_super_admin_email"),
        {"schema": "public"}
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # === USER DETAILS ===
    email = Column(String(255), nullable=False, unique=True)
    username = Column(String(100), nullable=False, unique=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)

    # === PERMISSIONS ===
    is_super_admin = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    can_create_tenants = Column(Boolean, default=True, nullable=False)
    can_delete_tenants = Column(Boolean, default=False, nullable=False)
    can_access_billing = Column(Boolean, default=True, nullable=False)
    can_access_all_tenants = Column(Boolean, default=True, nullable=False)

    # === SECURITY ===
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    last_login_ip = Column(String(45), nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)

    # === MFA ===
    mfa_enabled = Column(Boolean, default=False, nullable=False)
    mfa_secret = Column(String(255), nullable=True)

    # === PASSWORD RESET ===
    reset_token_hash = Column(String(255), nullable=True)
    reset_token_expires_at = Column(DateTime(timezone=True), nullable=True)

    # === METADATA ===
    phone = Column(String(20), nullable=True)
    department = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)

    @validates("email")
    def validate_email(self, key, value):
        """Validate email format."""
        import re
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}

        if not re.match(pattern, value):
            raise ValueError("Invalid email format")
        return value.lower()

    @hybrid_property
    def is_locked(self) -> bool:
        """Check if account is locked."""
        if self.locked_until:
            return datetime.utcnow() < self.locked_until
        return False

    def __repr__(self):
        return f"<SuperAdmin {self.email}>"
