"""Organization and team endpoints demonstrating RBAC and tenant authorization (§16 #10–12)."""

import uuid
from pydantic import BaseModel, ConfigDict, Field
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    AuthenticatedUser,
    get_current_user,
    require_finops_or_admin,
    require_system_admin,
    require_viewer_or_above,
    require_workspace_admin,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.models import Organization, Team
from app.modules.auth.schemas import OrganizationResponse
from app.modules.base import BaseRepository
from app.modules.costs.models import Project

router = APIRouter(tags=["organization"])


class UpdateOrganizationRequest(BaseModel):
    """Payload for updating tenant workspace/organization settings."""

    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)


class CreateProjectRequest(BaseModel):
    """Payload for creating a project inside the active workspace."""

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    team_id: uuid.UUID | None = None


class UpdateProjectRequest(BaseModel):
    """Payload for editing a project inside the active workspace."""

    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    team_id: uuid.UUID | None = None


class TeamResponse(BaseModel):
    """Public team cost center representation."""

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    cost_center_code: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ProjectResponse(BaseModel):
    """Public project representation (§16 #14)."""

    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID
    name: str
    description: str | None = None
    is_archived: bool

    model_config = ConfigDict(from_attributes=True)


@router.get(
    "/organization",
    response_model=OrganizationResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch caller's active organization profile (§16 #10)",
    responses={
        200: {"description": "Active tenant organization details", "model": OrganizationResponse},
        401: {"description": "Missing, invalid, or expired credentials"},
    },
)
async def get_organization(
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
) -> OrganizationResponse:
    """Return active tenant organization details strictly scoped to caller's verified session."""
    return OrganizationResponse.model_validate(current_user.organization)


@router.patch(
    "/organization",
    response_model=OrganizationResponse,
    status_code=status.HTTP_200_OK,
    summary="Update workspace/organization profile settings (§16 #11)",
    responses={
        200: {"description": "Updated organization details", "model": OrganizationResponse},
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden — OWNER, ADMIN, or SYSTEM_ADMIN role required"},
    },
)
async def update_organization(
    payload: UpdateOrganizationRequest,
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """Update active workspace settings. Restricted to OWNER, ADMIN, or SYSTEM_ADMIN."""
    org = current_user.organization
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.description is not None:
        org.description = payload.description.strip() or None
    if payload.default_currency is not None:
        org.default_currency = payload.default_currency.strip().upper()
    await db.flush()
    return OrganizationResponse.model_validate(org)


@router.get(
    "/teams",
    response_model=list[TeamResponse],
    status_code=status.HTTP_200_OK,
    summary="List teams belonging to caller's active organization (§16 #12)",
    responses={
        200: {"description": "List of scoped teams", "model": list[TeamResponse]},
        401: {"description": "Unauthorized"},
    },
)
async def list_teams(
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[TeamResponse]:
    """Retrieve departmental teams strictly filtered by caller's organization_id."""
    repo = BaseRepository[Team](db)
    stmt = repo.scope_query(select(Team), Team, current_user.organization_id)
    result = await db.execute(stmt)
    teams = result.scalars().all()
    return [TeamResponse.model_validate(t) for t in teams]


@router.get(
    "/teams/{team_id}",
    response_model=TeamResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch team by ID with strict tenant scoping (IDOR prevention)",
    responses={
        200: {"description": "Team details", "model": TeamResponse},
        401: {"description": "Unauthorized"},
        404: {"description": "Team not found or belongs to another tenant"},
    },
)
async def get_team(
    team_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> TeamResponse:
    """Retrieve team by ID ensuring strict tenant ownership to prevent IDOR attacks."""
    repo = BaseRepository[Team](db)
    team = await repo.get_by_id_scoped(Team, team_id, current_user.organization_id)
    if team is None:
        raise NotFoundError("Team not found.")
    return TeamResponse.model_validate(team)


@router.get(
    "/projects",
    response_model=list[ProjectResponse],
    status_code=status.HTTP_200_OK,
    summary="List projects belonging to caller's active organization (§16 #14)",
)
async def list_projects(
    team_id: uuid.UUID | None = None,
    include_archived: bool = False,
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectResponse]:
    """Retrieve projects strictly filtered by caller's organization_id."""
    repo = BaseRepository[Project](db)
    query = select(Project).where(Project.organization_id == current_user.organization_id)
    if team_id is not None:
        query = query.where(Project.team_id == team_id)
    if not include_archived:
        query = query.where(Project.is_archived.is_(False))
    query = query.order_by(Project.name.asc())

    result = await db.execute(query)
    projects = result.scalars().all()
    return [ProjectResponse.model_validate(p) for p in projects]


@router.post(
    "/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a project in caller's active workspace",
)
async def create_project(
    payload: CreateProjectRequest,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Create a workspace-scoped project, auto-creating a default team if none exists."""
    team_id = payload.team_id
    if team_id is not None:
        repo = BaseRepository[Team](db)
        team = await repo.get_by_id_scoped(Team, team_id, current_user.organization_id)
        if team is None:
            raise NotFoundError("Team not found in active workspace.")
    else:
        stmt = (
            select(Team)
            .where(Team.organization_id == current_user.organization_id)
            .order_by(Team.created_at.asc())
        )
        res = await db.execute(stmt)
        team = res.scalars().first()
        if team is None:
            team = Team(
                organization_id=current_user.organization_id,
                name="General",
                cost_center_code="GENERAL",
            )
            db.add(team)
            await db.flush()
        team_id = team.id

    project = Project(
        organization_id=current_user.organization_id,
        team_id=team_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        is_archived=False,
    )
    db.add(project)
    await db.flush()
    return ProjectResponse.model_validate(project)


@router.patch(
    "/projects/{project_id}",
    response_model=ProjectResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a project in caller's active workspace",
)
async def update_project(
    project_id: uuid.UUID,
    payload: UpdateProjectRequest,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Rename or update description/team for a workspace-scoped project."""
    repo = BaseRepository[Project](db)
    project = await repo.get_by_id_scoped(Project, project_id, current_user.organization_id)
    if project is None:
        raise NotFoundError("Project not found.")

    if payload.name is not None:
        cleaned_name = payload.name.strip()
        dup_stmt = select(Project).where(
            Project.organization_id == current_user.organization_id,
            Project.name == cleaned_name,
            Project.id != project_id,
        )
        if (await db.execute(dup_stmt)).scalars().first() is not None:
            raise ConflictError(f"A project named '{cleaned_name}' already exists.")
        project.name = cleaned_name

    if payload.description is not None:
        project.description = payload.description.strip() or None

    if payload.team_id is not None:
        team_repo = BaseRepository[Team](db)
        team = await team_repo.get_by_id_scoped(Team, payload.team_id, current_user.organization_id)
        if team is None:
            raise NotFoundError("Team not found in active workspace.")
        project.team_id = payload.team_id

    await db.flush()
    return ProjectResponse.model_validate(project)


@router.get(
    "/projects/{project_id}",
    response_model=ProjectResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch project by ID with strict tenant scoping (IDOR prevention)",
)
async def get_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Retrieve project by ID ensuring strict tenant ownership."""
    repo = BaseRepository[Project](db)
    project = await repo.get_by_id_scoped(Project, project_id, current_user.organization_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return ProjectResponse.model_validate(project)
