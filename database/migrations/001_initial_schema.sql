-- =============================================================================
-- database/migrations/001_initial_schema.sql
-- Cloud Cost Allocation Auditor - Initial Database Schema (PostgreSQL 16)
-- Authoritative Specification: docs/system-design.md v2.0.0
-- Executed strictly as finops_admin against finops_db
-- =============================================================================

\set ON_ERROR_STOP on

-- =============================================================================
-- 1. IDENTITY, ORGANIZATIONS & AUTHENTICATION TABLES (Core Tables 1-5)
-- =============================================================================

-- Table 1: organizations (Active Core)
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    default_currency VARCHAR(3) NOT NULL DEFAULT 'INR' CHECK (LENGTH(default_currency) = 3),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Table 2: users (Active Core)
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Table 3: refresh_tokens (Active Core)
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) UNIQUE NOT NULL,
    token_family UUID NOT NULL,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Table 4: password_reset_tokens (Active Core)
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) UNIQUE NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Table 5: organization_memberships (Active Core)
CREATE TABLE IF NOT EXISTS organization_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(30) NOT NULL CHECK (role IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER', 'VIEWER')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_org_memberships_org_user UNIQUE (organization_id, user_id),
    CONSTRAINT uq_org_memberships_id_org UNIQUE (id, organization_id)
);

-- =============================================================================
-- 2. STRUCTURE & ALLOCATION CONFIGURATION TABLES (Core Tables 7, 8, 10, 11, 12)
-- =============================================================================

-- Table 7: teams (Active Core)
CREATE TABLE IF NOT EXISTS teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    cost_center_code VARCHAR(50) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_teams_org_name UNIQUE (organization_id, name),
    CONSTRAINT uq_teams_id_org UNIQUE (id, organization_id)
);

-- Table 8: projects (Active Core)
CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    team_id UUID NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT NULL,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_projects_org_name UNIQUE (organization_id, name),
    CONSTRAINT uq_projects_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_projects_team FOREIGN KEY (team_id, organization_id) 
        REFERENCES teams(id, organization_id) ON DELETE RESTRICT
);

-- Table 10: cloud_accounts (Active Core)
CREATE TABLE IF NOT EXISTS cloud_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    provider VARCHAR(20) NOT NULL CHECK (provider IN ('AWS', 'AZURE')),
    connection_mode VARCHAR(20) NOT NULL CHECK (connection_mode IN ('CSV_ONLY', 'SYNTHETIC')),
    account_name VARCHAR(100) NOT NULL,
    account_identifier VARCHAR(100) NOT NULL,
    auth_credentials_vault_ref VARCHAR(255) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_cloud_accounts_org_provider_ident UNIQUE (organization_id, provider, account_identifier),
    CONSTRAINT uq_cloud_accounts_id_org UNIQUE (id, organization_id)
);

-- Table 11: allocation_rules (Active Core)
CREATE TABLE IF NOT EXISTS allocation_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    priority INTEGER NOT NULL DEFAULT 100 CHECK (priority > 0),
    rule_name VARCHAR(100) NOT NULL,
    rule_type VARCHAR(20) NOT NULL DEFAULT 'DIRECT' CHECK (rule_type IN ('DIRECT', 'SHARED_SPLIT')),
    match_provider VARCHAR(20) NULL CHECK (match_provider IN ('AWS', 'AZURE', 'ALL')),
    match_cloud_account_id UUID NULL,
    match_tag_key VARCHAR(50) NULL,
    match_tag_value VARCHAR(100) NULL,
    match_service_pattern VARCHAR(100) NULL,
    match_resource_pattern VARCHAR(150) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_allocation_rules_org_name UNIQUE (organization_id, rule_name),
    CONSTRAINT uq_allocation_rules_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_allocation_rules_cloud_account FOREIGN KEY (match_cloud_account_id, organization_id) 
        REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT
);

-- Table 12: allocation_rule_targets (Active Core)
CREATE TABLE IF NOT EXISTS allocation_rule_targets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    allocation_rule_id UUID NOT NULL,
    project_id UUID NOT NULL,
    allocation_percentage NUMERIC(5, 2) NOT NULL CHECK (allocation_percentage > 0.00 AND allocation_percentage <= 100.00),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_rule_targets_rule_proj UNIQUE (allocation_rule_id, project_id),
    CONSTRAINT uq_rule_targets_rule_proj_org UNIQUE (allocation_rule_id, project_id, organization_id),
    CONSTRAINT uq_rule_targets_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_rule_targets_rule FOREIGN KEY (allocation_rule_id, organization_id) 
        REFERENCES allocation_rules(id, organization_id) ON DELETE CASCADE,
    CONSTRAINT fk_rule_targets_project FOREIGN KEY (project_id, organization_id) 
        REFERENCES projects(id, organization_id) ON DELETE RESTRICT
);

-- =============================================================================
-- 3. CURRENCY, INGESTION & COST LEDGER TABLES (Core Tables 13-17)
-- =============================================================================

-- Table 13: exchange_rates (Active Core)
CREATE TABLE IF NOT EXISTS exchange_rates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NULL REFERENCES organizations(id) ON DELETE CASCADE,
    base_currency VARCHAR(3) NOT NULL CHECK (LENGTH(base_currency) = 3),
    target_currency VARCHAR(3) NOT NULL CHECK (LENGTH(target_currency) = 3),
    rate NUMERIC(12, 6) NOT NULL CHECK (rate > 0),
    effective_date DATE NOT NULL,
    expires_at DATE NULL CHECK (expires_at IS NULL OR expires_at >= effective_date),
    source VARCHAR(50) NOT NULL,
    source_priority INTEGER NOT NULL DEFAULT 100,
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_exchange_rates_id_currencies UNIQUE (id, base_currency, target_currency)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_fx_global_prio ON exchange_rates (base_currency, target_currency, effective_date, source_priority) 
WHERE organization_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_fx_org_prio ON exchange_rates (organization_id, base_currency, target_currency, effective_date, source_priority) 
WHERE organization_id IS NOT NULL;

-- Table 14: ingestion_batches (Active Core)
CREATE TABLE IF NOT EXISTS ingestion_batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    cloud_account_id UUID NULL,
    source_type VARCHAR(30) NOT NULL CHECK (source_type IN ('CSV_UPLOAD', 'SYNTHETIC_DATASET')),
    dedup_confidence VARCHAR(30) NOT NULL DEFAULT 'PROVIDER_ID_EXACT' CHECK (dedup_confidence IN ('PROVIDER_ID_EXACT', 'DIMENSION_AGGREGATED')),
    restatement_mode VARCHAR(30) NOT NULL DEFAULT 'PRESERVE_EXISTING' CHECK (restatement_mode IN ('PRESERVE_EXISTING', 'REPLACE_EXISTING_DIMENSIONS')),
    file_name VARCHAR(255) NULL,
    blob_uri TEXT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    total_rows INTEGER NOT NULL DEFAULT 0,
    ingested_rows INTEGER NOT NULL DEFAULT 0,
    revised_rows INTEGER NOT NULL DEFAULT 0,
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    conflict_skipped_rows INTEGER NOT NULL DEFAULT 0,
    unallocated_rows INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NULL,
    started_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_ingestion_batches_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_ingestion_batches_account FOREIGN KEY (cloud_account_id, organization_id) 
        REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT
);

-- Table 15: ingestion_row_errors (Active Core)
CREATE TABLE IF NOT EXISTS ingestion_row_errors (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    ingestion_batch_id UUID NOT NULL,
    row_number INTEGER NOT NULL,
    raw_snippet TEXT NULL,
    error_message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_ingestion_row_errors_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_ingestion_row_errors_batch FOREIGN KEY (ingestion_batch_id, organization_id) 
        REFERENCES ingestion_batches(id, organization_id) ON DELETE CASCADE
);

-- Table 16: cost_records (Active Core)
CREATE TABLE IF NOT EXISTS cost_records (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    cloud_account_id UUID NOT NULL,
    ingestion_batch_id UUID NOT NULL,
    billing_date DATE NOT NULL,
    provider_line_item_id VARCHAR(255) NULL,
    service_name VARCHAR(100) NOT NULL,
    resource_id VARCHAR(255) NOT NULL DEFAULT '__UNSPECIFIED_RESOURCE__',
    resource_name VARCHAR(255) NULL,
    region VARCHAR(50) NOT NULL DEFAULT 'GLOBAL',
    sku_id VARCHAR(120) NULL,
    meter_name VARCHAR(150) NULL,
    usage_type VARCHAR(150) NULL,
    charge_type VARCHAR(50) NULL,
    pricing_unit VARCHAR(50) NULL,
    usage_quantity NUMERIC(18, 6) NOT NULL DEFAULT 0.000000,
    original_cost_amount NUMERIC(18, 4) NOT NULL,
    original_currency VARCHAR(3) NOT NULL,
    converted_cost_amount NUMERIC(18, 4) NOT NULL,
    converted_currency VARCHAR(3) NOT NULL,
    exchange_rate_id UUID NOT NULL,
    exchange_rate NUMERIC(12, 6) NOT NULL CHECK (exchange_rate > 0),
    exchange_rate_date DATE NOT NULL,
    exchange_rate_source VARCHAR(50) NOT NULL,
    tags_json JSONB NULL,
    line_identity_hash VARCHAR(64) NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_cost_records_id_org UNIQUE (id, organization_id),
    CONSTRAINT fk_cost_records_batch FOREIGN KEY (ingestion_batch_id, organization_id) 
        REFERENCES ingestion_batches(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_cost_records_account FOREIGN KEY (cloud_account_id, organization_id) 
        REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_cost_records_fx FOREIGN KEY (exchange_rate_id, original_currency, converted_currency) 
        REFERENCES exchange_rates(id, base_currency, target_currency) ON DELETE RESTRICT,
    CONSTRAINT uq_cost_records_dedup UNIQUE (organization_id, cloud_account_id, billing_date, line_identity_hash)
);

CREATE INDEX IF NOT EXISTS idx_cost_org_date ON cost_records (organization_id, billing_date);
CREATE INDEX IF NOT EXISTS idx_cost_service ON cost_records (organization_id, service_name);

-- Table 17: cost_allocations (Active Core)
CREATE TABLE IF NOT EXISTS cost_allocations (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    cost_record_id BIGINT NOT NULL,
    project_id UUID NOT NULL,
    allocation_rule_id UUID NULL,
    allocation_percentage NUMERIC(5, 2) NOT NULL CHECK (allocation_percentage > 0.00 AND allocation_percentage <= 100.00),
    allocated_converted_amount NUMERIC(18, 4) NOT NULL,
    allocation_method VARCHAR(30) NOT NULL CHECK (allocation_method IN ('TAG_DIRECT', 'RULE_DIRECT', 'RULE_SHARED_SPLIT', 'MANUAL')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_cost_allocations_record_proj UNIQUE (cost_record_id, project_id),
    CONSTRAINT uq_cost_allocations_id_org UNIQUE (id, organization_id),
    CONSTRAINT chk_cost_allocations_method_rule CHECK (
        (allocation_method IN ('RULE_DIRECT', 'RULE_SHARED_SPLIT') AND allocation_rule_id IS NOT NULL) OR
        (allocation_method IN ('TAG_DIRECT', 'MANUAL') AND allocation_rule_id IS NULL)
    ),
    CONSTRAINT fk_cost_allocations_record FOREIGN KEY (cost_record_id, organization_id) 
        REFERENCES cost_records(id, organization_id) ON DELETE CASCADE,
    CONSTRAINT fk_cost_allocations_project FOREIGN KEY (project_id, organization_id) 
        REFERENCES projects(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_cost_allocations_rule_target FOREIGN KEY (allocation_rule_id, project_id, organization_id) 
        REFERENCES allocation_rule_targets(allocation_rule_id, project_id, organization_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_alloc_org_proj ON cost_allocations (organization_id, project_id, cost_record_id);

-- =============================================================================
-- 4. BUDGETS, INTELLIGENCE, TELEMETRY & GOVERNANCE TABLES (Core Tables 18-21)
-- =============================================================================

-- Table 18: budgets (Active Core)
CREATE TABLE IF NOT EXISTS budgets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    scope VARCHAR(20) NOT NULL CHECK (scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')),
    team_id UUID NULL,
    project_id UUID NULL,
    name VARCHAR(100) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    period VARCHAR(20) NOT NULL DEFAULT 'MONTHLY' CHECK (period = 'MONTHLY'),
    alert_threshold_percent INTEGER NOT NULL DEFAULT 80 CHECK (alert_threshold_percent BETWEEN 1 AND 200),
    revision INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_budgets_org_name UNIQUE (organization_id, name),
    CONSTRAINT uq_budgets_id_org UNIQUE (id, organization_id),
    CONSTRAINT chk_budgets_scope CHECK (
        (scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR
        (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR
        (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL)
    ),
    CONSTRAINT fk_budgets_team FOREIGN KEY (team_id, organization_id) 
        REFERENCES teams(id, organization_id) ON DELETE CASCADE,
    CONSTRAINT fk_budgets_project FOREIGN KEY (project_id, organization_id) 
        REFERENCES projects(id, organization_id) ON DELETE CASCADE
);

-- Table 19: alerts (Active Core)
CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    scope VARCHAR(20) NOT NULL DEFAULT 'ORGANIZATION' CHECK (scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')),
    budget_id UUID NULL,
    team_id UUID NULL,
    project_id UUID NULL,
    period_start_date DATE NOT NULL,
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL')),
    alert_type VARCHAR(50) NOT NULL CHECK (alert_type IN ('BUDGET_THRESHOLD', 'ANOMALY_SPIKE', 'IDLE_RESOURCE', 'TAG_HYGIENE')),
    threshold_percent_triggered INTEGER NULL,
    idempotency_key VARCHAR(150) NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    rationale_json JSONB NULL,
    is_acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    acknowledged_by UUID NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_alerts_id_org UNIQUE (id, organization_id),
    CONSTRAINT chk_alerts_ack CHECK (
        (is_acknowledged = FALSE AND acknowledged_by IS NULL) OR
        (is_acknowledged = TRUE AND acknowledged_by IS NOT NULL)
    ),
    CONSTRAINT chk_alerts_scope CHECK (
        (scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR
        (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR
        (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL)
    ),
    CONSTRAINT chk_alerts_budget CHECK (
        (alert_type = 'BUDGET_THRESHOLD' AND budget_id IS NOT NULL) OR
        (alert_type <> 'BUDGET_THRESHOLD' AND budget_id IS NULL)
    ),
    CONSTRAINT fk_alerts_budget FOREIGN KEY (budget_id, organization_id) 
        REFERENCES budgets(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_alerts_team FOREIGN KEY (team_id, organization_id) 
        REFERENCES teams(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_alerts_project FOREIGN KEY (project_id, organization_id) 
        REFERENCES projects(id, organization_id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_alerts_idempotency ON alerts (organization_id, idempotency_key) 
WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_alerts_budget_period ON alerts (organization_id, budget_id, period_start_date, severity);
CREATE INDEX IF NOT EXISTS idx_alerts_scope_proj ON alerts (organization_id, scope, project_id);

-- Table 20: cost_recommendations (Active Core)
CREATE TABLE IF NOT EXISTS cost_recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    scope VARCHAR(20) NOT NULL DEFAULT 'ORGANIZATION' CHECK (scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')),
    team_id UUID NULL,
    project_id UUID NULL,
    rule_code VARCHAR(30) NOT NULL CHECK (rule_code IN ('INTEL-02', 'INTEL-03', 'INTEL-04')),
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    estimated_monthly_savings NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    rationale TEXT NOT NULL,
    rationale_json JSONB NULL,
    analysis_window_days INTEGER NOT NULL DEFAULT 30,
    is_advisory_only BOOLEAN NOT NULL DEFAULT TRUE CHECK (is_advisory_only = TRUE),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_cost_recommendations_id_org UNIQUE (id, organization_id),
    CONSTRAINT chk_cost_recommendations_scope CHECK (
        (scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR
        (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR
        (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL)
    ),
    CONSTRAINT fk_cost_recommendations_team FOREIGN KEY (team_id, organization_id) 
        REFERENCES teams(id, organization_id) ON DELETE RESTRICT,
    CONSTRAINT fk_cost_recommendations_project FOREIGN KEY (project_id, organization_id) 
        REFERENCES projects(id, organization_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_cost_recs_scope_proj ON cost_recommendations (organization_id, scope, project_id);

-- Table 21: audit_logs (Active Core)
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id VARCHAR(100) NULL,
    ip_address VARCHAR(45) NULL,
    user_agent VARCHAR(255) NULL,
    details_json JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- 5. DATABASE FUNCTIONS & TRIGGERS
-- =============================================================================

-- Trigger 1: FX Snapshot Validation
CREATE OR REPLACE FUNCTION fn_validate_cost_record_fx_snapshot()
RETURNS TRIGGER AS $$
DECLARE
    v_fx RECORD;
    v_org_curr VARCHAR(3);
BEGIN
    SELECT default_currency INTO v_org_curr
    FROM organizations WHERE id = NEW.organization_id;

    IF v_org_curr IS NULL OR NEW.converted_currency <> v_org_curr THEN
        RAISE EXCEPTION 'converted_currency (%) must equal organization default_currency (%)', 
            NEW.converted_currency, v_org_curr;
    END IF;

    SELECT id, organization_id, rate, effective_date, expires_at, source, base_currency, target_currency, source_priority
    INTO v_fx
    FROM exchange_rates
    WHERE id = NEW.exchange_rate_id
      AND base_currency = NEW.original_currency
      AND target_currency = NEW.converted_currency;

    IF v_fx.id IS NULL THEN
        RAISE EXCEPTION 'Referenced exchange_rate_id % does not match currency pair % -> %', 
            NEW.exchange_rate_id, NEW.original_currency, NEW.converted_currency;
    END IF;

    IF v_fx.organization_id IS NOT NULL AND v_fx.organization_id <> NEW.organization_id THEN
        RAISE EXCEPTION 'Cannot reference an exchange rate belonging to another organization';
    END IF;

    IF v_fx.effective_date > NEW.billing_date OR (v_fx.expires_at IS NOT NULL AND v_fx.expires_at < NEW.billing_date) THEN
        RAISE EXCEPTION 'Exchange rate % is not active on billing_date %', v_fx.id, NEW.billing_date;
    END IF;

    IF NEW.exchange_rate <> v_fx.rate OR NEW.exchange_rate_date <> v_fx.effective_date OR NEW.exchange_rate_source <> v_fx.source THEN
        RAISE EXCEPTION 'Cost record FX snapshot fields do not match referenced rate record';
    END IF;

    IF NEW.original_currency = NEW.converted_currency THEN
        IF NEW.exchange_rate <> 1.000000 THEN
            RAISE EXCEPTION 'Same-currency conversion (% -> %) requires exchange_rate = 1.000000, got %',
                NEW.original_currency, NEW.converted_currency, NEW.exchange_rate;
        END IF;

        IF v_fx.source <> 'SYSTEM_IDENTITY' THEN
            RAISE EXCEPTION 'Same-currency conversion (% -> %) requires exchange_rates.source = ''SYSTEM_IDENTITY'', got %',
                NEW.original_currency, NEW.converted_currency, v_fx.source;
        END IF;
        IF v_fx.source_priority <> 1 THEN
            RAISE EXCEPTION 'Same-currency identity rate requires source_priority = 1, got %', v_fx.source_priority;
        END IF;

        IF v_fx.base_currency <> v_fx.target_currency OR v_fx.base_currency <> NEW.original_currency THEN
            RAISE EXCEPTION 'Referenced exchange rate % currency pair (% -> %) must match same-currency pair (% -> %)',
                v_fx.id, v_fx.base_currency, v_fx.target_currency, NEW.original_currency, NEW.converted_currency;
        END IF;

        IF NEW.exchange_rate_source <> 'SYSTEM_IDENTITY' THEN
            RAISE EXCEPTION 'Same-currency cost record requires exchange_rate_source = ''SYSTEM_IDENTITY'', got %',
                NEW.exchange_rate_source;
        END IF;
    END IF;

    IF NEW.converted_cost_amount <> ROUND(NEW.original_cost_amount * NEW.exchange_rate, 4) THEN
        RAISE EXCEPTION 'converted_cost_amount (%) does not equal ROUND(original * rate, 4) = %',
            NEW.converted_cost_amount, ROUND(NEW.original_cost_amount * NEW.exchange_rate, 4);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_cost_record_fx_snapshot ON cost_records;
CREATE TRIGGER trg_validate_cost_record_fx_snapshot
BEFORE INSERT OR UPDATE ON cost_records
FOR EACH ROW
EXECUTE FUNCTION fn_validate_cost_record_fx_snapshot();

-- Trigger 2: Cost Allocation Sum, Proportionality and Sign Validation
CREATE OR REPLACE FUNCTION fn_validate_cost_allocations_sum()
RETURNS TRIGGER AS $$
DECLARE
    v_record_ids BIGINT[];
    v_rec_id BIGINT;
    v_cost RECORD;
    v_sum_pct NUMERIC(7,2);
    v_sum_amt NUMERIC(18,4);
    v_min_amt NUMERIC(18,4);
    v_max_amt NUMERIC(18,4);
    v_expected_sum_amt NUMERIC(18,4);
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_record_ids := ARRAY[NEW.cost_record_id];
    ELSIF TG_OP = 'DELETE' THEN
        v_record_ids := ARRAY[OLD.cost_record_id];
    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.cost_record_id = OLD.cost_record_id THEN
            v_record_ids := ARRAY[NEW.cost_record_id];
        ELSE
            IF OLD.cost_record_id < NEW.cost_record_id THEN
                v_record_ids := ARRAY[OLD.cost_record_id, NEW.cost_record_id];
            ELSE
                v_record_ids := ARRAY[NEW.cost_record_id, OLD.cost_record_id];
            END IF;
        END IF;
    END IF;

    FOREACH v_rec_id IN ARRAY v_record_ids
    LOOP
        IF v_rec_id IS NULL THEN
            CONTINUE;
        END IF;

        SELECT id, converted_cost_amount INTO v_cost
        FROM cost_records
        WHERE id = v_rec_id
        FOR UPDATE;

        IF v_cost.id IS NULL THEN
            CONTINUE;
        END IF;

        SELECT 
            COALESCE(SUM(allocation_percentage), 0.00),
            COALESCE(SUM(allocated_converted_amount), 0.0000),
            COALESCE(MIN(allocated_converted_amount), 0.0000),
            COALESCE(MAX(allocated_converted_amount), 0.0000)
        INTO v_sum_pct, v_sum_amt, v_min_amt, v_max_amt
        FROM cost_allocations
        WHERE cost_record_id = v_rec_id;

        IF v_sum_pct > 100.00 THEN
            RAISE EXCEPTION 'Total allocation percentage (%) exceeds 100.00%% for cost_record %', v_sum_pct, v_rec_id;
        END IF;

        IF v_cost.converted_cost_amount >= 0 THEN
            IF v_min_amt < 0.0000 THEN
                RAISE EXCEPTION 'Negative allocation amount not permitted for positive cost_record %', v_rec_id;
            END IF;
            IF v_sum_amt > v_cost.converted_cost_amount THEN
                RAISE EXCEPTION 'Allocated sum (%) exceeds converted_cost_amount (%) for cost_record %', v_sum_amt, v_cost.converted_cost_amount, v_rec_id;
            END IF;
        ELSE
            IF v_max_amt > 0.0000 THEN
                RAISE EXCEPTION 'Positive allocation amount not permitted for negative credit record %', v_rec_id;
            END IF;
            IF v_sum_amt < v_cost.converted_cost_amount THEN
                RAISE EXCEPTION 'Allocated credit magnitude (%) exceeds credit amount (%) for cost_record %', v_sum_amt, v_cost.converted_cost_amount, v_rec_id;
            END IF;
        END IF;

        v_expected_sum_amt := ROUND((v_cost.converted_cost_amount * v_sum_pct) / 100.0, 4);

        IF v_sum_amt <> v_expected_sum_amt THEN
            RAISE EXCEPTION 'Allocated sum (%) does not match percentage-proportional expected amount (%) = ROUND(parent (%) * % / 100, 4) for cost_record %', 
                v_sum_amt, v_expected_sum_amt, v_cost.converted_cost_amount, v_sum_pct, v_rec_id;
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_cost_allocations_sum ON cost_allocations;
CREATE CONSTRAINT TRIGGER trg_validate_cost_allocations_sum
AFTER INSERT OR UPDATE OR DELETE ON cost_allocations
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION fn_validate_cost_allocations_sum();

-- Trigger 2A: Allocation Rule Target Sum
CREATE OR REPLACE FUNCTION fn_validate_rule_targets_sum()
RETURNS TRIGGER AS $$
DECLARE
    v_rule_ids UUID[];
    v_rule_id UUID;
    v_rule_type VARCHAR(20);
    v_total NUMERIC(7,2);
    v_count INTEGER;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_rule_ids := ARRAY[OLD.allocation_rule_id];
    ELSIF TG_OP = 'UPDATE' AND OLD.allocation_rule_id IS DISTINCT FROM NEW.allocation_rule_id THEN
        IF OLD.allocation_rule_id < NEW.allocation_rule_id THEN
            v_rule_ids := ARRAY[OLD.allocation_rule_id, NEW.allocation_rule_id];
        ELSE
            v_rule_ids := ARRAY[NEW.allocation_rule_id, OLD.allocation_rule_id];
        END IF;
    ELSE
        v_rule_ids := ARRAY[NEW.allocation_rule_id];
    END IF;

    FOREACH v_rule_id IN ARRAY v_rule_ids
    LOOP
        SELECT rule_type INTO v_rule_type
        FROM allocation_rules
        WHERE id = v_rule_id
        FOR UPDATE;

        IF NOT FOUND THEN
            CONTINUE;
        END IF;

        SELECT COALESCE(SUM(allocation_percentage), 0.00), COUNT(*)
          INTO v_total, v_count
        FROM allocation_rule_targets
        WHERE allocation_rule_id = v_rule_id;

        IF v_total > 100.00 THEN
            RAISE EXCEPTION 'Allocation rule % target total % exceeds 100%%', v_rule_id, v_total;
        END IF;

        IF v_rule_type = 'DIRECT' AND NOT (v_count = 1 AND v_total = 100.00) THEN
            RAISE EXCEPTION 'DIRECT rule % requires exactly one target totaling 100%% (count %, total %)',
                v_rule_id, v_count, v_total;
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_rule_targets_sum ON allocation_rule_targets;
CREATE CONSTRAINT TRIGGER trg_validate_rule_targets_sum
AFTER INSERT OR UPDATE OR DELETE ON allocation_rule_targets
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION fn_validate_rule_targets_sum();

-- Trigger 2B: Alert/Budget Scope Consistency
CREATE OR REPLACE FUNCTION fn_validate_alert_budget_consistency()
RETURNS TRIGGER AS $$
DECLARE
    v_budget RECORD;
BEGIN
    IF NEW.alert_type <> 'BUDGET_THRESHOLD' THEN
        RETURN NEW;
    END IF;

    SELECT id, organization_id, scope, team_id, project_id
      INTO v_budget
    FROM budgets
    WHERE id = NEW.budget_id
      AND organization_id = NEW.organization_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Budget % does not exist in organization %', NEW.budget_id, NEW.organization_id;
    END IF;

    IF NEW.scope <> v_budget.scope
       OR NEW.team_id IS DISTINCT FROM v_budget.team_id
       OR NEW.project_id IS DISTINCT FROM v_budget.project_id THEN
        RAISE EXCEPTION 'Alert scope/team/project must exactly match referenced budget %', NEW.budget_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_alert_budget_consistency ON alerts;
CREATE TRIGGER trg_validate_alert_budget_consistency
BEFORE INSERT OR UPDATE OF alert_type, budget_id, organization_id, scope, team_id, project_id
ON alerts
FOR EACH ROW
EXECUTE FUNCTION fn_validate_alert_budget_consistency();

-- Trigger 2C: Alert Acknowledger Membership
CREATE OR REPLACE FUNCTION fn_validate_alert_acknowledger_membership()
RETURNS TRIGGER AS $$
DECLARE
    v_role VARCHAR(30);
BEGIN
    IF NEW.is_acknowledged = FALSE THEN
        RETURN NEW;
    END IF;

    IF NEW.acknowledged_by IS NULL THEN
        RAISE EXCEPTION 'Acknowledged alert requires acknowledged_by';
    END IF;

    SELECT role INTO v_role
    FROM organization_memberships
    WHERE organization_id = NEW.organization_id
      AND user_id = NEW.acknowledged_by;

    IF NOT FOUND OR v_role NOT IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER') THEN
        RAISE EXCEPTION 'User % must have SYSTEM_ADMIN or FINOPS_MANAGER membership in organization % to acknowledge alerts',
            NEW.acknowledged_by, NEW.organization_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_alert_acknowledger_membership ON alerts;
CREATE TRIGGER trg_validate_alert_acknowledger_membership
BEFORE INSERT OR UPDATE OF is_acknowledged, acknowledged_by, organization_id
ON alerts
FOR EACH ROW
EXECUTE FUNCTION fn_validate_alert_acknowledger_membership();

-- Trigger 3: Immutable Audit Logs
CREATE OR REPLACE FUNCTION fn_audit_logs_immutable()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs entries are strictly immutable and cannot be updated or deleted';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION fn_audit_logs_immutable();

-- Trigger 4: Historical Exchange Rate Protection
CREATE OR REPLACE FUNCTION fn_protect_referenced_fx_rates()
RETURNS TRIGGER AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM cost_records WHERE exchange_rate_id = OLD.id) THEN
        IF NEW.base_currency <> OLD.base_currency OR
           NEW.target_currency <> OLD.target_currency OR
           NEW.rate <> OLD.rate OR
           NEW.effective_date <> OLD.effective_date THEN
            RAISE EXCEPTION 'Cannot modify currency pair, rate, or effective_date for exchange_rate % referenced by historical cost records', OLD.id;
        END IF;

        IF NEW.expires_at IS NOT NULL AND (OLD.expires_at IS NULL OR NEW.expires_at < OLD.expires_at) THEN
            IF EXISTS (SELECT 1 FROM cost_records WHERE exchange_rate_id = OLD.id AND billing_date > NEW.expires_at) THEN
                RAISE EXCEPTION 'Cannot set expires_at earlier than historical billing records referencing exchange_rate %', OLD.id;
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_protect_referenced_fx_rates ON exchange_rates;
CREATE TRIGGER trg_protect_referenced_fx_rates
BEFORE UPDATE ON exchange_rates
FOR EACH ROW
EXECUTE FUNCTION fn_protect_referenced_fx_rates();

-- Trigger 5: Audit Log Actor Membership Validation
CREATE OR REPLACE FUNCTION fn_validate_audit_log_actor()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.user_id IS NOT NULL AND NEW.organization_id IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1 FROM organization_memberships
            WHERE organization_id = NEW.organization_id
              AND user_id = NEW.user_id
        ) THEN
            RAISE EXCEPTION 'User % is not a member of organization %', NEW.user_id, NEW.organization_id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_audit_log_actor ON audit_logs;
CREATE TRIGGER trg_validate_audit_log_actor
BEFORE INSERT ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION fn_validate_audit_log_actor();

-- =============================================================================
-- 6. STORED PROCEDURE: Multi-Scope Budget Health Check
-- =============================================================================

CREATE OR REPLACE PROCEDURE proc_evaluate_budgets(p_org_id UUID)
LANGUAGE plpgsql
AS $$
DECLARE
    v_budget RECORD;
    v_org_currency VARCHAR(3);
    v_utc_today DATE;
    v_current_spend NUMERIC(14,2);
    v_ratio NUMERIC(7,2);
    v_period_start DATE;
    v_period_end DATE;
    v_tier_key VARCHAR(40);
    v_target_severity VARCHAR(20);
    v_threshold_triggered INTEGER;
    v_idempotency_key VARCHAR(150);
BEGIN
    SELECT default_currency INTO v_org_currency
    FROM organizations
    WHERE id = p_org_id AND is_active = TRUE;

    IF v_org_currency IS NULL THEN
        RETURN;
    END IF;

    v_utc_today := (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::DATE;

    FOR v_budget IN 
        SELECT b.id, b.name, b.scope, b.amount, b.team_id, b.project_id, 
               b.period, b.alert_threshold_percent, b.revision
        FROM budgets b
        WHERE b.organization_id = p_org_id 
          AND b.is_active = TRUE 
          AND b.period = 'MONTHLY'
    LOOP
        v_period_start := DATE_TRUNC('month', v_utc_today)::DATE;
        v_period_end := (v_period_start + INTERVAL '1 month')::DATE;

        IF v_budget.scope = 'ORGANIZATION' THEN
            SELECT COALESCE(SUM(cr.converted_cost_amount), 0.00)
            INTO v_current_spend
            FROM cost_records cr
            WHERE cr.organization_id = p_org_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;

        ELSIF v_budget.scope = 'TEAM' THEN
            SELECT COALESCE(SUM(ca.allocated_converted_amount), 0.00)
            INTO v_current_spend
            FROM cost_allocations ca
            JOIN cost_records cr ON ca.cost_record_id = cr.id
            JOIN projects p ON ca.project_id = p.id
            WHERE ca.organization_id = p_org_id
              AND p.team_id = v_budget.team_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;

        ELSIF v_budget.scope = 'PROJECT' THEN
            SELECT COALESCE(SUM(ca.allocated_converted_amount), 0.00)
            INTO v_current_spend
            FROM cost_allocations ca
            JOIN cost_records cr ON ca.cost_record_id = cr.id
            WHERE ca.organization_id = p_org_id
              AND ca.project_id = v_budget.project_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;
        END IF;

        v_target_severity := NULL;
        v_threshold_triggered := NULL;
        v_tier_key := NULL;

        IF v_budget.amount > 0 THEN
            v_ratio := (v_current_spend / v_budget.amount) * 100.0;

            IF v_ratio >= 100.0 THEN
                v_target_severity := 'CRITICAL';
                v_threshold_triggered := 100;
                v_tier_key := 'CRITICAL_100';
            ELSIF v_ratio >= v_budget.alert_threshold_percent THEN
                v_target_severity := 'WARNING';
                v_threshold_triggered := v_budget.alert_threshold_percent;
                v_tier_key := 'WARNING_' || v_budget.alert_threshold_percent;
            END IF;

            IF v_target_severity IS NOT NULL THEN
                v_idempotency_key := 'BUDGET:' || v_budget.id || ':' || v_period_start || ':REV' || v_budget.revision || ':' || v_tier_key;

                INSERT INTO alerts (
                    id, organization_id, scope, budget_id, team_id, project_id, period_start_date,
                    severity, alert_type, threshold_percent_triggered, idempotency_key,
                    title, message, created_at
                ) VALUES (
                    gen_random_uuid(),
                    p_org_id,
                    v_budget.scope,
                    v_budget.id,
                    CASE WHEN v_budget.scope = 'TEAM' THEN v_budget.team_id ELSE NULL END,
                    CASE WHEN v_budget.scope = 'PROJECT' THEN v_budget.project_id ELSE NULL END,
                    v_period_start,
                    v_target_severity,
                    'BUDGET_THRESHOLD',
                    v_threshold_triggered,
                    v_idempotency_key,
                    'Budget Alert: ' || v_budget.name || ' (' || v_target_severity || ')',
                    'Current spend (' || v_current_spend || ' ' || v_org_currency || ') reached ' || ROUND(v_ratio, 1) || '% of limit (' || v_budget.amount || ' ' || v_org_currency || ').',
                    CURRENT_TIMESTAMP
                )
                ON CONFLICT (organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL
                DO NOTHING;
            END IF;
        END IF;
    END LOOP;
END;
$$;

-- =============================================================================
-- 7. APPLICATION & REPORTING VIEWS
-- =============================================================================

-- View 1: Application Monthly Cost Summary (app_user Invoker-Rights)
CREATE OR REPLACE VIEW view_monthly_cost_summary
WITH (security_invoker = true, security_barrier = true) AS
WITH allocated_rows AS (
    SELECT 
        ca.organization_id,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS total_spend,
        COUNT(DISTINCT cr.resource_id) AS active_resources_count
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    GROUP BY 
        ca.organization_id, p.id, p.name, t.name, 
        DATE_TRUNC('month', cr.billing_date)::DATE, cr.converted_currency
),
unallocated_per_record AS (
    SELECT 
        cr.organization_id,
        cr.billing_date,
        cr.resource_id,
        cr.converted_currency,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY 
        cr.id, cr.organization_id, cr.billing_date, cr.resource_id, 
        cr.converted_currency, cr.converted_cost_amount
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_rows AS (
    SELECT 
        organization_id,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        DATE_TRUNC('month', billing_date)::DATE AS billing_month,
        converted_currency AS currency,
        SUM(unallocated_amount) AS total_spend,
        COUNT(DISTINCT resource_id) AS active_resources_count
    FROM unallocated_per_record
    GROUP BY organization_id, DATE_TRUNC('month', billing_date)::DATE, converted_currency
)
SELECT * FROM allocated_rows
UNION ALL
SELECT * FROM unallocated_rows;

-- View 2: Power BI Monthly Cost Summary (Filtered to Primary Demonstration Organization)
CREATE OR REPLACE VIEW view_pbi_monthly_cost_summary
WITH (security_barrier = true) AS
WITH primary_org AS (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
),
allocated_rows AS (
    SELECT 
        ca.organization_id,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS total_spend,
        COUNT(DISTINCT cr.resource_id) AS active_resources_count
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    JOIN primary_org po ON ca.organization_id = po.id
    GROUP BY 
        ca.organization_id, p.id, p.name, t.name, 
        DATE_TRUNC('month', cr.billing_date)::DATE, cr.converted_currency
),
unallocated_per_record AS (
    SELECT 
        cr.organization_id,
        cr.billing_date,
        cr.resource_id,
        cr.converted_currency,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    JOIN primary_org po ON cr.organization_id = po.id
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY 
        cr.id, cr.organization_id, cr.billing_date, cr.resource_id, 
        cr.converted_currency, cr.converted_cost_amount
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_rows AS (
    SELECT 
        organization_id,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        DATE_TRUNC('month', billing_date)::DATE AS billing_month,
        converted_currency AS currency,
        SUM(unallocated_amount) AS total_spend,
        COUNT(DISTINCT resource_id) AS active_resources_count
    FROM unallocated_per_record
    GROUP BY organization_id, DATE_TRUNC('month', billing_date)::DATE, converted_currency
)
SELECT * FROM allocated_rows
UNION ALL
SELECT * FROM unallocated_rows;

-- View 3: Power BI Daily Cost Details (Filtered to Primary Demonstration Organization)
CREATE OR REPLACE VIEW view_pbi_daily_cost_details
WITH (security_barrier = true) AS
WITH primary_org AS (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
),
allocated_daily AS (
    SELECT
        cr.organization_id,
        cr.billing_date,
        ca_acc.provider,
        cr.service_name,
        cr.region,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        ca.allocation_method,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS spend_amount,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb) AS has_tags
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN cloud_accounts ca_acc ON cr.cloud_account_id = ca_acc.id
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    JOIN primary_org po ON cr.organization_id = po.id
    GROUP BY
        cr.organization_id, cr.billing_date, ca_acc.provider, cr.service_name, cr.region,
        p.id, p.name, t.name, ca.allocation_method, cr.converted_currency,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb)
),
unallocated_per_record AS (
    SELECT
        cr.organization_id,
        cr.billing_date,
        ca_acc.provider,
        cr.service_name,
        cr.region,
        cr.converted_currency AS currency,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb) AS has_tags,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    JOIN cloud_accounts ca_acc ON cr.cloud_account_id = ca_acc.id
    JOIN primary_org po ON cr.organization_id = po.id
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY
        cr.id, cr.organization_id, cr.billing_date, ca_acc.provider, cr.service_name,
        cr.region, cr.converted_currency, cr.converted_cost_amount,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb)
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_daily AS (
    SELECT
        organization_id,
        billing_date,
        provider,
        service_name,
        region,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        'UNALLOCATED'::VARCHAR(30) AS allocation_method,
        currency,
        SUM(unallocated_amount) AS spend_amount,
        has_tags
    FROM unallocated_per_record
    GROUP BY
        organization_id, billing_date, provider, service_name, region, currency, has_tags
)
SELECT * FROM allocated_daily
UNION ALL
SELECT * FROM unallocated_daily;

-- View 4: Power BI Budget Status (Filtered to Primary Demonstration Organization)
CREATE OR REPLACE VIEW view_pbi_budget_status
WITH (security_barrier = true) AS
SELECT
    b.id AS budget_id,
    b.organization_id,
    b.scope,
    b.team_id,
    b.project_id,
    b.name AS budget_name,
    b.amount,
    o.default_currency AS currency,
    b.period,
    b.alert_threshold_percent
FROM budgets b
JOIN organizations o ON b.organization_id = o.id
WHERE b.is_active = TRUE
  AND b.organization_id = (
      SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
  );

-- View 5: Power BI Organizational Dimensions (Filtered to Primary Demonstration Organization)
CREATE OR REPLACE VIEW view_pbi_org_dimensions
WITH (security_barrier = true) AS
SELECT
    o.id AS organization_id,
    o.name AS organization_name,
    o.default_currency,
    t.id AS team_id,
    t.name AS team_name,
    p.id AS project_id,
    p.name AS project_name,
    p.is_archived
FROM organizations o
LEFT JOIN teams t ON t.organization_id = o.id
LEFT JOIN projects p ON p.team_id = t.id
WHERE o.id = (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
);

-- =============================================================================
-- 8. ROLE PERMISSIONS, REVOCATIONS & VIEW OWNERSHIP TRANSFER
-- =============================================================================

-- Grants to app_user (Application Runtime)
GRANT CONNECT ON DATABASE finops_db TO app_user;
GRANT USAGE ON SCHEMA public TO app_user;
REVOKE CREATE ON SCHEMA public FROM app_user;

GRANT SELECT, INSERT, UPDATE, DELETE ON 
    organizations, organization_memberships, users, refresh_tokens, password_reset_tokens,
    teams, projects, cloud_accounts, allocation_rules, allocation_rule_targets,
    exchange_rates, ingestion_batches, ingestion_row_errors, cost_records,
    cost_allocations, budgets, alerts, cost_recommendations 
TO app_user;

-- Audit logs: append-only for app_user
GRANT SELECT, INSERT ON audit_logs TO app_user;
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM app_user;

-- Sequences & Routines for app_user
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO app_user;

-- Grants to pbi_view_owner (Power BI View Owner - Non-Login)
GRANT USAGE ON SCHEMA public TO pbi_view_owner;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM pbi_view_owner;
GRANT SELECT ON organizations, teams, projects, cloud_accounts, 
                cost_records, cost_allocations, budgets TO pbi_view_owner;

-- Grants to pbi_reader (Power BI Reporting Login)
REVOKE ALL ON DATABASE finops_db FROM pbi_reader;
GRANT CONNECT ON DATABASE finops_db TO pbi_reader;
GRANT USAGE ON SCHEMA public TO pbi_reader;
REVOKE CREATE ON SCHEMA public FROM pbi_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON view_monthly_cost_summary FROM PUBLIC, pbi_reader;

-- Revoke default PUBLIC privileges across database and schema objects
REVOKE ALL ON DATABASE finops_db FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

-- Default privileges for finops_admin
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT EXECUTE ON ROUTINES TO app_user;

-- Grant SELECT on application view to app_user
GRANT SELECT ON view_monthly_cost_summary TO app_user;

-- Temporary handoff to transfer view ownership to pbi_view_owner (§14.2)
GRANT pbi_view_owner TO finops_admin;

-- Default privileges for pbi_view_owner (executed while finops_admin holds pbi_view_owner membership)
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader;

GRANT CREATE ON SCHEMA public TO pbi_view_owner;
ALTER VIEW view_pbi_monthly_cost_summary OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_daily_cost_details OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_budget_status OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_org_dimensions OWNER TO pbi_view_owner;
REVOKE CREATE ON SCHEMA public FROM pbi_view_owner;
REVOKE pbi_view_owner FROM finops_admin;

-- Grant SELECT strictly and exclusively on the four Power BI reporting views to pbi_reader and finops_admin
GRANT SELECT ON view_pbi_monthly_cost_summary, view_pbi_daily_cost_details, 
                view_pbi_budget_status, view_pbi_org_dimensions TO pbi_reader, finops_admin;
