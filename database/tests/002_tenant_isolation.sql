-- =============================================================================
-- database/tests/002_tenant_isolation.sql
-- Cloud Cost Allocation Auditor - Tenant Isolation & Role Privilege Tests
-- Authoritative Specification: docs/system-design.md v2.0.0 (§14.2 & §22.2)
-- =============================================================================

\set ON_ERROR_STOP on

-- =============================================================================
-- PART 1: Power BI Reporting Views Cross-Tenant Zero-Leakage Test
-- Verified: view_pbi_* reporting views return zero rows for Secondary Org (Beta)
-- =============================================================================

DO $$
DECLARE
    v_sec_org_id UUID;
    v_leak_count INTEGER;
BEGIN
    SELECT id INTO v_sec_org_id FROM organizations WHERE slug = 'secondary-org';

    -- 1. Check view_pbi_monthly_cost_summary
    SELECT COUNT(*) INTO v_leak_count 
    FROM view_pbi_monthly_cost_summary 
    WHERE organization_id = v_sec_org_id;
    IF v_leak_count <> 0 THEN
        RAISE EXCEPTION 'Cross-tenant leakage detected in view_pbi_monthly_cost_summary! Found % rows', v_leak_count;
    END IF;

    -- 2. Check view_pbi_daily_cost_details
    SELECT COUNT(*) INTO v_leak_count 
    FROM view_pbi_daily_cost_details 
    WHERE organization_id = v_sec_org_id;
    IF v_leak_count <> 0 THEN
        RAISE EXCEPTION 'Cross-tenant leakage detected in view_pbi_daily_cost_details! Found % rows', v_leak_count;
    END IF;

    -- 3. Check view_pbi_budget_status
    SELECT COUNT(*) INTO v_leak_count 
    FROM view_pbi_budget_status 
    WHERE organization_id = v_sec_org_id;
    IF v_leak_count <> 0 THEN
        RAISE EXCEPTION 'Cross-tenant leakage detected in view_pbi_budget_status! Found % rows', v_leak_count;
    END IF;

    -- 4. Check view_pbi_org_dimensions
    SELECT COUNT(*) INTO v_leak_count 
    FROM view_pbi_org_dimensions 
    WHERE organization_id = v_sec_org_id;
    IF v_leak_count <> 0 THEN
        RAISE EXCEPTION 'Cross-tenant leakage detected in view_pbi_org_dimensions! Found % rows', v_leak_count;
    END IF;

    RAISE NOTICE 'SUCCESS: All 4 Power BI reporting views enforce strict Primary Org isolation (0 Secondary Org rows).';
END $$;

-- =============================================================================
-- PART 2: Role Permission Assertions via PostgreSQL System Catalogs
-- =============================================================================

DO $$
BEGIN
    -- 1. pbi_view_owner must be NOLOGIN
    IF (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'pbi_view_owner') THEN
        RAISE EXCEPTION 'Security failure: pbi_view_owner must be NOLOGIN!';
    END IF;

    -- 2. pbi_view_owner must have ZERO access to sensitive tables
    IF has_table_privilege('pbi_view_owner', 'users', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_view_owner must NOT have SELECT on users!';
    END IF;
    IF has_table_privilege('pbi_view_owner', 'audit_logs', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_view_owner must NOT have SELECT on audit_logs!';
    END IF;
    IF has_table_privilege('pbi_view_owner', 'password_reset_tokens', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_view_owner must NOT have SELECT on password_reset_tokens!';
    END IF;
    IF has_table_privilege('pbi_view_owner', 'refresh_tokens', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_view_owner must NOT have SELECT on refresh_tokens!';
    END IF;

    -- 3. pbi_reader must have ZERO access to base tables
    IF has_table_privilege('pbi_reader', 'users', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must NOT have SELECT on users!';
    END IF;
    IF has_table_privilege('pbi_reader', 'cost_records', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must NOT have SELECT on cost_records!';
    END IF;
    IF has_table_privilege('pbi_reader', 'audit_logs', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must NOT have SELECT on audit_logs!';
    END IF;
    IF has_table_privilege('pbi_reader', 'view_monthly_cost_summary', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must NOT have SELECT on view_monthly_cost_summary!';
    END IF;

    -- 4. pbi_reader must have SELECT on the 4 reporting views
    IF NOT has_table_privilege('pbi_reader', 'view_pbi_monthly_cost_summary', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must have SELECT on view_pbi_monthly_cost_summary!';
    END IF;
    IF NOT has_table_privilege('pbi_reader', 'view_pbi_daily_cost_details', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must have SELECT on view_pbi_daily_cost_details!';
    END IF;
    IF NOT has_table_privilege('pbi_reader', 'view_pbi_budget_status', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must have SELECT on view_pbi_budget_status!';
    END IF;
    IF NOT has_table_privilege('pbi_reader', 'view_pbi_org_dimensions', 'SELECT') THEN
        RAISE EXCEPTION 'Security failure: pbi_reader must have SELECT on view_pbi_org_dimensions!';
    END IF;

    -- 5. app_user must NOT have UPDATE/DELETE/TRUNCATE on audit_logs
    IF has_table_privilege('app_user', 'audit_logs', 'UPDATE') OR
       has_table_privilege('app_user', 'audit_logs', 'DELETE') OR
       has_table_privilege('app_user', 'audit_logs', 'TRUNCATE') THEN
        RAISE EXCEPTION 'Security failure: app_user must NOT have UPDATE/DELETE/TRUNCATE on audit_logs!';
    END IF;

    -- 6. app_user must have SELECT, INSERT on audit_logs
    IF NOT has_table_privilege('app_user', 'audit_logs', 'SELECT') OR
       NOT has_table_privilege('app_user', 'audit_logs', 'INSERT') THEN
        RAISE EXCEPTION 'Security failure: app_user must have SELECT, INSERT on audit_logs!';
    END IF;

    -- 7. app_user, pbi_reader, and pbi_view_owner cannot CREATE in public schema
    IF has_schema_privilege('app_user', 'public', 'CREATE') OR
       has_schema_privilege('pbi_reader', 'public', 'CREATE') OR
       has_schema_privilege('pbi_view_owner', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'Security failure: Non-admin roles must NOT have CREATE on schema public!';
    END IF;

    RAISE NOTICE 'SUCCESS: All least-privilege role permissions and boundaries verified.';
END $$;

SELECT 'TENANT ISOLATION AND ROLE PRIVILEGE TESTS PASSED' AS status;
