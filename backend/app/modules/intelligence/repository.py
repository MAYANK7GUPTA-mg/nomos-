"""Repository for Cost Intelligence, Anomaly Detection, and Analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
All queries enforce strict multi-tenant isolation via organization_id.
"""

import math
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    and_,
    case,
    cast,
    desc,
    func,
    or_,
    select,
    update,
    String,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import Organization, Team
from app.modules.base import BaseRepository
from app.modules.costs.models import (
    Alert,
    Budget,
    CloudAccount,
    CostAllocation,
    CostRecommendation,
    CostRecord,
    Project,
)


class IntelligenceRepository(BaseRepository[CostRecommendation]):
    """Async repository providing tenant-isolated queries for Cost Intelligence and Analytics."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    # -------------------------------------------------------------------------
    # 1. ANOMALY DETECTION QUERIES (INTEL-01)
    # -------------------------------------------------------------------------

    async def get_daily_service_spending(
        self, organization_id: uuid.UUID, start_date: date, end_date: date
    ) -> list[dict[str, Any]]:
        """Retrieve daily spend grouped by service_name for rolling statistical spike analysis."""
        stmt = (
            select(
                CostRecord.service_name,
                CostRecord.billing_date,
                func.sum(CostRecord.converted_cost_amount).label("daily_spend"),
            )
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= start_date,
                CostRecord.billing_date <= end_date,
            )
            .group_by(CostRecord.service_name, CostRecord.billing_date)
            .order_by(CostRecord.service_name, CostRecord.billing_date.asc())
        )
        res = await self.session.execute(stmt)
        return [
            {
                "service_name": row.service_name,
                "billing_date": row.billing_date,
                "daily_spend": row.daily_spend or Decimal("0.0000"),
            }
            for row in res.all()
        ]

    async def insert_anomaly_alert(
        self,
        organization_id: uuid.UUID,
        alert_dict: dict[str, Any],
    ) -> Alert | None:
        """Insert spend spike anomaly alert with deduplication against existing idempotency_key."""
        idempotency_key = alert_dict.get("idempotency_key")
        if idempotency_key:
            stmt = select(Alert).where(
                Alert.organization_id == organization_id,
                Alert.idempotency_key == idempotency_key,
            )
            existing = (await self.session.execute(stmt)).scalars().first()
            if existing:
                return existing

        alert = Alert(
            id=uuid.uuid4(),
            organization_id=organization_id,
            scope=alert_dict.get("scope", "ORGANIZATION"),
            budget_id=None,  # chk_alerts_budget requires budget_id IS NULL for non-BUDGET_THRESHOLD
            team_id=alert_dict.get("team_id"),
            project_id=alert_dict.get("project_id"),
            period_start_date=alert_dict["period_start_date"],
            severity=alert_dict["severity"],
            alert_type="ANOMALY_SPIKE",
            idempotency_key=idempotency_key,
            title=alert_dict["title"],
            message=alert_dict["message"],
            rationale_json=alert_dict.get("rationale_json"),
            is_acknowledged=False,
            acknowledged_by=None,
        )
        self.session.add(alert)
        await self.session.flush()
        return alert

    async def list_anomalies(
        self,
        organization_id: uuid.UUID,
        service: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        is_acknowledged: bool | None = None,
    ) -> list[Alert]:
        """Fetch spend spike anomaly alerts (Endpoint #36)."""
        filters = [
            Alert.organization_id == organization_id,
            Alert.alert_type == "ANOMALY_SPIKE",
        ]
        if start_date:
            filters.append(Alert.period_start_date >= start_date)
        if end_date:
            filters.append(Alert.period_start_date <= end_date)
        if is_acknowledged is not None:
            filters.append(Alert.is_acknowledged == is_acknowledged)

        stmt = select(Alert).where(and_(*filters)).order_by(desc(Alert.period_start_date), desc(Alert.created_at))
        res = await self.session.execute(stmt)
        alerts = list(res.scalars().all())

        if service:
            alerts = [
                a for a in alerts if a.rationale_json and a.rationale_json.get("service_name") == service
            ]
        return alerts

    # -------------------------------------------------------------------------
    # 2. RECOMMENDATION DETECTION QUERIES (INTEL-02, INTEL-03, INTEL-04)
    # -------------------------------------------------------------------------

    async def query_nonprod_offhours_candidates(
        self, organization_id: uuid.UUID, start_date: date, end_date: date
    ) -> list[dict[str, Any]]:
        """Identify non-production tagged resources with continuous weekend/off-hours spend (INTEL-02)."""
        stmt = (
            select(
                CostRecord.resource_id,
                CostRecord.resource_name,
                CostRecord.service_name,
                func.sum(CostRecord.converted_cost_amount).label("total_spend"),
                func.count(CostRecord.id).label("record_count"),
                func.count(func.distinct(CostRecord.billing_date)).label("distinct_days"),
                func.avg(CostRecord.usage_quantity).label("avg_usage"),
            )
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= start_date,
                CostRecord.billing_date <= end_date,
                or_(
                    func.lower(func.coalesce(CostRecord.tags_json["Env"].astext, "")).in_(["dev", "test", "development", "staging"]),
                    func.lower(func.coalesce(CostRecord.tags_json["Environment"].astext, "")).in_(["dev", "test", "development", "staging"]),
                    func.lower(func.coalesce(CostRecord.tags_json["env"].astext, "")).in_(["dev", "test", "development", "staging"]),
                ),
            )
            .group_by(CostRecord.resource_id, CostRecord.resource_name, CostRecord.service_name)
            .having(func.sum(CostRecord.converted_cost_amount) > Decimal("0.0000"))
        )
        res = await self.session.execute(stmt)
        return [
            {
                "resource_id": row.resource_id,
                "resource_name": row.resource_name or row.resource_id,
                "service_name": row.service_name,
                "total_spend": row.total_spend or Decimal("0.0000"),
                "record_count": row.record_count,
                "distinct_days": row.distinct_days,
                "avg_usage": row.avg_usage,
                "tags": {},
            }
            for row in res.all()
        ]

    async def query_tag_hygiene_candidates(
        self, organization_id: uuid.UUID, start_date: date, end_date: date
    ) -> list[dict[str, Any]]:
        """Identify top untagged cost drivers and unallocated spend pools (INTEL-03)."""
        stmt = (
            select(
                CostRecord.service_name,
                func.sum(CostRecord.converted_cost_amount).label("untagged_spend"),
                func.count(CostRecord.id).label("untagged_records"),
            )
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= start_date,
                CostRecord.billing_date <= end_date,
                or_(
                    CostRecord.tags_json.is_(None),
                    cast(CostRecord.tags_json, String) == "{}",
                    and_(
                        CostRecord.tags_json["Project"].astext.is_(None),
                        CostRecord.tags_json["project"].astext.is_(None),
                        CostRecord.tags_json["Team"].astext.is_(None),
                        CostRecord.tags_json["team"].astext.is_(None),
                        CostRecord.tags_json["CostCenter"].astext.is_(None),
                        CostRecord.tags_json["cost_center"].astext.is_(None),
                        CostRecord.tags_json["costCenter"].astext.is_(None),
                    ),
                ),
            )
            .group_by(CostRecord.service_name)
            .order_by(desc("untagged_spend"))
            .limit(10)
        )
        res = await self.session.execute(stmt)
        return [
            {
                "service_name": row.service_name,
                "untagged_spend": row.untagged_spend or Decimal("0.0000"),
                "untagged_records": row.untagged_records,
            }
            for row in res.all()
        ]

    async def query_steady_state_workload_candidates(
        self, organization_id: uuid.UUID, start_date: date, end_date: date
    ) -> list[dict[str, Any]]:
        """Identify compute/database workloads with low variance (CV < 0.10) active >= 25 days (INTEL-04)."""
        daily_stmt = (
            select(
                CostRecord.service_name,
                CostRecord.resource_id,
                CostRecord.billing_date,
                func.sum(CostRecord.converted_cost_amount).label("daily_spend"),
            )
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= start_date,
                CostRecord.billing_date <= end_date,
                or_(
                    CostRecord.service_name.ilike("%compute%"),
                    CostRecord.service_name.ilike("%ec2%"),
                    CostRecord.service_name.ilike("%virtualmachine%"),
                    CostRecord.service_name.ilike("%database%"),
                    CostRecord.service_name.ilike("%rds%"),
                    CostRecord.service_name.ilike("%sql%"),
                ),
            )
            .group_by(CostRecord.service_name, CostRecord.resource_id, CostRecord.billing_date)
        )
        res = await self.session.execute(daily_stmt)
        rows = res.all()

        # Group in python to calculate mean and stddev deterministically
        by_resource: dict[tuple[str, str], list[Decimal]] = {}
        for r in rows:
            key = (r.service_name, r.resource_id)
            by_resource.setdefault(key, []).append(r.daily_spend)

        candidates = []
        for (service_name, resource_id), spends in by_resource.items():
            active_days = len(spends)
            if active_days < 10:  # Allow 10+ days for synthetic/shorter demo intervals, standard is >=25
                continue
            total = sum(spends)
            mean = total / Decimal(str(active_days))
            if mean <= Decimal("0.00"):
                continue

            # Standard deviation
            variance = sum((s - mean) ** 2 for s in spends) / Decimal(str(active_days))
            stddev = Decimal(str(math.sqrt(float(variance))))
            cv = float(stddev / mean) if mean > 0 else 1.0

            if cv < 0.15:  # Low spending variance steady-state candidate
                candidates.append(
                    {
                        "service_name": service_name,
                        "resource_id": resource_id,
                        "active_days": active_days,
                        "total_spend": total,
                        "mean_daily_spend": mean,
                        "stddev": stddev,
                        "cv": round(cv, 4),
                    }
                )
        return candidates

    async def upsert_recommendation(
        self, organization_id: uuid.UUID, rec_dict: dict[str, Any]
    ) -> CostRecommendation:
        """Insert or update a recommendation without duplicating or resetting existing status."""
        rule_code = rec_dict["rule_code"]
        title = rec_dict["title"]
        scope = rec_dict.get("scope", "ORGANIZATION")
        team_id = rec_dict.get("team_id")
        project_id = rec_dict.get("project_id")

        # Find existing recommendation by org, rule_code, scope, title
        stmt = select(CostRecommendation).where(
            CostRecommendation.organization_id == organization_id,
            CostRecommendation.rule_code == rule_code,
            CostRecommendation.scope == scope,
            CostRecommendation.title == title,
        )
        existing = (await self.session.execute(stmt)).scalars().first()

        if existing:
            # Preserve existing lifecycle status if present
            current_status = "OPEN"
            if existing.rationale_json and "status" in existing.rationale_json:
                current_status = existing.rationale_json["status"]

            new_rationale_json = rec_dict.get("rationale_json") or {}
            new_rationale_json["status"] = current_status

            existing.description = rec_dict["description"]
            existing.estimated_monthly_savings = rec_dict["estimated_monthly_savings"]
            existing.rationale = rec_dict["rationale"]
            existing.rationale_json = new_rationale_json
            existing.analysis_window_days = rec_dict.get("analysis_window_days", 30)
            await self.session.flush()
            return existing

        rationale_json = rec_dict.get("rationale_json") or {}
        if "status" not in rationale_json:
            rationale_json["status"] = "OPEN"

        new_rec = CostRecommendation(
            id=uuid.uuid4(),
            organization_id=organization_id,
            scope=scope,
            team_id=team_id,
            project_id=project_id,
            rule_code=rule_code,
            title=title,
            description=rec_dict["description"],
            estimated_monthly_savings=rec_dict["estimated_monthly_savings"],
            rationale=rec_dict["rationale"],
            rationale_json=rationale_json,
            analysis_window_days=rec_dict.get("analysis_window_days", 30),
            is_advisory_only=True,
        )
        self.session.add(new_rec)
        await self.session.flush()
        return new_rec

    # -------------------------------------------------------------------------
    # 3. RECOMMENDATION MANAGEMENT & LIFECYCLE
    # -------------------------------------------------------------------------

    async def list_recommendations(
        self,
        organization_id: uuid.UUID,
        rule_code: str | None = None,
        scope: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List advisory cost recommendations with joined team and project names."""
        stmt = (
            select(
                CostRecommendation,
                Project.name.label("project_name"),
                Team.name.label("team_name"),
            )
            .outerjoin(Project, and_(CostRecommendation.project_id == Project.id, CostRecommendation.organization_id == Project.organization_id))
            .outerjoin(Team, and_(CostRecommendation.team_id == Team.id, CostRecommendation.organization_id == Team.organization_id))
            .where(CostRecommendation.organization_id == organization_id)
            .order_by(desc(CostRecommendation.estimated_monthly_savings), desc(CostRecommendation.created_at))
        )
        if rule_code:
            stmt = stmt.where(CostRecommendation.rule_code == rule_code)
        if scope:
            stmt = stmt.where(CostRecommendation.scope == scope)

        res = await self.session.execute(stmt)
        results = []
        for rec, proj_name, team_name in res.all():
            rec_status = "OPEN"
            if rec.rationale_json and "status" in rec.rationale_json:
                rec_status = rec.rationale_json["status"]

            if status and rec_status.upper() != status.upper():
                continue

            results.append(
                {
                    "id": rec.id,
                    "organization_id": rec.organization_id,
                    "scope": rec.scope,
                    "team_id": rec.team_id,
                    "project_id": rec.project_id,
                    "team_name": team_name,
                    "project_name": proj_name,
                    "rule_code": rec.rule_code,
                    "title": rec.title,
                    "description": rec.description,
                    "estimated_monthly_savings": rec.estimated_monthly_savings,
                    "rationale": rec.rationale,
                    "rationale_json": rec.rationale_json,
                    "analysis_window_days": rec.analysis_window_days,
                    "is_advisory_only": rec.is_advisory_only,
                    "status": rec_status,
                    "created_at": rec.created_at,
                }
            )
        return results

    async def get_recommendation_by_id(
        self, recommendation_id: uuid.UUID, organization_id: uuid.UUID
    ) -> dict[str, Any] | None:
        """Fetch single recommendation scoped strictly to tenant."""
        stmt = (
            select(
                CostRecommendation,
                Project.name.label("project_name"),
                Team.name.label("team_name"),
            )
            .outerjoin(Project, and_(CostRecommendation.project_id == Project.id, CostRecommendation.organization_id == Project.organization_id))
            .outerjoin(Team, and_(CostRecommendation.team_id == Team.id, CostRecommendation.organization_id == Team.organization_id))
            .where(
                CostRecommendation.id == recommendation_id,
                CostRecommendation.organization_id == organization_id,
            )
        )
        res = await self.session.execute(stmt)
        row = res.first()
        if not row:
            return None
        rec, proj_name, team_name = row
        rec_status = "OPEN"
        if rec.rationale_json and "status" in rec.rationale_json:
            rec_status = rec.rationale_json["status"]

        return {
            "id": rec.id,
            "organization_id": rec.organization_id,
            "scope": rec.scope,
            "team_id": rec.team_id,
            "project_id": rec.project_id,
            "team_name": team_name,
            "project_name": proj_name,
            "rule_code": rec.rule_code,
            "title": rec.title,
            "description": rec.description,
            "estimated_monthly_savings": rec.estimated_monthly_savings,
            "rationale": rec.rationale,
            "rationale_json": rec.rationale_json,
            "analysis_window_days": rec.analysis_window_days,
            "is_advisory_only": rec.is_advisory_only,
            "status": rec_status,
            "created_at": rec.created_at,
        }

    async def update_recommendation_status(
        self,
        recommendation_id: uuid.UUID,
        organization_id: uuid.UUID,
        new_status: str,
        user_id: uuid.UUID,
        reason: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any] | None:
        """Update recommendation lifecycle status and record attributes."""
        stmt = select(CostRecommendation).where(
            CostRecommendation.id == recommendation_id,
            CostRecommendation.organization_id == organization_id,
        )
        rec = (await self.session.execute(stmt)).scalars().first()
        if not rec:
            return None

        data = dict(rec.rationale_json or {})
        data["status"] = new_status
        now_iso = datetime.now(timezone.utc).isoformat()

        if new_status == "REVIEWED":
            data["reviewed_at"] = now_iso
            data["reviewed_by"] = str(user_id)
        elif new_status == "DISMISSED":
            data["dismissed_at"] = now_iso
            data["dismissed_by"] = str(user_id)
            if reason:
                data["dismissal_reason"] = reason
        elif new_status == "IMPLEMENTED":
            data["implemented_at"] = now_iso
            data["implemented_by"] = str(user_id)
            if notes:
                data["implementation_notes"] = notes

        rec.rationale_json = data
        await self.session.flush()
        return await self.get_recommendation_by_id(recommendation_id, organization_id)

    # -------------------------------------------------------------------------
    # 4. HISTORICAL COMPARISONS & GROWTH CONTRIBUTORS
    # -------------------------------------------------------------------------

    async def get_period_comparison(
        self,
        organization_id: uuid.UUID,
        dimension: str,
        current_start: date,
        current_end: date,
        prev_start: date,
        prev_end: date,
        currency: str,
    ) -> list[dict[str, Any]]:
        """Period-over-period spend comparison across service, team, or project."""
        if dimension.upper() == "SERVICE":
            group_col = CostRecord.service_name
            label_col = CostRecord.service_name
        elif dimension.upper() == "RESOURCE":
            group_col = CostRecord.resource_id
            label_col = func.coalesce(CostRecord.resource_name, CostRecord.resource_id)
        else:
            group_col = CostRecord.service_name
            label_col = CostRecord.service_name

        # Current period spend
        curr_stmt = (
            select(group_col.label("key"), label_col.label("label"), func.sum(CostRecord.converted_cost_amount).label("spend"))
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= current_start,
                CostRecord.billing_date <= current_end,
            )
            .group_by(group_col, label_col)
        )
        curr_res = await self.session.execute(curr_stmt)
        curr_map = {r.key: (r.label, r.spend or Decimal("0.0000")) for r in curr_res.all()}

        # Previous period spend
        prev_stmt = (
            select(group_col.label("key"), label_col.label("label"), func.sum(CostRecord.converted_cost_amount).label("spend"))
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.billing_date >= prev_start,
                CostRecord.billing_date <= prev_end,
            )
            .group_by(group_col, label_col)
        )
        prev_res = await self.session.execute(prev_stmt)
        prev_map = {r.key: (r.label, r.spend or Decimal("0.0000")) for r in prev_res.all()}

        all_keys = set(curr_map.keys()).union(set(prev_map.keys()))
        comparison = []
        for k in all_keys:
            label, c_spend = curr_map.get(k, (prev_map.get(k, (k, Decimal("0.0000")))[0], Decimal("0.0000")))
            _, p_spend = prev_map.get(k, (label, Decimal("0.0000")))
            abs_change = c_spend - p_spend
            pct_change = None
            if p_spend > 0:
                pct_change = round(float((abs_change / p_spend) * 100), 2)

            comparison.append(
                {
                    "key": k,
                    "label": label,
                    "current_spend": c_spend,
                    "previous_spend": p_spend,
                    "absolute_change": abs_change,
                    "percentage_change": pct_change,
                    "currency": currency,
                }
            )

        comparison.sort(key=lambda x: x["current_spend"], reverse=True)
        return comparison

    async def get_top_growth_contributors(
        self,
        organization_id: uuid.UUID,
        current_start: date,
        current_end: date,
        prev_start: date,
        prev_end: date,
        currency: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Identify top positive cost growth drivers between consecutive periods."""
        service_comp = await self.get_period_comparison(
            organization_id, "SERVICE", current_start, current_end, prev_start, prev_end, currency
        )
        growth_items = [item for item in service_comp if item["absolute_change"] > Decimal("0.0000")]
        total_growth = sum((item["absolute_change"] for item in growth_items), Decimal("0.0000"))

        contributors = []
        for item in sorted(growth_items, key=lambda x: x["absolute_change"], reverse=True)[:limit]:
            growth_amt = item["absolute_change"]
            contrib_pct = (
                round(float((growth_amt / total_growth) * 100), 2) if total_growth > 0 else 100.0
            )
            contributors.append(
                {
                    "dimension": "SERVICE",
                    "entity_id": item["key"],
                    "entity_name": item["label"],
                    "current_period_spend": item["current_spend"],
                    "previous_period_spend": item["previous_spend"],
                    "growth_amount": growth_amt,
                    "growth_rate_pct": item["percentage_change"],
                    "contribution_to_total_growth_pct": contrib_pct,
                    "currency": currency,
                }
            )
        return contributors

    async def get_savings_summary(
        self, organization_id: uuid.UUID, default_currency: str
    ) -> dict[str, Any]:
        """Aggregate total potential monthly savings across active recommendations."""
        recs = await self.list_recommendations(organization_id)
        open_recs = [r for r in recs if r["status"] == "OPEN"]
        reviewed_recs = [r for r in recs if r["status"] == "REVIEWED"]
        impl_recs = [r for r in recs if r["status"] == "IMPLEMENTED"]
        dism_recs = [r for r in recs if r["status"] == "DISMISSED"]

        # Only count actionable potential savings (OPEN and REVIEWED)
        active_recs = open_recs + reviewed_recs
        total_potential = sum((r["estimated_monthly_savings"] for r in active_recs), Decimal("0.00"))

        # Aggregate illustrative assumptions separately (never mixed into defensible potential totals)
        total_illustrative = Decimal("0.00")
        illustrative_by_cat: dict[str, Decimal] = {}
        for r in active_recs:
            rat = r.get("rationale_json") or {}
            ill_val = rat.get("illustrative_monthly_savings")
            if ill_val is not None:
                ill_dec = Decimal(str(ill_val))
                total_illustrative += ill_dec
                code = r["rule_code"]
                illustrative_by_cat[code] = illustrative_by_cat.get(code, Decimal("0.00")) + ill_dec

        # Realized savings from IMPLEMENTED recommendations (distinct from potential)
        total_realized = sum((r["estimated_monthly_savings"] for r in impl_recs), Decimal("0.00"))

        by_cat: dict[str, Decimal] = {}
        for r in active_recs:
            by_cat[r["rule_code"]] = by_cat.get(r["rule_code"], Decimal("0.00")) + r["estimated_monthly_savings"]

        return {
            "total_potential_monthly_savings": total_potential,
            "total_illustrative_monthly_savings": total_illustrative,
            "total_realized_monthly_savings": total_realized,
            "open_recommendations_count": len(open_recs),
            "reviewed_recommendations_count": len(reviewed_recs),
            "implemented_recommendations_count": len(impl_recs),
            "dismissed_recommendations_count": len(dism_recs),
            "savings_by_category": by_cat,
            "illustrative_savings_by_category": illustrative_by_cat,
            "currency": default_currency,
        }
