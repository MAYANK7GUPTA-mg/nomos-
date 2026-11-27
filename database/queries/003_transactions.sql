-- =============================================================================
-- database/queries/003_transactions.sql
-- Cloud Cost Allocation Auditor - Concrete ACID Transaction Demonstrations
-- Authoritative Specification: docs/system-design.md v2.0.0 (§14.5)
-- =============================================================================

\set ON_ERROR_STOP on

-- =============================================================================
-- DEMO 1: Successful Atomic Shared-Cost Split with Sign-Aware Rounding
-- Re-allocates Record 1002 (16700.0000 INR) across Cloud Platform (60%) and ML Models (40%)
-- Demonstrates:
-- 1. Explicit FOR UPDATE lock on parent cost record
-- 2. Deletion of existing allocations within transaction
-- 3. 4-decimal truncation toward zero (TRUNC) & largest-remainder tie-breaking
-- 4. Successful COMMIT satisfying deferred trigger trg_validate_cost_allocations_sum
-- =============================================================================

BEGIN;

-- 1. Exclusively lock the parent cost record
SELECT id, converted_cost_amount, converted_currency
FROM cost_records
WHERE id = 1002 AND organization_id = '11111111-1111-1111-1111-111111111111'
FOR UPDATE;

-- 2. Clear existing allocations atomically
DELETE FROM cost_allocations
WHERE cost_record_id = 1002 AND organization_id = '11111111-1111-1111-1111-111111111111';

-- 3. Compute 4-decimal truncation toward zero & distribute signed residual penny
WITH target_splits(project_id, pct) AS (
    VALUES
        ('00000006-1111-0000-0000-000000000001'::UUID, 60.00::NUMERIC(5,2)),
        ('00000006-1111-0000-0000-000000000003'::UUID, 40.00::NUMERIC(5,2))
),
base_calc AS (
    SELECT
        cr.id AS cost_record_id,
        cr.organization_id,
        ts.project_id,
        ts.pct,
        cr.converted_cost_amount,
        TRUNC((cr.converted_cost_amount * ts.pct) / 100.0, 4) AS base_amt,
        ROW_NUMBER() OVER (
            ORDER BY
                ABS((cr.converted_cost_amount * ts.pct) / 100.0 - TRUNC((cr.converted_cost_amount * ts.pct) / 100.0, 4)) DESC,
                ts.pct DESC,
                ts.project_id ASC
        ) AS rn,
        SUM(ts.pct) OVER () AS total_pct
    FROM cost_records cr
    CROSS JOIN target_splits ts
    WHERE cr.id = 1002 AND cr.organization_id = '11111111-1111-1111-1111-111111111111'
),
residual_calc AS (
    SELECT
        *,
        ROUND((converted_cost_amount * total_pct) / 100.0, 4) - SUM(base_amt) OVER () AS remainder_amt
    FROM base_calc
)
INSERT INTO cost_allocations (
    organization_id, cost_record_id, project_id, allocation_rule_id,
    allocation_percentage, allocated_converted_amount, allocation_method
)
SELECT
    organization_id,
    cost_record_id,
    project_id,
    NULL,
    pct,
    CASE
        WHEN rn <= ROUND(ABS(remainder_amt) * 10000)::INT
        THEN base_amt + (SIGN(remainder_amt) * 0.0001)
        ELSE base_amt
    END,
    'MANUAL'
FROM residual_calc;

-- Confirm allocated rows within transaction
SELECT cost_record_id, project_id, allocation_percentage, allocated_converted_amount
FROM cost_allocations
WHERE cost_record_id = 1002;

COMMIT;

-- Verify final committed state outside transaction
SELECT 
    ca.cost_record_id,
    p.name AS project_name,
    ca.allocation_percentage,
    ca.allocated_converted_amount,
    ca.allocation_method
FROM cost_allocations ca
JOIN projects p ON ca.project_id = p.id
WHERE ca.cost_record_id = 1002;

-- =============================================================================
-- DEMO 2: Transaction Rollback on Constraint Violation
-- Attempts an illegal allocation totaling 120% (exceeding 100% threshold)
-- Demonstrates that the transaction cleanly aborts and leaves database unmodified
-- =============================================================================

\set ON_ERROR_STOP off

BEGIN;

-- Lock parent record
SELECT id, converted_cost_amount
FROM cost_records
WHERE id = 1001 AND organization_id = '11111111-1111-1111-1111-111111111111'
FOR UPDATE;

-- Insert an illegal allocation row that forces total percentage to 150%
INSERT INTO cost_allocations (
    organization_id, cost_record_id, project_id, allocation_rule_id,
    allocation_percentage, allocated_converted_amount, allocation_method
) VALUES (
    '11111111-1111-1111-1111-111111111111', 1001, '00000006-1111-0000-0000-000000000001',
    NULL, 50.00, 4175.0000, 'MANUAL'
);

-- At COMMIT, deferred trigger trg_validate_cost_allocations_sum fires and aborts transaction
COMMIT;

-- Clean up transaction status if aborted
ROLLBACK;

\set ON_ERROR_STOP on

-- Verify original allocation of Record 1001 is completely untouched
SELECT 
    ca.cost_record_id,
    p.name AS project_name,
    ca.allocation_percentage,
    ca.allocated_converted_amount
FROM cost_allocations ca
JOIN projects p ON ca.project_id = p.id
WHERE ca.cost_record_id = 1001;
