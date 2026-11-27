"""Business service implementing cost allocation algorithms and rule evaluations.

Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §10.2, §14.4, §14.5, §16 #24–28).
Features:
- Sign-aware largest-remainder TRUNC(..., 4) rounding reconciliation
- Direct tag-based allocation (FR-2.1)
- Priority-ordered automated rule evaluation (FR-2.2, FR-2.3)
- Manual cost record splits (FR-2.4)
- Multi-tenant validation & deadlock-free transaction execution
- Immutable audit logging
"""

import fnmatch
import uuid
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.allocations.repository import AllocationRepository
from app.modules.allocations.schemas import (
    AllocationRuleCreate,
    AllocationRuleResponse,
    AllocationRuleTargetCreate,
    AllocationRuleTargetResponse,
    AllocationRuleUpdate,
    ApplyAllocationsResponse,
    CostAllocationResponse,
    ManualSplitItem,
)
from app.modules.auth.models import AuditLog
from app.modules.costs.models import (
    AllocationRule,
    AllocationRuleTarget,
    CloudAccount,
    CostAllocation,
    CostRecord,
    Project,
)


def compute_largest_remainder_splits(
    converted_cost_amount: Decimal,
    targets: list[tuple[uuid.UUID, Decimal]],
) -> list[tuple[uuid.UUID, Decimal, Decimal]]:
    """Compute sign-aware largest-remainder TRUNC(..., 4) allocation splits.

    Specification: docs/system-design.md §14.5
    1. Base amount: TRUNC((converted_cost_amount * pct) / 100.0, 4)
    2. Expected aggregate: ROUND((converted_cost_amount * SUM(pct)) / 100.0, 4)
    3. Remainder: expected_aggregate - SUM(base_amount)
    4. Distribute +/- 0.0001 step penny across targets ranked by:
       - Fractional remainder magnitude DESC
       - Percentage DESC
       - Project ID tie-breaker ASC

    Returns: list of (project_id, allocation_percentage, allocated_converted_amount)
    """
    if not targets:
        return []

    sum_pct = sum(t[1] for t in targets)
    if sum_pct > Decimal("100.00"):
        raise ValidationError(f"Total allocation percentage ({sum_pct}%) cannot exceed 100.00%")

    # Expected aggregate proportional amount per Trigger 2
    expected_sum = (converted_cost_amount * sum_pct / Decimal("100.0")).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    items = []
    sum_base = Decimal("0.0000")
    for proj_id, pct in targets:
        exact = (converted_cost_amount * pct) / Decimal("100.0")
        # In Python Decimal, ROUND_DOWN truncates towards zero for both positive and negative
        base = exact.quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
        frac = abs(exact - base)
        sum_base += base
        items.append({
            "proj_id": proj_id,
            "pct": pct,
            "base": base,
            "frac": frac,
        })

    remainder = expected_sum - sum_base
    steps = int((abs(remainder) * Decimal("10000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    step_sign = Decimal("1") if remainder > 0 else Decimal("-1") if remainder < 0 else Decimal("0")
    step_delta = step_sign * Decimal("0.0001")

    # Sort indices by: frac DESC, pct DESC, proj_id ASC
    sorted_indices = sorted(
        range(len(items)),
        key=lambda i: (-items[i]["frac"], -items[i]["pct"], items[i]["proj_id"]),
    )

    result: list[tuple[uuid.UUID, Decimal, Decimal]] = [None] * len(items)  # type: ignore
    for rank, idx in enumerate(sorted_indices):
        item = items[idx]
        allocated = item["base"] + (step_delta if rank < steps else Decimal("0.0000"))
        result[idx] = (item["proj_id"], item["pct"], allocated)

    # Double check aggregate invariant before returning
    actual_sum = sum(r[2] for r in result)
    if actual_sum != expected_sum:
        raise ValidationError(
            f"Largest remainder calculation failed to reconcile: {actual_sum} != {expected_sum}"
        )

    return result


def pattern_matches(pattern: str | None, text: str | None) -> bool:
    """Case-insensitive pattern matching supporting SQL LIKE wildcard '%' and '_'."""
    if not pattern:
        return True
    if not text:
        return False
    fn_pat = pattern.replace("%", "*").replace("_", "?")
    return fnmatch.fnmatchcase(text.lower(), fn_pat.lower())


class AllocationService:
    """High-level orchestration for cost allocations and priority rule lifecycle."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = AllocationRepository(session)

    async def _log_audit(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID | None,
        action: str,
        resource_id: str | None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Write an append-only audit event."""
        log = AuditLog(
            organization_id=org_id,
            user_id=user_id,
            action=action,
            resource_type="ALLOCATION",
            resource_id=resource_id,
            details_json=details,
            ip_address=ip_address,
        )
        self.session.add(log)

    async def _validate_projects_exist(
        self, org_id: uuid.UUID, project_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, Project]:
        """Verify all project IDs belong to caller's organization."""
        query = select(Project).where(
            Project.organization_id == org_id,
            Project.id.in_(project_ids),
        )
        result = await self.session.execute(query)
        projects = {p.id: p for p in result.scalars().all()}
        for pid in project_ids:
            if pid not in projects:
                raise ValidationError(f"Target project {pid} does not exist in caller's organization")
        return projects

    async def _validate_cloud_account(
        self, org_id: uuid.UUID, cloud_account_id: uuid.UUID | None
    ) -> None:
        """Verify cloud account belongs to caller's organization."""
        if cloud_account_id is not None:
            query = select(CloudAccount).where(
                CloudAccount.organization_id == org_id,
                CloudAccount.id == cloud_account_id,
            )
            acc = (await self.session.execute(query)).scalar_one_or_none()
            if acc is None:
                raise ValidationError(
                    f"Cloud account {cloud_account_id} does not exist in caller's organization"
                )

    def _validate_targets_consistency(
        self, rule_type: str, targets: list[AllocationRuleTargetCreate]
    ) -> None:
        """Enforce DIRECT and SHARED_SPLIT invariants before DB persistence."""
        if not targets:
            raise ValidationError("Allocation rule requires at least one target project split")

        total_pct = sum(t.allocation_percentage for t in targets)
        if total_pct > Decimal("100.00"):
            raise ValidationError(f"Target percentages sum to {total_pct}%, which exceeds 100.00%")

        # Ensure no duplicate projects within target list
        project_ids = [t.project_id for t in targets]
        if len(project_ids) != len(set(project_ids)):
            raise ValidationError("Duplicate target projects specified in allocation rule")

        if rule_type == "DIRECT":
            if len(targets) != 1 or targets[0].allocation_percentage != Decimal("100.00"):
                raise ValidationError(
                    "DIRECT allocation rule requires exactly one target totaling 100.00%"
                )

    async def list_rules(
        self, organization_id: uuid.UUID, is_active: bool | None = None
    ) -> list[AllocationRuleResponse]:
        """List priority allocation rules."""
        rules = await self.repository.list_rules(organization_id, is_active)
        result = []
        for r in rules:
            targets_resp = [
                AllocationRuleTargetResponse(
                    id=t.id,
                    project_id=t.project_id,
                    project_name=t.project.name if t.project else None,
                    allocation_percentage=t.allocation_percentage,
                )
                for t in r.targets
            ]
            result.append(
                AllocationRuleResponse(
                    id=r.id,
                    organization_id=r.organization_id,
                    priority=r.priority,
                    rule_name=r.rule_name,
                    rule_type=r.rule_type,
                    match_provider=r.match_provider,
                    match_cloud_account_id=r.match_cloud_account_id,
                    match_tag_key=r.match_tag_key,
                    match_tag_value=r.match_tag_value,
                    match_service_pattern=r.match_service_pattern,
                    match_resource_pattern=r.match_resource_pattern,
                    is_active=r.is_active,
                    created_at=r.created_at,
                    targets=targets_resp,
                )
            )
        return result

    async def get_rule(
        self, organization_id: uuid.UUID, rule_id: uuid.UUID
    ) -> AllocationRuleResponse:
        """Fetch single rule details."""
        rule = await self.repository.get_rule_by_id(organization_id, rule_id)
        if not rule:
            raise NotFoundError("Allocation rule not found.")

        targets_resp = [
            AllocationRuleTargetResponse(
                id=t.id,
                project_id=t.project_id,
                project_name=t.project.name if t.project else None,
                allocation_percentage=t.allocation_percentage,
            )
            for t in rule.targets
        ]
        return AllocationRuleResponse(
            id=rule.id,
            organization_id=rule.organization_id,
            priority=rule.priority,
            rule_name=rule.rule_name,
            rule_type=rule.rule_type,
            match_provider=rule.match_provider,
            match_cloud_account_id=rule.match_cloud_account_id,
            match_tag_key=rule.match_tag_key,
            match_tag_value=rule.match_tag_value,
            match_service_pattern=rule.match_service_pattern,
            match_resource_pattern=rule.match_resource_pattern,
            is_active=rule.is_active,
            created_at=rule.created_at,
            targets=targets_resp,
        )

    async def create_rule(
        self,
        organization_id: uuid.UUID,
        payload: AllocationRuleCreate,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> AllocationRuleResponse:
        """Create new priority rule and validate target targets atomically."""
        self._validate_targets_consistency(payload.rule_type, payload.targets)
        await self._validate_cloud_account(organization_id, payload.match_cloud_account_id)
        await self._validate_projects_exist(
            organization_id, [t.project_id for t in payload.targets]
        )

        # Check unique rule_name per org
        existing = await self.session.execute(
            select(AllocationRule).where(
                AllocationRule.organization_id == organization_id,
                AllocationRule.rule_name == payload.rule_name.strip(),
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise ConflictError(f"An allocation rule named '{payload.rule_name}' already exists")

        rule_data = payload.model_dump(exclude={"targets"})
        rule_data["rule_name"] = payload.rule_name.strip()
        targets_data = [t.model_dump() for t in payload.targets]

        rule = await self.repository.create_rule_with_targets(
            organization_id, rule_data, targets_data
        )

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="ALLOCATION_RULE_CREATE",
            resource_id=str(rule.id),
            details={"rule_name": rule.rule_name, "rule_type": rule.rule_type, "priority": rule.priority},
            ip_address=ip_address,
        )

        return await self.get_rule(organization_id, rule.id)

    async def update_rule(
        self,
        organization_id: uuid.UUID,
        rule_id: uuid.UUID,
        payload: AllocationRuleUpdate,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> AllocationRuleResponse:
        """Update existing allocation rule."""
        rule = await self.repository.get_rule_by_id(organization_id, rule_id)
        if not rule:
            raise NotFoundError("Allocation rule not found.")

        target_type = payload.rule_type or rule.rule_type
        if payload.targets is not None:
            self._validate_targets_consistency(target_type, payload.targets)
            await self._validate_projects_exist(
                organization_id, [t.project_id for t in payload.targets]
            )

        if payload.match_cloud_account_id is not None:
            await self._validate_cloud_account(organization_id, payload.match_cloud_account_id)

        if payload.rule_name and payload.rule_name.strip() != rule.rule_name:
            # Check unique rule_name per org
            existing = await self.session.execute(
                select(AllocationRule).where(
                    AllocationRule.organization_id == organization_id,
                    AllocationRule.rule_name == payload.rule_name.strip(),
                    AllocationRule.id != rule_id,
                )
            )
            if existing.scalar_one_or_none() is not None:
                raise ConflictError(f"An allocation rule named '{payload.rule_name}' already exists")

        update_data = payload.model_dump(exclude={"targets"}, exclude_unset=True)
        if "rule_name" in update_data and update_data["rule_name"]:
            update_data["rule_name"] = update_data["rule_name"].strip()

        targets_data = (
            [t.model_dump() for t in payload.targets] if payload.targets is not None else None
        )

        rule = await self.repository.update_rule_with_targets(
            organization_id, rule, update_data, targets_data
        )

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="ALLOCATION_RULE_UPDATE",
            resource_id=str(rule.id),
            details={"rule_name": rule.rule_name, "is_active": rule.is_active},
            ip_address=ip_address,
        )

        return await self.get_rule(organization_id, rule.id)

    async def delete_rule(
        self,
        organization_id: uuid.UUID,
        rule_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Delete allocation rule."""
        rule = await self.repository.get_rule_by_id(organization_id, rule_id)
        if not rule:
            raise NotFoundError("Allocation rule not found.")

        rule_name = rule.rule_name
        await self.repository.delete_rule(organization_id, rule)

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="ALLOCATION_RULE_DELETE",
            resource_id=str(rule_id),
            details={"rule_name": rule_name},
            ip_address=ip_address,
        )

    async def apply_automated_allocations(
        self,
        organization_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> ApplyAllocationsResponse:
        """Execute automated allocation engine across eligible billing records.

        Priority order:
        1. Direct Tag Matching (FR-2.1): Resource tags (Project, CostCenter) matching registered projects.
        2. Configurable Priority Rules (FR-2.2, FR-2.3): Evaluated in ascending priority order.
        """
        # Fetch all active projects in caller's organization
        proj_query = select(Project).where(
            Project.organization_id == organization_id,
            Project.is_archived.is_(False),
        )
        projects = list((await self.session.execute(proj_query)).scalars().all())
        # Index by exact name (lowercased) and id
        proj_name_map = {p.name.strip().lower(): p for p in projects}
        proj_id_map = {str(p.id): p for p in projects}

        # Fetch active allocation rules with targets
        active_rules = await self.repository.list_rules(organization_id, is_active=True)

        # Pre-fetch cloud accounts mapping (to know provider)
        acc_query = select(CloudAccount).where(CloudAccount.organization_id == organization_id)
        cloud_accounts = {a.id: a for a in (await self.session.execute(acc_query)).scalars().all()}

        # Lock unallocated cost records in strictly ascending ID order
        unallocated_records = await self.repository.lock_unallocated_cost_records(
            organization_id, start_date=start_date, end_date=end_date
        )

        total_processed = len(unallocated_records)
        allocated_count = 0
        tag_matched_count = 0
        rule_matched_count = 0
        allocations_to_insert: list[CostAllocation] = []

        for record in unallocated_records:
            matched = False
            tags = record.tags_json or {}

            # -------------------------------------------------------------
            # Stage 1: Direct Tag Matching (FR-2.1)
            # -------------------------------------------------------------
            target_proj: Project | None = None
            for tag_key in ("Project", "project", "CostCenter", "cost_center", "costCenter"):
                if tag_key in tags and tags[tag_key]:
                    val = str(tags[tag_key]).strip().lower()
                    if val in proj_name_map:
                        target_proj = proj_name_map[val]
                        break
                    if val in proj_id_map:
                        target_proj = proj_id_map[val]
                        break

            if target_proj is not None:
                # Direct 100% allocation
                allocations_to_insert.append(
                    CostAllocation(
                        organization_id=organization_id,
                        cost_record_id=record.id,
                        project_id=target_proj.id,
                        allocation_rule_id=None,
                        allocation_percentage=Decimal("100.00"),
                        allocated_converted_amount=record.converted_cost_amount,
                        allocation_method="TAG_DIRECT",
                    )
                )
                allocated_count += 1
                tag_matched_count += 1
                matched = True

            # -------------------------------------------------------------
            # Stage 2: Priority Rules Evaluation (FR-2.2 & FR-2.3)
            # -------------------------------------------------------------
            if not matched:
                account = cloud_accounts.get(record.cloud_account_id)
                provider = account.provider if account else None

                for rule in active_rules:
                    # 1. Match provider
                    if rule.match_provider and rule.match_provider != "ALL":
                        if not provider or rule.match_provider.upper() != provider.upper():
                            continue

                    # 2. Match cloud account
                    if rule.match_cloud_account_id and rule.match_cloud_account_id != record.cloud_account_id:
                        continue

                    # 3. Match tag key & value
                    if rule.match_tag_key:
                        found_key = False
                        tag_val = None
                        for k, v in tags.items():
                            if k.lower() == rule.match_tag_key.lower():
                                found_key = True
                                tag_val = v
                                break
                        if not found_key:
                            continue
                        if rule.match_tag_value and str(tag_val).lower() != rule.match_tag_value.lower():
                            continue

                    # 4. Match service pattern
                    if rule.match_service_pattern and not pattern_matches(
                        rule.match_service_pattern, record.service_name
                    ):
                        continue

                    # 5. Match resource pattern
                    if rule.match_resource_pattern and not (
                        pattern_matches(rule.match_resource_pattern, record.resource_id)
                        or pattern_matches(rule.match_resource_pattern, record.resource_name)
                    ):
                        continue

                    # If all specified criteria match, execute rule targets split
                    target_tuples = [(t.project_id, t.allocation_percentage) for t in rule.targets]
                    splits = compute_largest_remainder_splits(record.converted_cost_amount, target_tuples)
                    alloc_method = (
                        "RULE_DIRECT" if rule.rule_type == "DIRECT" else "RULE_SHARED_SPLIT"
                    )

                    for proj_id, pct, amt in splits:
                        allocations_to_insert.append(
                            CostAllocation(
                                organization_id=organization_id,
                                cost_record_id=record.id,
                                project_id=proj_id,
                                allocation_rule_id=rule.id,
                                allocation_percentage=pct,
                                allocated_converted_amount=amt,
                                allocation_method=alloc_method,
                            )
                        )

                    allocated_count += 1
                    rule_matched_count += 1
                    matched = True
                    break

        if allocations_to_insert:
            await self.repository.insert_allocations(allocations_to_insert)

        remaining = total_processed - allocated_count

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="ALLOCATION_EXECUTE",
            resource_id=None,
            details={
                "total_processed": total_processed,
                "allocated_count": allocated_count,
                "remaining_unallocated": remaining,
                "direct_tag_matched_count": tag_matched_count,
                "rule_matched_count": rule_matched_count,
            },
            ip_address=ip_address,
        )

        return ApplyAllocationsResponse(
            status="COMPLETED",
            allocated_count=allocated_count,
            remaining_unallocated=remaining,
            total_processed=total_processed,
            direct_tag_matched_count=tag_matched_count,
            rule_matched_count=rule_matched_count,
        )

    async def manual_cost_split(
        self,
        organization_id: uuid.UUID,
        cost_record_id: int,
        splits_input: list[ManualSplitItem],
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> list[CostAllocationResponse]:
        """Manually split a billing line item across specified projects (§16 #28)."""
        # Validate target projects
        project_ids = [s.project_id for s in splits_input]
        projects_map = await self._validate_projects_exist(organization_id, project_ids)

        # Lock parent record
        record = await self.repository.lock_cost_record_for_update(organization_id, cost_record_id)
        if not record:
            raise NotFoundError(f"Cost record {cost_record_id} not found in caller's organization")

        # Compute TRUNC largest remainder splits
        target_tuples = [(s.project_id, s.allocation_percentage) for s in splits_input]
        computed_splits = compute_largest_remainder_splits(record.converted_cost_amount, target_tuples)

        # Clear existing allocations
        await self.repository.clear_cost_record_allocations(organization_id, cost_record_id)

        # Insert new manual allocations
        new_allocations: list[CostAllocation] = []
        for proj_id, pct, amt in computed_splits:
            alloc = CostAllocation(
                organization_id=organization_id,
                cost_record_id=cost_record_id,
                project_id=proj_id,
                allocation_rule_id=None,
                allocation_percentage=pct,
                allocated_converted_amount=amt,
                allocation_method="MANUAL",
            )
            new_allocations.append(alloc)

        await self.repository.insert_allocations(new_allocations)

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="MANUAL_ALLOCATION_SPLIT",
            resource_id=str(cost_record_id),
            details={"split_count": len(new_allocations), "cost_record_id": cost_record_id},
            ip_address=ip_address,
        )

        return [
            CostAllocationResponse(
                id=a.id,
                organization_id=a.organization_id,
                cost_record_id=a.cost_record_id,
                project_id=a.project_id,
                project_name=projects_map[a.project_id].name if a.project_id in projects_map else None,
                team_name=None,
                allocation_rule_id=None,
                allocation_percentage=a.allocation_percentage,
                allocated_converted_amount=a.allocated_converted_amount,
                allocation_method=a.allocation_method,
                created_at=a.created_at,
            )
            for a in new_allocations
        ]
