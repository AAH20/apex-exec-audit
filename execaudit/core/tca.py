"""Decimal-exact TCA engine, multi-horizon markout scorer, and LP leakage ranker.

All monetary and pip calculations use decimal.Decimal exclusively.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from execaudit.core.cost_ceiling import evaluate_cost_ceiling
from execaudit.core.lifecycle import is_last_look_reject, reconcile_lifecycle
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import (
    AuditFindings,
    CeilingEvaluation,
    ClockSpec,
    CostCeilingSpec,
    EventKind,
    LPMetrics,
    MarkoutResult,
    OrderEvent,
    Side,
)

PROFILE_ID = "apex.execaudit.tca@0.1"
DEFAULT_MARKOUT_HORIZONS_MS: Tuple[int, ...] = (50, 250, 1000, 5000, 60000)
Q8 = Decimal("0.00000001")
Q6 = Decimal("0.000001")
Q4 = Decimal("0.0001")
Q2 = Decimal("0.01")
ZERO = Decimal("0")
TWO = Decimal("2")
TEN_THOUSAND = Decimal("10000")
DAYS_PER_MONTH = Decimal("30")
NS_PER_DAY = Decimal("86400000000000")


def _q(val: Decimal, prec: Decimal = Q6) -> Decimal:
    return val.quantize(prec, rounding=ROUND_HALF_UP)


def _resolve_arrival(
    ev: OrderEvent, quote_tape: Optional[QuoteTape]
) -> Tuple[Optional[Decimal], Optional[Decimal]]:
    mid = ev.arrival_mid
    spread = ev.arrival_spread_price
    if (mid is None or spread is None) and quote_tape is not None:
        q = quote_tape.at_or_before(ev.symbol, ev.timestamp_ns)
        if q is not None:
            if mid is None:
                mid = q.mid
            if spread is None:
                spread = q.spread
    return mid, spread


def _compute_markouts(
    fills: List[OrderEvent],
    clock: ClockSpec,
    quote_tape: Optional[QuoteTape],
    horizons_ms: Tuple[int, ...],
) -> Tuple[MarkoutResult, ...]:
    results: List[MarkoutResult] = []
    for h_ms in horizons_ms:
        ok, reason = clock.can_measure_horizon_ms(h_ms)
        if not ok:
            results.append(
                MarkoutResult(
                    horizon_ms=h_ms,
                    status="UNMEASURED",
                    reason=reason,
                    sample_count=0,
                    mean_pips=None,
                    mean_bps=None,
                )
            )
            continue
        if quote_tape is None or len(quote_tape) == 0:
            results.append(
                MarkoutResult(
                    horizon_ms=h_ms,
                    status="UNMEASURED",
                    reason="no_reference_quote_tape",
                    sample_count=0,
                    mean_pips=None,
                    mean_bps=None,
                )
            )
            continue

        h_ns = h_ms * 1_000_000
        weighted_pips = ZERO
        weighted_bps = ZERO
        weight_pip_sum = ZERO
        weight_notional_sum = ZERO
        count = 0
        for ev in fills:
            q_fut = quote_tape.at_or_after(ev.symbol, ev.timestamp_ns + h_ns)
            if q_fut is None:
                continue
            diff = ev.side.sign * (q_fut.mid - ev.price)
            pip_val_usd = ev.exec_qty * ev.pip_size * ev.quote_to_usd
            notional_usd = ev.exec_qty * ev.price * ev.quote_to_usd
            if pip_val_usd <= ZERO or notional_usd <= ZERO:
                continue
            markout_pips = diff / ev.pip_size
            markout_bps = (diff / ev.price) * TEN_THOUSAND
            weighted_pips += markout_pips * pip_val_usd
            weight_pip_sum += pip_val_usd
            weighted_bps += markout_bps * notional_usd
            weight_notional_sum += notional_usd
            count += 1

        if count == 0:
            results.append(
                MarkoutResult(
                    horizon_ms=h_ms,
                    status="UNMEASURED",
                    reason="no_reference_quotes_in_horizon_window",
                    sample_count=0,
                    mean_pips=None,
                    mean_bps=None,
                )
            )
            continue

        results.append(
            MarkoutResult(
                horizon_ms=h_ms,
                status="measured",
                reason="ok",
                sample_count=count,
                mean_pips=_q(weighted_pips / weight_pip_sum, Q4),
                mean_bps=_q(weighted_bps / weight_notional_sum, Q4),
            )
        )
    return tuple(results)


def _estimate_reject_opp_cost_usd(
    rejects: List[OrderEvent],
    clock: ClockSpec,
    quote_tape: Optional[QuoteTape],
    horizon_ms: int = 1000,
) -> Decimal:
    ok, _ = clock.can_measure_horizon_ms(horizon_ms)
    if not ok or quote_tape is None or len(quote_tape) == 0:
        return ZERO
    h_ns = horizon_ms * 1_000_000
    total = ZERO
    for ev in rejects:
        ref_mid, _ = _resolve_arrival(ev, quote_tape)
        if ref_mid is None:
            continue
        q_fut = quote_tape.at_or_after(ev.symbol, ev.timestamp_ns + h_ns)
        if q_fut is None:
            continue
        adverse_move = ev.side.sign * (q_fut.mid - ref_mid)
        if adverse_move > ZERO:
            total += adverse_move * ev.order_qty * ev.quote_to_usd
    return _q(total, Q2)


def run_tca_audit(
    events: List[OrderEvent],
    clock: ClockSpec,
    quote_tape: Optional[QuoteTape] = None,
    ceilings: Optional[List[CostCeilingSpec]] = None,
    horizons_ms: Tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    last_look_threshold_ms: Decimal = Decimal("25"),
) -> AuditFindings:
    """Run full read-only Decimal TCA, markout scoring, LP ranking, and ceiling gating."""
    limitations: List[str] = [
        "read_only_historical_audit_no_live_order_routing",
        "reject_opportunity_cost_uses_1s_mid_move_proxy_when_quotes_and_clock_allow",
    ]
    if not clock.calibrated:
        limitations.append("clock_not_externally_calibrated_treat_sub_second_boundaries_as_nominal")

    summaries, anomalies = reconcile_lifecycle(events, last_look_threshold_ms=last_look_threshold_ms)
    if quote_tape is not None and quote_tape.frozen_quote_blocks > 0:
        limitations.append(
            f"frozen_quote_blocks_detected:{quote_tape.frozen_quote_blocks}:"
            f"{','.join(quote_tape.frozen_symbols)}"
        )

    events_by_lp: Dict[str, List[OrderEvent]] = {}
    orders_by_lp: Dict[str, int] = {}
    for ev in events:
        events_by_lp.setdefault(ev.venue_lp, []).append(ev)
    for summary in summaries.values():
        orders_by_lp[summary.venue_lp] = orders_by_lp.get(summary.venue_lp, 0) + 1

    lp_results: List[LPMetrics] = []
    missing_ref_fills = 0
    total_realized_cost_usd = ZERO
    total_reject_opp_usd = ZERO

    # Book+symbol accumulators for cost-ceiling evaluation
    bs_pip_weight: Dict[Tuple[str, str], Decimal] = {}
    bs_cost_usd: Dict[Tuple[str, str], Decimal] = {}
    bs_fill_notional: Dict[Tuple[str, str], Decimal] = {}
    bs_fills_count: Dict[Tuple[str, str], int] = {}
    bs_orders_count: Dict[Tuple[str, str], int] = {}
    bs_rejects_count: Dict[Tuple[str, str], int] = {}
    bs_lp_cost_ratio: Dict[Tuple[str, str], Dict[str, List[Decimal]]] = {}

    for summary in summaries.values():
        key = (summary.book_id, summary.symbol)
        bs_orders_count[key] = bs_orders_count.get(key, 0) + 1
        if summary.reject_events > 0:
            bs_rejects_count[key] = bs_rejects_count.get(key, 0) + 1

    for lp, lp_events in sorted(events_by_lp.items()):
        fills = [e for e in lp_events if e.is_fill]
        full_fills = [e for e in lp_events if e.kind is EventKind.FILL]
        partial_fills = [e for e in lp_events if e.kind is EventKind.PARTIAL_FILL]
        rejects = [e for e in lp_events if e.kind is EventKind.REJECT]
        cancels = [e for e in lp_events if e.kind is EventKind.CANCEL]

        buy_orders = len({e.cl_ord_id for e in lp_events if e.side is Side.BUY})
        sell_orders = len({e.cl_ord_id for e in lp_events if e.side is Side.SELL})
        buy_rejects = len({e.cl_ord_id for e in rejects if e.side is Side.BUY})
        sell_rejects = len({e.cl_ord_id for e in rejects if e.side is Side.SELL})
        orders_submitted = max(orders_by_lp.get(lp, 0), len({e.cl_ord_id for e in lp_events}))

        reject_rate = Decimal(len(rejects)) / Decimal(orders_submitted) if orders_submitted > 0 else ZERO
        buy_rr = Decimal(buy_rejects) / Decimal(buy_orders) if buy_orders > 0 else ZERO
        sell_rr = Decimal(sell_rejects) / Decimal(sell_orders) if sell_orders > 0 else ZERO
        asym = abs(buy_rr - sell_rr)

        filled_notional = ZERO
        pip_weight_sum = ZERO
        half_spread_usd_sum = ZERO
        slippage_usd_sum = ZERO
        comm_usd_sum = ZERO
        fin_usd_sum = ZERO
        lat_sum = ZERO
        lat_count = 0

        for ev in fills:
            notional = ev.exec_qty * ev.price * ev.quote_to_usd
            pip_val = ev.exec_qty * ev.pip_size * ev.quote_to_usd
            filled_notional += notional
            comm_usd_sum += ev.commission_usd
            fin_usd_sum += ev.financing_usd
            if ev.latency_ms is not None:
                lat_sum += ev.latency_ms
                lat_count += 1

            mid, spread = _resolve_arrival(ev, quote_tape)
            if mid is None:
                missing_ref_fills += 1
                continue
            half_sp_price = (spread / TWO) if spread is not None else ZERO
            is_price = ev.side.sign * (ev.price - mid)
            hs_usd = (half_sp_price / ev.pip_size) * pip_val
            sl_usd = ((is_price - half_sp_price) / ev.pip_size) * pip_val

            half_spread_usd_sum += hs_usd
            slippage_usd_sum += sl_usd
            pip_weight_sum += pip_val

            fill_total_usd = hs_usd + sl_usd + ev.commission_usd + ev.financing_usd
            key = (ev.book_id, ev.symbol)
            bs_pip_weight[key] = bs_pip_weight.get(key, ZERO) + pip_val
            bs_cost_usd[key] = bs_cost_usd.get(key, ZERO) + fill_total_usd
            bs_fill_notional[key] = bs_fill_notional.get(key, ZERO) + notional
            bs_fills_count[key] = bs_fills_count.get(key, 0) + 1
            entry = bs_lp_cost_ratio.setdefault(key, {}).setdefault(lp, [ZERO, ZERO])
            entry[0] += fill_total_usd
            entry[1] += pip_val

        lp_total_cost = half_spread_usd_sum + slippage_usd_sum + comm_usd_sum + fin_usd_sum
        total_realized_cost_usd += lp_total_cost

        if pip_weight_sum > ZERO:
            hs_pips = half_spread_usd_sum / pip_weight_sum
            sl_pips = slippage_usd_sum / pip_weight_sum
            cm_pips = comm_usd_sum / pip_weight_sum
            fn_pips = fin_usd_sum / pip_weight_sum
            all_in_rt = TWO * (hs_pips + sl_pips + cm_pips + fn_pips)
        else:
            hs_pips = sl_pips = cm_pips = fn_pips = all_in_rt = ZERO

        all_in_bps_rt = (
            TWO * (lp_total_cost / filled_notional) * TEN_THOUSAND
            if filled_notional > ZERO
            else ZERO
        )
        ll_count = sum(1 for r in rejects if is_last_look_reject(r, last_look_threshold_ms))
        opp_cost = _estimate_reject_opp_cost_usd(rejects, clock, quote_tape)
        total_reject_opp_usd += opp_cost
        markouts = _compute_markouts(fills, clock, quote_tape, horizons_ms)

        lp_results.append(
            LPMetrics(
                venue_lp=lp,
                orders_submitted=orders_submitted,
                fills_count=len(full_fills),
                partial_fills_count=len(partial_fills),
                rejects_count=len(rejects),
                cancels_count=len(cancels),
                reject_rate=_q(reject_rate, Q6),
                buy_reject_rate=_q(buy_rr, Q6),
                sell_reject_rate=_q(sell_rr, Q6),
                reject_asymmetry=_q(asym, Q6),
                filled_notional_usd=_q(filled_notional, Q2),
                half_spread_pips_per_side=_q(hs_pips, Q4),
                slippage_pips_per_side=_q(sl_pips, Q4),
                commission_pips_per_side=_q(cm_pips, Q4),
                financing_pips_per_side=_q(fn_pips, Q4),
                all_in_pips_per_rt=_q(all_in_rt, Q4),
                all_in_bps_per_rt=_q(all_in_bps_rt, Q4),
                total_cost_usd=_q(lp_total_cost, Q2),
                last_look_reject_count=ll_count,
                estimated_reject_opp_cost_usd=opp_cost,
                mean_ack_latency_ms=_q(lat_sum / Decimal(lat_count), Q4) if lat_count > 0 else None,
                markouts=markouts,
            )
        )

    if missing_ref_fills > 0:
        limitations.append(f"fills_missing_arrival_reference:{missing_ref_fills}")

    # Rank LPs by lowest all_in_bps_per_rt (only LPs with fills)
    active_lps = [lp for lp in lp_results if (lp.fills_count + lp.partial_fills_count) > 0]
    best_lp: Optional[str] = None
    worst_lp: Optional[str] = None
    excess_vs_best_usd = ZERO
    if active_lps:
        best_lp_obj = min(active_lps, key=lambda x: x.all_in_bps_per_rt)
        worst_lp_obj = max(active_lps, key=lambda x: x.all_in_bps_per_rt)
        best_lp = best_lp_obj.venue_lp
        worst_lp = worst_lp_obj.venue_lp
        best_bps_per_side = best_lp_obj.all_in_bps_per_rt / TWO
        for lp_obj in active_lps:
            lp_bps_per_side = lp_obj.all_in_bps_per_rt / TWO
            diff_bps = lp_bps_per_side - best_bps_per_side
            if diff_bps > ZERO:
                excess_vs_best_usd += (diff_bps / TEN_THOUSAND) * lp_obj.filled_notional_usd

    # Observation span in days
    if events:
        min_ts = min(e.timestamp_ns for e in events)
        max_ts = max(e.timestamp_ns for e in events)
        span_days = max(Decimal("1"), Decimal(max_ts - min_ts) / NS_PER_DAY)
    else:
        span_days = Decimal("1")
    monthly_leakage = _q((excess_vs_best_usd / span_days) * DAYS_PER_MONTH, Q2)

    # Cost-ceiling evaluations
    ceiling_evals: List[CeilingEvaluation] = []
    if ceilings:
        for spec in ceilings:
            key = (spec.book_id, spec.symbol)
            pw = bs_pip_weight.get(key, ZERO)
            cost = bs_cost_usd.get(key, ZERO)
            fills_n = bs_fills_count.get(key, 0)
            orders_n = bs_orders_count.get(key, 0)
            rejects_n = bs_rejects_count.get(key, 0)
            rr = Decimal(rejects_n) / Decimal(orders_n) if orders_n > 0 else ZERO
            # Approximate round trips = fills / 2
            rt_count = fills_n // 2
            realized_rt = _q(TWO * (cost / pw), Q4) if pw > ZERO else None

            book_excess = ZERO
            lp_map = bs_lp_cost_ratio.get(key, {})
            if len(lp_map) >= 2:
                best_ratio = min((c / p) for c, p in lp_map.values() if p > ZERO)
                for c, p in lp_map.values():
                    if p > ZERO:
                        delta = (c / p) - best_ratio
                        if delta > ZERO:
                            book_excess += delta * p

            ceiling_evals.append(
                evaluate_cost_ceiling(
                    spec=spec,
                    round_trips_observed=rt_count,
                    realized_all_in_pips_rt=realized_rt,
                    reject_rate=_q(rr, Q6),
                    excess_cost_usd_vs_best_lp=_q(book_excess, Q2),
                )
            )

    total_fills = sum(1 for e in events if e.is_fill)
    total_rejects = sum(1 for e in events if e.kind is EventKind.REJECT)
    total_cancels = sum(1 for e in events if e.kind is EventKind.CANCEL)

    return AuditFindings(
        profile=PROFILE_ID,
        clock=clock,
        total_events=len(events),
        total_orders=len(summaries),
        total_fills=total_fills,
        total_rejects=total_rejects,
        total_cancels=total_cancels,
        frozen_quote_blocks=quote_tape.frozen_quote_blocks if quote_tape is not None else 0,
        anomalies=tuple(sorted(anomalies)),
        lp_metrics=tuple(sorted(lp_results, key=lambda x: x.all_in_bps_per_rt)),
        ceiling_evaluations=tuple(ceiling_evals),
        total_realized_cost_usd=_q(total_realized_cost_usd, Q2),
        total_estimated_reject_opp_cost_usd=_q(total_reject_opp_usd, Q2),
        best_lp=best_lp,
        worst_lp=worst_lp,
        estimated_monthly_leakage_vs_best_lp_usd=monthly_leakage,
        observation_span_days=_q(span_days, Q2),
        limitations=tuple(limitations),
    )
