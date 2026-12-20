"""Parallel-contract cohort capacity and growth-rate scenario modeler.

Explicitly models throughput compression (serial vs. parallel batched delivery)
and sensitivity across sprint-to-retainer conversion and partner multipliers.
All projections carry claim_kind="model_estimate" and are never represented as
realized revenue.

Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Tuple

from execaudit.ops.icp_qualifier import ICPQualification, ICPTier, ParallelReadiness

ZERO = Decimal("0")
Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
MONTHS_PER_YEAR = Decimal("12")


@dataclass(frozen=True)
class GrowthScenario:
    name: str
    sprint_close_rate: Decimal
    retainer_conversion_rate: Decimal
    partner_multiplier: Decimal
    est_sprints_closed: int
    est_retainers_converted: int
    est_sprint_revenue_usd: Decimal
    est_monthly_retainer_mrr_usd: Decimal
    est_annualized_run_rate_usd: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "claim_kind": "model_estimate",
            "sprint_close_rate": format(self.sprint_close_rate, "f"),
            "retainer_conversion_rate": format(self.retainer_conversion_rate, "f"),
            "partner_multiplier": format(self.partner_multiplier, "f"),
            "est_sprints_closed": self.est_sprints_closed,
            "est_retainers_converted": self.est_retainers_converted,
            "est_sprint_revenue_usd": format(self.est_sprint_revenue_usd, "f"),
            "est_monthly_retainer_mrr_usd": format(self.est_monthly_retainer_mrr_usd, "f"),
            "est_annualized_run_rate_usd": format(self.est_annualized_run_rate_usd, "f"),
        }


@dataclass(frozen=True)
class CohortGrowthReport:
    total_desks_evaluated: int
    ready_now_count: int
    preflight_fix_count: int
    blocked_count: int
    tier_counts: Dict[str, int]
    peer_opt_in_eligible_count: int
    partner_candidate_count: int
    serial_delivery_days: Decimal
    parallel_delivery_days: Decimal
    time_compression_ratio: Decimal
    scenarios: Tuple[GrowthScenario, ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            "claim_kind": "model_estimate",
            "total_desks_evaluated": self.total_desks_evaluated,
            "ready_now_count": self.ready_now_count,
            "preflight_fix_count": self.preflight_fix_count,
            "blocked_count": self.blocked_count,
            "tier_counts": dict(self.tier_counts),
            "peer_opt_in_eligible_count": self.peer_opt_in_eligible_count,
            "partner_candidate_count": self.partner_candidate_count,
            "serial_delivery_days": format(self.serial_delivery_days, "f"),
            "parallel_delivery_days": format(self.parallel_delivery_days, "f"),
            "time_compression_ratio": format(self.time_compression_ratio, "f"),
            "scenarios": [s.to_dict() for s in self.scenarios],
        }


DEFAULT_SCENARIO_INPUTS: Tuple[Tuple[str, Decimal, Decimal, Decimal], ...] = (
    ("conservative", Decimal("0.20"), Decimal("0.25"), Decimal("1.00")),
    ("base", Decimal("0.35"), Decimal("0.40"), Decimal("1.25")),
    ("partner_led", Decimal("0.40"), Decimal("0.45"), Decimal("2.00")),
)


def model_cohort_growth(
    qualifications: List[ICPQualification],
    parallel_workers: int = 4,
    serial_days_per_desk: Decimal = Decimal("5"),
    parallel_batch_overhead_days: Decimal = Decimal("1.5"),
    human_readout_days_per_desk: Decimal = Decimal("0.25"),
    sprint_fee_usd: Decimal = Decimal("7500"),
    monthly_retainer_usd: Decimal = Decimal("4000"),
    scenario_inputs: Tuple[Tuple[str, Decimal, Decimal, Decimal], ...] = DEFAULT_SCENARIO_INPUTS,
) -> CohortGrowthReport:
    """Compute parallel delivery compression and modeled growth scenarios for a cohort."""
    if parallel_workers < 1:
        raise ValueError("parallel_workers must be >= 1")
    if serial_days_per_desk <= ZERO:
        raise ValueError("serial_days_per_desk must be strictly positive")

    ready_now = sum(
        1 for q in qualifications if q.parallel_readiness is ParallelReadiness.READY_STANDARD_SOW
    )
    preflight = sum(
        1 for q in qualifications if q.parallel_readiness is ParallelReadiness.CONDITIONAL_PREFLIGHT
    )
    blocked = sum(
        1 for q in qualifications if q.parallel_readiness is ParallelReadiness.BLOCKED_DATA_FIX
    )
    tier_counts: Dict[str, int] = {t.value: 0 for t in ICPTier}
    for q in qualifications:
        tier_counts[q.icp_tier.value] += 1

    contractable = ready_now + preflight
    serial_days = (Decimal(contractable) * serial_days_per_desk).quantize(
        Q2, rounding=ROUND_HALF_UP
    )
    if contractable == 0:
        parallel_days = ZERO
        compression = ZERO
    else:
        waves = Decimal(math.ceil(contractable / parallel_workers))
        parallel_days = (
            waves * parallel_batch_overhead_days
            + Decimal(contractable) * human_readout_days_per_desk
        ).quantize(Q2, rounding=ROUND_HALF_UP)
        compression = (serial_days / parallel_days).quantize(Q2, rounding=ROUND_HALF_UP)

    scenarios: List[GrowthScenario] = []
    # Only qualified multi-LP desks enter the modeled commercial funnel
    funnel_pool = Decimal(
        sum(1 for q in qualifications if q.icp_tier is not ICPTier.ANTI_ICP_SELF_SERVE)
    )
    for name, close_rate, ret_rate, partner_mult in scenario_inputs:
        effective_pool = funnel_pool * partner_mult
        sprints = int((effective_pool * close_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        retainers = int(
            (Decimal(sprints) * ret_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        sprint_rev = (Decimal(sprints) * sprint_fee_usd).quantize(Q2, rounding=ROUND_HALF_UP)
        mrr = (Decimal(retainers) * monthly_retainer_usd).quantize(Q2, rounding=ROUND_HALF_UP)
        arr = (mrr * MONTHS_PER_YEAR).quantize(Q2, rounding=ROUND_HALF_UP)
        scenarios.append(
            GrowthScenario(
                name=name,
                sprint_close_rate=close_rate.quantize(Q4),
                retainer_conversion_rate=ret_rate.quantize(Q4),
                partner_multiplier=partner_mult.quantize(Q4),
                est_sprints_closed=sprints,
                est_retainers_converted=retainers,
                est_sprint_revenue_usd=sprint_rev,
                est_monthly_retainer_mrr_usd=mrr,
                est_annualized_run_rate_usd=arr,
            )
        )

    return CohortGrowthReport(
        total_desks_evaluated=len(qualifications),
        ready_now_count=ready_now,
        preflight_fix_count=preflight,
        blocked_count=blocked,
        tier_counts=tier_counts,
        peer_opt_in_eligible_count=sum(1 for q in qualifications if q.peer_benchmark_eligible),
        partner_candidate_count=sum(1 for q in qualifications if q.partner_white_label_candidate),
        serial_delivery_days=serial_days,
        parallel_delivery_days=parallel_days,
        time_compression_ratio=compression,
        scenarios=tuple(scenarios),
    )


def render_cohort_growth_markdown(report: CohortGrowthReport) -> str:
    """Render a compact Markdown summary of cohort readiness and modeled growth."""
    lines = [
        "## Parallel-Contract Cohort & Growth Model (`model_estimate`)",
        "",
        "> **Disclaimer:** Scenario revenue and conversion figures below are modeled "
        "templates driven by explicit assumptions, not realized customer revenue.",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Desks evaluated | {report.total_desks_evaluated} |",
        f"| Ready for standard SOW now | {report.ready_now_count} |",
        f"| Needs pre-flight clock/sample fix | {report.preflight_fix_count} |",
        f"| Blocked (keep in OSS self-serve) | {report.blocked_count} |",
        f"| Peer-benchmark opt-in eligible | {report.peer_opt_in_eligible_count} |",
        f"| Partner white-label candidates | {report.partner_candidate_count} |",
        f"| Serial delivery days vs. parallel | {report.serial_delivery_days}d -> {report.parallel_delivery_days}d ({report.time_compression_ratio}x) |",
        "",
        "| Scenario | Close Rate | Retainer Conv. | Partner Mult. | Est. Sprints | Est. Retainers | Est. Sprint Rev | Est. MRR | Est. ARR |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in report.scenarios:
        lines.append(
            f"| `{s.name}` | {s.sprint_close_rate * 100:.0f}% | {s.retainer_conversion_rate * 100:.0f}% "
            f"| {s.partner_multiplier}x | {s.est_sprints_closed} | {s.est_retainers_converted} "
            f"| ${s.est_sprint_revenue_usd} | ${s.est_monthly_retainer_mrr_usd} | ${s.est_annualized_run_rate_usd} |"
        )
    return "\n".join(lines) + "\n"
