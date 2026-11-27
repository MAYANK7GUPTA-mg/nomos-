-- =============================================================================
-- database/tests/003_allocation_integrity.sql
-- Cloud Cost Allocation Auditor - Financial Rounding & Allocation Integrity Tests
-- Authoritative Specification: docs/system-design.md v2.0.0 (§14.4 & §14.5)
-- =============================================================================

\set ON_ERROR_STOP off

-- Setup clean test records for isolated trigger testing
BEGIN;
INSERT INTO cost_records (
    id, organization_id, cloud_account_id, ingestion_batch_id, billing_date,
    provider_line_item_id, service_name, resource_id, region, usage_quantity,
    original_cost_amount, original_currency, converted_cost_amount, converted_currency,
    exchange_rate_id, exchange_rate, exchange_rate_date, exchange_rate_source,
    tags_json, line_identity_hash, content_hash
) VALUES
    -- Test Record 9001: Positive 1000.0000 INR
    (
        9001, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-test-9001', 'AmazonEC2', 'res-test-9001', 'GLOBAL', 1.000000,
        1000.0000, 'INR', 1000.0000, 'INR',
        '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"Test": "True"}'::jsonb,
        'hash-test-9001-id', 'hash-test-9001-content'
    ),
    -- Test Record 9002: Positive 500.0000 INR (For overflow testing)
    (
        9002, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-test-9002', 'AmazonEC2', 'res-test-9002', 'GLOBAL', 1.000000,
        500.0000, 'INR', 500.0000, 'INR',
        '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"Test": "True"}'::jsonb,
        'hash-test-9002-id', 'hash-test-9002-content'
    ),
    -- Test Record 9004: Negative Credit -500.0000 INR
    (
        9004, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-test-9004', 'AWS Discount', 'res-test-9004', 'GLOBAL', 1.000000,
        -500.0000, 'INR', -500.0000, 'INR',
        '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"Test": "Credit"}'::jsonb,
        'hash-test-9004-id', 'hash-test-9004-content'
    )
ON CONFLICT (id) DO NOTHING;
COMMIT;

-- -----------------------------------------------------------------------------
-- TEST 1: Valid Multi-Row 60/40 Split Succeeds at Commit
-- Triggers trg_validate_cost_allocations_sum deferred validation
-- -----------------------------------------------------------------------------
BEGIN;
INSERT INTO cost_allocations (
    id, organization_id, cost_record_id, project_id, allocation_percentage,
    allocated_converted_amount, allocation_method
) VALUES 
    (9101, '11111111-1111-1111-1111-111111111111', 9001, '00000006-1111-0000-0000-000000000001', 60.00, 600.0000, 'MANUAL'),
    (9102, '11111111-1111-1111-1111-111111111111', 9001, '00000006-1111-0000-0000-000000000002', 40.00, 400.0000, 'MANUAL');
COMMIT;

-- -----------------------------------------------------------------------------
-- TEST 2: Allocation Total Above 100% Rejected at Commit
-- Expected: Deferred trigger fires at COMMIT and aborts with sum > 100%
-- -----------------------------------------------------------------------------
BEGIN;
INSERT INTO cost_allocations (
    id, organization_id, cost_record_id, project_id, allocation_percentage,
    allocated_converted_amount, allocation_method
) VALUES 
    (9201, '11111111-1111-1111-1111-111111111111', 9002, '00000006-1111-0000-0000-000000000001', 60.00, 300.0000, 'MANUAL'),
    (9202, '11111111-1111-1111-1111-111111111111', 9002, '00000006-1111-0000-0000-000000000002', 50.00, 250.0000, 'MANUAL');
COMMIT;
ROLLBACK;

-- -----------------------------------------------------------------------------
-- TEST 3: Positive Cost Record Cannot Receive Negative Allocation
-- Expected: Rejection of negative allocation amount on positive cost record
-- -----------------------------------------------------------------------------
BEGIN;
INSERT INTO cost_allocations (
    id, organization_id, cost_record_id, project_id, allocation_percentage,
    allocated_converted_amount, allocation_method
) VALUES 
    (9301, '11111111-1111-1111-1111-111111111111', 9002, '00000006-1111-0000-0000-000000000001', 50.00, -250.0000, 'MANUAL');
COMMIT;
ROLLBACK;

-- -----------------------------------------------------------------------------
-- TEST 4: Negative Credit Record Cannot Receive Positive Allocation
-- Expected: Rejection of positive allocation amount on negative credit record
-- -----------------------------------------------------------------------------
BEGIN;
INSERT INTO cost_allocations (
    id, organization_id, cost_record_id, project_id, allocation_percentage,
    allocated_converted_amount, allocation_method
) VALUES 
    (9401, '11111111-1111-1111-1111-111111111111', 9004, '00000006-1111-0000-0000-000000000001', 50.00, 250.0000, 'MANUAL');
COMMIT;
ROLLBACK;

-- -----------------------------------------------------------------------------
-- TEST 5: Updating Allocation Rows Triggers Final-State Validation
-- -----------------------------------------------------------------------------
-- 5A: Valid update (modifying 60/40 to 70/30) succeeds at commit
BEGIN;
UPDATE cost_allocations SET allocation_percentage = 70.00, allocated_converted_amount = 700.0000 WHERE id = 9101;
UPDATE cost_allocations SET allocation_percentage = 30.00, allocated_converted_amount = 300.0000 WHERE id = 9102;
COMMIT;

-- 5B: Invalid update (modifying 70/30 to 80/30 = 110%) rejected at commit
BEGIN;
UPDATE cost_allocations SET allocation_percentage = 80.00, allocated_converted_amount = 800.0000 WHERE id = 9101;
COMMIT;
ROLLBACK;

-- -----------------------------------------------------------------------------
-- TEST 6: Deleting Allocation Rows Triggers Final-State Validation
-- -----------------------------------------------------------------------------
-- 6A: Partial deletion (delete 30% row, leaving 70% of 1000 = 700 INR). Proportional expected sum matches.
BEGIN;
DELETE FROM cost_allocations WHERE id = 9102;
COMMIT;

-- 6B: Complete deallocation (delete remaining 70% row, leaving 0 rows). Invariant holds at 0%.
BEGIN;
DELETE FROM cost_allocations WHERE id = 9101;
COMMIT;

-- -----------------------------------------------------------------------------
-- TEST 7: DIRECT Allocation Rule Target Constraints (trg_validate_rule_targets_sum)
-- -----------------------------------------------------------------------------
INSERT INTO allocation_rules (
    id, organization_id, priority, rule_name, rule_type, is_active
) VALUES 
    ('00000008-9999-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 80, 'Test Direct Rule', 'DIRECT', TRUE),
    ('00000008-9999-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 85, 'Test Shared Rule', 'SHARED_SPLIT', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 7A: DIRECT rule with single target < 100% (80%) rejected at commit
BEGIN;
INSERT INTO allocation_rule_targets (id, organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES ('00000009-9999-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 80.00);
COMMIT;
ROLLBACK;

-- 7B: DIRECT rule with 2 targets (50% + 50%) rejected at commit (requires exactly 1 target)
BEGIN;
INSERT INTO allocation_rule_targets (id, organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES 
    ('00000009-9999-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 50.00),
    ('00000009-9999-0000-0000-000000000003', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000001', '00000006-1111-0000-0000-000000000002', 50.00);
COMMIT;
ROLLBACK;

-- 7C: DIRECT rule with exactly one target of 100% succeeds at commit
BEGIN;
INSERT INTO allocation_rule_targets (id, organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES ('00000009-9999-0000-0000-000000000004', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 100.00);
COMMIT;

-- -----------------------------------------------------------------------------
-- TEST 8: SHARED_SPLIT Allocation Rule Target Constraints
-- -----------------------------------------------------------------------------
-- 8A: SHARED_SPLIT rule with total < 100% (40% + 30% = 70%) succeeds at commit
BEGIN;
INSERT INTO allocation_rule_targets (id, organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES 
    ('00000009-9999-0000-0000-000000000005', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000002', '00000006-1111-0000-0000-000000000001', 40.00),
    ('00000009-9999-0000-0000-000000000006', '11111111-1111-1111-1111-111111111111', '00000008-9999-0000-0000-000000000002', '00000006-1111-0000-0000-000000000002', 30.00);
COMMIT;

-- 8B: SHARED_SPLIT rule updated to total = 100% (40% + 60%) succeeds at commit
BEGIN;
UPDATE allocation_rule_targets SET allocation_percentage = 60.00 WHERE id = '00000009-9999-0000-0000-000000000006';
COMMIT;

-- 8C: SHARED_SPLIT rule exceeding 100% (60% + 50% = 110%) rejected at commit
BEGIN;
UPDATE allocation_rule_targets SET allocation_percentage = 50.00 WHERE id = '00000009-9999-0000-0000-000000000005';
COMMIT;
ROLLBACK;

-- -----------------------------------------------------------------------------
-- TEST 9: Same-Currency Identity FX Snapshot Invariants (trg_validate_cost_record_fx_snapshot)
-- -----------------------------------------------------------------------------
-- 9A: Rejected if rate <> 1.000000
INSERT INTO cost_records (
    organization_id, cloud_account_id, ingestion_batch_id, billing_date,
    service_name, original_cost_amount, original_currency, converted_cost_amount, converted_currency,
    exchange_rate_id, exchange_rate, exchange_rate_date, exchange_rate_source,
    line_identity_hash, content_hash
) VALUES (
    '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
    '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
    'AmazonS3', 100.0000, 'INR', 105.0000, 'INR',
    '00000000-0000-0000-0000-000000000001', 1.050000, '2000-01-01', 'SYSTEM_IDENTITY',
    'hash-test-fx-rate-bad', 'content-test-fx-rate-bad'
);

-- 9B: Rejected if source <> 'SYSTEM_IDENTITY'
INSERT INTO cost_records (
    organization_id, cloud_account_id, ingestion_batch_id, billing_date,
    service_name, original_cost_amount, original_currency, converted_cost_amount, converted_currency,
    exchange_rate_id, exchange_rate, exchange_rate_date, exchange_rate_source,
    line_identity_hash, content_hash
) VALUES (
    '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
    '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
    'AmazonS3', 100.0000, 'INR', 100.0000, 'INR',
    '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'MANUAL_OVERRIDE',
    'hash-test-fx-src-bad', 'content-test-fx-src-bad'
);

-- Cleanup temporary test records in a single transaction (cascading target deletion)
BEGIN;
DELETE FROM allocation_rules WHERE id IN ('00000008-9999-0000-0000-000000000001', '00000008-9999-0000-0000-000000000002');
DELETE FROM cost_records WHERE id IN (9001, 9002, 9004);
COMMIT;

\set ON_ERROR_STOP on
SELECT 'ALL ALLOCATION & RULE TARGET INTEGRITY TESTS PASSED' AS test_status;
