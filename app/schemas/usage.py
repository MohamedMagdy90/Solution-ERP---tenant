"""
Pydantic schemas for usage tracking and monitoring.
"""

from datetime import date, datetime
from typing import Dict, List, Optional, Any
from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, Field, validator


# === Request Schemas ===

class UsageTrackRequest(BaseModel):
    """Request to track a usage event."""
    event_type: str = Field(
        ...,
        description="Type of event: login, transaction, api_call, storage_update, user_added, user_removed"
    )
    quantity: int = Field(
        default=1,
        ge=0,
        description="Quantity to track (default: 1)"
    )
    value: Optional[float] = Field(
        None,
        ge=0,
        description="Optional value for events like storage_update (in GB)"
    )
    metadata: Optional[Dict[str, Any]] = Field(
        None,
        description="Additional metadata for the event"
    )

    @validator('event_type')
    def validate_event_type(cls, v):
        allowed_types = [
            'login', 'transaction', 'api_call',
            'storage_update', 'user_added', 'user_removed'
        ]
        if v not in allowed_types:
            raise ValueError(f"Event type must be one of: {', '.join(allowed_types)}")
        return v


# === Response Schemas ===

class UsageStats(BaseModel):
    """Current usage statistics."""
    active_users: int = Field(..., ge=0, description="Number of active users")
    api_calls: int = Field(..., ge=0, description="Number of API calls")
    storage_gb: float = Field(..., ge=0, description="Storage used in GB")
    transactions: int = Field(..., ge=0, description="Number of transactions")
    login_count: int = Field(..., ge=0, description="Number of logins")
    companies_count: int = Field(..., ge=0, description="Number of companies")


class UsageLimits(BaseModel):
    """Subscription plan limits."""
    max_users: int = Field(..., ge=0, description="Maximum users allowed")
    max_api_calls: int = Field(..., ge=0, description="Maximum API calls per day")
    max_storage_gb: float = Field(..., ge=0, description="Maximum storage in GB")
    max_transactions: int = Field(..., ge=0, description="Maximum transactions per month")
    max_companies: int = Field(..., ge=0, description="Maximum companies allowed")


class UsageResponse(BaseModel):
    """Response with current usage and limits."""
    tenant_id: UUID = Field(..., description="Tenant ID")
    month: date = Field(..., description="Usage month")
    usage: UsageStats = Field(..., description="Current usage statistics")
    limits: UsageLimits = Field(..., description="Plan limits")
    percentages: Dict[str, float] = Field(..., description="Usage percentages by resource")
    limits_exceeded: bool = Field(..., description="Whether any limits are exceeded")
    warnings: List[str] = Field(..., description="Resources approaching limits")

    class Config:
        orm_mode = True
        json_encoders = {
            UUID: str,
            date: lambda v: v.isoformat(),
            datetime: lambda v: v.isoformat()
        }


class UsageHistoryResponse(BaseModel):
    """Historical usage data."""
    tenant_id: UUID = Field(..., description="Tenant ID")
    month: date = Field(..., description="Usage month")
    usage: UsageStats = Field(..., description="Usage statistics for the month")
    estimated_cost: float = Field(..., ge=0, description="Estimated cost in USD")
    created_at: datetime = Field(..., description="Record creation time")
    updated_at: datetime = Field(..., description="Last update time")

    class Config:
        orm_mode = True
        json_encoders = {
            UUID: str,
            date: lambda v: v.isoformat(),
            datetime: lambda v: v.isoformat()
        }


class UsageAlert(BaseModel):
    """Usage alert for limits approaching or exceeded."""
    id: int = Field(..., description="Alert ID")
    tenant_id: UUID = Field(..., description="Tenant ID")
    resource: str = Field(..., description="Resource type")
    current_usage: float = Field(..., ge=0, description="Current usage value")
    limit: float = Field(..., ge=0, description="Resource limit")
    percentage: float = Field(..., ge=0, le=200, description="Usage percentage")
    severity: str = Field(..., description="Alert severity: low, medium, high, critical")
    message: str = Field(..., description="Alert message")
    created_at: datetime = Field(..., description="Alert creation time")

    @validator('severity')
    def validate_severity(cls, v):
        allowed_severities = ['low', 'medium', 'high', 'critical']
        if v not in allowed_severities:
            raise ValueError(f"Severity must be one of: {', '.join(allowed_severities)}")
        return v

    class Config:
        json_encoders = {
            UUID: str,
            datetime: lambda v: v.isoformat()
        }


class UsageSummary(BaseModel):
    """Summary of usage across all tenants (admin view)."""
    total_tenants: int = Field(..., ge=0, description="Total number of tenants")
    total_users: int = Field(..., ge=0, description="Total users across all tenants")
    total_api_calls: int = Field(..., ge=0, description="Total API calls today")
    total_storage_gb: float = Field(..., ge=0, description="Total storage used")
    total_transactions: int = Field(..., ge=0, description="Total transactions this month")
    tenants_near_limits: int = Field(..., ge=0, description="Tenants approaching limits")
    tenants_over_limits: int = Field(..., ge=0, description="Tenants exceeding limits")

    class Config:
        orm_mode = True


class UsageTrend(BaseModel):
    """Usage trend analysis."""
    resource: str = Field(..., description="Resource type")
    period: str = Field(..., description="Time period: daily, weekly, monthly")
    trend: str = Field(..., description="Trend direction: increasing, stable, decreasing")
    change_percentage: float = Field(..., description="Percentage change")
    forecast_next_period: Optional[float] = Field(None, description="Forecasted usage")
    recommendation: Optional[str] = Field(None, description="Action recommendation")


class BillingEstimate(BaseModel):
    """Billing estimate based on usage."""
    tenant_id: UUID = Field(..., description="Tenant ID")
    period_start: date = Field(..., description="Billing period start")
    period_end: date = Field(..., description="Billing period end")
    base_cost: Decimal = Field(..., description="Base subscription cost")
    overage_costs: Dict[str, Decimal] = Field(..., description="Overage costs by resource")
    total_estimated: Decimal = Field(..., description="Total estimated cost")
    currency: str = Field(default="USD", description="Currency code")

    class Config:
        json_encoders = {
            UUID: str,
            date: lambda v: v.isoformat(),
            Decimal: str
        }


class ResourceQuota(BaseModel):
    """Resource quota allocation."""
    resource: str = Field(..., description="Resource name")
    allocated: float = Field(..., ge=0, description="Allocated amount")
    used: float = Field(..., ge=0, description="Used amount")
    available: float = Field(..., ge=0, description="Available amount")
    unit: str = Field(..., description="Unit of measurement")
    reset_period: Optional[str] = Field(None, description="Reset period: daily, monthly, never")


class UsageReport(BaseModel):
    """Comprehensive usage report."""
    tenant_id: UUID = Field(..., description="Tenant ID")
    report_date: date = Field(..., description="Report generation date")
    period: str = Field(..., description="Report period")
    summary: UsageStats = Field(..., description="Usage summary")
    trends: List[UsageTrend] = Field(..., description="Usage trends")
    alerts: List[UsageAlert] = Field(..., description="Active alerts")
    quotas: List[ResourceQuota] = Field(..., description="Resource quotas")
    billing_estimate: BillingEstimate = Field(..., description="Billing estimate")
    recommendations: List[str] = Field(..., description="Optimization recommendations")

    class Config:
        json_encoders = {
            UUID: str,
            date: lambda v: v.isoformat(),
            datetime: lambda v: v.isoformat(),
            Decimal: str
        }
