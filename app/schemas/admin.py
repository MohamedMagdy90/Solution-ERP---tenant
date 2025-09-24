"""
Pydantic schemas for admin dashboard and platform management.
"""

from datetime import datetime, date
from typing import Dict, List, Optional, Any
from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, Field, validator


# === Dashboard Statistics ===

class DashboardStats(BaseModel):
    """Overall platform statistics."""
    total_tenants: int = Field(..., ge=0, description="Total number of tenants")
    active_tenants: int = Field(..., ge=0, description="Number of active tenants")
    trial_tenants: int = Field(..., ge=0, description="Number of trial tenants")
    suspended_tenants: int = Field(..., ge=0, description="Number of suspended tenants")
    new_tenants_month: int = Field(..., ge=0, description="New tenants this month")
    new_tenants_week: int = Field(..., ge=0, description="New tenants this week")
    total_users: int = Field(..., ge=0, description="Total users across all tenants")
    total_api_calls: int = Field(..., ge=0, description="Total API calls today")
    total_storage_gb: float = Field(..., ge=0, description="Total storage used (GB)")
    total_transactions: int = Field(..., ge=0, description="Total transactions this month")
    subscription_distribution: Dict[str, int] = Field(..., description="Tenant count by plan")
    growth_rate: float = Field(..., description="Month-over-month growth rate (%)")
    timestamp: datetime = Field(..., description="Statistics timestamp")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# === Revenue Metrics ===

class RevenueMetrics(BaseModel):
    """Revenue and financial metrics."""
    mrr: float = Field(..., ge=0, description="Monthly Recurring Revenue")
    arr: float = Field(..., ge=0, description="Annual Recurring Revenue")
    churn_rate: float = Field(..., ge=0, le=100, description="Monthly churn rate (%)")
    arpu: float = Field(..., ge=0, description="Average Revenue Per User")
    clv: float = Field(..., ge=0, description="Customer Lifetime Value")
    revenue_by_plan: Dict[str, float] = Field(..., description="Revenue breakdown by plan")
    mrr_growth: float = Field(..., description="MRR growth rate (%)")
    projected_mrr_3m: float = Field(..., ge=0, description="Projected MRR in 3 months")
    projected_arr: float = Field(..., ge=0, description="Projected ARR")
    currency: str = Field(default="USD", description="Currency code")


# === Growth Metrics ===

class GrowthMetrics(BaseModel):
    """Growth and acquisition metrics."""
    daily_signups: List[Dict[str, Any]] = Field(..., description="Daily signup data")
    total_signups: int = Field(..., ge=0, description="Total signups in period")
    conversion_rate: float = Field(..., ge=0, le=100, description="Trial to paid conversion (%)")
    activation_rate: float = Field(..., ge=0, le=100, description="Activation rate (%)")
    retention_cohorts: List[Dict[str, Any]] = Field(..., description="Retention by cohort")
    growth_rate: float = Field(..., description="Overall growth rate (%)")
    avg_users_per_tenant: float = Field(..., ge=0, description="Average users per tenant")
    period_days: int = Field(..., ge=1, description="Analysis period in days")


# === System Health ===

class SystemHealth(BaseModel):
    """System health and monitoring status."""
    status: str = Field(..., description="Overall status: healthy, warning, unhealthy, critical")
    checks: Dict[str, Dict[str, Any]] = Field(..., description="Individual health checks")
    issues: List[str] = Field(..., description="List of current issues")
    timestamp: datetime = Field(..., description="Health check timestamp")
    uptime_seconds: int = Field(..., ge=0, description="System uptime in seconds")
    version: str = Field(..., description="API version")

    @validator('status')
    def validate_status(cls, v):
        allowed = ['healthy', 'warning', 'unhealthy', 'critical']
        if v not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return v

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# === Tenant Summary ===

class TenantSummary(BaseModel):
    """Summary information about a tenant."""
    id: UUID = Field(..., description="Tenant ID")
    company_name: str = Field(..., description="Company name")
    subdomain: str = Field(..., description="Tenant subdomain")
    subscription_plan: str = Field(..., description="Current plan")
    status: str = Field(..., description="Tenant status")
    created_at: datetime = Field(..., description="Creation date")
    mrr: float = Field(..., ge=0, description="Monthly recurring revenue")
    active_users: int = Field(..., ge=0, description="Number of active users")
    storage_gb: float = Field(..., ge=0, description="Storage used (GB)")
    health_score: float = Field(..., ge=0, le=100, description="Health score (0-100)")

    class Config:
        orm_mode = True
        json_encoders = {
            UUID: str,
            datetime: lambda v: v.isoformat()
        }


# === Platform Analytics ===

class PlatformAnalytics(BaseModel):
    """Comprehensive platform analytics."""
    period: str = Field(..., description="Analysis period")
    kpis: Dict[str, float] = Field(..., description="Key Performance Indicators")
    trends: Dict[str, List[Dict[str, Any]]] = Field(..., description="Trend data")
    forecasts: Dict[str, float] = Field(..., description="Forecasted metrics")
    recommendations: List[str] = Field(..., description="Action recommendations")
    generated_at: datetime = Field(..., description="Report generation time")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# === Alerts ===

class AlertResponse(BaseModel):
    """System alert or warning."""
    id: int = Field(..., description="Alert ID")
    severity: str = Field(..., description="Severity: low, medium, high, critical")
    category: str = Field(..., description="Alert category")
    title: str = Field(..., description="Alert title")
    description: str = Field(..., description="Detailed description")
    tenant_id: Optional[UUID] = Field(None, description="Related tenant ID")
    created_at: datetime = Field(..., description="Alert creation time")
    resolved_at: Optional[datetime] = Field(None, description="Resolution time")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional data")

    @validator('severity')
    def validate_severity(cls, v):
        allowed = ['low', 'medium', 'high', 'critical']
        if v not in allowed:
            raise ValueError(f"Severity must be one of: {', '.join(allowed)}")
        return v

    class Config:
        json_encoders = {
            UUID: str,
            datetime: lambda v: v.isoformat()
        }


# === Backup Status ===

class BackupStatus(BaseModel):
    """Backup operation status."""
    backup_id: str = Field(..., description="Backup identifier")
    status: str = Field(..., description="Status: initiated, in_progress, completed, failed")
    type: str = Field(..., description="Backup type: full, incremental")
    started_at: datetime = Field(..., description="Start time")
    completed_at: Optional[datetime] = Field(None, description="Completion time")
    size_gb: float = Field(..., ge=0, description="Backup size in GB")
    location: str = Field(..., description="Storage location")
    message: str = Field(..., description="Status message")
    error: Optional[str] = Field(None, description="Error message if failed")

    @validator('status')
    def validate_status(cls, v):
        allowed = ['initiated', 'in_progress', 'completed', 'failed']
        if v not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return v

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# === Admin User ===

class AdminUserResponse(BaseModel):
    """Admin user information."""
    id: UUID = Field(..., description="Admin ID")
    email: str = Field(..., description="Email address")
    username: str = Field(..., description="Username")
    full_name: str = Field(..., description="Full name")
    is_super_admin: bool = Field(..., description="Super admin status")
    is_active: bool = Field(..., description="Active status")
    permissions: Dict[str, bool] = Field(..., description="Permission flags")
    last_login_at: Optional[datetime] = Field(None, description="Last login time")
    created_at: datetime = Field(..., description="Creation time")

    class Config:
        orm_mode = True
        json_encoders = {
            UUID: str,
            datetime: lambda v: v.isoformat()
        }


# === Activity Log ===

class ActivityLog(BaseModel):
    """Admin activity log entry."""
    id: UUID = Field(..., description="Log ID")
    admin_id: UUID = Field(..., description="Admin who performed action")
    action: str = Field(..., description="Action performed")
    resource_type: str = Field(..., description="Resource type affected")
    resource_id: Optional[str] = Field(None, description="Resource ID")
    details: Optional[Dict[str, Any]] = Field(None, description="Action details")
    ip_address: Optional[str] = Field(None, description="IP address")
    timestamp: datetime = Field(..., description="Action timestamp")

    class Config:
        json_encoders = {
            UUID: str,
            datetime: lambda v: v.isoformat()
        }


# === Billing Summary ===

class BillingSummary(BaseModel):
    """Platform billing summary."""
    total_revenue: Decimal = Field(..., description="Total revenue")
    outstanding_amount: Decimal = Field(..., description="Outstanding payments")
    failed_payments: int = Field(..., ge=0, description="Number of failed payments")
    upcoming_renewals: int = Field(..., ge=0, description="Renewals in next 30 days")
    at_risk_revenue: Decimal = Field(..., description="Revenue at risk (churn)")
    payment_methods: Dict[str, int] = Field(..., description="Payment methods distribution")
    invoice_stats: Dict[str, Any] = Field(..., description="Invoice statistics")

    class Config:
        json_encoders = {
            Decimal: str
        }


# === Infrastructure Stats ===

class InfrastructureStats(BaseModel):
    """Infrastructure and resource statistics."""
    total_databases: int = Field(..., ge=0, description="Total tenant databases")
    total_storage_tb: float = Field(..., ge=0, description="Total storage in TB")
    avg_database_size_gb: float = Field(..., ge=0, description="Average database size")
    cpu_usage_percent: float = Field(..., ge=0, le=100, description="CPU usage")
    memory_usage_percent: float = Field(..., ge=0, le=100, description="Memory usage")
    network_bandwidth_mbps: float = Field(..., ge=0, description="Network usage in Mbps")
    estimated_monthly_cost: Decimal = Field(..., description="Infrastructure cost estimate")
    cost_per_tenant: Decimal = Field(..., description="Average cost per tenant")

    class Config:
        json_encoders = {
            Decimal: str
        }


# === Support Metrics ===

class SupportMetrics(BaseModel):
    """Customer support metrics."""
    open_tickets: int = Field(..., ge=0, description="Open support tickets")
    avg_response_time_hours: float = Field(..., ge=0, description="Average response time")
    avg_resolution_time_hours: float = Field(..., ge=0, description="Average resolution time")
    satisfaction_score: float = Field(..., ge=0, le=5, description="Customer satisfaction (1-5)")
    tickets_by_category: Dict[str, int] = Field(..., description="Tickets by category")
    escalated_tickets: int = Field(..., ge=0, description="Escalated tickets")
    sla_compliance_percent: float = Field(..., ge=0, le=100, description="SLA compliance")
