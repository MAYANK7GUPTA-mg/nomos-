-- =============================================================================
-- database/queries/001_joins_and_aggregates.sql
-- Cloud Cost Allocation Auditor - Multi-Table Joins & Aggregations
-- Authoritative Specification: docs/system-design.md v2.0.0
-- =============================================================================

\set ON_ERROR_STOP on

-- 1. Multi-Table Spend Breakdown by Organization, Team, Project, and Service
-- Joins: organizations -> teams -> projects -> cost_allocations -> cost_records -> cloud_accounts
SELECT 
    o.slug AS org_slug,
    t.name AS team_name,
    p.name AS project_name,
    ca_acc.provider,
    cr.service_name,
    cr.converted_currency AS currency,
    COUNT(DISTINCT cr.id) AS total_billing_lines,
    COUNT(DISTINCT cr.resource_id) AS active_resources,
    ROUND(SUM(ca.allocated_converted_amount), 4) AS total_allocated_spend,
    ROUND(AVG(ca.allocation_percentage), 2) AS avg_allocation_pct
FROM cost_allocations ca
JOIN cost_records cr ON ca.cost_record_id = cr.id
JOIN projects p ON ca.project_id = p.id
JOIN teams t ON p.team_id = t.id
JOIN organizations o ON ca.organization_id = o.id
JOIN cloud_accounts ca_acc ON cr.cloud_account_id = ca_acc.id
GROUP BY 
    o.slug, t.name, p.name, ca_acc.provider, cr.service_name, cr.converted_currency
ORDER BY 
    o.slug, total_allocated_spend DESC;

-- 2. HAVING Clause Residual Spend Detection
-- Identifies cost records that are either partially allocated or completely unallocated
SELECT 
    cr.organization_id,
    o.name AS organization_name,
    cr.id AS cost_record_id,
    cr.billing_date,
    cr.service_name,
    cr.resource_id,
    cr.converted_currency,
    cr.converted_cost_amount,
    COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS total_allocated,
    cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS residual_unallocated_amount
FROM cost_records cr
JOIN organizations o ON cr.organization_id = o.id
LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
GROUP BY 
    cr.id, cr.organization_id, o.name, cr.billing_date, cr.service_name,
    cr.resource_id, cr.converted_currency, cr.converted_cost_amount
HAVING 
    cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
ORDER BY 
    cr.billing_date DESC, residual_unallocated_amount DESC;

-- 3. Monthly Spend vs Budget Utilization Aggregation
-- Aggregates monthly allocated spend per project and compares to configured project budgets
SELECT 
    b.id AS budget_id,
    b.name AS budget_name,
    p.name AS project_name,
    b.amount AS budget_limit,
    b.alert_threshold_percent,
    COALESCE(SUM(ca.allocated_converted_amount), 0.00) AS current_monthly_spend,
    ROUND((COALESCE(SUM(ca.allocated_converted_amount), 0.00) / b.amount) * 100.0, 2) AS utilization_percentage,
    CASE 
        WHEN (COALESCE(SUM(ca.allocated_converted_amount), 0.00) / b.amount) * 100.0 >= 100.0 THEN 'CRITICAL'
        WHEN (COALESCE(SUM(ca.allocated_converted_amount), 0.00) / b.amount) * 100.0 >= b.alert_threshold_percent THEN 'WARNING'
        ELSE 'OK'
    END AS budget_status
FROM budgets b
JOIN projects p ON b.project_id = p.id
LEFT JOIN cost_allocations ca ON ca.project_id = p.id
LEFT JOIN cost_records cr ON ca.cost_record_id = cr.id 
    AND cr.billing_date >= DATE_TRUNC('month', CURRENT_DATE)::DATE
    AND cr.billing_date < (DATE_TRUNC('month', CURRENT_DATE)::DATE + INTERVAL '1 month')::DATE
WHERE b.is_active = TRUE AND b.scope = 'PROJECT'
GROUP BY b.id, b.name, p.name, b.amount, b.alert_threshold_percent
ORDER BY utilization_percentage DESC;
