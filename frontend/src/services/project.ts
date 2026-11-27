/**
 * Frontend API client for Teams and Projects.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #12–16).
 */

import { api } from "./api";
import type { Project, Team } from "../types/project";

export const projectService = {
  /**
   * List departmental teams in active organization.
   */
  async listTeams(): Promise<Team[]> {
    const response = await api.get<Team[]>("/teams");
    return response.data;
  },

  /**
   * List projects in active organization, optionally filtered by team.
   */
  async listProjects(teamId?: string): Promise<Project[]> {
    const params = new URLSearchParams();
    if (teamId) params.append("team_id", teamId);
    const response = await api.get<Project[]>(`/projects?${params.toString()}`);
    return response.data;
  },

  /**
   * Create a new project inside the active workspace.
   */
  async createProject(payload: {
    name: string;
    description?: string;
    team_id?: string;
  }): Promise<Project> {
    const response = await api.post<Project>("/projects", payload);
    return response.data;
  },

  /**
   * Update an existing project inside the active workspace.
   */
  async updateProject(
    projectId: string,
    payload: {
      name?: string;
      description?: string | null;
      team_id?: string;
    }
  ): Promise<Project> {
    const response = await api.patch<Project>(`/projects/${projectId}`, payload);
    return response.data;
  },
};
