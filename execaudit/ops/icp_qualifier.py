"""Deterministic ICP qualification, buyer-persona attraction, and parallel-close planner.

Evaluates observed AuditFindings and conservative RoutingScenario estimates
against Kotler-style measurable, substantial, actionable, and clock-readiness
gates to route each prospect to the fastest contractable tier without manual
scoping overhead, while generating role-specific champion hooks and a
standardized parallel Mutual Action Plan (MAP).

Pure Python 3.11+ standard library. Zero external dependencies.
All monetary/ratio math uses Decimal. Modeled values are explicitly tagged.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Dict, List, Optional, Tuple

from execaudit.models import AuditFindings, CeilingVerdict, ClockSource
from execaudit.ops.savings_model import RoutingScenario

ZERO = Decimal("0")
Q2 = Decimal("0.01")
Q1 = Decimal("0.1")
MONTHS_PER_YEAR = Decimal("12")
DAYS_PER_MONTH = Decimal("30")
MILLION = Decimal("1000000")
LEGACY_BASELINE_HOURS = Decimal("672.0")  # 28 calendar days serial scoping + integration


class ICPTier(str, Enum):
    TIER_1_FAST_CLOSE = "TIER_1_FAST_CLOSE"
    TIER_2_MULTI_LP_MONITOR = "TIER_2_MULTI_LP_MONITOR"
    TIER_3_CUSTOM_ENTERPRISE = "TIER_3_CUSTOM_ENTERPRISE"
    ANTI_ICP_SELF_SERVE = "ANTI_ICP_SELF_SERVE"


class ParallelReadiness(str, Enum):
    READY_STANDARD_SOW = "READY_STANDARD_SOW"
    CONDITIONAL_PREFLIGHT = "CONDITIONAL_PREFLIGHT"
    BLOCKED_DATA_FIX = "BLOCKED_DATA_FIX"


class RecommendedSKU(str, Enum):
    TIER_0_OSS_SELF_SERVE = "tier_0_oss_self_serve"
    TIER_1_DIAGNOSTIC_14D = "tier_1_diagnostic_14d"
    TIER_2_CONTINUOUS_RETAINER = "tier_2_continuous_retainer"
    TIER_3_ON_PREM_ENTERPRISE = "tier_3_on_prem_enterprise"


class ICPArchetype(str, Enum):
    POP_MULTI_LP_BROKER = "pop_multi_lp_broker"
    SYSTEMATIC_QUANT_PROP = "systematic_quant_prop"
    AGENCY_BEST_EX_DESK = "agency_best_ex_desk"
    BRIDGE_CHANNEL_MULTIPLIER = "bridge_channel_multiplier"
    RETAIL_OSS_SELF_SERVE = "retail_oss_self_serve"


@dataclass(frozen=True)
class GateCheck:
    gate_id: str
    passed: bool
    score_awarded: int
    max_score: int
    evidence: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "gate_id": self.gate_id,
            "passed": self.passed,
            "score_awarded": self.score_awarded,
            "max_score": self.max_score,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class PersonaHook:
    persona: str
    headline: str
    proof_anchor: str
    objection_preemptor: str
    cta: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "persona": self.persona,
            "headline": self.headline,
            "proof_anchor": self.proof_anchor,
            "objection_preemptor": self.objection_preemptor,
            "cta": self.cta,
        }


@dataclass(frozen=True)
class MutualActionStep:
    window: str
    owner: str
    milestone: str
    exit_artifact: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "window": self.window,
            "owner": self.owner,
            "milestone": self.milestone,
            "exit_artifact": self.exit_artifact,
        }


@dataclass(frozen=True)
class ICPQualification:
    desk_id: str
    icp_tier: ICPTier
    total_score: int
    parallel_readiness: ParallelReadiness
    recommended_sku: RecommendedSKU
    active_lp_count: int
    total_fills: int
    monthly_notional_usd: Decimal
    diagnostic_fee_usd: Decimal
    est_monthly_savings_haircut_usd: Decimal
    est_annual_savings_haircut_usd: Decimal
    value_to_fee_multiple_annual: Decimal
    est_payback_days: Optional[Decimal]
    value_band: str  # "strong_10x_plus" | "viable_3x_to_10x" | "weak_below_3x"
    peer_benchmark_eligible: bool
    partner_white_label_candidate: bool
    gates: Tuple[GateCheck, ...]
    blockers: Tuple[str, ...]
    next_actions: Tuple[str, ...]
    archetype: ICPArchetype = ICPArchetype.POP_MULTI_LP_BROKER
    est_time_to_contract_hours: Decimal = Decimal("48.0")
    cycle_compression_vs_legacy: Decimal = Decimal("14.0")
    persona_hooks: Tuple[PersonaHook, ...] = ()
    mutual_action_plan: Tuple[MutualActionStep, ...] = ()
    champion_brief_md: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "desk_id": self.desk_id,
            "claim_kind": "model_estimate",
            "archetype": self.archetype.value,
            "icp_tier": self.icp_tier.value,
            "total_score": self.total_score,
            "parallel_readiness": self.parallel_readiness.value,
            "recommended_sku": self.recommended_sku.value,
            "active_lp_count": self.active_lp_count,
            "total_fills": self.total_fills,
            "monthly_notional_usd": format(self.monthly_notional_usd, "f"),
            "diagnostic_fee_usd": format(self.diagnostic_fee_usd, "f"),
            "est_monthly_savings_haircut_usd": format(
                self.est_monthly_savings_haircut_usd, "f"
            ),
            "est_annual_savings_haircut_usd": format(
                self.est_annual_savings_haircut_usd, "f"
            ),
            "value_to_fee_multiple_annual": format(
                self.value_to_fee_multiple_annual, "f"
            ),
            "est_payback_days": (
                format(self.est_payback_days, "f")
                if self.est_payback_days is not None
                else None
            ),
            "est_time_to_contract_hours": format(self.est_time_to_contract_hours, "f"),
            "cycle_compression_vs_legacy": format(self.cycle_compression_vs_legacy, "f"),
            "value_band": self.value_band,
            "peer_benchmark_eligible": self.peer_benchmark_eligible,
            "partner_white_label_candidate": self.partner_white_label_candidate,
            "gates": [g.to_dict() for g in self.gates],
            "persona_hooks": [p.to_dict() for p in self.persona_hooks],
            "mutual_action_plan": [m.to_dict() for m in self.mutual_action_plan],
            "blockers": list(self.blockers),
            "next_actions": list(self.next_actions),
            "champion_brief_md": self.champion_brief_md,
        }


def _best_scenario(scenarios: List[RoutingScenario]) -> Optional[RoutingScenario]:
    if not scenarios:
        return None
    return max(scenarios, key=lambda sc: sc.est_monthly_savings_haircut_usd)


def classify_icp_archetype(
    findings: AuditFindings,
    active_lp_count: int,
    monthly_notional: Decimal,
) -> ICPArchetype:
    """Classify a desk into its highest-fit buyer archetype from observed telemetry."""
    if active_lp_count < 2 and monthly_notional < Decimal("10000000"):
        return ICPArchetype.RETAIL_OSS_SELF_SERVE
    has_killed = any(
        ce.verdict is CeilingVerdict.KILLED for ce in findings.ceiling_evaluations
    )
    high_reject = any(lp.reject_rate > Decimal("0.05") for lp in findings.lp_metrics)
    if active_lp_count >= 4 and monthly_notional >= Decimal("100000000"):
        return ICPArchetype.BRIDGE_CHANNEL_MULTIPLIER
    if has_killed and findings.clock.source in (
        ClockSource.EXCHANGE_NS,
        ClockSource.DROPCOPY_MS,
    ):
        return ICPArchetype.SYSTEMATIC_QUANT_PROP
    if active_lp_count >= 2 and high_reject:
        return ICPArchetype.POP_MULTI_LP_BROKER
    if active_lp_count >= 2:
        return ICPArchetype.AGENCY_BEST_EX_DESK
    return ICPArchetype.RETAIL_OSS_SELF_SERVE


def build_parallel_action_plan(
    readiness: ParallelReadiness,
    desk_id: str,
) -> Tuple[Tuple[MutualActionStep, ...], Decimal, Decimal]:
    """Return standardized parallel Mutual Action Plan, close hours, and legacy speedup."""
    if readiness is ParallelReadiness.READY_STANDARD_SOW:
        steps = (
            MutualActionStep(
                window="Hour 0",
                owner=f"{desk_id} Champion + InfoSec",
                milestone="Run local HMAC-SHA256 `anonymize` (zero PII) & sign standard 48h Sprint SOW",
                exit_artifact="anonymized_fills.csv + KEEP_LOCAL_lp_map.json",
            ),
            MutualActionStep(
                window="Hour 12",
                owner="Apex_ExecAudit",
                milestone="Run parallel Decimal TCA, LP last-look attribution & naive oracle cross-check",
                exit_artifact="findings.json + ledger.json",
            ),
            MutualActionStep(
                window="Hour 24",
                owner="Apex_ExecAudit",
                milestone="Generate counterfactual routing scenarios, Atlas v0.1 run.json & HTML packet",
                exit_artifact="TEARSHEET.html + savings_scenarios.json",
            ),
            MutualActionStep(
                window="Hour 48",
                owner="Joint COO / CFO / Dealing",
                milestone="30-minute routing readout; execute LP cap rules & lock Tier 2 CI release gate",
                exit_artifact="LP routing change ticket + Tier 2 Retainer SOW",
            ),
        )
        est_hours = Decimal("48.0")
    elif readiness is ParallelReadiness.CONDITIONAL_PREFLIGHT:
        steps = (
            MutualActionStep(
                window="Hour 0-24",
                owner=f"{desk_id} Ops / Dealing",
                milestone="Resolve pre-flight item (export ms/ns drop-copy clock or extend sample window)",
                exit_artifact="READY_STANDARD_SOW preflight check pass",
            ),
            MutualActionStep(
                window="Hour 24",
                owner="Client + Apex_ExecAudit",
                milestone="Run local `anonymize` & trigger standard parallel Sprint SOW",
                exit_artifact="anonymized_fills.csv + signed Sprint SOW",
            ),
            MutualActionStep(
                window="Hour 48",
                owner="Apex_ExecAudit",
                milestone="Deliver sealed oracle-verified TEARSHEET.html & LP cap simulations",
                exit_artifact="TEARSHEET.html + ledger.json",
            ),
            MutualActionStep(
                window="Hour 72",
                owner="Joint COO / CFO / Dealing",
                milestone="30-minute executive readout & ongoing weekly LP drift monitoring vote",
                exit_artifact="LP cap order + Tier 2 Retainer SOW",
            ),
        )
        est_hours = Decimal("72.0")
    else:
        steps = (
            MutualActionStep(
                window="Self-Serve",
                owner=f"{desk_id} Quant / Engineer",
                milestone="Remediate data blocker using local CLI (`execaudit preflight`) at zero cost",
                exit_artifact="Clean >=20 fill multi-LP log with millisecond/second timestamps",
            ),
            MutualActionStep(
                window="Re-Check",
                owner="Apex_ExecAudit CLI",
                milestone="Re-run `execaudit qualify` to unlock fast-track 48h parallel Sprint SOW",
                exit_artifact="icp_qualification.json (READY_STANDARD_SOW)",
            ),
        )
        est_hours = ZERO

    compression = (
        (LEGACY_BASELINE_HOURS / est_hours).quantize(Q1, rounding=ROUND_HALF_UP)
        if est_hours > ZERO
        else ZERO
    )
    return steps, est_hours, compression


def build_persona_hooks(
    desk_id: str,
    findings: AuditFindings,
    archetype: ICPArchetype,
    value_multiple: Decimal,
    est_monthly_savings: Decimal,
    est_annual_savings: Decimal,
    est_payback_days: Optional[Decimal],
    diagnostic_fee_usd: Decimal,
) -> Tuple[PersonaHook, ...]:
    """Generate role-tailored attraction hooks grounded in observed audit metrics."""
    best_lp = findings.best_lp or "n/a"
    worst_lp = findings.worst_lp or "n/a"
    worst_obj = next((lp for lp in findings.lp_metrics if lp.venue_lp == worst_lp), None)
    worst_rr = (
        f"{(worst_obj.reject_rate * Decimal('100')).quantize(Q2)}%"
        if worst_obj is not None
        else "n/a"
    )
    last_look_n = worst_obj.last_look_reject_count if worst_obj is not None else 0
    killed_syms = [
        ce.symbol for ce in findings.ceiling_evaluations if ce.verdict is CeilingVerdict.KILLED
    ]
    payback_txt = f"{est_payback_days} days" if est_payback_days is not None else "n/a"

    if archetype is ICPArchetype.RETAIL_OSS_SELF_SERVE:
        return (
            PersonaHook(
                persona="Individual Quant / Trader",
                headline=f"Self-serve Decimal TCA & cost-ceiling sanity check for {desk_id}",
                proof_anchor=(
                    f"{findings.total_fills} fills audited locally with independent oracle; "
                    "zero cloud uploads required."
                ),
                objection_preemptor="100% free AGPL-3.0 OSS CLI with zero pip dependencies.",
                cta="Run `python3 -m execaudit.cli preflight` after adding a second LP or ms clock.",
            ),
        )

    dealing_proof = (
        f"Observed monthly leakage vs best LP (`{best_lp}`): "
        f"${findings.estimated_monthly_leakage_vs_best_lp_usd}; worst venue `{worst_lp}` shows "
        f"{worst_rr} reject rate ({last_look_n} last-look rejects) and "
        f"${findings.total_estimated_reject_opp_cost_usd} 1s reject opportunity cost."
    )
    cfo_proof = (
        f"Conservative 25%-haircut LP cap scenario projects ${est_monthly_savings}/mo "
        f"(${est_annual_savings}/yr est., {value_multiple}x the ${diagnostic_fee_usd} sprint fee; "
        f"est. payback {payback_txt})."
    )
    infosec_proof = (
        f"Zero outbound network calls, pure Python 3.11+ stdlib, local HMAC-SHA256 `anonymize` "
        f"(hides LPs/orders/books + optional volume scaling), and SHA-256 ledger verification."
    )
    killed_note = (
        f" {len(killed_syms)} symbol ceiling(s) KILLED ({', '.join(killed_syms[:4])})."
        if killed_syms
        else ""
    )

    return (
        PersonaHook(
            persona="Head of Dealing / Execution",
            headline=f"Pinpoint toxic LP last-look & slippage cost across {len(findings.lp_metrics)} venues.{killed_note}",
            proof_anchor=dealing_proof,
            objection_preemptor=(
                "Read-only post-trade analysis: zero FIX order routing, zero EA changes, zero colo."
            ),
            cta="Authorize local `anonymize` export to receive sealed 48h LP cap scenarios.",
        ),
        PersonaHook(
            persona="CFO / Commercial Approver",
            headline=f"Fixed-fee 48h diagnostic with modeled {value_multiple}x annualized savings/fee ratio.",
            proof_anchor=cfo_proof,
            objection_preemptor=(
                "Desk-tier pricing (never per-seat) so Risk, Dealing, and Exec review together at zero extra fee."
            ),
            cta=f"Approve ${diagnostic_fee_usd} Tier 1 sprint (est. payback: {payback_txt}; modeled estimate).",
        ),
        PersonaHook(
            persona="CISO / InfoSec & Legal",
            headline="Pass InfoSec review in 5 minutes with client-side HMAC pseudonymization.",
            proof_anchor=infosec_proof,
            objection_preemptor=(
                "LP names, client order IDs, books, and true notional size never leave your perimeter."
            ),
            cta="Inspect `anonymizer.py` (<110 LOC stdlib) and issue read-only waiver.",
        ),
    )


def render_champion_brief_md(
    desk_id: str,
    archetype: ICPArchetype,
    tier: ICPTier,
    readiness: ParallelReadiness,
    score: int,
    findings: AuditFindings,
    est_monthly_savings: Decimal,
    est_annual_savings: Decimal,
    value_multiple: Decimal,
    est_payback_days: Optional[Decimal],
    diagnostic_fee_usd: Decimal,
    est_hours: Decimal,
) -> str:
    """Create a 10-second forwardable champion business case in Markdown."""
    payback_txt = f"{est_payback_days} days" if est_payback_days is not None else "n/a"
    close_txt = f"{est_hours}h standardized sprint SLA" if est_hours > ZERO else "OSS self-serve lane"
    return "\n".join(
        [
            f"# Executive Champion Brief: {desk_id}",
            "",
            f"- **Qualification (`model_estimate`):** `{tier.value}` ({score}/100) · Archetype: `{archetype.value}` · Readiness: `{readiness.value}`",
            f"- **Observed Execution Pain:** Total realized cost **${findings.total_realized_cost_usd}** over **{findings.observation_span_days}d**; monthly leakage vs `{findings.best_lp or 'n/a'}` = **${findings.estimated_monthly_leakage_vs_best_lp_usd}** (`{findings.worst_lp or 'n/a'}` worst venue).",
            f"- **Conservative Reallocation Upside (25% haircut, `model_estimate`):** **${est_monthly_savings}/mo** (**${est_annual_savings}/yr**), **{value_multiple}x** the **${diagnostic_fee_usd}** diagnostic fee (est. payback: **{payback_txt}**).",
            f"- **Zero-PII InfoSec Model:** Client runs `execaudit anonymize` on-prem before sharing; pure Python stdlib, zero network calls, zero order routing, SHA-256 tamper-evident ledger.",
            f"- **Parallel Close Path:** {close_txt} (`execaudit verify` + `TEARSHEET.html` + `SALES_PACKET.html`).",
        ]
    )


def qualify_icp(
    desk_id: str,
    findings: AuditFindings,
    scenarios: List[RoutingScenario],
    diagnostic_fee_usd: Decimal = Decimal("7500"),
    min_fills_for_sow: int = 100,
    high_notional_monthly_usd: Decimal = Decimal("50000000"),
) -> ICPQualification:
    """Deterministically score a desk's ICP fit, persona hooks, and parallel-contract readiness."""
    if diagnostic_fee_usd <= ZERO:
        raise ValueError("diagnostic_fee_usd must be strictly positive")

    active_lps = [
        lp
        for lp in findings.lp_metrics
        if (lp.fills_count + lp.partial_fills_count) > 0 and lp.filled_notional_usd > ZERO
    ]
    active_lp_count = len(active_lps)
    span_days = max(Decimal("1"), findings.observation_span_days)
    total_notional = sum((lp.filled_notional_usd for lp in active_lps), ZERO)
    monthly_notional = ((total_notional / span_days) * DAYS_PER_MONTH).quantize(
        Q2, rounding=ROUND_HALF_UP
    )

    best_sc = _best_scenario(scenarios)
    est_monthly_savings = (
        best_sc.est_monthly_savings_haircut_usd if best_sc is not None else ZERO
    )
    est_annual_savings = (est_monthly_savings * MONTHS_PER_YEAR).quantize(
        Q2, rounding=ROUND_HALF_UP
    )
    value_multiple = (est_annual_savings / diagnostic_fee_usd).quantize(
        Q2, rounding=ROUND_HALF_UP
    )
    est_payback_days: Optional[Decimal] = (
        (diagnostic_fee_usd / (est_monthly_savings / DAYS_PER_MONTH)).quantize(
            Q1, rounding=ROUND_HALF_UP
        )
        if est_monthly_savings > ZERO
        else None
    )

    if value_multiple >= Decimal("10"):
        value_band = "strong_10x_plus"
    elif value_multiple >= Decimal("3"):
        value_band = "viable_3x_to_10x"
    else:
        value_band = "weak_below_3x"

    # Gate 1: Measurable (sample size & observation integrity) - 20 pts
    has_enough_fills = findings.total_fills >= min_fills_for_sow
    measurable_score = 20 if has_enough_fills else (10 if findings.total_fills >= 20 else 0)
    g_measurable = GateCheck(
        gate_id="measurable_sample",
        passed=has_enough_fills,
        score_awarded=measurable_score,
        max_score=20,
        evidence=f"{findings.total_fills} fills over {span_days} days (target >= {min_fills_for_sow})",
    )

    # Gate 2: Substantial (routing capacity via LP count + notional scale) - 25 pts
    multi_lp = active_lp_count >= 2
    sub_score = 0
    if active_lp_count >= 3:
        sub_score += 15
    elif active_lp_count == 2:
        sub_score += 10
    if monthly_notional >= high_notional_monthly_usd:
        sub_score += 10
    elif monthly_notional >= Decimal("10000000"):
        sub_score += 6
    elif monthly_notional >= Decimal("1000000"):
        sub_score += 2
    g_substantial = GateCheck(
        gate_id="substantial_multi_lp",
        passed=multi_lp and monthly_notional >= Decimal("1000000"),
        score_awarded=sub_score,
        max_score=25,
        evidence=(
            f"{active_lp_count} active LPs; ~${(monthly_notional / MILLION).quantize(Q2)}M/mo filled notional"
        ),
    )

    # Gate 3: Actionable Economic Pain (value vs fee + rejects/killed ceilings) - 30 pts
    killed_count = sum(
        1 for ce in findings.ceiling_evaluations if ce.verdict is CeilingVerdict.KILLED
    )
    high_reject_lp = any(lp.reject_rate > Decimal("0.05") for lp in active_lps)
    pain_score = 0
    if value_multiple >= Decimal("10"):
        pain_score += 20
    elif value_multiple >= Decimal("3"):
        pain_score += 12
    elif est_monthly_savings > ZERO:
        pain_score += 5
    if killed_count > 0:
        pain_score += 5
    if high_reject_lp:
        pain_score += 5
    g_actionable = GateCheck(
        gate_id="actionable_economics",
        passed=value_multiple >= Decimal("3") or killed_count > 0 or high_reject_lp,
        score_awarded=pain_score,
        max_score=30,
        evidence=(
            f"{value_multiple}x est. annual value/fee; {killed_count} KILLED ceilings; "
            f"high_reject_lp={high_reject_lp}"
        ),
    )

    # Gate 4: Clock Readiness (determines sub-second markout eligibility) - 15 pts
    clk = findings.clock.source
    if clk in (ClockSource.EXCHANGE_NS, ClockSource.DROPCOPY_MS):
        clk_score, clk_pass = 15, True
    elif clk is ClockSource.BROKER_SEC:
        clk_score, clk_pass = 8, False
    else:
        clk_score, clk_pass = 0, False
    g_clock = GateCheck(
        gate_id="clock_readiness",
        passed=clk_pass,
        score_awarded=clk_score,
        max_score=15,
        evidence=f"clock={clk.value} (calibrated={findings.clock.calibrated})",
    )

    # Gate 5: Data Cleanliness (zero structural anomalies / low frozen quotes) - 10 pts
    clean = len(findings.anomalies) == 0 and findings.frozen_quote_blocks == 0
    clean_score = 10 if clean else (5 if len(findings.anomalies) == 0 else 0)
    g_clean = GateCheck(
        gate_id="data_cleanliness",
        passed=clean,
        score_awarded=clean_score,
        max_score=10,
        evidence=f"{len(findings.anomalies)} anomalies; {findings.frozen_quote_blocks} frozen quote blocks",
    )

    gates = (g_measurable, g_substantial, g_actionable, g_clock, g_clean)
    total_score = sum(g.score_awarded for g in gates)

    blockers: List[str] = []
    if findings.total_fills < 20:
        blockers.append("insufficient_fills_below_20")
    if active_lp_count < 2:
        blockers.append("single_or_zero_active_lp_no_reallocation_leverage")
    if clk in (ClockSource.BAR_ONLY, ClockSource.UNKNOWN):
        blockers.append(f"clock_{clk.value}_blocks_execution_markouts")
    elif clk is ClockSource.BROKER_SEC:
        blockers.append("clock_broker_sec_limits_sub_second_markouts")
    if findings.anomalies:
        blockers.append(f"{len(findings.anomalies)}_structural_lifecycle_anomalies")
    if findings.frozen_quote_blocks > 0:
        blockers.append(f"{findings.frozen_quote_blocks}_frozen_quote_blocks")

    hard_block = (
        findings.total_fills < 20
        or active_lp_count < 1
        or clk in (ClockSource.BAR_ONLY, ClockSource.UNKNOWN)
        or len(findings.anomalies) > 0
    )
    if hard_block:
        readiness = ParallelReadiness.BLOCKED_DATA_FIX
    elif not g_clock.passed or not g_measurable.passed or active_lp_count < 2 or findings.frozen_quote_blocks > 0:
        readiness = ParallelReadiness.CONDITIONAL_PREFLIGHT
    else:
        readiness = ParallelReadiness.READY_STANDARD_SOW

    # Tier & SKU routing
    if active_lp_count < 2 and monthly_notional < Decimal("10000000"):
        tier = ICPTier.ANTI_ICP_SELF_SERVE
        sku = RecommendedSKU.TIER_0_OSS_SELF_SERVE
    elif active_lp_count >= 3 and monthly_notional >= Decimal("100000000") and total_score >= 70:
        tier = ICPTier.TIER_3_CUSTOM_ENTERPRISE
        sku = RecommendedSKU.TIER_3_ON_PREM_ENTERPRISE
    elif total_score >= 75 and readiness is ParallelReadiness.READY_STANDARD_SOW and value_multiple >= Decimal("3"):
        tier = ICPTier.TIER_1_FAST_CLOSE
        sku = RecommendedSKU.TIER_1_DIAGNOSTIC_14D
    elif active_lp_count >= 2 and total_score >= 50:
        tier = ICPTier.TIER_2_MULTI_LP_MONITOR
        sku = RecommendedSKU.TIER_2_CONTINUOUS_RETAINER
    else:
        tier = ICPTier.ANTI_ICP_SELF_SERVE
        sku = RecommendedSKU.TIER_0_OSS_SELF_SERVE

    actions: List[str] = []
    if readiness is ParallelReadiness.READY_STANDARD_SOW:
        actions.append("Send standardized zero-PII SOW + SALES_PACKET.html for immediate parallel signature.")
    elif readiness is ParallelReadiness.CONDITIONAL_PREFLIGHT:
        actions.append("Run pre-flight remediation (clock upgrade or longer fill window) before SOW start clock.")
    else:
        actions.append("Keep in OSS self-serve lane until drop-copy anomalies/clock blockers are cleared.")

    if tier is ICPTier.TIER_1_FAST_CLOSE and value_multiple >= Decimal("10"):
        actions.append("Anchor 14-day diagnostic fee against 25%-haircut annual savings (>10x ratio).")
    if tier in (ICPTier.TIER_1_FAST_CLOSE, ICPTier.TIER_2_MULTI_LP_MONITOR, ICPTier.TIER_3_CUSTOM_ENTERPRISE):
        actions.append("Offer optional zero-PII peer_digest opt-in during readout to unlock benchmark cohort.")
    if tier is ICPTier.TIER_3_CUSTOM_ENTERPRISE:
        actions.append("Scope custom FIX/SBE adapter and AGPL-exemption commercial on-prem license.")

    archetype = classify_icp_archetype(findings, active_lp_count, monthly_notional)
    map_steps, est_hours, compression = build_parallel_action_plan(readiness, desk_id)
    hooks = build_persona_hooks(
        desk_id=desk_id,
        findings=findings,
        archetype=archetype,
        value_multiple=value_multiple,
        est_monthly_savings=est_monthly_savings,
        est_annual_savings=est_annual_savings,
        est_payback_days=est_payback_days,
        diagnostic_fee_usd=diagnostic_fee_usd,
    )
    brief_md = render_champion_brief_md(
        desk_id=desk_id,
        archetype=archetype,
        tier=tier,
        readiness=readiness,
        score=total_score,
        findings=findings,
        est_monthly_savings=est_monthly_savings,
        est_annual_savings=est_annual_savings,
        value_multiple=value_multiple,
        est_payback_days=est_payback_days,
        diagnostic_fee_usd=diagnostic_fee_usd,
        est_hours=est_hours,
    )

    peer_eligible = findings.total_fills >= 100 and active_lp_count >= 2 and not findings.anomalies
    partner_candidate = active_lp_count >= 3 and readiness is not ParallelReadiness.BLOCKED_DATA_FIX

    return ICPQualification(
        desk_id=desk_id,
        icp_tier=tier,
        total_score=total_score,
        parallel_readiness=readiness,
        recommended_sku=sku,
        active_lp_count=active_lp_count,
        total_fills=findings.total_fills,
        monthly_notional_usd=monthly_notional,
        diagnostic_fee_usd=diagnostic_fee_usd.quantize(Q2, rounding=ROUND_HALF_UP),
        est_monthly_savings_haircut_usd=est_monthly_savings.quantize(Q2, rounding=ROUND_HALF_UP),
        est_annual_savings_haircut_usd=est_annual_savings,
        value_to_fee_multiple_annual=value_multiple,
        est_payback_days=est_payback_days,
        value_band=value_band,
        peer_benchmark_eligible=peer_eligible,
        partner_white_label_candidate=partner_candidate,
        gates=gates,
        blockers=tuple(blockers),
        next_actions=tuple(actions),
        archetype=archetype,
        est_time_to_contract_hours=est_hours,
        cycle_compression_vs_legacy=compression,
        persona_hooks=hooks,
        mutual_action_plan=map_steps,
        champion_brief_md=brief_md,
    )
