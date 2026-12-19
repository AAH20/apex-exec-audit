"""Conservative counterfactual LP-routing savings estimator.

Always labeled as an estimate: models capping the highest-cost LP at declared
share ceilings and redistributing notional proportionally across remaining LPs
using observed per-side bps costs, with an explicit capacity/impact haircut.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Tuple

from execaudit.models import AuditFindings

Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
ZERO = Decimal("0")
TWO = Decimal("2")
TEN_THOUSAND = Decimal("10000")
DAYS_PER_MONTH = Decimal("30")
MONTHS_PER_YEAR = Decimal("12")


@dataclass(frozen=True)
class RoutingScenario:
    scenario_id: str
    worst_lp: str
    worst_lp_cap_ratio: Decimal
    capacity_haircut_factor: Decimal
    reallocated_notional_usd: Decimal
    est_monthly_savings_gross_usd: Decimal
    est_monthly_savings_haircut_usd: Decimal
    est_annual_savings_haircut_usd: Decimal
    est_bps_rt_saved_gross: Decimal
    diagnostic_payback_days: Decimal | None

    def to_dict(self) -> Dict[str, object]:
        return {
            "scenario_id": self.scenario_id,
            "claim_kind": "estimate",
            "worst_lp": self.worst_lp,
            "worst_lp_cap_ratio": format(self.worst_lp_cap_ratio, "f"),
            "capacity_haircut_factor": format(self.capacity_haircut_factor, "f"),
            "reallocated_notional_usd": format(self.reallocated_notional_usd, "f"),
            "est_monthly_savings_gross_usd": format(self.est_monthly_savings_gross_usd, "f"),
            "est_monthly_savings_haircut_usd": format(self.est_monthly_savings_haircut_usd, "f"),
            "est_annual_savings_haircut_usd": format(self.est_annual_savings_haircut_usd, "f"),
            "est_bps_rt_saved_gross": format(self.est_bps_rt_saved_gross, "f"),
            "diagnostic_payback_days": (
                format(self.diagnostic_payback_days, "f")
                if self.diagnostic_payback_days is not None
                else None
            ),
        }


def simulate_routing_reallocation(
    findings: AuditFindings,
    caps: Tuple[Decimal, ...] = (Decimal("0.10"), Decimal("0.05"), Decimal("0.00")),
    haircut_factor: Decimal = Decimal("0.75"),
    diagnostic_fee_usd: Decimal = Decimal("7500"),
) -> List[RoutingScenario]:
    """Estimate conservative savings from capping worst_lp share."""
    active = [
        lp for lp in findings.lp_metrics
        if (lp.fills_count + lp.partial_fills_count) > 0 and lp.filled_notional_usd > ZERO
    ]
    if len(active) < 2 or not findings.worst_lp:
        return []

    worst = next((lp for lp in active if lp.venue_lp == findings.worst_lp), None)
    others = [lp for lp in active if lp.venue_lp != findings.worst_lp]
    if worst is None or not others:
        return []

    total_notional = sum((lp.filled_notional_usd for lp in active), ZERO)
    others_notional = sum((lp.filled_notional_usd for lp in others), ZERO)
    if total_notional <= ZERO or others_notional <= ZERO:
        return []

    # Weighted average per-side bps cost across the non-worst LPs
    others_cost_usd = sum((lp.total_cost_usd for lp in others), ZERO)
    others_bps_side = (others_cost_usd / others_notional) * TEN_THOUSAND
    worst_bps_side = (worst.total_cost_usd / worst.filled_notional_usd) * TEN_THOUSAND
    span_days = max(Decimal("1"), findings.observation_span_days)

    scenarios: List[RoutingScenario] = []
    for cap in caps:
        target_worst_notional = total_notional * cap
        shift = worst.filled_notional_usd - target_worst_notional
        if shift <= ZERO:
            continue
        delta_bps_side = worst_bps_side - others_bps_side
        if delta_bps_side <= ZERO:
            continue

        obs_savings_gross = (delta_bps_side / TEN_THOUSAND) * shift
        monthly_gross = (obs_savings_gross / span_days) * DAYS_PER_MONTH
        monthly_net = monthly_gross * haircut_factor
        annual_net = monthly_net * MONTHS_PER_YEAR
        payback_days = (
            (diagnostic_fee_usd / (monthly_net / DAYS_PER_MONTH)).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
            if monthly_net > ZERO
            else None
        )
        pct = int((cap * Decimal("100")).quantize(Decimal("1")))
        scenarios.append(
            RoutingScenario(
                scenario_id=f"cap_{worst.venue_lp}_at_{pct}pct",
                worst_lp=worst.venue_lp,
                worst_lp_cap_ratio=cap.quantize(Q4),
                capacity_haircut_factor=haircut_factor.quantize(Q4),
                reallocated_notional_usd=shift.quantize(Q2, rounding=ROUND_HALF_UP),
                est_monthly_savings_gross_usd=monthly_gross.quantize(Q2, rounding=ROUND_HALF_UP),
                est_monthly_savings_haircut_usd=monthly_net.quantize(Q2, rounding=ROUND_HALF_UP),
                est_annual_savings_haircut_usd=annual_net.quantize(Q2, rounding=ROUND_HALF_UP),
                est_bps_rt_saved_gross=(delta_bps_side * TWO).quantize(Q4, rounding=ROUND_HALF_UP),
                diagnostic_payback_days=payback_days,
            )
        )
    return scenarios
