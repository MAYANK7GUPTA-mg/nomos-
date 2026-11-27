"""Generic repository and service interfaces for domain modules."""

import inspect
import uuid
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError

ModelType = TypeVar("ModelType")


class BaseRepository(Generic[ModelType]):
    """Base repository class providing AsyncSession injection and tenant isolation helpers."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def scope_query(self, stmt: Select, model: Any, organization_id: uuid.UUID) -> Select:
        """Enforce tenant scoping on an arbitrary SQLAlchemy Select query.

        Guarantees that database queries are parameterized and filtered strictly by
        organization_id matching System Design §18.1.
        """
        if not hasattr(model, "organization_id"):
            raise ValueError(
                f"Model {getattr(model, '__name__', str(model))} does not contain an organization_id column."
            )
        return stmt.where(model.organization_id == organization_id)

    async def get_by_id_scoped(
        self, model: type[ModelType], entity_id: Any, organization_id: uuid.UUID
    ) -> ModelType | None:
        """Fetch an entity by primary key ensuring strict tenant ownership.

        Guarantees that requesting an ID belonging to another tenant returns None,
        preventing Insecure Direct Object Reference (IDOR) vulnerabilities (§18.1).
        """
        if not hasattr(model, "organization_id"):
            raise ValueError(
                f"Model {getattr(model, '__name__', str(model))} does not contain an organization_id column."
            )
        stmt = select(model).where(
            model.id == entity_id,
            model.organization_id == organization_id,
        )
        result = await self.session.execute(stmt)
        scalar_res = result.scalars()
        if inspect.isawaitable(scalar_res):
            scalar_res = await scalar_res
        first_res = scalar_res.first()
        if inspect.isawaitable(first_res):
            first_res = await first_res
        return first_res

    def verify_tenant_ownership(
        self, resource_org_id: uuid.UUID, caller_org_id: uuid.UUID
    ) -> None:
        """Validate that a resource belongs to the caller's tenant, rejecting cross-tenant operations."""
        if resource_org_id != caller_org_id:
            raise ForbiddenError("Cross-tenant resource access is strictly prohibited.")


class BaseService:
    """Base domain service class orchestrating business logic and transactions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
