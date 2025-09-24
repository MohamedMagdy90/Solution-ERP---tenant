-- PostgreSQL Initialization Script for ERP Tenant Management System
-- This script sets up the master database with necessary extensions and initial schema

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";      -- For UUID generation
CREATE EXTENSION IF NOT EXISTS "pg_trgm";        -- For text search
CREATE EXTENSION IF NOT EXISTS "pgcrypto";       -- For encryption functions
CREATE EXTENSION IF NOT EXISTS "btree_gist";     -- For advanced indexing

-- Create schemas for logical separation
CREATE SCHEMA IF NOT EXISTS public;              -- Default schema
CREATE SCHEMA IF NOT EXISTS audit;               -- Audit logs
CREATE SCHEMA IF NOT EXISTS metrics;             -- Performance metrics

-- Set default search path
ALTER DATABASE erp_master SET search_path TO public, audit, metrics;

-- Create custom types if needed
DO $$ BEGIN
    CREATE TYPE tenant_status AS ENUM (
        'pending',
        'provisioning',
        'active',
        'suspended',
        'cancelled',
        'expired',
        'error'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE subscription_plan AS ENUM (
        'trial',
        'starter',
        'professional',
        'enterprise',
        'custom'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Grant permissions
GRANT ALL ON SCHEMA public TO erp_admin;
GRANT ALL ON SCHEMA audit TO erp_admin;
GRANT ALL ON SCHEMA metrics TO erp_admin;

-- Create initial super admin user record will be handled by the application

-- Performance optimizations
ALTER SYSTEM SET shared_buffers = '256MB';
ALTER SYSTEM SET effective_cache_size = '1GB';
ALTER SYSTEM SET maintenance_work_mem = '64MB';
ALTER SYSTEM SET checkpoint_completion_target = 0.9;
ALTER SYSTEM SET wal_buffers = '16MB';
ALTER SYSTEM SET default_statistics_target = 100;
ALTER SYSTEM SET random_page_cost = 1.1;

-- Connection settings for multi-tenant environment
ALTER SYSTEM SET max_connections = 200;
ALTER SYSTEM SET max_prepared_transactions = 100;

-- Logging for audit purposes
ALTER SYSTEM SET log_statement = 'mod';
ALTER SYSTEM SET log_connections = on;
ALTER SYSTEM SET log_disconnections = on;
ALTER SYSTEM SET log_duration = off;

-- Apply configuration changes
SELECT pg_reload_conf();

-- Create a function for tenant database names
CREATE OR REPLACE FUNCTION get_tenant_database_name(tenant_id UUID)
RETURNS TEXT AS $$
BEGIN
    RETURN 'erp_tenant_' || LOWER(REPLACE(tenant_id::TEXT, '-', '_'));
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- Create audit trigger function
CREATE OR REPLACE FUNCTION audit.audit_trigger_function()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO audit.audit_log(
            table_name,
            operation,
            user_name,
            new_data,
            query_text
        ) VALUES (
            TG_TABLE_NAME,
            TG_OP,
            current_user,
            row_to_json(NEW),
            current_query()
        );
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO audit.audit_log(
            table_name,
            operation,
            user_name,
            old_data,
            new_data,
            query_text
        ) VALUES (
            TG_TABLE_NAME,
            TG_OP,
            current_user,
            row_to_json(OLD),
            row_to_json(NEW),
            current_query()
        );
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO audit.audit_log(
            table_name,
            operation,
            user_name,
            old_data,
            query_text
        ) VALUES (
            TG_TABLE_NAME,
            TG_OP,
            current_user,
            row_to_json(OLD),
            current_query()
        );
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Create audit log table
CREATE TABLE IF NOT EXISTS audit.audit_log (
    id BIGSERIAL PRIMARY KEY,
    table_name TEXT NOT NULL,
    operation TEXT NOT NULL,
    user_name TEXT NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT NOW(),
    old_data JSONB,
    new_data JSONB,
    query_text TEXT,
    ip_address INET
);

-- Create indexes for audit log
CREATE INDEX idx_audit_log_timestamp ON audit.audit_log(timestamp);
CREATE INDEX idx_audit_log_table_name ON audit.audit_log(table_name);
CREATE INDEX idx_audit_log_operation ON audit.audit_log(operation);

-- Success message
DO $$
BEGIN
    RAISE NOTICE 'Database initialization completed successfully';
END $$;
