-- Migration 001: Multi-tenant Individual + Organization Workspaces & Invitations
-- Preserves existing organizations, users, memberships, and seed data.

BEGIN;

-- 1. Extend organizations table to represent both INDIVIDUAL and ORGANIZATION workspaces
ALTER TABLE organizations
    ADD COLUMN IF NOT EXISTS workspace_type VARCHAR(20) NOT NULL DEFAULT 'ORGANIZATION',
    ADD COLUMN IF NOT EXISTS owner_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS description VARCHAR(500);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'organizations_workspace_type_check'
    ) THEN
        ALTER TABLE organizations
            ADD CONSTRAINT organizations_workspace_type_check
            CHECK (workspace_type IN ('INDIVIDUAL', 'ORGANIZATION'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_organizations_workspace_type ON organizations (workspace_type);
CREATE INDEX IF NOT EXISTS ix_organizations_owner_user_id ON organizations (owner_user_id);

-- Enforce at most one active INDIVIDUAL workspace per owner user
CREATE UNIQUE INDEX IF NOT EXISTS uq_organizations_single_personal_per_owner
    ON organizations (owner_user_id)
    WHERE workspace_type = 'INDIVIDUAL' AND owner_user_id IS NOT NULL;

-- 2. Extend organization_memberships roles to support OWNER, ADMIN, SYSTEM_ADMIN, FINOPS_MANAGER, VIEWER
ALTER TABLE organization_memberships
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE organization_memberships
    DROP CONSTRAINT IF EXISTS organization_memberships_role_check;

ALTER TABLE organization_memberships
    ADD CONSTRAINT organization_memberships_role_check
    CHECK (role IN ('OWNER', 'ADMIN', 'SYSTEM_ADMIN', 'FINOPS_MANAGER', 'VIEWER'));

-- 3. Create invitations table for organization member onboarding (3NF)
CREATE TABLE IF NOT EXISTS invitations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    invited_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    email VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL CHECK (role IN ('ADMIN', 'FINOPS_MANAGER', 'VIEWER')),
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'ACCEPTED', 'REVOKED', 'EXPIRED')),
    expires_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ,
    accepted_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_invitations_org_email ON invitations (organization_id, lower(email));
CREATE INDEX IF NOT EXISTS ix_invitations_email_status ON invitations (lower(email), status);
CREATE INDEX IF NOT EXISTS ix_invitations_token_hash ON invitations (token_hash);

-- Grant runtime role permissions
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finops_admin') THEN
        ALTER TABLE invitations OWNER TO finops_admin;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON invitations TO app_user;
    END IF;
END $$;

COMMIT;
