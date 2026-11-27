-- =============================================================================
-- database/seeds/001_demo_data.sql
-- Cloud Cost Allocation Auditor - Synthetic Demonstration Dataset
-- Authoritative Specification: docs/system-design.md v2.0.0
-- Executed strictly as finops_admin against finops_db
-- =============================================================================

\set ON_ERROR_STOP on

BEGIN;

-- 1. Organizations
-- Fixed UUIDs for deterministic testing across suites
-- Primary Org: INR currency
-- Secondary Org: USD currency
INSERT INTO organizations (id, name, slug, default_currency, is_active)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'Primary Demonstration Org', 'primary-org', 'INR', TRUE),
    ('22222222-2222-2222-2222-222222222222', 'Secondary Org (Beta)', 'secondary-org', 'USD', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 2. Foreign Exchange Rates
-- Mandatory SYSTEM_IDENTITY rates for same-currency conversions (source_priority = 1, rate = 1.000000)
-- Plus global USD -> INR benchmark rate
INSERT INTO exchange_rates (
    id, organization_id, base_currency, target_currency, rate, effective_date, expires_at, source, source_priority, is_synthetic
) VALUES
    ('00000000-0000-0000-0000-000000000001', NULL, 'INR', 'INR', 1.000000, '2000-01-01', NULL, 'SYSTEM_IDENTITY', 1, TRUE),
    ('00000000-0000-0000-0000-000000000002', NULL, 'USD', 'USD', 1.000000, '2000-01-01', NULL, 'SYSTEM_IDENTITY', 1, TRUE),
    ('00000000-0000-0000-0000-000000000003', NULL, 'USD', 'INR', 83.500000, '2024-01-01', NULL, 'STATIC_PARITY', 50, TRUE)
ON CONFLICT (id) DO NOTHING;

-- 3. Users (Argon2id password hashes)
INSERT INTO users (id, email, hashed_password, full_name, is_active)
VALUES
    ('aaaaaaaa-1111-0000-0000-000000000001', 'admin@primary.org', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$RdescudvJCsgqlfreSAAcw', 'FinOps Primary Admin', TRUE),
    ('aaaaaaaa-1111-0000-0000-000000000002', 'manager@primary.org', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$RdescudvJCsgqlfreSAAcw', 'FinOps Cost Manager', TRUE),
    ('aaaaaaaa-1111-0000-0000-000000000003', 'viewer@primary.org', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$RdescudvJCsgqlfreSAAcw', 'FinOps Readonly Viewer', TRUE),
    ('bbbbbbbb-2222-0000-0000-000000000001', 'admin@secondary.org', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$RdescudvJCsgqlfreSAAcw', 'FinOps Secondary Admin', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 4. Organization Memberships
INSERT INTO organization_memberships (id, organization_id, user_id, role)
VALUES
    ('00000004-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'aaaaaaaa-1111-0000-0000-000000000001', 'SYSTEM_ADMIN'),
    ('00000004-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 'aaaaaaaa-1111-0000-0000-000000000002', 'FINOPS_MANAGER'),
    ('00000004-1111-0000-0000-000000000003', '11111111-1111-1111-1111-111111111111', 'aaaaaaaa-1111-0000-0000-000000000003', 'VIEWER'),
    ('00000004-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', 'bbbbbbbb-2222-0000-0000-000000000001', 'SYSTEM_ADMIN')
ON CONFLICT (id) DO NOTHING;

-- 5. Teams
INSERT INTO teams (id, organization_id, name, cost_center_code)
VALUES
    ('00000005-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'Engineering', 'CC-ENG-01'),
    ('00000005-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 'Data Science', 'CC-DS-01'),
    ('00000005-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', 'Operations', 'CC-OPS-01')
ON CONFLICT (id) DO NOTHING;

-- 6. Projects
INSERT INTO projects (id, organization_id, team_id, name, description, is_archived)
VALUES
    ('00000006-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', '00000005-1111-0000-0000-000000000001', 'Cloud Platform', 'Core AWS Platform Infrastructure', FALSE),
    ('00000006-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', '00000005-1111-0000-0000-000000000001', 'Data Pipeline', 'ETL and Streaming Ingestion Pipeline', FALSE),
    ('00000006-1111-0000-0000-000000000003', '11111111-1111-1111-1111-111111111111', '00000005-1111-0000-0000-000000000002', 'ML Models', 'Machine Learning Training Workloads', FALSE),
    ('00000006-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', '00000005-2222-0000-0000-000000000001', 'DevOps Infrastructure', 'Secondary Org DevOps Foundation', FALSE)
ON CONFLICT (id) DO NOTHING;

-- 7. Cloud Accounts
INSERT INTO cloud_accounts (id, organization_id, provider, connection_mode, account_name, account_identifier, is_active)
VALUES
    ('00000007-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'AWS', 'SYNTHETIC', 'Primary AWS Production', '123456789012', TRUE),
    ('00000007-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 'AZURE', 'CSV_ONLY', 'Primary Azure Enterprise', '11112222-3333-4444-5555-666677778888', TRUE),
    ('00000007-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', 'AWS', 'SYNTHETIC', 'Secondary AWS Dev', '987654321098', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 8. Allocation Rules
INSERT INTO allocation_rules (
    id, organization_id, priority, rule_name, rule_type, match_provider, match_cloud_account_id, match_service_pattern, is_active
) VALUES
    ('00000008-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 10, 'Direct Data Pipeline EC2', 'DIRECT', 'AWS', '00000007-1111-0000-0000-000000000001', '%AmazonEC2%', TRUE),
    ('00000008-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 20, 'Shared Kubernetes EKS Split', 'SHARED_SPLIT', 'ALL', NULL, '%AmazonEKS%', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 9. Allocation Rule Targets
-- Trigger trg_validate_rule_targets_sum validates: DIRECT = 1 target totaling 100%; SHARED_SPLIT <= 100%
INSERT INTO allocation_rule_targets (id, organization_id, allocation_rule_id, project_id, allocation_percentage)
VALUES
    ('00000009-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', '00000008-1111-0000-0000-000000000001', '00000006-1111-0000-0000-000000000002', 100.00),
    ('00000009-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', '00000008-1111-0000-0000-000000000002', '00000006-1111-0000-0000-000000000001', 60.00),
    ('00000009-1111-0000-0000-000000000003', '11111111-1111-1111-1111-111111111111', '00000008-1111-0000-0000-000000000002', '00000006-1111-0000-0000-000000000003', 40.00)
ON CONFLICT (id) DO NOTHING;

-- 10. Ingestion Batches
INSERT INTO ingestion_batches (
    id, organization_id, cloud_account_id, source_type, status, total_rows, ingested_rows, started_at, completed_at
) VALUES
    ('00000010-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001', 'SYNTHETIC_DATASET', 'COMPLETED', 4, 4, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
    ('00000010-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', '00000007-2222-0000-0000-000000000001', 'SYNTHETIC_DATASET', 'COMPLETED', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
ON CONFLICT (id) DO NOTHING;

-- 11. Cost Records
-- Explicit FX snapshots verified by trg_validate_cost_record_fx_snapshot:
-- Primary Org (INR):
-- Row 1001: 100.0000 USD * 83.500000 = 8350.0000 INR (AmazonEC2)
-- Row 1002: 200.0000 USD * 83.500000 = 16700.0000 INR (AmazonEKS)
-- Row 1003: 5000.0000 INR * 1.000000 = 5000.0000 INR (AmazonS3 - same currency identity)
-- Row 1004: -500.0000 INR * 1.000000 = -500.0000 INR (AWS Discount Credit - negative credit record)
-- Secondary Org (USD):
-- Row 2001: 150.0000 USD * 1.000000 = 150.0000 USD (AmazonEC2 - same currency identity)
INSERT INTO cost_records (
    id, organization_id, cloud_account_id, ingestion_batch_id, billing_date,
    provider_line_item_id, service_name, resource_id, region, usage_quantity,
    original_cost_amount, original_currency, converted_cost_amount, converted_currency,
    exchange_rate_id, exchange_rate, exchange_rate_date, exchange_rate_source,
    tags_json, line_identity_hash, content_hash
) VALUES
    (
        1001, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-ec2-001', 'AmazonEC2', 'i-0123456789abcdef0', 'ap-south-1', 720.000000,
        100.0000, 'USD', 8350.0000, 'INR',
        '00000000-0000-0000-0000-000000000003', 83.500000, '2024-01-01', 'STATIC_PARITY',
        '{"Environment": "Production", "Team": "Data"}'::jsonb,
        'hash1001-identity-line-item-001-ec2', 'hash1001-content-hash-001-ec2'
    ),
    (
        1002, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-eks-002', 'AmazonEKS', 'cluster/prod-eks', 'ap-south-1', 1.000000,
        200.0000, 'USD', 16700.0000, 'INR',
        '00000000-0000-0000-0000-000000000003', 83.500000, '2024-01-01', 'STATIC_PARITY',
        '{"Environment": "Production", "Workload": "Core"}'::jsonb,
        'hash1002-identity-line-item-002-eks', 'hash1002-content-hash-002-eks'
    ),
    (
        1003, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-s3-003', 'AmazonS3', 'bucket/finops-audit-data', 'ap-south-1', 50000.000000,
        5000.0000, 'INR', 5000.0000, 'INR',
        '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"StorageTier": "Standard"}'::jsonb,
        'hash1003-identity-line-item-003-s3', 'hash1003-content-hash-003-s3'
    ),
    (
        1004, '11111111-1111-1111-1111-111111111111', '00000007-1111-0000-0000-000000000001',
        '00000010-1111-0000-0000-000000000001', CURRENT_DATE,
        'item-credit-004', 'AWS Discount', 'res-credit-004', 'GLOBAL', 1.000000,
        -500.0000, 'INR', -500.0000, 'INR',
        '00000000-0000-0000-0000-000000000001', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"Category": "Credit"}'::jsonb,
        'hash1004-identity-line-item-004-credit', 'hash1004-content-hash-004-credit'
    ),
    (
        2001, '22222222-2222-2222-2222-222222222222', '00000007-2222-0000-0000-000000000001',
        '00000010-2222-0000-0000-000000000001', CURRENT_DATE,
        'sec-ec2-001', 'AmazonEC2', 'i-sec9988776655', 'us-east-1', 720.000000,
        150.0000, 'USD', 150.0000, 'USD',
        '00000000-0000-0000-0000-000000000002', 1.000000, '2000-01-01', 'SYSTEM_IDENTITY',
        '{"Env": "SecondaryDev"}'::jsonb,
        'hash2001-sec-identity-001', 'hash2001-sec-content-001'
    )
ON CONFLICT (id) DO NOTHING;

-- Reset sequence to avoid serial conflicts
SELECT setval('cost_records_id_seq', (SELECT MAX(id) FROM cost_records));

-- 12. Cost Allocations
-- Record 1001 (8350.0000 INR): 100% to Data Pipeline (8350.0000 INR)
-- Record 1002 (16700.0000 INR): 60% to Cloud Platform (10020.0000 INR) and 40% to ML Models (6680.0000 INR)
-- Record 1003 (5000.0000 INR): intentionally left UNALLOCATED to demonstrate residual view queries
-- Record 1004 (-500.0000 INR credit): 100% allocated to Cloud Platform (-500.0000 INR) demonstrating signed credit allocation
-- Record 2001 (150.0000 USD): 100% to DevOps Infrastructure (150.0000 USD)
INSERT INTO cost_allocations (
    id, organization_id, cost_record_id, project_id, allocation_rule_id,
    allocation_percentage, allocated_converted_amount, allocation_method
) VALUES
    (
        1001, '11111111-1111-1111-1111-111111111111', 1001, '00000006-1111-0000-0000-000000000002',
        '00000008-1111-0000-0000-000000000001', 100.00, 8350.0000, 'RULE_DIRECT'
    ),
    (
        1002, '11111111-1111-1111-1111-111111111111', 1002, '00000006-1111-0000-0000-000000000001',
        '00000008-1111-0000-0000-000000000002', 60.00, 10020.0000, 'RULE_SHARED_SPLIT'
    ),
    (
        1003, '11111111-1111-1111-1111-111111111111', 1002, '00000006-1111-0000-0000-000000000003',
        '00000008-1111-0000-0000-000000000002', 40.00, 6680.0000, 'RULE_SHARED_SPLIT'
    ),
    (
        1004, '11111111-1111-1111-1111-111111111111', 1004, '00000006-1111-0000-0000-000000000001',
        NULL, 100.00, -500.0000, 'MANUAL'
    ),
    (
        2001, '22222222-2222-2222-2222-222222222222', 2001, '00000006-2222-0000-0000-000000000001',
        NULL, 100.00, 150.0000, 'MANUAL'
    )
ON CONFLICT (cost_record_id, project_id) DO NOTHING;

SELECT setval('cost_allocations_id_seq', (SELECT MAX(id) FROM cost_allocations));

-- 13. Budgets (Monthly scopes)
INSERT INTO budgets (
    id, organization_id, scope, team_id, project_id, name, amount, period, alert_threshold_percent, revision, is_active
) VALUES
    ('00000013-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'ORGANIZATION', NULL, NULL, 'Primary Org Overall Monthly', 50000.00, 'MONTHLY', 80, 1, TRUE),
    ('00000013-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 'TEAM', '00000005-1111-0000-0000-000000000001', NULL, 'Engineering Team Monthly', 30000.00, 'MONTHLY', 80, 1, TRUE),
    ('00000013-1111-0000-0000-000000000003', '11111111-1111-1111-1111-111111111111', 'PROJECT', NULL, '00000006-1111-0000-0000-000000000001', 'Cloud Platform Project Monthly', 10000.00, 'MONTHLY', 80, 1, TRUE),
    ('00000013-2222-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', 'ORGANIZATION', NULL, NULL, 'Secondary Org Monthly', 1000.00, 'MONTHLY', 80, 1, TRUE)
ON CONFLICT (id) DO NOTHING;

-- 14. Cost Recommendations (Deterministic INTEL-02, INTEL-03, INTEL-04)
INSERT INTO cost_recommendations (
    id, organization_id, scope, team_id, project_id, rule_code, title, description,
    estimated_monthly_savings, rationale, rationale_json, analysis_window_days, is_advisory_only
) VALUES
    (
        '00000014-1111-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'PROJECT', NULL, '00000006-1111-0000-0000-000000000002',
        'INTEL-02', 'Non-Production Off-Hours Idle Workload',
        'Data Pipeline dev instances run 24/7 without night/weekend usage.',
        1250.00, 'Heuristic detected 720 continuous active hours on non-production tagged assets.',
        '{"active_hours_weekly": 168, "idle_hours_offpeak": 68, "recommended_schedule": "Mon-Fri 08:00-19:00"}'::jsonb,
        30, TRUE
    ),
    (
        '00000014-1111-0000-0000-000000000002', '11111111-1111-1111-1111-111111111111', 'ORGANIZATION', NULL, NULL,
        'INTEL-03', 'Untagged S3 Bucket Storage Hygiene',
        'Storage bucket finops-audit-data lacks departmental cost center tags.',
        0.00, 'Untagged storage bucket creates unallocated spend and degrades allocation completeness.',
        '{"resource_id": "bucket/finops-audit-data", "missing_mandatory_tags": ["CostCenter", "Owner"]}'::jsonb,
        30, TRUE
    )
ON CONFLICT (id) DO NOTHING;

-- 15. Audit Logs
INSERT INTO audit_logs (
    organization_id, user_id, action, resource_type, resource_id, ip_address, details_json
) VALUES
    (
        '11111111-1111-1111-1111-111111111111', 'aaaaaaaa-1111-0000-0000-000000000001',
        'DEMO_DATA_SEED', 'SYSTEM', 'finops_db', '127.0.0.1',
        '{"status": "SUCCESS", "records_seeded": ["organizations", "teams", "projects", "cost_records", "budgets"]}'::jsonb
    );

COMMIT;
