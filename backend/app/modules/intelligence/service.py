"""Service layer for Cost Intelligence, Anomaly Detection, and Analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
Ensures 100% deterministic mathematical calculations, strict tenant isolation,
append-only audit logging, and advisory-only guardrails.
"""

import math
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.modules.auth.models import AuditLog
from app.modules.costs.repository import CostRepository
from app.modules.intelligence.repository import IntelligenceRepository


class IntelligenceService:
    """Service implementing explainable anomaly detection and advisory savings recommendations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = IntelligenceRepository(session)
        self.cost_repo = CostRepository(session)

    async def log_audit_event(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record immutable event in audit_logs."""
        log = AuditLog(
            organization_id=organization_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address="127.0.0.1",
            user_agent="Internal/FinOpsEngine",
            details_json=details,
        )
        self.session.add(log)
        await self.session.flush()

    # -------------------------------------------------------------------------
    # 1. RUN COMPREHENSIVE INTELLIGENCE ANALYSIS (INTEL-01 to INTEL-04)
    # -------------------------------------------------------------------------

    async def run_analysis(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        lookback_days: int = 30,
    ) -> dict[str, Any]:
        """Execute deterministic INTEL-01 to INTEL-04 rule analysis over available billing records."""
        # Find maximum billing date in cost records to anchor analysis window reliably
        end_date = date.today()
        # If historical demo data is older than today, anchor window to max available date
        max_date_stmt = await self.repo.get_daily_service_spending(
            organization_id, date(2000, 1, 1), date(2099, 12, 31)
        )
        if max_date_stmt:
            end_date = max(r["billing_date"] for r in max_date_stmt)

        start_date = end_date - timedelta(days=lookback_days)
        anomalies_detected = 0
        recommendations_generated = 0
        details: dict[str, Any] = {"intel_01": 0, "intel_02": 0, "intel_03": 0, "intel_04": 0}

        # ---------------------------------------------------------------------
        # Rule INTEL-01: Statistical Spend Spike Detection
        # ---------------------------------------------------------------------
        # Trailing 14-day daily spend per service
        trailing_start = end_date - timedelta(days=14)
        daily_records = await self.repo.get_daily_service_spending(
            organization_id, trailing_start, end_date
        )

        by_service: dict[str, list[dict[str, Any]]] = {}
        for r in daily_records:
            by_service.setdefault(r["service_name"], []).append(r)

        for service_name, records in by_service.items():
            if len(records) < 3:
                # Insufficient historical period to compute meaningful sample variance
                continue

            # Evaluate the latest available billing day against the preceding window
            latest_rec = records[-1]
            history = records[:-1]
            hist_spends = [r["daily_spend"] for r in history]

            n = len(hist_spends)
            if n < 2:
                # Sample variance requires at least 2 historical observations (n - 1 degrees of freedom)
                continue

            mean_14d = sum(hist_spends) / Decimal(str(n))
            # Sample variance using Bessel's correction with (n - 1) degrees of freedom
            variance = sum((s - mean_14d) ** 2 for s in hist_spends) / Decimal(str(n - 1))
            variance_float = max(0.0, float(variance))
            stddev_14d = Decimal(str(math.sqrt(variance_float)))

            # 7-day trailing average
            recent_7 = hist_spends[-7:] if len(hist_spends) >= 7 else hist_spends
            mean_7d = sum(recent_7) / Decimal(str(len(recent_7)))

            observed_spend = latest_rec["daily_spend"]
            analysis_date = latest_rec["billing_date"]

            is_spike = False
            reasons = []
            z_score = 0.0

            # Condition 1: Statistical condition S_today > mean_14d + (2.5 * stddev_14d)
            stat_threshold = mean_14d + (Decimal("2.5") * stddev_14d)
            is_stat_spike = observed_spend > stat_threshold

            if stddev_14d > Decimal("0.0001"):
                raw_z = (observed_spend - mean_14d) / stddev_14d
                z_float = float(raw_z)
                if not (math.isnan(z_float) or math.isinf(z_float)):
                    z_score = z_float
                else:
                    z_score = 0.0
            else:
                # Zero standard deviation: historical observations are uniform.
                # Keep z_score finite at 0.0 for JSON safety; statistical check is evaluated directly above.
                z_score = 0.0

            if is_stat_spike:
                is_spike = True
                reasons.append(
                    f"Spend exceeded rolling 14d mean + 2.5*stddev ({stat_threshold:.2f}, observed {observed_spend:.2f})"
                )

            # Condition 2: Seven-day condition S_today > 1.50 * mean_7d
            seven_day_threshold = Decimal("1.50") * mean_7d
            is_seven_day_spike = observed_spend > seven_day_threshold

            pct_over_7d = 0.0
            if mean_7d > Decimal("0.0001"):
                raw_pct = ((observed_spend - mean_7d) / mean_7d) * Decimal("100.0")
                pct_float = float(raw_pct)
                if not (math.isnan(pct_float) or math.isinf(pct_float)):
                    pct_over_7d = pct_float
                else:
                    pct_over_7d = 0.0
            else:
                pct_over_7d = 0.0

            if is_seven_day_spike:
                is_spike = True
                reasons.append(
                    f"Spend exceeded 1.50x 7-day average ({seven_day_threshold:.2f}, observed {observed_spend:.2f})"
                )

            if is_spike:
                severity = "CRITICAL" if (z_score >= 3.5 or pct_over_7d >= 100.0) else "WARNING"
                idempotency_key = f"ANOMALY_SPIKE:{organization_id}:{service_name}:{analysis_date}"
                alert_payload = {
                    "scope": "ORGANIZATION",
                    "period_start_date": analysis_date,
                    "severity": severity,
                    "idempotency_key": idempotency_key,
                    "title": f"Cost Spike Detected: {service_name}",
                    "message": (
                        f"Unusual expenditure observed on {analysis_date}: {observed_spend:.2f} "
                        f"({'; '.join(reasons)})."
                    ),
                    "rationale_json": {
                        "rule_code": "INTEL-01",
                        "service_name": service_name,
                        "analysis_date": analysis_date.isoformat(),
                        "observed_spend": float(observed_spend),
                        "rolling_mean_14d": float(mean_14d),
                        "stddev_14d": float(stddev_14d),
                        "stat_threshold": float(stat_threshold),
                        "sample_size_n": n,
                        "degrees_of_freedom": n - 1,
                        "variance_formula": "sample_variance_bessels_correction_n_minus_1",
                        "z_score": round(z_score, 2),
                        "rolling_mean_7d": float(mean_7d),
                        "seven_day_threshold": float(seven_day_threshold),
                        "pct_increase_vs_7d": round(pct_over_7d, 2),
                        "detection_reasons": reasons,
                    },
                }
                new_alert = await self.repo.insert_anomaly_alert(organization_id, alert_payload)
                if new_alert:
                    anomalies_detected += 1
                    details["intel_01"] += 1

        # ---------------------------------------------------------------------
        # Rule INTEL-02: Non-Production Off-Hours Cost-Pattern Analysis
        # ---------------------------------------------------------------------
        nonprod_candidates = await self.repo.query_nonprod_offhours_candidates(
            organization_id, start_date, end_date
        )
        for cand in nonprod_candidates:
            spend = cand["total_spend"]
            # Illustrative scenario: hypothetical 68 off-hours weekly out of 168 total hours (~40.5%)
            illustrative_savings = (spend * Decimal("68.0") / Decimal("168.0")).quantize(Decimal("0.01"))
            title = f"Off-Hours Schedule Analysis: {cand['service_name']}"
            desc = (
                f"Resource {cand['resource_name']} ({cand['resource_id']}) is tagged as non-production "
                f"and incurs continuous 24/7 charges over trailing {lookback_days} days. "
                f"Operational scheduling analysis and application-owner approval required."
            )
            rationale = (
                f"Resource is tagged with non-production environment metadata ({cand['distinct_days']} active days, spend: {spend:.2f}). "
                f"Billing metadata alone does not establish resource idleness, and off-hours expenditure cannot be assumed to be fully eliminable. "
                f"Operational scheduling analysis and application-owner review are required. "
                f"An illustrative scenario assuming standard off-hours shutdown (68/168 hours weekly, Mon–Fri 08:00–19:00 UTC) "
                f"indicates hypothetical savings up to {illustrative_savings:.2f}/mo under ideal shutdown assumptions. "
                f"This is an illustrative scenario assumption, not an expected or verified saving."
            )
            rec_payload = {
                "rule_code": "INTEL-02",
                "scope": "ORGANIZATION",
                "title": title,
                "description": desc,
                "estimated_monthly_savings": Decimal("0.00"),  # Excluded from defensible potential-savings totals
                "rationale": rationale,
                "rationale_json": {
                    "resource_id": cand["resource_id"],
                    "resource_name": cand["resource_name"],
                    "service_name": cand["service_name"],
                    "total_spend": float(spend),
                    "distinct_days": cand["distinct_days"],
                    "savings_type": "ILLUSTRATIVE_SCENARIO",
                    "is_illustrative_savings": True,
                    "illustrative_scenario_pct": 40.48,
                    "illustrative_monthly_savings": float(illustrative_savings),
                    "recommended_schedule": "Mon-Fri 08:00-19:00 UTC",
                    "caveat": (
                        "Billing records alone do not establish idleness or complete spend elimination. "
                        "Application-owner approval and operational scheduling analysis required."
                    ),
                },
                "analysis_window_days": lookback_days,
            }
            await self.repo.upsert_recommendation(organization_id, rec_payload)
            recommendations_generated += 1
            details["intel_02"] += 1

        # ---------------------------------------------------------------------
        # Rule INTEL-03: Tag Hygiene & Unallocated Reduction
        # ---------------------------------------------------------------------
        tag_candidates = await self.repo.query_tag_hygiene_candidates(
            organization_id, start_date, end_date
        )
        for tc in tag_candidates:
            if tc["untagged_spend"] > Decimal("100.00"):
                title = f"Tag Hygiene & Allocation Rule: {tc['service_name']}"
                desc = (
                    f"Service {tc['service_name']} generated {tc['untagged_records']} billing records "
                    f"({tc['untagged_spend']:.2f}) lacking cost center or project attribution tags."
                )
                rationale = (
                    f"Untagged expenditure creates unallocated residuals in the general ledger. "
                    f"Configure an automated priority allocation rule (DIRECT or SHARED_SPLIT) matching "
                    f"service '{tc['service_name']}' to eliminate unallocated balances."
                )
                rec_payload = {
                    "rule_code": "INTEL-03",
                    "scope": "ORGANIZATION",
                    "title": title,
                    "description": desc,
                    "estimated_monthly_savings": Decimal("0.00"),  # Governance rule: no direct dollar reduction
                    "rationale": rationale,
                    "rationale_json": {
                        "service_name": tc["service_name"],
                        "untagged_records": tc["untagged_records"],
                        "untagged_spend": float(tc["untagged_spend"]),
                        "missing_tags": ["Project", "Team", "CostCenter"],
                        "savings_type": "GOVERNANCE_VISIBILITY",
                        "is_illustrative_savings": False,
                        "direct_savings_usd": 0.0,
                        "recommended_action": "Configure allocation rule in Cost Allocations module",
                    },
                    "analysis_window_days": lookback_days,
                }
                await self.repo.upsert_recommendation(organization_id, rec_payload)
                recommendations_generated += 1
                details["intel_03"] += 1

        # ---------------------------------------------------------------------
        # Rule INTEL-04: Workload Commitment & Rightsizing Candidates
        # ---------------------------------------------------------------------
        workload_candidates = await self.repo.query_steady_state_workload_candidates(
            organization_id, start_date, end_date
        )
        for wc in workload_candidates:
            spend = wc["total_spend"]
            # Illustrative scenario: hypothetical 25% commitment discount rate
            illustrative_savings = (spend * Decimal("0.25")).quantize(Decimal("0.01"))
            title = f"Commitment Evaluation Candidate: {wc['service_name']}"
            desc = (
                f"Workload {wc['resource_id']} demonstrates consistent steady-state spend "
                f"over {wc['active_days']} days with a coefficient of variation CV={wc['cv']:.2f}. "
                f"Evaluate provider commitment pricing eligibility and utilization telemetry."
            )
            rationale = (
                f"Steady-state baseline spend ({spend:.2f}) indicates predictable capacity demand (CV={wc['cv']:.2f}). "
                f"Actual commitment pricing, provider plan eligibility, term commitments (1-year vs 3-year), "
                f"payment options, and hardware utilization telemetry must be evaluated before calculating defensible savings. "
                f"An illustrative scenario applying a hypothetical 25% commitment discount yields {illustrative_savings:.2f}/mo, "
                f"but this is an illustrative scenario assumption, not a verified provider discount."
            )
            rec_payload = {
                "rule_code": "INTEL-04",
                "scope": "ORGANIZATION",
                "title": title,
                "description": desc,
                "estimated_monthly_savings": Decimal("0.00"),  # Excluded from defensible potential-savings totals
                "rationale": rationale,
                "rationale_json": {
                    "service_name": wc["service_name"],
                    "resource_id": wc["resource_id"],
                    "active_days": wc["active_days"],
                    "total_spend": float(spend),
                    "coefficient_of_variation": wc["cv"],
                    "savings_type": "ILLUSTRATIVE_SCENARIO",
                    "is_illustrative_savings": True,
                    "illustrative_discount_pct": 25.0,
                    "illustrative_monthly_savings": float(illustrative_savings),
                    "caveat": (
                        "Stable billing spend does not verify provider plan eligibility or hardware sizing. "
                        "Actual commitment contract pricing and utilization telemetry must be evaluated before calculating defensible savings."
                    ),
                },
                "analysis_window_days": lookback_days,
            }
            await self.repo.upsert_recommendation(organization_id, rec_payload)
            recommendations_generated += 1
            details["intel_04"] += 1

        # Log audit event for intelligence run
        await self.log_audit_event(
            organization_id=organization_id,
            user_id=user_id,
            action="INTELLIGENCE_ANALYSIS_RUN",
            resource_type="INTELLIGENCE",
            resource_id=f"WINDOW_{lookback_days}D",
            details={
                "lookback_days": lookback_days,
                "anomalies_detected": anomalies_detected,
                "recommendations_generated": recommendations_generated,
                "details": details,
            },
        )

        return {
            "status": "SUCCESS",
            "anomalies_detected": anomalies_detected,
            "recommendations_generated": recommendations_generated,
            "details": details,
        }

    # -------------------------------------------------------------------------
    # 2. QUERY ANOMALIES & RECOMMENDATIONS
    # -------------------------------------------------------------------------

    async def get_anomalies(
        self,
        organization_id: uuid.UUID,
        service: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        is_acknowledged: bool | None = None,
    ) -> list[dict[str, Any]]:
        """List anomaly alerts (Endpoint #36)."""
        alerts = await self.repo.list_anomalies(
            organization_id=organization_id,
            service=service,
            start_date=start_date,
            end_date=end_date,
            is_acknowledged=is_acknowledged,
        )
        return [
            {
                "id": a.id,
                "organization_id": a.organization_id,
                "scope": a.scope,
                "service_name": a.rationale_json.get("service_name") if a.rationale_json else None,
                "period_start_date": a.period_start_date,
                "severity": a.severity,
                "alert_type": a.alert_type,
                "title": a.title,
                "message": a.message,
                "rationale_json": a.rationale_json,
                "is_acknowledged": a.is_acknowledged,
                "acknowledged_by": a.acknowledged_by,
                "created_at": a.created_at,
            }
            for a in alerts
        ]

    async def get_recommendations(
        self,
        organization_id: uuid.UUID,
        rule_code: str | None = None,
        scope: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List advisory cost recommendations (Endpoint #37)."""
        return await self.repo.list_recommendations(
            organization_id=organization_id,
            rule_code=rule_code,
            scope=scope,
            status=status,
        )

    async def get_recommendation_by_id(
        self, recommendation_id: uuid.UUID, organization_id: uuid.UUID
    ) -> dict[str, Any]:
        """Fetch single recommendation."""
        rec = await self.repo.get_recommendation_by_id(recommendation_id, organization_id)
        if not rec:
            raise NotFoundError("Recommendation not found")
        return rec

    async def update_recommendation_status(
        self,
        recommendation_id: uuid.UUID,
        organization_id: uuid.UUID,
        new_status: str,
        user_id: uuid.UUID,
        reason: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Update recommendation lifecycle status and record audit log."""
        existing = await self.repo.get_recommendation_by_id(recommendation_id, organization_id)
        if not existing:
            raise NotFoundError("Recommendation not found")

        current_status = existing["status"]
        # Enforce valid state transitions
        valid_transitions = {
            "OPEN": ["REVIEWED", "DISMISSED"],
            "REVIEWED": ["IMPLEMENTED", "DISMISSED", "OPEN"],
            "DISMISSED": ["OPEN"],
            "IMPLEMENTED": ["OPEN"],
        }
        if new_status != current_status and new_status not in valid_transitions.get(current_status, []):
            raise ValidationError(
                f"Invalid lifecycle transition from {current_status} to {new_status}"
            )

        updated = await self.repo.update_recommendation_status(
            recommendation_id=recommendation_id,
            organization_id=organization_id,
            new_status=new_status,
            user_id=user_id,
            reason=reason,
            notes=notes,
        )

        await self.log_audit_event(
            organization_id=organization_id,
            user_id=user_id,
            action=f"RECOMMENDATION_{new_status}",
            resource_type="COST_RECOMMENDATION",
            resource_id=str(recommendation_id),
            details={
                "previous_status": current_status,
                "new_status": new_status,
                "reason": reason,
                "notes": notes,
            },
        )
        return updated or existing

    # -------------------------------------------------------------------------
    # 3. HISTORICAL COMPARISONS & CONTRIBUTORS
    # -------------------------------------------------------------------------

    async def get_historical_comparison(
        self,
        organization_id: uuid.UUID,
        dimension: str = "SERVICE",
        current_start: date | None = None,
        current_end: date | None = None,
        prev_start: date | None = None,
        prev_end: date | None = None,
        default_currency: str = "USD",
    ) -> list[dict[str, Any]]:
        """Period-over-period spend comparisons."""
        if not current_end:
            current_end = date.today()
        if not current_start:
            current_start = current_end - timedelta(days=30)
        if not prev_end:
            prev_end = current_start - timedelta(days=1)
        if not prev_start:
            prev_start = prev_end - timedelta(days=30)

        org_curr = default_currency or "USD"
        return await self.repo.get_period_comparison(
            organization_id=organization_id,
            dimension=dimension,
            current_start=current_start,
            current_end=current_end,
            prev_start=prev_start,
            prev_end=prev_end,
            currency=org_curr,
        )

    async def get_cost_growth_contributors(
        self,
        organization_id: uuid.UUID,
        current_start: date | None = None,
        current_end: date | None = None,
        prev_start: date | None = None,
        prev_end: date | None = None,
        limit: int = 5,
        default_currency: str = "USD",
    ) -> list[dict[str, Any]]:
        """Top contributors to positive expenditure growth."""
        if not current_end:
            current_end = date.today()
        if not current_start:
            current_start = current_end - timedelta(days=30)
        if not prev_end:
            prev_end = current_start - timedelta(days=1)
        if not prev_start:
            prev_start = prev_end - timedelta(days=30)

        org_curr = default_currency or "USD"
        return await self.repo.get_top_growth_contributors(
            organization_id=organization_id,
            current_start=current_start,
            current_end=current_end,
            prev_start=prev_start,
            prev_end=prev_end,
            currency=org_curr,
            limit=limit,
        )

    async def get_savings_summary(
        self, organization_id: uuid.UUID, default_currency: str = "USD"
    ) -> dict[str, Any]:
        """Aggregate total potential monthly savings across active recommendations."""
        org_curr = default_currency or "USD"
        return await self.repo.get_savings_summary(organization_id, org_curr)
