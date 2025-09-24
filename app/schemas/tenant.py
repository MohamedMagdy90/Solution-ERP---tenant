"""
Pydantic schemas for tenant management API.
Provides request/response validation and serialization.
"""

from datetime import datetime, date
from typing import Optional, List, Dict, Any
from decimal import Decimal
import re

from pydantic import (
    BaseModel, Field, EmailStr, validator,
    constr, conint, confloat, HttpUrl
)

from app.models.tenant import (
    SubscriptionPlan, TenantStatus, BillingCycle, DatabaseStatus
)


# === BASE SCHEMAS ===

class TenantBase(BaseModel):
    """Base schema for tenant data."""

    company_name: constr(min_length=1, max_length=200) = Field(
        ...,
        description="Company name"
    )
    legal_entity_name: Optional[constr(max_length=200)] = Field(
        None,
        description="Legal entity name if different from company name"
    )
    subdomain: constr(min_length=3, max_length=50, regex="^[a-z0-9-]+$") = Field(
        ...,
        description="Subdomain for tenant access (lowercase, alphanumeric, hyphens only)"
    )
    company_email: EmailStr = Field(
        ...,
        description="Primary company email"
    )
    company_phone: Optional[constr(max_length=50)] = Field(
        None,
        description="Company phone number"
    )
    company_website: Optional[HttpUrl] = Field(
        None,
        description="Company website URL"
    )

    # Address
    address_line1: Optional[constr(max_length=255)] = None
    address_line2: Optional[constr(max_length=255)] = None
    city: Optional[constr(max_length=100)] = None
    state_province: Optional[constr(max_length=100)] = None
    postal_code: Optional[constr(max_length=20)] = None
    country: Optional[constr(min_length=2, max_length=2)] = Field(
        None,
        description="ISO 3166-1 alpha-2 country code"
    )

    # Metadata
    industry: Optional[constr(max_length=100)] = None
    employee_count: Optional[constr(max_length=50)] = None
    timezone: Optional[constr(max_length=50)] = Field(
        "UTC",
        description="Timezone (e.g., America/New_York)"
    )
    locale: Optional[constr(max_length=10)] = Field(
        "en_US",
        description="Locale (e.g., en_US, fr_FR)"
    )

    @validator("subdomain")
    def validate_subdomain(cls, v):
        """Validate subdomain format and reserved names."""
        if not v:
            raise ValueError("Subdomain is required")

        v = v.lower()

        # Check format
        if not re.match(r"^[a-z0-9-]+$", v):
            raise ValueError("Subdomain can only contain lowercase letters, numbers, and hyphens")

        # Check reserved subdomains
        reserved = [
            "www", "api", "admin", "app", "portal", "dashboard",
            "help", "support", "blog", "mail", "ftp", "ssh"
        ]
        if v in reserved:
            raise ValueError(f"Subdomain '{v}' is reserved")

        return v

    @validator("country")
    def validate_country(cls, v):
        """Validate country code."""
        if v and len(v) != 2:
            raise ValueError("Country must be ISO 3166-1 alpha-2 code")
        return v.upper() if v else v

    class Config:
        orm_mode = True
        use_enum_values = True


# === CREATE SCHEMAS ===

class TenantCreate(TenantBase):
    """Schema for creating a new tenant."""

    subscription_plan: SubscriptionPlan = Field(
        SubscriptionPlan.TRIAL,
        description="Subscription plan"
    )
    billing_cycle: BillingCycle = Field(
        BillingCycle.MONTHLY,
        description="Billing cycle"
    )

    # Admin user details
    admin_email: Optional[EmailStr] = Field(
        None,
        description="Admin user email (defaults to admin@subdomain.local)"
    )
    admin_name: Optional[constr(max_length=200)] = Field(
        None,
        description="Admin user full name"
    )

    # Billing
    billing_email: Optional[EmailStr] = Field(
        None,
        description="Billing contact email"
    )
    tax_id: Optional[constr(max_length=50)] = Field(
        None,
        description="Tax ID / VAT number"
    )

    # Optional overrides for limits
    max_companies: Optional[conint(ge=1)] = None
    max_users_per_company: Optional[conint(ge=1)] = None
    max_transactions_per_month: Optional[conint(ge=0)] = None
    max_storage_gb: Optional[confloat(ge=0)] = None

    # Additional metadata
    currency: Optional[constr(min_length=3, max_length=3)] = Field(
        "USD",
        description="Currency code (ISO 4217)"
    )
    notes: Optional[constr(max_length=1000)] = Field(
        None,
        description="Internal notes about the tenant"
    )

    # Audit
    created_by: Optional[str] = Field(
        None,
        description="User who created the tenant"
    )
    created_by_ip: Optional[str] = Field(
        None,
        description="IP address of creator"
    )


# === UPDATE SCHEMAS ===

class TenantUpdate(BaseModel):
    """Schema for updating tenant information."""

    company_name: Optional[constr(min_length=1, max_length=200)] = None
    legal_entity_name: Optional[constr(max_length=200)] = None
    company_email: Optional[EmailStr] = None
    company_phone: Optional[constr(max_length=50)] = None
    company_website: Optional[HttpUrl] = None

    # Address
    address_line1: Optional[constr(max_length=255)] = None
    address_line2: Optional[constr(max_length=255)] = None
    city: Optional[constr(max_length=100)] = None
    state_province: Optional[constr(max_length=100)] = None
    postal_code: Optional[constr(max_length=20)] = None
    country: Optional[constr(min_length=2, max_length=2)] = None

    # Metadata
    industry: Optional[constr(max_length=100)] = None
    employee_count: Optional[constr(max_length=50)] = None
    timezone: Optional[constr(max_length=50)] = None
    locale: Optional[constr(max_length=10)] = None

    # Billing
    billing_email: Optional[EmailStr] = None
    tax_id: Optional[constr(max_length=50)] = None

    class Config:
        orm_mode = True


class TenantSubscriptionUpdate(BaseModel):
    """Schema for updating tenant subscription."""

    subscription_plan: SubscriptionPlan
    billing_cycle: BillingCycle
    auto_renew: Optional[bool] = True

    class Config:
        use_enum_values = True


# === RESPONSE SCHEMAS ===

class TenantResponse(TenantBase):
    """Schema for tenant response."""

    id: str
    tenant_code: str
    subscription_plan: SubscriptionPlan
    status: TenantStatus
    billing_cycle: BillingCycle

    # Dates
    created_at: datetime
    updated_at: datetime
    trial_start_date: Optional[date] = None
    trial_end_date: Optional[date] = None
    subscription_start_date: Optional[date] = None
    subscription_end_date: Optional[date] = None
    next_billing_date: Optional[date] = None

    # Limits
    max_companies: int
    max_users_per_company: int
    max_transactions_per_month: int
    max_storage_gb: float
    max_api_calls_per_day: int

    # Database
    database_name: Optional[str] = None
    database_status: DatabaseStatus
    database_size_mb: float
    database_created_at: Optional[datetime] = None
    database_last_backup: Optional[datetime] = None

    # Billing
    monthly_rate: Decimal
    annual_rate: Decimal
    currency: str

    # Flags
    is_active: bool
    is_verified: bool
    is_beta_tester: bool
    auto_renew: bool

    # Computed fields
    is_trial: bool
    is_paid: bool
    days_until_expiry: Optional[int] = None
    is_expired: bool

    class Config:
        orm_mode = True
        use_enum_values = True


class TenantListResponse(BaseModel):
    """Schema for paginated tenant list."""

    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_previous: bool
    items: List[TenantResponse]


# === USAGE SCHEMAS ===

class TenantUsageResponse(BaseModel):
    """Schema for tenant usage statistics."""

    tenant_id: str
    date: date

    # Current usage
    companies_count: int
    users_count: int
    active_users_count: int
    transactions_count: int
    api_calls_count: int
    storage_used_mb: float
    database_size_mb: float

    # Limits
    max_companies: int
    max_users_per_company: int
    max_transactions_per_month: int
    max_storage_gb: float
    max_api_calls_per_day: int

    # Usage percentages
    companies_usage_percent: float
    users_usage_percent: float
    transactions_usage_percent: float
    storage_usage_percent: float
    api_usage_percent: float

    # Detailed metrics
    invoices_created: int
    orders_processed: int
    reports_generated: int
    emails_sent: int
    login_count: int

    # Performance
    avg_response_time_ms: Optional[float] = None
    error_count: int
    uptime_percentage: float

    class Config:
        orm_mode = True


# === AUDIT SCHEMAS ===

class TenantAuditLogResponse(BaseModel):
    """Schema for audit log entries."""

    id: str
    tenant_id: str
    action: str
    category: str
    description: Optional[str] = None
    performed_by: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime
    old_value: Optional[Dict[str, Any]] = None
    new_value: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None

    class Config:
        orm_mode = True


# === PROVISIONING SCHEMAS ===

class TenantProvisionResult(BaseModel):
    """Schema for tenant provisioning result."""

    success: bool
    tenant_id: str
    tenant_code: str
    database_name: str
    subdomain: str
    admin_email: str
    admin_password: str
    message: str
    provisioning_time_seconds: Optional[float] = None


# === HEALTH CHECK SCHEMAS ===

class TenantHealthResponse(BaseModel):
    """Schema for tenant health check."""

    tenant_id: str
    status: str  # healthy, degraded, unhealthy
    database_connected: bool
    database_size_mb: float
    active_connections: int
    last_backup: Optional[datetime] = None
    uptime_hours: float
    error_rate_percent: float
    avg_response_time_ms: float

    issues: List[str] = []
    recommendations: List[str] = []


# === API KEY SCHEMAS ===

class APIKeyCreate(BaseModel):
    """Schema for creating API key."""

    name: constr(min_length=1, max_length=100)
    description: Optional[str] = None
    scopes: List[str] = []
    expires_in_days: Optional[conint(ge=1, le=365)] = None
    rate_limit_per_minute: conint(ge=1, le=1000) = 60
    allowed_ips: Optional[List[str]] = None


class APIKeyResponse(BaseModel):
    """Schema for API key response."""

    id: str
    name: str
    key: str  # Only returned on creation
    key_prefix: str
    scopes: List[str]
    expires_at: Optional[datetime] = None
    created_at: datetime
    last_used_at: Optional[datetime] = None
    is_active: bool

    class Config:
        orm_mode = True


# === ADDITIONAL REQUEST SCHEMAS ===

class TenantSuspend(BaseModel):
    """Schema for suspending a tenant."""

    reason: constr(min_length=1, max_length=500) = Field(
        ...,
        description="Reason for suspension"
    )
    notify_tenant: bool = Field(
        True,
        description="Whether to notify the tenant via email"
    )


class TenantActivate(BaseModel):
    """Schema for activating a tenant."""

    extend_days: Optional[conint(ge=0, le=365)] = Field(
        None,
        description="Number of days to extend subscription"
    )
    notify_tenant: bool = Field(
        True,
        description="Whether to notify the tenant via email"
    )


# === DETAIL RESPONSE SCHEMAS ===

class TenantDetailResponse(TenantResponse):
    """Detailed tenant response with optional usage and audit data."""

    latest_usage: Optional[TenantUsageResponse] = None
    recent_audit_logs: Optional[List[TenantAuditLogResponse]] = None
    api_keys_count: Optional[int] = None
    active_sessions_count: Optional[int] = None


# === STATISTICS SCHEMAS ===

class TenantStatsResponse(BaseModel):
    """Schema for tenant statistics response."""

    tenant_id: str
    period_days: int
    usage_statistics: Dict[str, Any]
    utilization: Dict[str, float]
    audit_summary: Dict[str, int]
    subscription_info: Dict[str, Any]


class TenantStatistics(BaseModel):
    """Schema for tenant statistics dashboard."""

    total_tenants: int
    active_tenants: int
    trial_tenants: int
    paid_tenants: int
    suspended_tenants: int

    new_tenants_today: int
    new_tenants_this_week: int
    new_tenants_this_month: int

    total_revenue_monthly: Decimal
    total_revenue_annual: Decimal
    average_revenue_per_tenant: Decimal

    total_users: int
    total_companies: int
    total_transactions: int
    total_storage_gb: float

    by_plan: Dict[str, int]
    by_country: Dict[str, int]
    by_industry: Dict[str, int]
