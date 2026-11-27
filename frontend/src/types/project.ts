/**
 * TypeScript types for Teams and Projects.
 * Authoritative specification: docs/system-design.md v2.0.0 (§12.1, §16 #12–16).
 */

export interface Team {
  id: string;
  organization_id: string;
  name: string;
  cost_center_code?: string | null;
}

export interface Project {
  id: string;
  organization_id: string;
  team_id: string;
  name: string;
  description?: string | null;
  is_archived: boolean;
}
