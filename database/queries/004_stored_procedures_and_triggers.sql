-- =============================================================================
-- database/queries/004_stored_procedures_and_triggers.sql
-- Cloud Cost Allocation Auditor - Stored Procedure & Trigger Demonstrations
-- Authoritative Specification: docs/system-design.md v2.0.0 (§14.3 & §14.4)
-- =============================================================================

\set ON_ERROR_STOP on

-- =============================================================================
-- PART 1: Stored Procedure Execution (proc_evaluate_budgets)
-- Evaluates all active monthly budgets in Primary Org and creates threshold alerts
-- =============================================================================

-- Call budget evaluation stored procedure
CALL proc_evaluate_budgets('11111111-1111-1111-1111-111111111111');

-- Inspect generated alerts
SELECT 
    id,
    scope,
    severity,
    alert_type,
    threshold_percent_triggered,
    idempotency_key,
    title,
    message,
    is_acknowledged
FROM alerts
WHERE organization_id = '11111111-1111-1111-1111-111111111111'
ORDER BY created_at DESC;

-- Test Idempotency: Re-calling procedure produces zero duplicate alerts
CALL proc_evaluate_budgets('11111111-1111-1111-1111-111111111111');

SELECT 
    scope,
    severity,
    COUNT(*) AS alert_count
FROM alerts
WHERE organization_id = '11111111-1111-1111-1111-111111111111'
GROUP BY scope, severity;

-- =============================================================================
-- PART 2: Trigger Demonstrations
-- =============================================================================

-- Trigger 3: Immutable Audit Logs (trg_audit_logs_immutable)
-- Demonstrates that attempting an UPDATE or DELETE on audit_logs is rejected
\set ON_ERROR_STOP off

UPDATE audit_logs 
SET action = 'TAMPERED_ACTION' 
WHERE id = (SELECT MIN(id) FROM audit_logs);

DELETE FROM audit_logs 
WHERE id = (SELECT MIN(id) FROM audit_logs);

\set ON_ERROR_STOP on

-- Trigger 4: Historical Exchange Rate Protection (trg_protect_referenced_fx_rates)
-- Demonstrates that modifying rate/currency of a referenced exchange rate is rejected
\set ON_ERROR_STOP off

UPDATE exchange_rates 
SET rate = 99.999999 
WHERE id = '00000000-0000-0000-0000-000000000003';

\set ON_ERROR_STOP on

-- Trigger 2C: Alert Acknowledger Role Validation (trg_validate_alert_acknowledger_membership)
-- Demonstrates that a user with VIEWER role cannot acknowledge alerts
\set ON_ERROR_STOP off

UPDATE alerts
SET is_acknowledged = TRUE,
    acknowledged_by = 'aaaaaaaa-1111-0000-0000-000000000003' -- Readonly Viewer
WHERE organization_id = '11111111-1111-1111-1111-111111111111';

\set ON_ERROR_STOP on

-- Demonstrates that a user with FINOPS_MANAGER or SYSTEM_ADMIN CAN acknowledge alerts
UPDATE alerts
SET is_acknowledged = TRUE,
    acknowledged_by = 'aaaaaaaa-1111-0000-0000-000000000002' -- Cost Manager (FINOPS_MANAGER)
WHERE organization_id = '11111111-1111-1111-1111-111111111111';

SELECT 
    id,
    title,
    is_acknowledged,
    acknowledged_by
FROM alerts
WHERE organization_id = '11111111-1111-1111-1111-111111111111'
LIMIT 1;

-- Trigger 2: Deferred Cost Allocations Sum (trg_validate_cost_allocations_sum)
-- Demonstrates deferred validation rejection when total percentage exceeds 100%
\set ON_ERROR_STOP off

BEGIN;
INSERT INTO cost_allocations (
    organization_id, cost_record_id, project_id, allocation_percentage,
    allocated_converted_amount, allocation_method
) VALUES 
    ('11111111-1111-1111-1111-111111111111', 1003, '00000006-1111-0000-0000-000000000001', 60.00, 3000.0000, 'MANUAL'),
    ('11111111-1111-1111-1111-111111111111', 1003, '00000006-1111-0000-0000-000000000002', 50.00, 2500.0000, 'MANUAL');
COMMIT;
ROLLBACK;

-- Trigger 2A: Deferred Rule Targets Sum (trg_validate_rule_targets_sum)
-- Demonstrates that DIRECT rules cannot commit with targets not totaling 100%
BEGIN;
INSERT INTO allocation_rules (
    id, organization_id, priority, rule_name, rule_type, is_active
) VALUES (
    '00000008-8888-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 99,
    'Invalid Demo Direct Rule', 'DIRECT', TRUE
);
INSERT INTO allocation_rule_targets (
    id, organization_id, allocation_rule_id, project_id, allocation_percentage
) VALUES (
    '00000009-8888-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111',
    '00000008-8888-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 50.00
);
COMMIT;
ROLLBACK;

\set ON_ERROR_STOP on
