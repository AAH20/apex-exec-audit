"""Markdown best-execution and LP leakage report generator.

Clean GFM tables, plain technical language, zero hype tokens, zero non-ASCII dashes.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from typing import List

from execaudit.models import AuditFindings, IntegrityVerdict, ReleaseVerdict
from execaudit.oracle.fault_controls import FaultControlResult
from execaudit.oracle.independent_oracle import OracleCheckResult


def render_markdown_report(
    run_id: str,
    findings: AuditFindings,
    oracle_result: OracleCheckResult,
    fault_results: List[FaultControlResult],
    integrity_verdict: IntegrityVerdict,
    release_verdict: ReleaseVerdict,
    ledger_head: str,
    data_label: str = "synthetic",
) -> str:
    lines: List[str] = [
        f"# Apex_ExecAudit Report: `{run_id}`",
        "",
        f"> **Data classification:** `{data_label}`  ",
        f"> **Profile:** `{findings.profile}`  ",
        f"> **Integrity verdict:** **{integrity_verdict.value}** | **Release verdict:** **{release_verdict.value}**  ",
        f"> **Ledger head SHA-256:** `{ledger_head}`",
        "",
        "## 1. Executive Summary",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Observation span | {findings.observation_span_days} days |",
        f"| Events / Orders / Fills / Rejects | {findings.total_events} / {findings.total_orders} / {findings.total_fills} / {findings.total_rejects} |",
        f"| Total realized execution cost (USD) | ${findings.total_realized_cost_usd} |",
        f"| Estimated reject opportunity cost (1s proxy, USD) | ${findings.total_estimated_reject_opp_cost_usd} |",
        f"| Best / Worst LP (by all-in bps/RT) | `{findings.best_lp or 'n/a'}` / `{findings.worst_lp or 'n/a'}` |",
        f"| Estimated monthly leakage vs best LP (USD) | **${findings.estimated_monthly_leakage_vs_best_lp_usd}** |",
        f"| Clock source / calibrated | `{findings.clock.source.value}` / `{findings.clock.calibrated}` |",
        f"| Data anomalies / frozen quote blocks | {len(findings.anomalies)} / {findings.frozen_quote_blocks} |",
        "",
        "## 2. Liquidity Provider Cost & Reject Attribution",
        "",
        "| LP | Orders | Fills | Rejects | Reject % | Buy/Sell Asym | Half-Spd | Slip | Comm | All-In (pips/RT) | All-In (bps/RT) | Cost (USD) | Last-Look | Reject Opp (USD) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for lp in findings.lp_metrics:
        fills_tot = lp.fills_count + lp.partial_fills_count
        rr_pct = f"{lp.reject_rate * 100:.2f}%"
        asym_pct = f"{lp.reject_asymmetry * 100:.2f}%"
        lines.append(
            f"| `{lp.venue_lp}` | {lp.orders_submitted} | {fills_tot} | {lp.rejects_count} | "
            f"{rr_pct} | {asym_pct} | {lp.half_spread_pips_per_side} | {lp.slippage_pips_per_side} | "
            f"{lp.commission_pips_per_side} | **{lp.all_in_pips_per_rt}** | {lp.all_in_bps_per_rt} | "
            f"${lp.total_cost_usd} | {lp.last_look_reject_count} | ${lp.estimated_reject_opp_cost_usd} |"
        )

    lines.extend([
        "",
        "## 3. Multi-Horizon Post-Fill Markouts (pips, + = move in order direction)",
        "",
        "| LP | +50ms | +250ms | +1s | +5s | +60s |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for lp in findings.lp_metrics:
        by_h = {m.horizon_ms: m for m in lp.markouts}
        cells = []
        for h in (50, 250, 1000, 5000, 60000):
            m = by_h.get(h)
            if m is None:
                cells.append("n/a")
            elif m.status == "UNMEASURED":
                cells.append("UNMEASURED")
            else:
                cells.append(f"{m.mean_pips}")
        lines.append(f"| `{lp.venue_lp}` | " + " | ".join(cells) + " |")

    if findings.ceiling_evaluations:
        lines.extend([
            "",
            "## 4. Strategy Cost-Ceiling Gate Verdicts",
            "",
            "| Book | Symbol | Verdict | RTs | Realized (pips/RT) | Break-even IR | CI Floor | Reject % | Excess vs Best LP (USD) | Reason |",
            "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
        ])
        for ce in findings.ceiling_evaluations:
            realized = str(ce.realized_all_in_pips_rt) if ce.realized_all_in_pips_rt is not None else "n/a"
            lines.append(
                f"| `{ce.book_id}` | `{ce.symbol}` | **{ce.verdict.value}** | {ce.round_trips_observed} | "
                f"{realized} | {ce.breakeven_ir_pips_rt} | {ce.ci_lower_pips_rt} | "
                f"{ce.reject_rate * 100:.2f}% | ${ce.excess_cost_usd_vs_best_lp} | `{ce.reason}` |"
            )

    lines.extend([
        "",
        "## 5. Verification Gate & Negative Fault Controls",
        "",
        f"- **Independent Decimal oracle:** `{'PASS' if oracle_result.passed else 'FAIL'}` "
        f"(checked {oracle_result.lps_checked} LPs, {oracle_result.fills_recomputed} fills, "
        f"{len(oracle_result.mismatches)} mismatches).",
        "",
        "| Fault Control | Detected | Detail |",
        "| :--- | :---: | :--- |",
    ])
    for fc in fault_results:
        lines.append(f"| `{fc.name}` | {'YES' if fc.detected else 'NO'} | `{fc.detail}` |")

    lines.extend([
        "",
        "## 6. Declared Limitations",
        "",
    ])
    for lim in findings.limitations:
        lines.append(f"- `{lim}`")
    lines.append("")
    return "\n".join(lines)
