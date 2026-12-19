"""Independent pure-stdlib Decimal recomputation oracle.

Intentionally shares zero math or aggregation helpers with execaudit.core.tca.
Recomputes per-LP fill counts, reject counts, USD notional, realized cost USD,
and all-in bps/pips round-trip figures from raw OrderEvents and QuoteTicks.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from execaudit.models import AuditFindings, EventKind, OrderEvent, QuoteTick, Side


@dataclass(frozen=True)
class OracleCheckResult:
    passed: bool
    mismatches: Tuple[str, ...]
    lps_checked: int
    fills_recomputed: int

    def to_dict(self) -> Dict[str, object]:
        return {
            "passed": self.passed,
            "mismatches": list(self.mismatches),
            "lps_checked": self.lps_checked,
            "fills_recomputed": self.fills_recomputed,
        }


def _find_prev_quote(
    ticks_by_sym: Dict[str, List[QuoteTick]], sym: str, ts_ns: int
) -> Optional[QuoteTick]:
    rows = ticks_by_sym.get(sym, [])
    best: Optional[QuoteTick] = None
    for row in rows:
        if row.timestamp_ns <= ts_ns:
            best = row
        else:
            break
    if best is None or ts_ns - best.timestamp_ns > 5_000_000_000:
        return None
    return best


def verify_findings_with_oracle(
    events: List[OrderEvent],
    findings: AuditFindings,
    quotes: Optional[List[QuoteTick]] = None,
    usd_tolerance: Decimal = Decimal("0.02"),
    rate_tolerance: Decimal = Decimal("0.0005"),
) -> OracleCheckResult:
    """Recompute every core metric independently and report any discrepancy."""
    ticks_by_sym: Dict[str, List[QuoteTick]] = {}
    if quotes:
        for q in quotes:
            ticks_by_sym.setdefault(q.symbol, []).append(q)
        for sym in ticks_by_sym:
            ticks_by_sym[sym].sort(key=lambda r: r.timestamp_ns)

    # Naive dictionary accumulation
    lp_fill_cnt: Dict[str, int] = {}
    lp_rej_cnt: Dict[str, int] = {}
    lp_notional: Dict[str, Decimal] = {}
    lp_cost_usd: Dict[str, Decimal] = {}
    lp_pip_w: Dict[str, Decimal] = {}
    lp_orders: Dict[str, set] = {}

    fills_recomputed = 0
    for ev in events:
        lp = ev.venue_lp
        lp_orders.setdefault(lp, set()).add(ev.cl_ord_id)
        if ev.kind is EventKind.REJECT:
            lp_rej_cnt[lp] = lp_rej_cnt.get(lp, 0) + 1
            continue
        if ev.kind not in (EventKind.FILL, EventKind.PARTIAL_FILL):
            continue

        fills_recomputed += 1
        lp_fill_cnt[lp] = lp_fill_cnt.get(lp, 0) + 1
        n_usd = ev.exec_qty * ev.price * ev.quote_to_usd
        p_val = ev.exec_qty * ev.pip_size * ev.quote_to_usd
        lp_notional[lp] = lp_notional.get(lp, Decimal("0")) + n_usd
        lp_cost_usd[lp] = lp_cost_usd.get(lp, Decimal("0")) + ev.commission_usd + ev.financing_usd

        mid = ev.arrival_mid
        if mid is None and ticks_by_sym:
            q = _find_prev_quote(ticks_by_sym, ev.symbol, ev.timestamp_ns)
            if q is not None:
                mid = (q.bid + q.ask) / Decimal("2")
        if mid is None:
            continue

        direction = Decimal("1") if ev.side is Side.BUY else Decimal("-1")
        shortfall_usd = direction * (ev.price - mid) * ev.exec_qty * ev.quote_to_usd
        lp_cost_usd[lp] = lp_cost_usd.get(lp, Decimal("0")) + shortfall_usd
        lp_pip_w[lp] = lp_pip_w.get(lp, Decimal("0")) + p_val

    mismatches: List[str] = []
    if len(events) != findings.total_events:
        mismatches.append(f"total_events:{len(events)}!={findings.total_events}")
    if fills_recomputed != findings.total_fills:
        mismatches.append(f"total_fills:{fills_recomputed}!={findings.total_fills}")

    findings_map = {lp.venue_lp: lp for lp in findings.lp_metrics}
    all_lps = set(lp_orders.keys()) | set(findings_map.keys())
    oracle_total_usd = Decimal("0")

    for lp in sorted(all_lps):
        if lp not in findings_map:
            mismatches.append(f"missing_lp_in_findings:{lp}")
            continue
        f_lp = findings_map[lp]
        exp_fills = lp_fill_cnt.get(lp, 0)
        got_fills = f_lp.fills_count + f_lp.partial_fills_count
        if exp_fills != got_fills:
            mismatches.append(f"{lp}:fills:{exp_fills}!={got_fills}")

        exp_rej = lp_rej_cnt.get(lp, 0)
        if exp_rej != f_lp.rejects_count:
            mismatches.append(f"{lp}:rejects:{exp_rej}!={f_lp.rejects_count}")

        exp_notional = lp_notional.get(lp, Decimal("0")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if abs(exp_notional - f_lp.filled_notional_usd) > usd_tolerance:
            mismatches.append(f"{lp}:notional_usd:{exp_notional}!={f_lp.filled_notional_usd}")

        exp_cost = lp_cost_usd.get(lp, Decimal("0")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        oracle_total_usd += lp_cost_usd.get(lp, Decimal("0"))
        if abs(exp_cost - f_lp.total_cost_usd) > usd_tolerance:
            mismatches.append(f"{lp}:total_cost_usd:{exp_cost}!={f_lp.total_cost_usd}")

        if lp_pip_w.get(lp, Decimal("0")) > Decimal("0"):
            exp_pips_rt = (
                Decimal("2") * lp_cost_usd[lp] / lp_pip_w[lp]
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if abs(exp_pips_rt - f_lp.all_in_pips_per_rt) > rate_tolerance:
                mismatches.append(f"{lp}:all_in_pips_rt:{exp_pips_rt}!={f_lp.all_in_pips_per_rt}")

        if lp_notional.get(lp, Decimal("0")) > Decimal("0"):
            exp_bps_rt = (
                Decimal("2") * lp_cost_usd[lp] / lp_notional[lp] * Decimal("10000")
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if abs(exp_bps_rt - f_lp.all_in_bps_per_rt) > rate_tolerance:
                mismatches.append(f"{lp}:all_in_bps_rt:{exp_bps_rt}!={f_lp.all_in_bps_per_rt}")

    exp_total_q = oracle_total_usd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if abs(exp_total_q - findings.total_realized_cost_usd) > usd_tolerance:
        mismatches.append(
            f"global:total_cost_usd:{exp_total_q}!={findings.total_realized_cost_usd}"
        )

    return OracleCheckResult(
        passed=len(mismatches) == 0,
        mismatches=tuple(mismatches),
        lps_checked=len(all_lps),
        fills_recomputed=fills_recomputed,
    )
