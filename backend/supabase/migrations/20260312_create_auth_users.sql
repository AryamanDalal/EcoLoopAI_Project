-- Migration: Create public.auth_users (the app's own account table)
-- Date: 2026-03-12
--
-- WHY THIS FILE EXISTS
-- The backend does not use Supabase Auth. Accounts (email, bcrypt password
-- hash, verification/approval status, role) live in public.auth_users, which
-- the API accesses through SQLAlchemy (app/db/models.py::AuthUser) while every
-- other table is accessed through the Supabase REST client. Until this
-- migration the table was created only by a separate Alembic migration or by
-- SQLAlchemy's create_all() at app startup in development, so a fresh
-- `supabase start` / `supabase db reset` failed at
-- 20260324_fix_auth_users_fk_constraints.sql ("relation public.auth_users
-- does not exist") before the app ever ran. The Supabase SQL migrations in
-- this directory are the single source of truth for the schema, so the table
-- is defined here as well. The definition mirrors app/db/models.py exactly;
-- keep the two in sync when adding columns.
--
-- CREATE TABLE IF NOT EXISTS keeps this migration safe to apply to existing
-- databases where the table was created by the old Alembic script or by
-- create_all().

CREATE TABLE IF NOT EXISTS public.auth_users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    display_name VARCHAR(100),
    username VARCHAR(100),
    organization VARCHAR(200),
    bio TEXT,
    auth_provider VARCHAR(50) NOT NULL DEFAULT 'local',
    provider_id VARCHAR(255),
    email_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    admin_approval VARCHAR(20) NOT NULL DEFAULT 'pending',
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_auth_users_email ON public.auth_users (email);

-- Keep updated_at current on every UPDATE, using the helper function created
-- in 20251020_db_schema.sql. SQLAlchemy also sets onupdate=func.now(), but the
-- trigger covers rows changed outside the ORM (Studio, psql, scripts).
DROP TRIGGER IF EXISTS update_auth_users_updated_at ON public.auth_users;
CREATE TRIGGER update_auth_users_updated_at
    BEFORE UPDATE ON public.auth_users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
