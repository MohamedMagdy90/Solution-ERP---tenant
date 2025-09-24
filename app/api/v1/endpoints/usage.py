"""
Usage tracking and limit enforcement endpoints.
Critical for billing and preventing abuse.
"""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    get_master_db,
    get_current_super_admin,
    rate_limit_dependency,
    get_pagination_params
)
from app.models.tenant import Tenant, TenantUsage, TenantAuditLog
from app.schemas.usage import (
    UsageResponse,
    UsageHistoryResponse,
    UsageTrackRequest,
    UsageStats,
    UsageLimits,
    UsageAlert
)
from app.core.config import get_settings

router = APIRouter()
settings = get_settings()


@router.get("/tenants/{tenant_id}/usage", response_model=UsageResponse)
async def get_current_usage(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> UsageResponse:
    """
    Get current month's usage statistics for a tenant.

    Returns usage metrics compared to subscription limits.
    """
    # Verify tenant exists
    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    tenant = tenant_result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant {tenant_id} not found"
        )

    # Get current month's start date
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    # Query current month's usage
    usage_result = await db.execute(
        select(TenantUsage).where(
            and_(
                TenantUsage.tenant_id == tenant_id,
                TenantUsage.month == month_start.date()
            )
        )
    )
    usage = usage_result.scalar_one_or_none()

    # If no usage record exists for this month, create one
    if not usage:
        usage = TenantUsage(
            tenant_id=tenant_id,
            month=month_start.date(),
            active_users=0,
            api_calls=0,
            storage_gb=0.0,
            transactions=0,
            login_count=0,
            companies_count=0
        )
        db.add(usage)
        await db.commit()
        await db.refresh(usage)

    # Calculate usage percentages
    usage_percentages = {
        "users": (usage.active_users / tenant.max_users_per_company * 100)
                if tenant.max_users_per_company > 0 else 0,
        "api_calls": (usage.api_calls / tenant.max_api_calls_per_day * 100)
                    if tenant.max_api_calls_per_day > 0 else 0,
        "storage": (usage.storage_gb / tenant.max_storage_gb * 100)
                  if tenant.max_storage_gb > 0 else 0,
        "transactions": (usage.transactions / tenant.max_transactions_per_month * 100)
                       if tenant.max_transactions_per_month > 0 else 0,
    }

    # Determine if any limits are exceeded
    limits_exceeded = any(pct >= 100 for pct in usage_percentages.values())
    warnings = [key for key, pct in usage_percentages.items() if pct >= 80]

    return UsageResponse(
        tenant_id=tenant_id,
        month=usage.month,
        usage=UsageStats(
            active_users=usage.active_users,
            api_calls=usage.api_calls,
            storage_gb=usage.storage_gb,
            transactions=usage.transactions,
            login_count=usage.login_count,
            companies_count=usage.companies_count
        ),
        limits=UsageLimits(
            max_users=tenant.max_users_per_company,
            max_api_calls=tenant.max_api_calls_per_day,
            max_storage_gb=tenant.max_storage_gb,
            max_transactions=tenant.max_transactions_per_month,
            max_companies=tenant.max_companies
        ),
        percentages=usage_percentages,
        limits_exceeded=limits_exceeded,
        warnings=warnings
    )


@router.post("/tenants/{tenant_id}/usage/track", response_model=Dict[str, Any])
async def track_usage_event(
    tenant_id: UUID,
    request: UsageTrackRequest,
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> Dict[str, Any]:
    """
    Track a usage event for a tenant.

    Event types:
    - login: User login event
    - transaction: Business transaction
    - api_call: API endpoint call
    - storage_update: Storage usage change
    - user_added: New user added
    - user_removed: User removed
    """
    # Verify tenant exists and is active
    tenant_result = await db.execute(
        select(Tenant).where(
            and_(
                Tenant.id == tenant_id,
                Tenant.is_active == True
            )
        )
    )
    tenant = tenant_result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Active tenant {tenant_id} not found"
        )

    # Get or create current month's usage record
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    usage_result = await db.execute(
        select(TenantUsage).where(
            and_(
                TenantUsage.tenant_id == tenant_id,
                TenantUsage.month == month_start.date()
            )
        ).with_for_update()  # Lock for update
    )
    usage = usage_result.scalar_one_or_none()

    if not usage:
        usage = TenantUsage(
            tenant_id=tenant_id,
            month=month_start.date(),
            active_users=0,
            api_calls=0,
            storage_gb=0.0,
            transactions=0,
            login_count=0,
            companies_count=0
        )
        db.add(usage)

    # Track the event
    limit_warning = None
    limit_exceeded = False

    if request.event_type == "login":
        usage.login_count += request.quantity

    elif request.event_type == "transaction":
        new_total = usage.transactions + request.quantity
        if new_total > tenant.max_transactions_per_month:
            limit_exceeded = True
            limit_warning = f"Transaction limit exceeded: {new_total}/{tenant.max_transactions_per_month}"
        else:
            usage.transactions = new_total
            if new_total >= tenant.max_transactions_per_month * 0.8:
                limit_warning = f"Approaching transaction limit: {new_total}/{tenant.max_transactions_per_month}"

    elif request.event_type == "api_call":
        new_total = usage.api_calls + request.quantity
        if new_total > tenant.max_api_calls_per_day:
            limit_exceeded = True
            limit_warning = f"API call limit exceeded: {new_total}/{tenant.max_api_calls_per_day}"
        else:
            usage.api_calls = new_total
            if new_total >= tenant.max_api_calls_per_day * 0.8:
                limit_warning = f"Approaching API call limit: {new_total}/{tenant.max_api_calls_per_day}"

    elif request.event_type == "storage_update":
        # For storage, the quantity is the new total, not an increment
        if request.value and request.value > tenant.max_storage_gb:
            limit_exceeded = True
            limit_warning = f"Storage limit exceeded: {request.value}/{tenant.max_storage_gb} GB"
        else:
            usage.storage_gb = request.value or usage.storage_gb
            if usage.storage_gb >= tenant.max_storage_gb * 0.8:
                limit_warning = f"Approaching storage limit: {usage.storage_gb}/{tenant.max_storage_gb} GB"

    elif request.event_type == "user_added":
        new_total = usage.active_users + request.quantity
        if new_total > tenant.max_users_per_company:
            limit_exceeded = True
            limit_warning = f"User limit exceeded: {new_total}/{tenant.max_users_per_company}"
        else:
            usage.active_users = new_total
            if new_total >= tenant.max_users_per_company * 0.8:
                limit_warning = f"Approaching user limit: {new_total}/{tenant.max_users_per_company}"

    elif request.event_type == "user_removed":
        usage.active_users = max(0, usage.active_users - request.quantity)

    # If limit exceeded, log it and potentially suspend tenant
    if limit_exceeded:
        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=tenant_id,
            action="limit_exceeded",
            category="usage",
            description=limit_warning,
            performed_by="system"
        )
        db.add(audit_log)

        # TODO: Send notification to tenant admin
        # TODO: Consider auto-suspension based on settings

        await db.commit()

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=limit_warning
        )

    # Save usage update
    await db.commit()
    await db.refresh(usage)

    # Create audit log for tracking
    audit_log = TenantAuditLog(
        tenant_id=tenant_id,
        action=f"usage_tracked_{request.event_type}",
        category="usage",
        description=f"Tracked {request.quantity} {request.event_type} events",
        performed_by=current_user.get("email", "system")
    )
    db.add(audit_log)
    await db.commit()

    return {
        "status": "tracked",
        "event_type": request.event_type,
        "quantity": request.quantity,
        "current_usage": {
            "active_users": usage.active_users,
            "api_calls": usage.api_calls,
            "storage_gb": usage.storage_gb,
            "transactions": usage.transactions,
            "login_count": usage.login_count
        },
        "warning": limit_warning
    }


@router.get("/tenants/{tenant_id}/usage/history", response_model=List[UsageHistoryResponse])
async def get_usage_history(
    tenant_id: UUID,
    start_date: date = Query(..., description="Start date for usage history"),
    end_date: date = Query(..., description="End date for usage history"),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    pagination: dict = Depends(get_pagination_params),
    _: None = Depends(rate_limit_dependency)
) -> List[UsageHistoryResponse]:
    """
    Get historical usage data for a tenant within a date range.

    Returns time series data for analyzing usage trends.
    """
    # Verify tenant exists
    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    tenant = tenant_result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant {tenant_id} not found"
        )

    # Validate date range
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must be before end date"
        )

    # Limit to maximum 12 months
    max_date_range = timedelta(days=365)
    if end_date - start_date > max_date_range:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Date range cannot exceed 12 months"
        )

    # Query usage history
    offset = (pagination["page"] - 1) * pagination["size"]

    usage_result = await db.execute(
        select(TenantUsage)
        .where(
            and_(
                TenantUsage.tenant_id == tenant_id,
                TenantUsage.month >= start_date,
                TenantUsage.month <= end_date
            )
        )
        .order_by(TenantUsage.month.desc())
        .offset(offset)
        .limit(pagination["size"])
    )
    usage_records = usage_result.scalars().all()

    # Format response
    history = []
    for record in usage_records:
        # Calculate costs (simplified - should use actual billing rates)
        estimated_cost = (
            (record.active_users * 10) +  # $10 per user
            (record.api_calls * 0.001) +  # $0.001 per API call
            (record.storage_gb * 0.5) +   # $0.50 per GB
            (record.transactions * 0.01)  # $0.01 per transaction
        )

        history.append(UsageHistoryResponse(
            tenant_id=tenant_id,
            month=record.month,
            usage=UsageStats(
                active_users=record.active_users,
                api_calls=record.api_calls,
                storage_gb=record.storage_gb,
                transactions=record.transactions,
                login_count=record.login_count,
                companies_count=record.companies_count
            ),
            estimated_cost=estimated_cost,
            created_at=record.created_at,
            updated_at=record.updated_at
        ))

    return history


@router.get("/tenants/{tenant_id}/usage/limits", response_model=Dict[str, Any])
async def check_usage_limits(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> Dict[str, Any]:
    """
    Check if tenant is within usage limits.

    Returns detailed limit status and recommendations.
    """
    # Get current usage
    usage_response = await get_current_usage(tenant_id, db, current_user, _)

    # Analyze limits
    recommendations = []

    for resource, percentage in usage_response.percentages.items():
        if percentage >= 100:
            recommendations.append({
                "resource": resource,
                "severity": "critical",
                "message": f"{resource.title()} limit exceeded. Consider upgrading your plan.",
                "action": "upgrade_required"
            })
        elif percentage >= 90:
            recommendations.append({
                "resource": resource,
                "severity": "high",
                "message": f"{resource.title()} usage is at {percentage:.1f}%. Limit will be reached soon.",
                "action": "upgrade_recommended"
            })
        elif percentage >= 80:
            recommendations.append({
                "resource": resource,
                "severity": "medium",
                "message": f"{resource.title()} usage is at {percentage:.1f}%. Monitor closely.",
                "action": "monitor"
            })

    # Get tenant info
    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    tenant = tenant_result.scalar_one_or_none()

    return {
        "tenant_id": tenant_id,
        "subscription_plan": tenant.subscription_plan,
        "usage_summary": usage_response.percentages,
        "limits_ok": not usage_response.limits_exceeded,
        "warnings": usage_response.warnings,
        "recommendations": recommendations,
        "upgrade_options": _get_upgrade_options(tenant.subscription_plan)
    }


@router.post("/tenants/{tenant_id}/usage/reset", response_model=Dict[str, str])
async def reset_usage_counters(
    tenant_id: UUID,
    counters: List[str] = Query(
        ...,
        description="Counters to reset: api_calls, login_count"
    ),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> Dict[str, str]:
    """
    Reset specific daily usage counters for a tenant.

    Only resets daily counters like API calls and login count.
    Monthly counters (transactions, storage) are not reset.
    """
    # Verify tenant exists
    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    tenant = tenant_result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant {tenant_id} not found"
        )

    # Get current month's usage
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    usage_result = await db.execute(
        select(TenantUsage).where(
            and_(
                TenantUsage.tenant_id == tenant_id,
                TenantUsage.month == month_start.date()
            )
        ).with_for_update()
    )
    usage = usage_result.scalar_one_or_none()

    if not usage:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No usage record found for current month"
        )

    # Reset specified counters
    reset_counters = []
    for counter in counters:
        if counter == "api_calls":
            usage.api_calls = 0
            reset_counters.append("api_calls")
        elif counter == "login_count":
            usage.login_count = 0
            reset_counters.append("login_count")
        else:
            # Only daily counters can be reset
            continue

    # Create audit log
    audit_log = TenantAuditLog(
        tenant_id=tenant_id,
        action="usage_counters_reset",
        category="usage",
        description=f"Reset counters: {', '.join(reset_counters)}",
        performed_by=current_user.get("email", "system")
    )
    db.add(audit_log)

    await db.commit()

    return {
        "status": "success",
        "message": f"Reset {len(reset_counters)} counters",
        "reset_counters": ", ".join(reset_counters)
    }


@router.get("/tenants/{tenant_id}/usage/alerts", response_model=List[UsageAlert])
async def get_usage_alerts(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> List[UsageAlert]:
    """
    Get active usage alerts for a tenant.

    Returns alerts for limits that are close to being exceeded.
    """
    # Get current usage
    usage_response = await get_current_usage(tenant_id, db, current_user, _)

    alerts = []
    alert_id = 1

    for resource, percentage in usage_response.percentages.items():
        if percentage >= 80:
            severity = "critical" if percentage >= 100 else "high" if percentage >= 90 else "medium"

            alerts.append(UsageAlert(
                id=alert_id,
                tenant_id=tenant_id,
                resource=resource,
                current_usage=getattr(usage_response.usage,
                                     f"{resource[:-1] if resource.endswith('s') else resource}", 0),
                limit=getattr(usage_response.limits,
                            f"max_{resource[:-1] if resource.endswith('s') else resource}", 0),
                percentage=percentage,
                severity=severity,
                message=_get_alert_message(resource, percentage),
                created_at=datetime.utcnow()
            ))
            alert_id += 1

    return alerts


def _get_upgrade_options(current_plan: str) -> List[Dict[str, Any]]:
    """Get available upgrade options based on current plan."""
    plans = {
        "trial": ["starter", "professional", "enterprise"],
        "starter": ["professional", "enterprise"],
        "professional": ["enterprise"],
        "enterprise": []
    }

    upgrade_options = []
    for plan in plans.get(current_plan, []):
        upgrade_options.append({
            "plan": plan,
            "benefits": _get_plan_benefits(plan),
            "price": _get_plan_price(plan)
        })

    return upgrade_options


def _get_plan_benefits(plan: str) -> List[str]:
    """Get benefits for a specific plan."""
    benefits = {
        "starter": [
            "Up to 10 users",
            "1,000 API calls/day",
            "10 GB storage",
            "5,000 transactions/month",
            "Email support"
        ],
        "professional": [
            "Up to 50 users",
            "10,000 API calls/day",
            "100 GB storage",
            "50,000 transactions/month",
            "Priority support",
            "Advanced analytics"
        ],
        "enterprise": [
            "Unlimited users",
            "Unlimited API calls",
            "1 TB storage",
            "Unlimited transactions",
            "24/7 phone support",
            "Custom integrations",
            "Dedicated account manager"
        ]
    }
    return benefits.get(plan, [])


def _get_plan_price(plan: str) -> Dict[str, Any]:
    """Get pricing for a specific plan."""
    prices = {
        "starter": {"monthly": 49, "yearly": 490, "currency": "USD"},
        "professional": {"monthly": 199, "yearly": 1990, "currency": "USD"},
        "enterprise": {"monthly": "Custom", "yearly": "Custom", "currency": "USD"}
    }
    return prices.get(plan, {})


def _get_alert_message(resource: str, percentage: float) -> str:
    """Generate alert message based on resource and usage percentage."""
    if percentage >= 100:
        return f"Your {resource} limit has been exceeded. Please upgrade your plan to continue."
    elif percentage >= 90:
        return f"You've used {percentage:.1f}% of your {resource} limit. Consider upgrading soon."
    elif percentage >= 80:
        return f"You've used {percentage:.1f}% of your {resource} limit. Monitor your usage closely."
    else:
        return f"Your {resource} usage is at {percentage:.1f}%."
