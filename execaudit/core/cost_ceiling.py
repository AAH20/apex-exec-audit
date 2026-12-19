"""Fail-closed strategy cost-ceiling gate.

Follows apex-quant verdict ordering: KILLED > UNMEASURED > MARGINAL > CLEAR.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional

from execaudit.models import (
    CeilingEvaluation,
    CeilingVerdict,
    CostCeilingSpec,
    LPMetrics,
)


def evaluate_cost_ceiling(
    spec: CostCeilingSpec,
    round_trips_observed: int,
    realized_all_in_pips_rt: Optional[Decimal],
    reject_rate: Decimal,
    excess_cost_usd_vs_best_lp: Decimal,
) -> CeilingEvaluation:
    """Evaluate a book against its certified execution-quality ceiling."""
    if realized_all_in_pips_rt is not None and realized_all_in_pips_rt > spec.breakeven_ir_pips_rt:
        gap = realized_all_in_pips_rt - spec.breakeven_ir_pips_rt
        return CeilingEvaluation(
            book_id=spec.book_id,
            symbol=spec.symbol,
            verdict=CeilingVerdict.KILLED,
            reason=(
                f"realized_cost_{realized_all_in_pips_rt:.4f}_exceeds_breakeven_"
                f"{spec.breakeven_ir_pips_rt:.4f}_pips_rt"
            ),
            round_trips_observed=round_trips_observed,
            realized_all_in_pips_rt=realized_all_in_pips_rt,
            breakeven_ir_pips_rt=spec.breakeven_ir_pips_rt,
            ci_lower_pips_rt=spec.ci_lower_pips_rt,
            working_margin_pips_rt=spec.working_margin_pips_rt,
            gap_vs_breakeven_pips_rt=gap,
            reject_rate=reject_rate,
            max_reject_rate=spec.max_reject_rate,
            excess_cost_usd_vs_best_lp=excess_cost_usd_vs_best_lp,
        )

    if round_trips_observed < spec.min_round_trips or realized_all_in_pips_rt is None:
        return CeilingEvaluation(
            book_id=spec.book_id,
            symbol=spec.symbol,
            verdict=CeilingVerdict.UNMEASURED,
            reason=(
                f"insufficient_sample_{round_trips_observed}_below_min_{spec.min_round_trips}"
                if realized_all_in_pips_rt is not None
                else "missing_arrival_reference_quotes_for_realized_cost"
            ),
            round_trips_observed=round_trips_observed,
            realized_all_in_pips_rt=realized_all_in_pips_rt,
            breakeven_ir_pips_rt=spec.breakeven_ir_pips_rt,
            ci_lower_pips_rt=spec.ci_lower_pips_rt,
            working_margin_pips_rt=spec.working_margin_pips_rt,
            gap_vs_breakeven_pips_rt=(
                realized_all_in_pips_rt - spec.breakeven_ir_pips_rt
                if realized_all_in_pips_rt is not None
                else None
            ),
            reject_rate=reject_rate,
            max_reject_rate=spec.max_reject_rate,
            excess_cost_usd_vs_best_lp=excess_cost_usd_vs_best_lp,
        )

    gap = realized_all_in_pips_rt - spec.breakeven_ir_pips_rt
    if reject_rate > spec.max_reject_rate:
        return CeilingEvaluation(
            book_id=spec.book_id,
            symbol=spec.symbol,
            verdict=CeilingVerdict.MARGINAL,
            reason=(
                f"reject_rate_{reject_rate:.4f}_exceeds_budget_{spec.max_reject_rate:.4f}"
            ),
            round_trips_observed=round_trips_observed,
            realized_all_in_pips_rt=realized_all_in_pips_rt,
            breakeven_ir_pips_rt=spec.breakeven_ir_pips_rt,
            ci_lower_pips_rt=spec.ci_lower_pips_rt,
            working_margin_pips_rt=spec.working_margin_pips_rt,
            gap_vs_breakeven_pips_rt=gap,
            reject_rate=reject_rate,
            max_reject_rate=spec.max_reject_rate,
            excess_cost_usd_vs_best_lp=excess_cost_usd_vs_best_lp,
        )

    if realized_all_in_pips_rt > spec.ci_lower_pips_rt:
        return CeilingEvaluation(
            book_id=spec.book_id,
            symbol=spec.symbol,
            verdict=CeilingVerdict.MARGINAL,
            reason=(
                f"clears_point_breakeven_but_exceeds_ci_floor_{spec.ci_lower_pips_rt:.4f}"
            ),
            round_trips_observed=round_trips_observed,
            realized_all_in_pips_rt=realized_all_in_pips_rt,
            breakeven_ir_pips_rt=spec.breakeven_ir_pips_rt,
            ci_lower_pips_rt=spec.ci_lower_pips_rt,
            working_margin_pips_rt=spec.working_margin_pips_rt,
            gap_vs_breakeven_pips_rt=gap,
            reject_rate=reject_rate,
            max_reject_rate=spec.max_reject_rate,
            excess_cost_usd_vs_best_lp=excess_cost_usd_vs_best_lp,
        )

    return CeilingEvaluation(
        book_id=spec.book_id,
        symbol=spec.symbol,
        verdict=CeilingVerdict.CLEAR,
        reason="realized_cost_clears_ci_floor_and_reject_budget",
        round_trips_observed=round_trips_observed,
        realized_all_in_pips_rt=realized_all_in_pips_rt,
        breakeven_ir_pips_rt=spec.breakeven_ir_pips_rt,
        ci_lower_pips_rt=spec.ci_lower_pips_rt,
        working_margin_pips_rt=spec.working_margin_pips_rt,
        gap_vs_breakeven_pips_rt=gap,
        reject_rate=reject_rate,
        max_reject_rate=spec.max_reject_rate,
        excess_cost_usd_vs_best_lp=excess_cost_usd_vs_best_lp,
    )


def default_apex_quant_ceilings() -> List[CostCeilingSpec]:
    """Reference ceilings directly cited from AAH20/apex-quant/docs/EXECUTION_QUALITY_SPEC.md."""
    return [
        CostCeilingSpec(
            book_id="m5_mr",
            symbol="EURUSD",
            gross_edge_pips_rt=Decimal("0.593"),
            breakeven_ir_pips_rt=Decimal("0.743"),
            ci_lower_pips_rt=Decimal("0.317"),
            working_margin_pips_rt=Decimal("0.520"),
            min_round_trips=20,
            max_reject_rate=Decimal("0.05"),
            source_ref="apex-quant/docs/EXECUTION_QUALITY_SPEC.md",
        ),
        CostCeilingSpec(
            book_id="m5_mr",
            symbol="GBPUSD",
            gross_edge_pips_rt=Decimal("0.560"),
            breakeven_ir_pips_rt=Decimal("0.739"),
            ci_lower_pips_rt=Decimal("0.241"),
            working_margin_pips_rt=Decimal("0.450"),
            min_round_trips=20,
            max_reject_rate=Decimal("0.05"),
            source_ref="apex-quant/docs/EXECUTION_QUALITY_SPEC.md",
        ),
        CostCeilingSpec(
            book_id="m5_mr",
            symbol="USDCHF",
            gross_edge_pips_rt=Decimal("0.563"),
            breakeven_ir_pips_rt=Decimal("0.733"),
            ci_lower_pips_rt=Decimal("0.347"),
            working_margin_pips_rt=Decimal("0.510"),
            min_round_trips=20,
            max_reject_rate=Decimal("0.05"),
            source_ref="apex-quant/docs/EXECUTION_QUALITY_SPEC.md",
        ),
    ]
