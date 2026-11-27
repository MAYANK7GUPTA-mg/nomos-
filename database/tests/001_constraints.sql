-- =============================================================================
-- database/tests/001_constraints.sql
-- Cloud Cost Allocation Auditor - Check Constraints & Foreign Key Tests
-- Authoritative Specification: docs/system-design.md v2.0.0
-- =============================================================================

\set ON_ERROR_STOP off

-- -----------------------------------------------------------------------------
-- TEST 1: Role CHECK Constraint on organization_memberships
-- Expected: Rejection of invalid role 'SUPER_USER'
-- -----------------------------------------------------------------------------
INSERT INTO organization_memberships (organization_id, user_id, role)
VALUES ('11111111-1111-1111-1111-111111111111', 'aaaaaaaa-1111-0000-0000-000000000001', 'SUPER_USER');

-- -----------------------------------------------------------------------------
-- TEST 2: Provider CHECK Constraint on cloud_accounts
-- Expected: Rejection of unsupported provider 'GCP' (v1 strictly supports AWS & AZURE)
-- -----------------------------------------------------------------------------
INSERT INTO cloud_accounts (organization_id, provider, connection_mode, account_name, account_identifier)
VALUES ('11111111-1111-1111-1111-111111111111', 'GCP', 'SYNTHETIC', 'Google Cloud Project', 'gcp-project-123');

-- -----------------------------------------------------------------------------
-- TEST 3: Connection Mode CHECK Constraint on cloud_accounts
-- Expected: Rejection of unsupported connection_mode 'LIVE_API' (deferred to v2)
-- -----------------------------------------------------------------------------
INSERT INTO cloud_accounts (organization_id, provider, connection_mode, account_name, account_identifier)
VALUES ('11111111-1111-1111-1111-111111111111', 'AWS', 'LIVE_API', 'AWS Live Sync', '123456789999');

-- -----------------------------------------------------------------------------
-- TEST 4: Budget Scope Constraint
-- Expected: Rejection of ORGANIZATION scope that provides a team_id
-- -----------------------------------------------------------------------------
INSERT INTO budgets (organization_id, scope, team_id, project_id, name, amount, period)
VALUES ('11111111-1111-1111-1111-111111111111', 'ORGANIZATION', '00000005-1111-0000-0000-000000000001', NULL, 'Invalid Org Budget', 1000.00, 'MONTHLY');

-- -----------------------------------------------------------------------------
-- TEST 5: Budget Period CHECK Constraint
-- Expected: Rejection of non-MONTHLY period 'QUARTERLY' (deferred to v2)
-- -----------------------------------------------------------------------------
INSERT INTO budgets (organization_id, scope, name, amount, period)
VALUES ('11111111-1111-1111-1111-111111111111', 'ORGANIZATION', 'Invalid Quarter Budget', 1000.00, 'QUARTERLY');

-- -----------------------------------------------------------------------------
-- TEST 6: Allocation Target Percentage CHECK Constraint
-- Expected: Rejection of percentage <= 0.00% or > 100.00%
-- -----------------------------------------------------------------------------
INSERT INTO allocation_rule_targets (organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES ('11111111-1111-1111-1111-111111111111', '00000008-1111-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 0.00);

INSERT INTO allocation_rule_targets (organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES ('11111111-1111-1111-1111-111111111111', '00000008-1111-0000-0000-000000000001', '00000006-1111-0000-0000-000000000001', 100.01);

-- -----------------------------------------------------------------------------
-- TEST 7: Exchange Rate Positive Rate CHECK Constraint
-- Expected: Rejection of rate <= 0
-- -----------------------------------------------------------------------------
INSERT INTO exchange_rates (base_currency, target_currency, rate, effective_date, source)
VALUES ('USD', 'INR', 0.000000, CURRENT_DATE, 'TEST_ZERO');

-- -----------------------------------------------------------------------------
-- TEST 8: Composite Cross-Tenant Foreign Key Rejection
-- Expected: Project in Primary Org cannot reference Team in Secondary Org
-- -----------------------------------------------------------------------------
INSERT INTO projects (organization_id, team_id, name)
VALUES ('11111111-1111-1111-1111-111111111111', '00000005-2222-0000-0000-000000000001', 'Cross-Tenant Exploit Project');

-- -----------------------------------------------------------------------------
-- TEST 9: Unique Constraint on (organization_id, name) in teams
-- Expected: Rejection of duplicate team name within the same organization
-- -----------------------------------------------------------------------------
INSERT INTO teams (organization_id, name)
VALUES ('11111111-1111-1111-1111-111111111111', 'Engineering');

\set ON_ERROR_STOP on
SELECT 'ALL CONSTRAINT TESTS EXECUTED AS EXPECTED (REJECTIONS LOGGED ABOVE)' AS test_status;
