-- =============================================================================
-- database/queries/002_views.sql
-- Cloud Cost Allocation Auditor - View Inspection & Verification Queries
-- Authoritative Specification: docs/system-design.md v2.0.0
-- =============================================================================

\set ON_ERROR_STOP on

-- 1. Query Application View (view_monthly_cost_summary)
-- Combines allocated project spend and unallocated residual balances across tenants
SELECT 
    organization_id,
    team_name,
    project_name,
    billing_month,
    currency,
    total_spend,
    active_resources_count
FROM view_monthly_cost_summary
ORDER BY organization_id, total_spend DESC;

-- 2. Query Power BI Monthly Cost Summary (view_pbi_monthly_cost_summary)
-- Strictly filtered to Primary Demonstration Organization (slug = 'primary-org')
SELECT 
    team_name,
    project_name,
    billing_month,
    currency,
    total_spend,
    active_resources_count
FROM view_pbi_monthly_cost_summary
ORDER BY total_spend DESC;

-- 3. Query Power BI Daily Cost Details (view_pbi_daily_cost_details)
-- Strictly filtered to Primary Demonstration Organization, reconciling daily spend
SELECT 
    billing_date,
    provider,
    service_name,
    team_name,
    project_name,
    allocation_method,
    currency,
    spend_amount,
    has_tags
FROM view_pbi_daily_cost_details
ORDER BY billing_date, spend_amount DESC;

-- 4. Query Power BI Budget Status (view_pbi_budget_status)
SELECT 
    budget_name,
    scope,
    amount,
    currency,
    period,
    alert_threshold_percent
FROM view_pbi_budget_status
ORDER BY amount DESC;

-- 5. Query Power BI Organizational Dimensions (view_pbi_org_dimensions)
SELECT 
    organization_name,
    default_currency,
    team_name,
    project_name,
    is_archived
FROM view_pbi_org_dimensions
ORDER BY team_name, project_name;
