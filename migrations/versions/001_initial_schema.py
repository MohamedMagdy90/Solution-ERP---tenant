"""Initial tenant management schema

Revision ID: 001
Revises:
Create Date: 2024-01-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all tenant management tables."""

    # Create enum types
    op.execute("CREATE TYPE subscription_plan AS ENUM ('trial', 'starter', 'professional', 'enterprise', 'custom')")
    op.execute("CREATE TYPE billing_cycle AS ENUM ('monthly', 'quarterly', 'yearly')")
    op.execute("CREATE TYPE tenant_status AS ENUM ('pending', 'active', 'suspended', 'cancelled', 'expired')")
    op.execute("CREATE TYPE database_status AS ENUM ('pending', 'creating', 'ready', 'error', 'deleted')")

    # Create tenants table
    op.create_table('tenants',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_code', sa.String(length=20), nullable=False),
        sa.Column('company_name', sa.String(length=200), nullable=False),
        sa.Column('subdomain', sa.String(length=50), nullable=False),
        sa.Column('company_email', sa.String(length=255), nullable=False),
        sa.Column('company_phone', sa.String(length=50), nullable=True),
        sa.Column('company_address', sa.Text(), nullable=True),
        sa.Column('admin_name', sa.String(length=200), nullable=False),
        sa.Column('admin_email', sa.String(length=255), nullable=False),
        sa.Column('subscription_plan', sa.Enum('trial', 'starter', 'professional', 'enterprise', 'custom',
                                               name='subscription_plan', native_enum=False), nullable=False),
        sa.Column('billing_cycle', sa.Enum('monthly', 'quarterly', 'yearly',
                                          name='billing_cycle', native_enum=False), nullable=False),
        sa.Column('status', sa.Enum('pending', 'active', 'suspended', 'cancelled', 'expired',
                                   name='tenant_status', native_enum=False), nullable=False),
        sa.Column('trial_ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('subscription_ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('max_companies', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('max_users_per_company', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('max_transactions_per_month', sa.Integer(), nullable=False, server_default='1000'),
        sa.Column('max_storage_gb', sa.Float(), nullable=False, server_default='10.0'),
        sa.Column('max_api_calls_per_day', sa.Integer(), nullable=False, server_default='1000'),
        sa.Column('database_name', sa.String(length=100), nullable=False),
        sa.Column('database_status', sa.Enum('pending', 'creating', 'ready', 'error', 'deleted',
                                            name='database_status', native_enum=False),
                  nullable=False, server_default='pending'),
        sa.Column('currency', sa.String(length=3), nullable=False, server_default='USD'),
        sa.Column('timezone', sa.String(length=50), nullable=False, server_default='UTC'),
        sa.Column('country', sa.String(length=2), nullable=False, server_default='US'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_code'),
        sa.UniqueConstraint('subdomain'),
        sa.UniqueConstraint('company_email'),
        sa.UniqueConstraint('database_name')
    )
    op.create_index('ix_tenants_status', 'tenants', ['status'], unique=False)
    op.create_index('ix_tenants_subscription_plan', 'tenants', ['subscription_plan'], unique=False)
    op.create_index('ix_tenants_created_at', 'tenants', ['created_at'], unique=False)

    # Create tenant_usage table
    op.create_table('tenant_usage',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('active_users', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('api_calls', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('storage_gb', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('transactions', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('login_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('companies_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'month', name='uq_tenant_month')
    )
    op.create_index('ix_tenant_usage_tenant_id', 'tenant_usage', ['tenant_id'], unique=False)
    op.create_index('ix_tenant_usage_month', 'tenant_usage', ['month'], unique=False)

    # Create tenant_audit_logs table
    op.create_table('tenant_audit_logs',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('performed_by', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_tenant_audit_logs_tenant_id', 'tenant_audit_logs', ['tenant_id'], unique=False)
    op.create_index('ix_tenant_audit_logs_action', 'tenant_audit_logs', ['action'], unique=False)
    op.create_index('ix_tenant_audit_logs_created_at', 'tenant_audit_logs', ['created_at'], unique=False)

    # Create tenant_api_keys table
    op.create_table('tenant_api_keys',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('key_hash', sa.String(length=255), nullable=False),
        sa.Column('key_prefix', sa.String(length=10), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('permissions', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key_hash')
    )
    op.create_index('ix_tenant_api_keys_tenant_id', 'tenant_api_keys', ['tenant_id'], unique=False)
    op.create_index('ix_tenant_api_keys_key_prefix', 'tenant_api_keys', ['key_prefix'], unique=False)

    # Create super_admins table
    op.create_table('super_admins',
        sa.Column('id', sa.UUID(), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('username', sa.String(length=100), nullable=False),
        sa.Column('full_name', sa.String(length=200), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('is_super_admin', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('can_create_tenants', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('can_delete_tenants', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('can_access_billing', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('can_access_all_tenants', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('failed_login_attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sa.UniqueConstraint('username')
    )
    op.create_index('ix_super_admins_email', 'super_admins', ['email'], unique=False)

    # Create trigger for updated_at columns
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ language 'plpgsql';
    """)

    # Add triggers to all tables with updated_at
    for table in ['tenants', 'tenant_usage', 'tenant_api_keys', 'super_admins']:
        op.execute(f"""
            CREATE TRIGGER update_{table}_updated_at BEFORE UPDATE ON {table}
            FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
        """)


def downgrade() -> None:
    """Drop all tenant management tables."""

    # Drop triggers
    for table in ['tenants', 'tenant_usage', 'tenant_api_keys', 'super_admins']:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {table}")

    # Drop function
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")

    # Drop tables
    op.drop_table('super_admins')
    op.drop_table('tenant_api_keys')
    op.drop_table('tenant_audit_logs')
    op.drop_table('tenant_usage')
    op.drop_table('tenants')

    # Drop enum types
    op.execute("DROP TYPE IF EXISTS database_status")
    op.execute("DROP TYPE IF EXISTS tenant_status")
    op.execute("DROP TYPE IF EXISTS billing_cycle")
    op.execute("DROP TYPE IF EXISTS subscription_plan")
