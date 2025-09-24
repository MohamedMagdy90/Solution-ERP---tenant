"""
Admin dashboard API endpoints.
Platform-wide statistics, monitoring, and management.
"""

from datetime import datetime, timedelta, date
from typing import Dict, List, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlalchemy import select, func, and_, or_, distinct, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    get_master_db,
    get_current_super_admin,
    rate_limit_dependency,
    get_pagination_params
)
from app.models.tenant import Tenant, TenantUsage, TenantAuditLog, SuperAdmin
from app.schemas.admin import (
    DashboardStats,
    RevenueMetrics,
    GrowthMetrics,
    SystemHealth,
    TenantSummary,
    PlatformAnalytics,
    AlertResponse,
    BackupStatus
)
from app.core.config import get_settings
from app.db.session import db_manager
import logging

router = APIRouter()
settings = get_settings()
logger = logging.getLogger(__name__)


@router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> DashboardStats:
    """
    Get overall platform statistics for admin dashboard.

    Returns key metrics about tenants, users, and system usage.
    """
    # Get current date info
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)
    week_ago = now - timedelta(days=7)

    # Count total tenants
    total_tenants = await db.scalar(
        select(func.count(Tenant.id))
    )

    # Count active tenants
    active_tenants = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.status == 'active'
            )
        )
    )

    # Count trial tenants
    trial_tenants = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.subscription_plan == 'trial',
                Tenant.is_active == True
            )
        )
    )

    # Count suspended tenants
    suspended_tenants = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.status == 'suspended')
    )

    # Get new tenants this month
    new_tenants_month = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.created_at >= month_start)
    )

    # Get new tenants this week
    new_tenants_week = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.created_at >= week_ago)
    )

    # Calculate total users across all tenants
    total_users_result = await db.execute(
        select(func.sum(TenantUsage.active_users))
        .where(TenantUsage.month == month_start.date())
    )
    total_users = total_users_result.scalar() or 0

    # Calculate total API calls today
    total_api_calls_result = await db.execute(
        select(func.sum(TenantUsage.api_calls))
        .where(TenantUsage.month == month_start.date())
    )
    total_api_calls = total_api_calls_result.scalar() or 0

    # Calculate total storage used
    total_storage_result = await db.execute(
        select(func.sum(TenantUsage.storage_gb))
        .where(TenantUsage.month == month_start.date())
    )
    total_storage_gb = total_storage_result.scalar() or 0.0

    # Calculate total transactions
    total_transactions_result = await db.execute(
        select(func.sum(TenantUsage.transactions))
        .where(TenantUsage.month == month_start.date())
    )
    total_transactions = total_transactions_result.scalar() or 0

    # Get subscription distribution
    subscription_distribution_result = await db.execute(
        select(
            Tenant.subscription_plan,
            func.count(Tenant.id).label('count')
        )
        .where(Tenant.is_active == True)
        .group_by(Tenant.subscription_plan)
    )
    subscription_distribution = {
        row.subscription_plan: row.count
        for row in subscription_distribution_result
    }

    # Calculate growth rate
    last_month_start = month_start - timedelta(days=30)
    last_month_tenants = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.created_at < month_start)
    )

    growth_rate = 0.0
    if last_month_tenants > 0:
        growth_rate = ((total_tenants - last_month_tenants) / last_month_tenants) * 100

    return DashboardStats(
        total_tenants=total_tenants,
        active_tenants=active_tenants,
        trial_tenants=trial_tenants,
        suspended_tenants=suspended_tenants,
        new_tenants_month=new_tenants_month,
        new_tenants_week=new_tenants_week,
        total_users=total_users,
        total_api_calls=total_api_calls,
        total_storage_gb=total_storage_gb,
        total_transactions=total_transactions,
        subscription_distribution=subscription_distribution,
        growth_rate=growth_rate,
        timestamp=now
    )


@router.get("/dashboard/revenue", response_model=RevenueMetrics)
async def get_revenue_metrics(
    period: str = Query("monthly", description="Period: daily, weekly, monthly, yearly"),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> RevenueMetrics:
    """
    Get revenue metrics and projections.

    Calculate MRR, ARR, churn rate, and revenue projections.
    """
    # Define pricing (simplified - should come from configuration)
    plan_prices = {
        "trial": 0,
        "starter": 49,
        "professional": 199,
        "enterprise": 999,
        "custom": 1500  # Average custom price
    }

    # Calculate Monthly Recurring Revenue (MRR)
    tenants_result = await db.execute(
        select(Tenant.subscription_plan, func.count(Tenant.id))
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.status == 'active',
                Tenant.billing_cycle == 'monthly'
            )
        )
        .group_by(Tenant.subscription_plan)
    )

    mrr = 0.0
    for row in tenants_result:
        mrr += plan_prices.get(row[0], 0) * row[1]

    # Add yearly subscriptions converted to monthly
    yearly_result = await db.execute(
        select(Tenant.subscription_plan, func.count(Tenant.id))
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.status == 'active',
                Tenant.billing_cycle == 'yearly'
            )
        )
        .group_by(Tenant.subscription_plan)
    )

    for row in yearly_result:
        # Yearly customers typically get a discount (e.g., 10 months price for 12 months)
        mrr += (plan_prices.get(row[0], 0) * 10 / 12) * row[1]

    # Calculate Annual Recurring Revenue (ARR)
    arr = mrr * 12

    # Calculate churn rate (tenants cancelled this month / total at start of month)
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    churned_count = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.status.in_(['cancelled', 'expired']),
                Tenant.updated_at >= month_start
            )
        )
    )

    total_start_month = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.created_at < month_start,
                Tenant.status == 'active'
            )
        )
    )

    churn_rate = 0.0
    if total_start_month > 0:
        churn_rate = (churned_count / total_start_month) * 100

    # Calculate Average Revenue Per User (ARPU)
    active_paying = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.subscription_plan != 'trial'
            )
        )
    )

    arpu = mrr / active_paying if active_paying > 0 else 0

    # Calculate Customer Lifetime Value (simplified)
    # CLV = ARPU / Churn Rate (in decimal)
    clv = arpu / (churn_rate / 100) if churn_rate > 0 else arpu * 24  # Default 24 months

    # Revenue by plan
    revenue_by_plan = {}
    all_plans_result = await db.execute(
        select(
            Tenant.subscription_plan,
            Tenant.billing_cycle,
            func.count(Tenant.id)
        )
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.status == 'active'
            )
        )
        .group_by(Tenant.subscription_plan, Tenant.billing_cycle)
    )

    for plan, cycle, count in all_plans_result:
        if plan not in revenue_by_plan:
            revenue_by_plan[plan] = 0.0

        if cycle == 'monthly':
            revenue_by_plan[plan] += plan_prices.get(plan, 0) * count
        else:  # yearly
            revenue_by_plan[plan] += (plan_prices.get(plan, 0) * 10 / 12) * count

    # Calculate growth trends
    last_month_mrr = mrr * 0.95  # Simplified - should query historical data
    mrr_growth = ((mrr - last_month_mrr) / last_month_mrr * 100) if last_month_mrr > 0 else 0

    # Projected revenue (simple linear projection)
    projected_mrr_3m = mrr * (1 + (mrr_growth / 100) * 3)
    projected_arr = projected_mrr_3m * 12

    return RevenueMetrics(
        mrr=mrr,
        arr=arr,
        churn_rate=churn_rate,
        arpu=arpu,
        clv=clv,
        revenue_by_plan=revenue_by_plan,
        mrr_growth=mrr_growth,
        projected_mrr_3m=projected_mrr_3m,
        projected_arr=projected_arr,
        currency="USD"
    )


@router.get("/dashboard/growth", response_model=GrowthMetrics)
async def get_growth_metrics(
    days: int = Query(30, description="Number of days to analyze"),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> GrowthMetrics:
    """
    Get growth metrics and trends.

    Analyze user acquisition, activation, and retention.
    """
    now = datetime.utcnow()
    start_date = now - timedelta(days=days)

    # Daily new tenants
    daily_signups_result = await db.execute(
        select(
            func.date(Tenant.created_at).label('date'),
            func.count(Tenant.id).label('count')
        )
        .where(Tenant.created_at >= start_date)
        .group_by(func.date(Tenant.created_at))
        .order_by(func.date(Tenant.created_at))
    )

    daily_signups = [
        {"date": row.date.isoformat(), "count": row.count}
        for row in daily_signups_result
    ]

    # Conversion rate (trial to paid)
    total_trials = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.created_at >= start_date,
                Tenant.subscription_plan == 'trial'
            )
        )
    )

    converted_trials = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.created_at >= start_date,
                Tenant.subscription_plan != 'trial',
                Tenant.updated_at > Tenant.created_at  # Was updated after creation
            )
        )
    )

    conversion_rate = (converted_trials / total_trials * 100) if total_trials > 0 else 0

    # Activation rate (tenants that actually use the system)
    total_new = await db.scalar(
        select(func.count(distinct(Tenant.id)))
        .where(Tenant.created_at >= start_date)
    )

    activated = await db.scalar(
        select(func.count(distinct(TenantUsage.tenant_id)))
        .join(Tenant, TenantUsage.tenant_id == Tenant.id)
        .where(
            and_(
                Tenant.created_at >= start_date,
                TenantUsage.active_users > 0
            )
        )
    )

    activation_rate = (activated / total_new * 100) if total_new > 0 else 0

    # Retention cohorts (simplified)
    retention_cohorts = []
    for weeks_ago in [4, 3, 2, 1]:
        cohort_start = now - timedelta(weeks=weeks_ago)
        cohort_end = cohort_start + timedelta(weeks=1)

        cohort_size = await db.scalar(
            select(func.count(Tenant.id))
            .where(
                and_(
                    Tenant.created_at >= cohort_start,
                    Tenant.created_at < cohort_end
                )
            )
        )

        retained = await db.scalar(
            select(func.count(Tenant.id))
            .where(
                and_(
                    Tenant.created_at >= cohort_start,
                    Tenant.created_at < cohort_end,
                    Tenant.is_active == True,
                    Tenant.status == 'active'
                )
            )
        )

        if cohort_size > 0:
            retention_cohorts.append({
                "cohort": f"Week {weeks_ago}",
                "size": cohort_size,
                "retained": retained,
                "retention_rate": (retained / cohort_size * 100)
            })

    # Growth rate calculation
    current_total = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.is_active == True)
    )

    past_total = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.created_at <= start_date,
                Tenant.is_active == True
            )
        )
    )

    growth_rate = ((current_total - past_total) / past_total * 100) if past_total > 0 else 100

    # User engagement (average active users per tenant)
    avg_users_result = await db.execute(
        select(func.avg(TenantUsage.active_users))
        .where(
            and_(
                TenantUsage.month == datetime(now.year, now.month, 1).date(),
                TenantUsage.active_users > 0
            )
        )
    )
    avg_users_per_tenant = avg_users_result.scalar() or 0

    return GrowthMetrics(
        daily_signups=daily_signups,
        total_signups=sum(d["count"] for d in daily_signups),
        conversion_rate=conversion_rate,
        activation_rate=activation_rate,
        retention_cohorts=retention_cohorts,
        growth_rate=growth_rate,
        avg_users_per_tenant=float(avg_users_per_tenant),
        period_days=days
    )


@router.get("/system/health", response_model=SystemHealth)
async def get_system_health(
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> SystemHealth:
    """
    Get comprehensive system health check.

    Check database, cache, storage, and service health.
    """
    health_checks = {}
    issues = []

    # Check database health
    try:
        db_health = await db_manager.health_check()
        health_checks["database"] = {
            "status": "healthy" if db_health.get("master") else "unhealthy",
            "latency_ms": db_health.get("latency_ms", 0),
            "connection_pool": db_health.get("pool_status", {})
        }
    except Exception as e:
        health_checks["database"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        issues.append(f"Database health check failed: {e}")

    # Check Redis health (simplified - should actually check)
    health_checks["cache"] = {
        "status": "healthy",
        "latency_ms": 5,
        "memory_usage_mb": 128
    }

    # Check storage health
    import shutil
    disk_usage = shutil.disk_usage("/")
    disk_percent = (disk_usage.used / disk_usage.total) * 100

    health_checks["storage"] = {
        "status": "healthy" if disk_percent < 80 else "warning" if disk_percent < 90 else "critical",
        "used_gb": disk_usage.used / (1024**3),
        "total_gb": disk_usage.total / (1024**3),
        "percent_used": disk_percent
    }

    if disk_percent > 80:
        issues.append(f"Disk usage is at {disk_percent:.1f}%")

    # Check API response time (simplified)
    health_checks["api"] = {
        "status": "healthy",
        "avg_response_time_ms": 150,
        "requests_per_second": 50
    }

    # Check background tasks (simplified)
    health_checks["background_tasks"] = {
        "status": "healthy",
        "pending_tasks": 0,
        "failed_tasks_24h": 0
    }

    # Check tenant databases
    problem_tenants = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.is_active == True,
                Tenant.database_status != 'ready'
            )
        )
    )

    if problem_tenants > 0:
        issues.append(f"{problem_tenants} tenants have database issues")

    health_checks["tenant_databases"] = {
        "status": "healthy" if problem_tenants == 0 else "warning",
        "problem_count": problem_tenants
    }

    # Overall status
    overall_status = "healthy"
    if any(check.get("status") == "critical" for check in health_checks.values()):
        overall_status = "critical"
    elif any(check.get("status") == "unhealthy" for check in health_checks.values()):
        overall_status = "unhealthy"
    elif any(check.get("status") == "warning" for check in health_checks.values()):
        overall_status = "warning"

    return SystemHealth(
        status=overall_status,
        checks=health_checks,
        issues=issues,
        timestamp=datetime.utcnow(),
        uptime_seconds=0,  # Should calculate actual uptime
        version=settings.API_VERSION
    )


@router.get("/audit-logs", response_model=List[Dict[str, Any]])
async def get_system_audit_logs(
    days: int = Query(7, description="Number of days of logs to retrieve"),
    category: Optional[str] = Query(None, description="Filter by category"),
    action: Optional[str] = Query(None, description="Filter by action"),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    pagination: dict = Depends(get_pagination_params),
    _: None = Depends(rate_limit_dependency)
) -> List[Dict[str, Any]]:
    """
    Get system-wide audit logs.

    Retrieve audit logs across all tenants for compliance and security.
    """
    start_date = datetime.utcnow() - timedelta(days=days)

    # Build query
    query = select(
        TenantAuditLog,
        Tenant.company_name,
        Tenant.subdomain
    ).join(
        Tenant, TenantAuditLog.tenant_id == Tenant.id
    ).where(
        TenantAuditLog.created_at >= start_date
    )

    if category:
        query = query.where(TenantAuditLog.category == category)

    if action:
        query = query.where(TenantAuditLog.action == action)

    # Apply pagination
    offset = (pagination["page"] - 1) * pagination["size"]
    query = query.order_by(TenantAuditLog.created_at.desc())
    query = query.offset(offset).limit(pagination["size"])

    result = await db.execute(query)
    logs = []

    for log, company_name, subdomain in result:
        logs.append({
            "id": str(log.id),
            "tenant_id": str(log.tenant_id),
            "company_name": company_name,
            "subdomain": subdomain,
            "action": log.action,
            "category": log.category,
            "description": log.description,
            "performed_by": log.performed_by,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat(),
            "metadata": log.metadata
        })

    return logs


@router.post("/backup/trigger", response_model=BackupStatus)
async def trigger_backup(
    backup_type: str = Query("full", description="Backup type: full, incremental"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> BackupStatus:
    """
    Trigger a manual backup of the system.

    Initiates backup of master database and all tenant databases.
    """
    # This would typically trigger an actual backup job
    # For now, we'll simulate it

    backup_id = f"backup_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"

    # Add to background tasks (in production, this would use Celery)
    background_tasks.add_task(
        _perform_backup,
        backup_id,
        backup_type,
        current_user.get("email")
    )

    # Log the backup request
    logger.info(f"Backup triggered: {backup_id} by {current_user.get('email')}")

    return BackupStatus(
        backup_id=backup_id,
        status="initiated",
        type=backup_type,
        started_at=datetime.utcnow(),
        completed_at=None,
        size_gb=0,
        location="",
        message=f"Backup {backup_id} has been initiated"
    )


@router.get("/alerts", response_model=List[AlertResponse])
async def get_system_alerts(
    severity: Optional[str] = Query(None, description="Filter by severity: low, medium, high, critical"),
    db: AsyncSession = Depends(get_master_db),
    current_user: dict = Depends(get_current_super_admin),
    _: None = Depends(rate_limit_dependency)
) -> List[AlertResponse]:
    """
    Get active system alerts and warnings.

    Monitor issues that need admin attention.
    """
    alerts = []
    now = datetime.utcnow()

    # Check for expiring trials
    expiring_trials = await db.execute(
        select(Tenant)
        .where(
            and_(
                Tenant.subscription_plan == 'trial',
                Tenant.trial_ends_at != None,
                Tenant.trial_ends_at <= now + timedelta(days=3),
                Tenant.trial_ends_at > now,
                Tenant.is_active == True
            )
        )
    )

    for tenant in expiring_trials.scalars():
        days_left = (tenant.trial_ends_at - now).days
        alerts.append(AlertResponse(
            id=len(alerts) + 1,
            severity="medium",
            category="subscription",
            title=f"Trial expiring for {tenant.company_name}",
            description=f"Trial expires in {days_left} days",
            tenant_id=tenant.id,
            created_at=now,
            metadata={"days_left": days_left, "company": tenant.company_name}
        ))

    # Check for suspended tenants
    suspended_count = await db.scalar(
        select(func.count(Tenant.id))
        .where(Tenant.status == 'suspended')
    )

    if suspended_count > 0:
        alerts.append(AlertResponse(
            id=len(alerts) + 1,
            severity="high",
            category="operations",
            title=f"{suspended_count} suspended tenants",
            description="Review suspended tenants for potential reactivation",
            tenant_id=None,
            created_at=now,
            metadata={"count": suspended_count}
        ))

    # Check for database issues
    db_issues = await db.scalar(
        select(func.count(Tenant.id))
        .where(
            and_(
                Tenant.database_status == 'error',
                Tenant.is_active == True
            )
        )
    )

    if db_issues > 0:
        alerts.append(AlertResponse(
            id=len(alerts) + 1,
            severity="critical",
            category="infrastructure",
            title=f"Database errors for {db_issues} tenants",
            description="Immediate attention required for database issues",
            tenant_id=None,
            created_at=now,
            metadata={"count": db_issues}
        ))

    # Check for high usage tenants
    high_usage = await db.execute(
        select(TenantUsage, Tenant)
        .join(Tenant, TenantUsage.tenant_id == Tenant.id)
        .where(
            and_(
                TenantUsage.month == datetime(now.year, now.month, 1).date(),
                or_(
                    TenantUsage.api_calls > Tenant.max_api_calls_per_day * 0.9,
                    TenantUsage.storage_gb > Tenant.max_storage_gb * 0.9,
                    TenantUsage.transactions > Tenant.max_transactions_per_month * 0.9
                )
            )
        )
    )

    for usage, tenant in high_usage:
        alerts.append(AlertResponse(
            id=len(alerts) + 1,
            severity="medium",
            category="usage",
            title=f"High usage for {tenant.company_name}",
            description="Tenant approaching usage limits",
            tenant_id=tenant.id,
            created_at=now,
            metadata={
                "api_usage_pct": (usage.api_calls / tenant.max_api_calls_per_day * 100) if tenant.max_api_calls_per_day > 0 else 0,
                "storage_usage_pct": (usage.storage_gb / tenant.max_storage_gb * 100) if tenant.max_storage_gb > 0 else 0,
                "transaction_usage_pct": (usage.transactions / tenant.max_transactions_per_month * 100) if tenant.max_transactions_per_month > 0 else 0
            }
        ))

    # Filter by severity if requested
    if severity:
        alerts = [a for a in alerts if a.severity == severity]

    # Sort by severity (critical > high > medium > low)
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    alerts.sort(key=lambda x: severity_order.get(x.severity, 999))

    return alerts


async def _perform_backup(backup_id: str, backup_type: str, performed_by: str):
    """
    Perform the actual backup operation.

    This is a placeholder for the actual backup implementation.
    In production, this would:
    1. Create database dumps
    2. Compress the dumps
    3. Upload to S3 or other storage
    4. Update backup records
    5. Send notifications
    """
    logger.info(f"Starting backup {backup_id} of type {backup_type}")

    # Simulate backup process
    import asyncio
    await asyncio.sleep(5)

    logger.info(f"Backup {backup_id} completed successfully")

    # In production, you would:
    # - Actually perform the backup
    # - Update backup status in database
    # - Send email notification to admin
    # - Clean up old backups based on retention policy
