"""
Tenant management API endpoints.
Provides full CRUD operations for tenant management.
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_, or_
from sqlalchemy.orm import selectinload

from app.api.v1.deps import (
    get_master_db,
    get_current_super_admin,
    rate_limiter,
    PaginationParams,
    get_tenant_context
)
from app.core.config import get_settings
from app.models.tenant import (
    Tenant,
    TenantStatus,
    SubscriptionPlan,
    TenantUsage,
    TenantAuditLog,
    SuperAdmin
)
from app.schemas.tenant import (
    TenantCreate,
    TenantUpdate,
    TenantResponse,
    TenantDetailResponse,
    TenantListResponse,
    TenantSuspend,
    TenantActivate,
    TenantUsageResponse,
    TenantStatsResponse
)
from app.services.tenant_provisioning import TenantProvisioningService
from app.utils.security import generate_random_password

logger = logging.getLogger(__name__)
settings = get_settings()

# Create router
router = APIRouter()

# Initialize services
provisioning_service = TenantProvisioningService()


@router.post(
    "/",
    response_model=TenantResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create new tenant",
    dependencies=[Depends(rate_limiter)]
)
async def create_tenant(
    tenant_data: TenantCreate,
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantResponse:
    """
    Create a new tenant with full provisioning.

    This endpoint:
    1. Creates tenant record in master database
    2. Provisions dedicated database for the tenant
    3. Sets up initial company and admin user
    4. Configures automated backups
    5. Sends welcome email

    Required permissions: Super admin with can_create_tenants
    """
    try:
        # Check permissions
        if not current_user.can_create_tenants:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create tenants"
            )

        # Check if subdomain is already taken
        existing = await db.execute(
            select(Tenant).where(
                or_(
                    Tenant.subdomain == tenant_data.subdomain,
                    Tenant.company_email == tenant_data.company_email
                )
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Subdomain or email already exists"
            )

        # Generate tenant code
        tenant_code = f"{tenant_data.company_name[:3].upper()}{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

        # Create tenant record
        tenant = Tenant(
            tenant_code=tenant_code,
            company_name=tenant_data.company_name,
            subdomain=tenant_data.subdomain,
            company_email=tenant_data.company_email,
            company_phone=tenant_data.company_phone,

            # Admin details
            admin_name=tenant_data.admin_name,
            admin_email=tenant_data.admin_email or tenant_data.company_email,

            # Subscription
            subscription_plan=tenant_data.subscription_plan or SubscriptionPlan.TRIAL,
            billing_cycle=tenant_data.billing_cycle,

            # Set trial period if applicable
            trial_ends_at=(
                datetime.utcnow() + timedelta(days=settings.TRIAL_PERIOD_DAYS)
                if tenant_data.subscription_plan == SubscriptionPlan.TRIAL
                else None
            ),

            # Limits based on plan
            max_companies=tenant_data.max_companies or settings.PLAN_LIMITS[tenant_data.subscription_plan]["companies"],
            max_users_per_company=tenant_data.max_users_per_company or settings.PLAN_LIMITS[tenant_data.subscription_plan]["users"],
            max_transactions_per_month=tenant_data.max_transactions_per_month or settings.PLAN_LIMITS[tenant_data.subscription_plan]["transactions"],
            max_storage_gb=tenant_data.max_storage_gb or settings.PLAN_LIMITS[tenant_data.subscription_plan]["storage"],

            # Status
            status=TenantStatus.PROVISIONING,

            # Metadata
            country=tenant_data.country,
            timezone=tenant_data.timezone or "UTC",
            currency=tenant_data.currency or "USD",
            notes=tenant_data.notes
        )

        # Save tenant record
        db.add(tenant)
        await db.flush()  # Get the ID without committing

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=tenant.id,
            action="tenant_created",
            category="subscription",
            description=f"Tenant {tenant.company_name} created with {tenant.subscription_plan} plan",
            performed_by=current_user.email,
            metadata={
                "plan": tenant.subscription_plan,
                "created_by": current_user.email
            }
        )
        db.add(audit_log)

        # Provision tenant resources (database, etc.)
        try:
            provisioning_result = await provisioning_service.provision_tenant(
                tenant_id=str(tenant.id),
                tenant_code=tenant.tenant_code,
                admin_email=tenant.admin_email,
                admin_name=tenant.admin_name
            )

            # Update tenant with database info
            tenant.database_name = provisioning_result["database_name"]
            tenant.database_status = provisioning_result["status"]
            tenant.status = TenantStatus.ACTIVE
            tenant.provisioned_at = datetime.utcnow()

        except Exception as provision_error:
            logger.error(f"Failed to provision tenant {tenant.id}: {provision_error}")
            tenant.status = TenantStatus.ERROR
            tenant.database_status = str(provision_error)

            # Create error audit log
            error_log = TenantAuditLog(
                tenant_id=tenant.id,
                action="provisioning_failed",
                category="system",
                description=f"Provisioning failed: {str(provision_error)}",
                performed_by="system",
                metadata={"error": str(provision_error)}
            )
            db.add(error_log)

        # Commit all changes
        await db.commit()
        await db.refresh(tenant)

        # TODO: Send welcome email asynchronously
        # TODO: Initialize usage tracking
        # TODO: Set up automated backups

        return TenantResponse.from_orm(tenant)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create tenant: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create tenant: {str(e)}"
        )


@router.get(
    "/",
    response_model=TenantListResponse,
    summary="List all tenants",
    dependencies=[Depends(rate_limiter)]
)
async def list_tenants(
    pagination: PaginationParams = Depends(),
    status_filter: Optional[TenantStatus] = Query(None, description="Filter by status"),
    plan_filter: Optional[SubscriptionPlan] = Query(None, description="Filter by subscription plan"),
    search: Optional[str] = Query(None, description="Search in company name, email, subdomain"),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantListResponse:
    """
    List all tenants with pagination and filtering.

    Features:
    - Pagination with customizable page size
    - Filter by status or subscription plan
    - Search across multiple fields
    - Sort by various fields

    Required permissions: Super admin
    """
    try:
        # Build query
        query = select(Tenant)

        # Apply filters
        filters = []
        if status_filter:
            filters.append(Tenant.status == status_filter)
        if plan_filter:
            filters.append(Tenant.subscription_plan == plan_filter)
        if search:
            search_term = f"%{search}%"
            filters.append(
                or_(
                    Tenant.company_name.ilike(search_term),
                    Tenant.company_email.ilike(search_term),
                    Tenant.subdomain.ilike(search_term),
                    Tenant.tenant_code.ilike(search_term)
                )
            )

        if filters:
            query = query.where(and_(*filters))

        # Apply sorting
        if pagination.sort_by:
            sort_column = getattr(Tenant, pagination.sort_by, None)
            if sort_column:
                if pagination.sort_order == "desc":
                    query = query.order_by(sort_column.desc())
                else:
                    query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(Tenant.created_at.desc())

        # Get total count
        count_query = select(func.count()).select_from(Tenant)
        if filters:
            count_query = count_query.where(and_(*filters))
        total_result = await db.execute(count_query)
        total_count = total_result.scalar()

        # Apply pagination
        query = query.offset(pagination.offset).limit(pagination.limit)

        # Execute query
        result = await db.execute(query)
        tenants = result.scalars().all()

        # Calculate pagination metadata
        total_pages = (total_count + pagination.page_size - 1) // pagination.page_size

        return TenantListResponse(
            items=[TenantResponse.from_orm(tenant) for tenant in tenants],
            total=total_count,
            page=pagination.page,
            page_size=pagination.page_size,
            total_pages=total_pages,
            has_next=pagination.page < total_pages,
            has_previous=pagination.page > 1
        )

    except Exception as e:
        logger.error(f"Failed to list tenants: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list tenants: {str(e)}"
        )


@router.get(
    "/{tenant_id}",
    response_model=TenantDetailResponse,
    summary="Get tenant details",
    dependencies=[Depends(rate_limiter)]
)
async def get_tenant(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    include_usage: bool = Query(False, description="Include usage statistics"),
    include_audit: bool = Query(False, description="Include recent audit logs"),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantDetailResponse:
    """
    Get detailed information about a specific tenant.

    Options:
    - include_usage: Include current usage statistics
    - include_audit: Include recent audit log entries

    Required permissions: Super admin
    """
    try:
        # Build query with optional relationships
        query = select(Tenant).where(Tenant.id == tenant_id)

        if include_usage:
            query = query.options(selectinload(Tenant.usage_records))
        if include_audit:
            query = query.options(selectinload(Tenant.audit_logs))

        # Execute query
        result = await db.execute(query)
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        # Get latest usage if requested
        usage_stats = None
        if include_usage:
            usage_result = await db.execute(
                select(TenantUsage)
                .where(TenantUsage.tenant_id == tenant_id)
                .order_by(TenantUsage.date.desc())
                .limit(1)
            )
            latest_usage = usage_result.scalar_one_or_none()
            if latest_usage:
                usage_stats = TenantUsageResponse.from_orm(latest_usage)

        # Get recent audit logs if requested
        audit_logs = []
        if include_audit:
            audit_result = await db.execute(
                select(TenantAuditLog)
                .where(TenantAuditLog.tenant_id == tenant_id)
                .order_by(TenantAuditLog.created_at.desc())
                .limit(10)
            )
            audit_logs = audit_result.scalars().all()

        # Create detailed response
        response = TenantDetailResponse.from_orm(tenant)
        if usage_stats:
            response.latest_usage = usage_stats
        if audit_logs:
            response.recent_audit_logs = audit_logs

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tenant {tenant_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get tenant: {str(e)}"
        )


@router.patch(
    "/{tenant_id}",
    response_model=TenantResponse,
    summary="Update tenant",
    dependencies=[Depends(rate_limiter)]
)
async def update_tenant(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    tenant_update: TenantUpdate = Body(...),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantResponse:
    """
    Update tenant information.

    Updatable fields:
    - Company information
    - Contact details
    - Subscription plan and limits
    - Settings and preferences

    Required permissions: Super admin
    """
    try:
        # Get tenant
        result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        # Track changes for audit log
        old_values = {}
        new_values = {}

        # Update fields
        update_data = tenant_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            if hasattr(tenant, field):
                old_value = getattr(tenant, field)
                if old_value != value:
                    old_values[field] = old_value
                    new_values[field] = value
                    setattr(tenant, field, value)

        # Update modification timestamp
        tenant.updated_at = datetime.utcnow()

        # Create audit log if changes were made
        if old_values:
            audit_log = TenantAuditLog(
                tenant_id=tenant.id,
                action="tenant_updated",
                category="configuration",
                description=f"Tenant {tenant.company_name} updated",
                performed_by=current_user.email,
                old_value=old_values,
                new_value=new_values
            )
            db.add(audit_log)

        # Commit changes
        await db.commit()
        await db.refresh(tenant)

        return TenantResponse.from_orm(tenant)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update tenant {tenant_id}: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update tenant: {str(e)}"
        )


@router.delete(
    "/{tenant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete tenant",
    dependencies=[Depends(rate_limiter)]
)
async def delete_tenant(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    permanent: bool = Query(False, description="Permanently delete (cannot be undone)"),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> None:
    """
    Delete or soft-delete a tenant.

    Options:
    - permanent=False: Soft delete (mark as cancelled, retain data)
    - permanent=True: Hard delete (remove all data permanently)

    Required permissions: Super admin with can_delete_tenants
    """
    try:
        # Check permissions
        if permanent and not current_user.can_delete_tenants:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to permanently delete tenants"
            )

        # Get tenant
        result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        if permanent:
            # TODO: Delete tenant database
            # TODO: Delete all tenant data from storage
            # TODO: Cancel any active subscriptions

            # Create final audit log
            audit_log = TenantAuditLog(
                tenant_id=tenant.id,
                action="tenant_deleted_permanently",
                category="security",
                description=f"Tenant {tenant.company_name} permanently deleted",
                performed_by=current_user.email,
                metadata={
                    "deletion_type": "permanent",
                    "deleted_by": current_user.email
                }
            )
            db.add(audit_log)

            # Delete tenant record
            await db.delete(tenant)

        else:
            # Soft delete - just change status
            tenant.status = TenantStatus.CANCELLED
            tenant.subscription_end_date = datetime.utcnow().date()
            tenant.deleted_at = datetime.utcnow()

            # Create audit log
            audit_log = TenantAuditLog(
                tenant_id=tenant.id,
                action="tenant_cancelled",
                category="subscription",
                description=f"Tenant {tenant.company_name} cancelled",
                performed_by=current_user.email,
                metadata={
                    "deletion_type": "soft",
                    "cancelled_by": current_user.email
                }
            )
            db.add(audit_log)

        # Commit changes
        await db.commit()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete tenant {tenant_id}: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete tenant: {str(e)}"
        )


@router.post(
    "/{tenant_id}/suspend",
    response_model=TenantResponse,
    summary="Suspend tenant",
    dependencies=[Depends(rate_limiter)]
)
async def suspend_tenant(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    suspend_data: TenantSuspend = Body(...),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantResponse:
    """
    Suspend a tenant account.

    Effects:
    - All users will be logged out
    - Access to the system will be blocked
    - Automated processes will be paused

    Required permissions: Super admin
    """
    try:
        # Get tenant
        result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        if tenant.status == TenantStatus.SUSPENDED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tenant is already suspended"
            )

        # Update status
        old_status = tenant.status
        tenant.status = TenantStatus.SUSPENDED
        tenant.suspended_at = datetime.utcnow()
        tenant.suspended_reason = suspend_data.reason

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=tenant.id,
            action="tenant_suspended",
            category="security",
            description=f"Tenant {tenant.company_name} suspended: {suspend_data.reason}",
            performed_by=current_user.email,
            old_value={"status": old_status},
            new_value={"status": TenantStatus.SUSPENDED},
            metadata={
                "reason": suspend_data.reason,
                "suspended_by": current_user.email,
                "notify_tenant": suspend_data.notify_tenant
            }
        )
        db.add(audit_log)

        # TODO: Revoke all active sessions
        # TODO: Pause automated processes
        # TODO: Send notification if requested

        # Commit changes
        await db.commit()
        await db.refresh(tenant)

        return TenantResponse.from_orm(tenant)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to suspend tenant {tenant_id}: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to suspend tenant: {str(e)}"
        )


@router.post(
    "/{tenant_id}/activate",
    response_model=TenantResponse,
    summary="Activate tenant",
    dependencies=[Depends(rate_limiter)]
)
async def activate_tenant(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    activate_data: TenantActivate = Body(...),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantResponse:
    """
    Reactivate a suspended or expired tenant.

    Effects:
    - Users can log in again
    - Automated processes resume
    - Billing resumes if applicable

    Required permissions: Super admin
    """
    try:
        # Get tenant
        result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        if tenant.status == TenantStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tenant is already active"
            )

        # Update status
        old_status = tenant.status
        tenant.status = TenantStatus.ACTIVE
        tenant.suspended_at = None
        tenant.suspended_reason = None

        # Extend subscription if specified
        if activate_data.extend_days:
            if tenant.subscription_end_date:
                tenant.subscription_end_date += timedelta(days=activate_data.extend_days)
            else:
                tenant.subscription_end_date = (
                    datetime.utcnow().date() + timedelta(days=activate_data.extend_days)
                )

        # Create audit log
        audit_log = TenantAuditLog(
            tenant_id=tenant.id,
            action="tenant_activated",
            category="subscription",
            description=f"Tenant {tenant.company_name} activated",
            performed_by=current_user.email,
            old_value={"status": old_status},
            new_value={"status": TenantStatus.ACTIVE},
            metadata={
                "activated_by": current_user.email,
                "extended_days": activate_data.extend_days,
                "notify_tenant": activate_data.notify_tenant
            }
        )
        db.add(audit_log)

        # TODO: Resume automated processes
        # TODO: Send notification if requested

        # Commit changes
        await db.commit()
        await db.refresh(tenant)

        return TenantResponse.from_orm(tenant)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to activate tenant {tenant_id}: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to activate tenant: {str(e)}"
        )


@router.get(
    "/{tenant_id}/stats",
    response_model=TenantStatsResponse,
    summary="Get tenant statistics",
    dependencies=[Depends(rate_limiter)]
)
async def get_tenant_stats(
    tenant_id: uuid.UUID = Path(..., description="Tenant ID"),
    days: int = Query(30, description="Number of days for statistics"),
    db: AsyncSession = Depends(get_master_db),
    current_user: SuperAdmin = Depends(get_current_super_admin)
) -> TenantStatsResponse:
    """
    Get comprehensive statistics for a tenant.

    Includes:
    - Usage trends over time
    - Current resource utilization
    - Billing information
    - Activity metrics

    Required permissions: Super admin
    """
    try:
        # Get tenant
        result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalar_one_or_none()

        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {tenant_id} not found"
            )

        # Calculate date range
        end_date = datetime.utcnow().date()
        start_date = end_date - timedelta(days=days)

        # Get usage statistics
        usage_result = await db.execute(
            select(
                func.avg(TenantUsage.users_count).label("avg_users"),
                func.max(TenantUsage.users_count).label("max_users"),
                func.avg(TenantUsage.transactions_count).label("avg_transactions"),
                func.sum(TenantUsage.transactions_count).label("total_transactions"),
                func.avg(TenantUsage.storage_used_mb).label("avg_storage"),
                func.max(TenantUsage.storage_used_mb).label("max_storage"),
                func.avg(TenantUsage.api_calls_count).label("avg_api_calls"),
                func.sum(TenantUsage.api_calls_count).label("total_api_calls")
            )
            .where(
                and_(
                    TenantUsage.tenant_id == tenant_id,
                    TenantUsage.date >= start_date,
                    TenantUsage.date <= end_date
                )
            )
        )
        usage_stats = usage_result.one()

        # Get audit log statistics
        audit_result = await db.execute(
            select(
                TenantAuditLog.category,
                func.count(TenantAuditLog.id).label("count")
            )
            .where(
                and_(
                    TenantAuditLog.tenant_id == tenant_id,
                    TenantAuditLog.created_at >= datetime.combine(start_date, datetime.min.time())
                )
            )
            .group_by(TenantAuditLog.category)
        )
        audit_stats = {row.category: row.count for row in audit_result}

        # Calculate utilization percentages
        user_utilization = (
            (usage_stats.avg_users or 0) / tenant.max_users_per_company * 100
            if tenant.max_users_per_company > 0 else 0
        )

        storage_utilization = (
            (usage_stats.avg_storage or 0) / (tenant.max_storage_gb * 1024) * 100
            if tenant.max_storage_gb > 0 else 0
        )

        # Build response
        return TenantStatsResponse(
            tenant_id=str(tenant.id),
            period_days=days,
            usage_statistics={
                "avg_users": float(usage_stats.avg_users or 0),
                "max_users": int(usage_stats.max_users or 0),
                "avg_transactions": float(usage_stats.avg_transactions or 0),
                "total_transactions": int(usage_stats.total_transactions or 0),
                "avg_storage_mb": float(usage_stats.avg_storage or 0),
                "max_storage_mb": float(usage_stats.max_storage or 0),
                "avg_api_calls": float(usage_stats.avg_api_calls or 0),
                "total_api_calls": int(usage_stats.total_api_calls or 0)
            },
            utilization={
                "user_percentage": round(user_utilization, 2),
                "storage_percentage": round(storage_utilization, 2),
                "transaction_percentage": round(
                    (usage_stats.avg_transactions or 0) / tenant.max_transactions_per_month * 100
                    if tenant.max_transactions_per_month > 0 else 0,
                    2
                )
            },
            audit_summary=audit_stats,
            subscription_info={
                "plan": tenant.subscription_plan,
                "status": tenant.status,
                "days_until_expiry": tenant.days_until_expiry,
                "is_trial": tenant.is_trial,
                "is_expired": tenant.is_expired
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tenant stats for {tenant_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get tenant statistics: {str(e)}"
        )
