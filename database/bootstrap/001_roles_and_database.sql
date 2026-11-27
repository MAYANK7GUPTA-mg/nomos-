-- =============================================================================
-- database/bootstrap/001_roles_and_database.sql
-- Bootstrap Provisioning Script for Cloud Cost Allocation Auditor
-- Executed strictly by PostgreSQL bootstrap administrator (e.g. postgres)
-- =============================================================================

\set ON_ERROR_STOP on

-- Validate that required role passwords are explicitly supplied via psql -v
-- Hardcoded fallback passwords are strictly prohibited.
\if :{?finops_admin_pw}
\else
  \warn 'FATAL ERROR: Required psql variable finops_admin_pw is missing. Supply via: psql -v finops_admin_pw=...'
  SELECT 'FATAL: finops_admin_pw variable missing'::int;
\endif

\if :{?app_user_pw}
\else
  \warn 'FATAL ERROR: Required psql variable app_user_pw is missing. Supply via: psql -v app_user_pw=...'
  SELECT 'FATAL: app_user_pw variable missing'::int;
\endif

\if :{?pbi_reader_pw}
\else
  \warn 'FATAL ERROR: Required psql variable pbi_reader_pw is missing. Supply via: psql -v pbi_reader_pw=...'
  SELECT 'FATAL: pbi_reader_pw variable missing'::int;
\endif

-- 1. Create database finops_db if it does not already exist
SELECT 'CREATE DATABASE finops_db'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'finops_db')\gexec

-- Connect to finops_db
\connect finops_db

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 2. Create least-privilege roles idempotently
DO $$
BEGIN
    -- Migration & Administration Login Role
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'finops_admin') THEN
        CREATE ROLE finops_admin WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    ELSE
        ALTER ROLE finops_admin WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;

    -- Application Runtime Login Role (FastAPI)
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
        CREATE ROLE app_user WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    ELSE
        ALTER ROLE app_user WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;

    -- Power BI Reporting View Owner Role (Non-Login)
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pbi_view_owner') THEN
        CREATE ROLE pbi_view_owner WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    ELSE
        ALTER ROLE pbi_view_owner WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;

    -- Power BI Reporting Login Role
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pbi_reader') THEN
        CREATE ROLE pbi_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    ELSE
        ALTER ROLE pbi_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END $$;

-- Set passwords securely via variables (never printed to logs)
ALTER ROLE finops_admin WITH PASSWORD :'finops_admin_pw';
ALTER ROLE app_user WITH PASSWORD :'app_user_pw';
ALTER ROLE pbi_reader WITH PASSWORD :'pbi_reader_pw';

-- 3. Database connection and schema privileges
REVOKE ALL ON DATABASE finops_db FROM PUBLIC;
GRANT CONNECT ON DATABASE finops_db TO finops_admin, app_user, pbi_reader;

-- Ensure schema public exists and transfer ownership to finops_admin
GRANT USAGE, CREATE ON SCHEMA public TO finops_admin;
ALTER SCHEMA public OWNER TO finops_admin;

-- Grant USAGE on schema public to runtime and reporting roles
GRANT USAGE ON SCHEMA public TO app_user, pbi_view_owner, pbi_reader;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, app_user, pbi_view_owner, pbi_reader;

-- Allow finops_admin to manage pbi_view_owner during migration view handoff
GRANT pbi_view_owner TO finops_admin WITH ADMIN OPTION;

-- 4. Default privileges for objects created by postgres in schema public (§14.2 & §22.2)
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT EXECUTE ON ROUTINES TO app_user;

-- Configure default privileges for pbi_view_owner in schema public
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader;
