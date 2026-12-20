"""Parallel-contract cohort capacity, velocity SLA, and compounding growth modeler.

Explicitly models:
1. Cohort delivery compression (serial vs. parallel batched execution).
2. Time-to-Parallel-Contracts SLA vs. 28-day legacy serial scoping/InfoSec track.
3. Multi-month compounding growth trajectory with Net Revenue Retention (NRR),
   Tier 2 -> Tier 3 expansion, partner channel waves, and peer-benchmark flywheel.
4. Triangulated Top-Down vs. Bottoms-Up market sizing reconciliation.

All projections carry claim_kind="model_estimate" and are never represented as
realized customer revenue or signed contracts.
Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from execaudit.ops.icp_qualifier import ICPQualification, ICPTier, ParallelReadiness

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
DAYS_PER_MONTH = Decimal("30")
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
class ParallelVelocityResult:
    target_contracts: int
    parallel_workers: int
    waves_required: int
    serial_days_to_target: Decimal
    parallel_days_to_target: Decimal
    days_saved: Decimal
    velocity_multiplier: Decimal
    contracts_per_month_serial: Decimal
    contracts_per_month_parallel: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "claim_kind": "model_estimate",
            "target_contracts": self.target_contracts,
            "parallel_workers": self.parallel_workers,
            "waves_required": self.waves_required,
            "serial_days_to_target": format(self.serial_days_to_target, "f"),
            "parallel_days_to_target": format(self.parallel_days_to_target, "f"),
            "days_saved": format(self.days_saved, "f"),
            "velocity_multiplier": format(self.velocity_multiplier, "f"),
            "contracts_per_month_serial": format(self.contracts_per_month_serial, "f"),
            "contracts_per_month_parallel": format(self.contracts_per_month_parallel, "f"),
        }


@dataclass(frozen=True)
class MonthlyGrowthPoint:
    month: int
    sprints_closed: int
    active_retainers: Decimal
    active_enterprise: Decimal
    cumulative_peer_digests: Decimal
    peer_flywheel_active: bool
    sprint_revenue_usd: Decimal
    recurring_mrr_usd: Decimal
    arr_run_rate_usd: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "month": self.month,
            "sprints_closed": self.sprints_closed,
            "active_retainers": format(self.active_retainers, "f"),
            "active_enterprise": format(self.active_enterprise, "f"),
            "cumulative_peer_digests": format(self.cumulative_peer_digests, "f"),
            "peer_flywheel_active": self.peer_flywheel_active,
            "sprint_revenue_usd": format(self.sprint_revenue_usd, "f"),
            "recurring_mrr_usd": format(self.recurring_mrr_usd, "f"),
            "arr_run_rate_usd": format(self.arr_run_rate_usd, "f"),
        }


@dataclass(frozen=True)
class CompoundingGrowthProjection:
    months: int
    parallel_workers: int
    ending_active_retainers: Decimal
    ending_enterprise_licenses: Decimal
    ending_mrr_usd: Decimal
    ending_arr_usd: Decimal
    cumulative_sprint_revenue_usd: Decimal
    cumulative_total_revenue_usd: Decimal
    cmgr_pct: Decimal
    nrr_annual_pct: Decimal
    peer_moat_unlocked_month: Optional[int]
    milestones: Dict[str, Optional[int]]
    trajectory: Tuple[MonthlyGrowthPoint, ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            "claim_kind": "model_estimate",
            "months": self.months,
            "parallel_workers": self.parallel_workers,
            "ending_active_retainers": format(self.ending_active_retainers, "f"),
            "ending_enterprise_licenses": format(self.ending_enterprise_licenses, "f"),
            "ending_mrr_usd": format(self.ending_mrr_usd, "f"),
            "ending_arr_usd": format(self.ending_arr_usd, "f"),
            "cumulative_sprint_revenue_usd": format(self.cumulative_sprint_revenue_usd, "f"),
            "cumulative_total_revenue_usd": format(self.cumulative_total_revenue_usd, "f"),
            "cmgr_pct": format(self.cmgr_pct, "f"),
            "nrr_annual_pct": format(self.nrr_annual_pct, "f"),
            "peer_moat_unlocked_month": self.peer_moat_unlocked_month,
            "milestones": dict(self.milestones),
            "trajectory": [pt.to_dict() for pt in self.trajectory],
        }


@dataclass(frozen=True)
class MarketSizingCheck:
    top_down_sam_usd: Decimal
    bottoms_up_sam_usd: Decimal
    divergence_ratio: Decimal
    passes_30pct_threshold: bool
    midpoint_sam_usd: Decimal
    target_som_share: Decimal
    implied_som_usd: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "claim_kind": "model_estimate",
            "top_down_sam_usd": format(self.top_down_sam_usd, "f"),
            "bottoms_up_sam_usd": format(self.bottoms_up_sam_usd, "f"),
            "divergence_ratio": format(self.divergence_ratio, "f"),
            "passes_30pct_threshold": self.passes_30pct_threshold,
            "midpoint_sam_usd": format(self.midpoint_sam_usd, "f"),
            "target_som_share": format(self.target_som_share, "f"),
            "implied_som_usd": format(self.implied_som_usd, "f"),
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
    velocity_12_contracts: Optional[ParallelVelocityResult] = None
    compounding_24m: Optional[CompoundingGrowthProjection] = None

    def to_dict(self) -> Dict[str, object]:
        out: Dict[str, object] = {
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
        if self.velocity_12_contracts is not None:
            out["velocity_12_contracts"] = self.velocity_12_contracts.to_dict()
        if self.compounding_24m is not None:
            c_dict = self.compounding_24m.to_dict()
            c_dict.pop("trajectory", None)
            out["compounding_24m"] = c_dict
        return out


DEFAULT_SCENARIO_INPUTS: Tuple[Tuple[str, Decimal, Decimal, Decimal], ...] = (
    ("conservative", Decimal("0.20"), Decimal("0.25"), Decimal("1.00")),
    ("base", Decimal("0.35"), Decimal("0.40"), Decimal("1.25")),
    ("partner_led", Decimal("0.40"), Decimal("0.45"), Decimal("2.00")),
)


def model_parallel_contract_velocity(
    target_contracts: int = 12,
    parallel_workers: int = 4,
    serial_infosec_days: Decimal = Decimal("14"),
    serial_scoping_days: Decimal = Decimal("5"),
    serial_ingest_days: Decimal = Decimal("5"),
    serial_delivery_days: Decimal = Decimal("4"),
    parallel_wave_days: Decimal = Decimal("2"),
    parallel_preflight_days: Decimal = Decimal("0.5"),
) -> ParallelVelocityResult:
    """Compare serial bespoke sales/delivery cycles vs. zero-PII parallel Sprint waves."""
    if target_contracts <= 0:
        raise ValueError("target_contracts must be positive")
    if parallel_workers < 1:
        raise ValueError("parallel_workers must be >= 1")
    if parallel_wave_days <= ZERO:
        raise ValueError("parallel_wave_days must be positive")

    serial_per_contract = (
        serial_infosec_days + serial_scoping_days + serial_ingest_days + serial_delivery_days
    )
    serial_total = (Decimal(target_contracts) * serial_per_contract).quantize(
        Q2, rounding=ROUND_HALF_UP
    )
    waves = math.ceil(target_contracts / parallel_workers)
    # Local anonymize + standardized SOW collapses InfoSec/scoping into initial 0.5d preflight + wave SLA
    parallel_total = (
        parallel_preflight_days + Decimal(waves) * parallel_wave_days
    ).quantize(Q2, rounding=ROUND_HALF_UP)
    days_saved = (serial_total - parallel_total).quantize(Q2, rounding=ROUND_HALF_UP)
    multiplier = (serial_total / parallel_total).quantize(Q2, rounding=ROUND_HALF_UP)
    rate_serial = (DAYS_PER_MONTH / serial_per_contract).quantize(Q2, rounding=ROUND_HALF_UP)
    # Capacity in a 30-day month at wave cadence
    monthly_waves = DAYS_PER_MONTH / parallel_wave_days
    rate_parallel = (monthly_waves * Decimal(parallel_workers)).quantize(Q2, rounding=ROUND_HALF_UP)

    return ParallelVelocityResult(
        target_contracts=target_contracts,
        parallel_workers=parallel_workers,
        waves_required=waves,
        serial_days_to_target=serial_total,
        parallel_days_to_target=parallel_total,
        days_saved=days_saved,
        velocity_multiplier=multiplier,
        contracts_per_month_serial=rate_serial,
        contracts_per_month_parallel=rate_parallel,
    )


def project_compounding_growth(
    months: int = 24,
    parallel_workers: int = 4,
    base_sprints_per_month: Decimal = Decimal("2.5"),
    partner_multiplier: Decimal = Decimal("1.25"),
    sprint_to_retainer_rate: Decimal = Decimal("0.40"),
    retainer_to_enterprise_rate: Decimal = Decimal("0.04"),
    monthly_logo_churn: Decimal = Decimal("0.02"),
    monthly_desk_expansion: Decimal = Decimal("0.035"),
    sprint_fee_usd: Decimal = Decimal("7500"),
    retainer_mrr_usd: Decimal = Decimal("4000"),
    enterprise_mrr_usd: Decimal = Decimal("12000"),
    peer_opt_in_rate: Decimal = Decimal("0.45"),
    peer_flywheel_threshold: Decimal = Decimal("10"),
    peer_flywheel_boost: Decimal = Decimal("0.20"),
) -> CompoundingGrowthProjection:
    """Project compounding recurring revenue with NRR expansion and peer-cohort flywheel."""
    if months < 1:
        raise ValueError("months must be >= 1")
    if parallel_workers < 1:
        raise ValueError("parallel_workers must be >= 1")

    max_monthly_sprints = parallel_workers * 4  # conservative operational wave cap
    active_retainers = ZERO
    active_enterprise = ZERO
    arpa_retainer = retainer_mrr_usd
    cum_peer_digests = ZERO
    cum_sprint_rev = ZERO
    cum_total_rev = ZERO
    peer_moat_month: Optional[int] = None

    trajectory: List[MonthlyGrowthPoint] = []
    for m in range(1, months + 1):
        flywheel_active = cum_peer_digests >= peer_flywheel_threshold
        boost = (ONE + peer_flywheel_boost) if flywheel_active else ONE
        raw_sprints = base_sprints_per_month * partner_multiplier * boost
        sprints = min(
            max_monthly_sprints,
            int(raw_sprints.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        )

        # Retain existing accounts minus churn, add sprint conversions & enterprise upgrades
        retained_retainers = active_retainers * (ONE - monthly_logo_churn)
        new_retainers = Decimal(sprints) * sprint_to_retainer_rate
        upgraded_to_ent = retained_retainers * retainer_to_enterprise_rate
        active_retainers = retained_retainers - upgraded_to_ent + new_retainers
        active_enterprise = active_enterprise * (ONE - monthly_logo_churn * Decimal("0.5")) + upgraded_to_ent

        # Multi-desk / book expansion raises ARPA on retained Tier 2/3 cohorts
        arpa_retainer = arpa_retainer * (ONE + monthly_desk_expansion - monthly_logo_churn)

        cum_peer_digests = cum_peer_digests + (Decimal(sprints) * peer_opt_in_rate)
        if peer_moat_month is None and cum_peer_digests >= peer_flywheel_threshold:
            peer_moat_month = m

        sprint_rev = (Decimal(sprints) * sprint_fee_usd).quantize(Q2, rounding=ROUND_HALF_UP)
        recurring_mrr = (
            active_retainers * arpa_retainer + active_enterprise * enterprise_mrr_usd
        ).quantize(Q2, rounding=ROUND_HALF_UP)
        arr = (recurring_mrr * MONTHS_PER_YEAR).quantize(Q2, rounding=ROUND_HALF_UP)

        cum_sprint_rev = (cum_sprint_rev + sprint_rev).quantize(Q2, rounding=ROUND_HALF_UP)
        cum_total_rev = (cum_total_rev + sprint_rev + recurring_mrr).quantize(Q2, rounding=ROUND_HALF_UP)

        trajectory.append(
            MonthlyGrowthPoint(
                month=m,
                sprints_closed=sprints,
                active_retainers=active_retainers.quantize(Q2, rounding=ROUND_HALF_UP),
                active_enterprise=active_enterprise.quantize(Q2, rounding=ROUND_HALF_UP),
                cumulative_peer_digests=cum_peer_digests.quantize(Q2, rounding=ROUND_HALF_UP),
                peer_flywheel_active=flywheel_active,
                sprint_revenue_usd=sprint_rev,
                recurring_mrr_usd=recurring_mrr,
                arr_run_rate_usd=arr,
            )
        )

    end_pt = trajectory[-1]
    start_mrr = trajectory[0].recurring_mrr_usd
    if len(trajectory) > 1 and start_mrr > ZERO:
        ratio = float(end_pt.recurring_mrr_usd / start_mrr)
        cmgr = Decimal(str((ratio ** (1.0 / (len(trajectory) - 1)) - 1.0) * 100.0)).quantize(
            Q2, rounding=ROUND_HALF_UP
        )
    else:
        cmgr = ZERO

    # Net monthly retention rate compounded over 12 months
    net_monthly_ret = float(ONE + monthly_desk_expansion - monthly_logo_churn)
    nrr_annual = Decimal(str((net_monthly_ret ** 12) * 100.0)).quantize(
        Q2, rounding=ROUND_HALF_UP
    )

    milestones: Dict[str, Optional[int]] = {}
    for target_k in (25, 50, 100):
        target_usd = Decimal(target_k * 1000)
        hit = next((pt.month for pt in trajectory if pt.recurring_mrr_usd >= target_usd), None)
        milestones[f"mrr_{target_k}k_month"] = hit

    return CompoundingGrowthProjection(
        months=months,
        parallel_workers=parallel_workers,
        ending_active_retainers=end_pt.active_retainers,
        ending_enterprise_licenses=end_pt.active_enterprise,
        ending_mrr_usd=end_pt.recurring_mrr_usd,
        ending_arr_usd=end_pt.arr_run_rate_usd,
        cumulative_sprint_revenue_usd=cum_sprint_rev,
        cumulative_total_revenue_usd=cum_total_rev,
        cmgr_pct=cmgr,
        nrr_annual_pct=nrr_annual,
        peer_moat_unlocked_month=peer_moat_month,
        milestones=milestones,
        trajectory=tuple(trajectory),
    )


def reconcile_market_sizing(
    top_down_tam_usd: Decimal,
    serviceable_fraction: Decimal,
    target_desk_count: int,
    blended_annual_arpu_usd: Decimal,
    target_som_share: Decimal = Decimal("0.05"),
) -> MarketSizingCheck:
    """Reconcile top-down and bottoms-up SAM and flag >30% divergence."""
    if top_down_tam_usd <= ZERO or target_desk_count <= 0 or blended_annual_arpu_usd <= ZERO:
        raise ValueError("TAM, desk count, and ARPU must be strictly positive")
    if not (ZERO < serviceable_fraction <= ONE):
        raise ValueError("serviceable_fraction must be in (0, 1]")

    td_sam = (top_down_tam_usd * serviceable_fraction).quantize(Q2, rounding=ROUND_HALF_UP)
    bu_sam = (Decimal(target_desk_count) * blended_annual_arpu_usd).quantize(
        Q2, rounding=ROUND_HALF_UP
    )
    denom = max(td_sam, bu_sam)
    div = ((abs(td_sam - bu_sam) / denom) if denom > ZERO else ZERO).quantize(
        Q4, rounding=ROUND_HALF_UP
    )
    midpoint = ((td_sam + bu_sam) / Decimal("2")).quantize(Q2, rounding=ROUND_HALF_UP)
    som = (midpoint * target_som_share).quantize(Q2, rounding=ROUND_HALF_UP)
    return MarketSizingCheck(
        top_down_sam_usd=td_sam,
        bottoms_up_sam_usd=bu_sam,
        divergence_ratio=div,
        passes_30pct_threshold=div <= Decimal("0.30"),
        midpoint_sam_usd=midpoint,
        target_som_share=target_som_share.quantize(Q4, rounding=ROUND_HALF_UP),
        implied_som_usd=som,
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

    vel_12 = model_parallel_contract_velocity(target_contracts=12, parallel_workers=parallel_workers)
    comp_24m = project_compounding_growth(
        months=24,
        parallel_workers=parallel_workers,
        sprint_fee_usd=sprint_fee_usd,
        retainer_mrr_usd=monthly_retainer_usd,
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
        velocity_12_contracts=vel_12,
        compounding_24m=comp_24m,
    )


def render_cohort_growth_markdown(report: CohortGrowthReport) -> str:
    """Render a compact Markdown summary of cohort readiness, parallel velocity, and growth."""
    lines = [
        "## Parallel-Contract Cohort & Growth Model (`model_estimate`)",
        "",
        "> **Disclaimer:** Scenario revenue, NRR, and velocity figures below are modeled "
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
    ]
    if report.velocity_12_contracts is not None:
        v = report.velocity_12_contracts
        lines.append(
            f"| Time to 12 contracts (serial vs. parallel) | {v.serial_days_to_target}d -> {v.parallel_days_to_target}d ({v.velocity_multiplier}x faster) |"
        )
    if report.compounding_24m is not None:
        c = report.compounding_24m
        lines.append(
            f"| 24-month modeled ARR / NRR / CMGR | ${c.ending_arr_usd} ARR | {c.nrr_annual_pct}% NRR | {c.cmgr_pct}% CMGR |"
        )

    lines += [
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
