"""Self-contained dark-slate HTML executive tear sheet (zero external assets).

Print-ready single-file HTML summary designed for COO/CFO/IC distribution.
Escapes all dynamic strings via html.escape and clearly labels data classification.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import html
from typing import List

from execaudit.models import AuditFindings, IntegrityVerdict, ReleaseVerdict
from execaudit.ops.savings_model import RoutingScenario


def render_executive_tearsheet_html(
    run_id: str,
    findings: AuditFindings,
    scenarios: List[RoutingScenario],
    integrity_verdict: IntegrityVerdict,
    release_verdict: ReleaseVerdict,
    ledger_head: str,
    data_label: str = "synthetic",
) -> str:
    esc = html.escape
    max_bps = max(
        (float(lp.all_in_bps_per_rt) for lp in findings.lp_metrics if (lp.fills_count + lp.partial_fills_count) > 0),
        default=1.0,
    )
    if max_bps <= 0:
        max_bps = 1.0

    lp_rows = []
    bars = []
    for lp in findings.lp_metrics:
        fills_tot = lp.fills_count + lp.partial_fills_count
        pct = min(100.0, (float(lp.all_in_bps_per_rt) / max_bps) * 100.0)
        bar_color = "#10b981" if lp.venue_lp == findings.best_lp else ("#ef4444" if lp.venue_lp == findings.worst_lp else "#38bdf8")
        lp_rows.append(
            f"<tr>"
            f"<td><code>{esc(lp.venue_lp)}</code></td>"
            f"<td class='num'>{lp.orders_submitted}</td>"
            f"<td class='num'>{fills_tot}</td>"
            f"<td class='num'>{lp.reject_rate * 100:.2f}%</td>"
            f"<td class='num'>{lp.last_look_reject_count}</td>"
            f"<td class='num'><strong>{esc(str(lp.all_in_pips_per_rt))}</strong></td>"
            f"<td class='num'>{esc(str(lp.all_in_bps_per_rt))}</td>"
            f"<td class='num'>${esc(str(lp.total_cost_usd))}</td>"
            f"</tr>"
        )
        bars.append(
            f"<div class='bar-row'>"
            f"<span class='bar-label'>{esc(lp.venue_lp)}</span>"
            f"<div class='bar-track'><div class='bar-fill' style='width:{pct:.1f}%;background:{bar_color}'></div></div>"
            f"<span class='bar-val'>{esc(str(lp.all_in_pips_per_rt))} pips/RT</span>"
            f"</div>"
        )

    scen_rows = []
    for sc in scenarios:
        pb = f"{sc.diagnostic_payback_days} days" if sc.diagnostic_payback_days is not None else "n/a"
        scen_rows.append(
            f"<tr>"
            f"<td><code>{esc(sc.scenario_id)}</code></td>"
            f"<td class='num'>${esc(str(sc.est_monthly_savings_gross_usd))}</td>"
            f"<td class='num'><strong>${esc(str(sc.est_monthly_savings_haircut_usd))}</strong></td>"
            f"<td class='num'>${esc(str(sc.est_annual_savings_haircut_usd))}</td>"
            f"<td class='num'>{esc(pb)}</td>"
            f"</tr>"
        )

    ceil_rows = []
    for ce in findings.ceiling_evaluations:
        badge_cls = "pass" if ce.verdict.value == "CLEAR" else ("warn" if ce.verdict.value in ("MARGINAL", "UNMEASURED") else "fail")
        real = str(ce.realized_all_in_pips_rt) if ce.realized_all_in_pips_rt is not None else "n/a"
        ceil_rows.append(
            f"<tr>"
            f"<td><code>{esc(ce.symbol)}</code></td>"
            f"<td><span class='badge {badge_cls}'>{esc(ce.verdict.value)}</span></td>"
            f"<td class='num'>{esc(real)}</td>"
            f"<td class='num'>{esc(str(ce.breakeven_ir_pips_rt))}</td>"
            f"<td class='num'>{esc(str(ce.ci_lower_pips_rt))}</td>"
            f"<td class='num'>${esc(str(ce.excess_cost_usd_vs_best_lp))}</td>"
            f"</tr>"
        )

    rel_cls = "pass" if release_verdict is ReleaseVerdict.PASS else "fail"
    int_cls = "pass" if integrity_verdict is IntegrityVerdict.PASS else "fail"

    scen_section = (
        f"<section><h2>Counterfactual Reallocation Estimates (25% Impact Haircut)</h2>"
        f"<p class='note'>Estimates assume observed per-LP unit costs remain constant after moving flow. Not guaranteed revenue.</p>"
        f"<table><thead><tr><th>Scenario</th><th class='num'>Monthly Gross</th><th class='num'>Monthly Net (Est.)</th><th class='num'>Annual Net (Est.)</th><th class='num'>Est. Payback ($7.5k fee)</th></tr></thead>"
        f"<tbody>{''.join(scen_rows)}</tbody></table></section>"
        if scen_rows
        else ""
    )
    ceil_section = (
        f"<section><h2>Strategy Cost-Ceiling Gate Verdicts</h2>"
        f"<table><thead><tr><th>Symbol</th><th>Verdict</th><th class='num'>Realized (pips/RT)</th><th class='num'>Break-even IR</th><th class='num'>CI Floor</th><th class='num'>Excess vs Best LP</th></tr></thead>"
        f"<tbody>{''.join(ceil_rows)}</tbody></table></section>"
        if ceil_rows
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit Tear Sheet - {esc(run_id)}</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.45; }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 32px 24px 48px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #27272a; padding-bottom: 16px; gap: 16px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  h2 {{ margin: 28px 0 10px; font-size: 15px; text-transform: uppercase; letter-spacing: 0.06em; color: #a1a1aa; }}
  .sub {{ font-size: 12px; color: #a1a1aa; margin-top: 4px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 20px; }}
  .card {{ background: #18181b; border: 1px solid #27272a; border-radius: 8px; padding: 14px 16px; }}
  .card .k {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #a1a1aa; }}
  .card .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
  .badge.pass {{ background: #064e3b; color: #6ee7b7; border: 1px solid #10b981; }}
  .badge.warn {{ background: #451a03; color: #fcd34d; border: 1px solid #f59e0b; }}
  .badge.fail {{ background: #450a0a; color: #fca5a5; border: 1px solid #ef4444; }}
  table {{ width: 100%; border-collapse: collapse; background: #18181b; border: 1px solid #27272a; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 10px; border-bottom: 1px solid #27272a; text-align: left; }}
  th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #a1a1aa; background: #121215; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .bar-row {{ display: grid; grid-template-columns: 110px 1fr 120px; align-items: center; gap: 10px; margin: 8px 0; font-size: 13px; }}
  .bar-track {{ height: 12px; background: #27272a; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 6px; }}
  .bar-val {{ text-align: right; font-variant-numeric: tabular-nums; color: #d4d4d8; }}
  .note {{ font-size: 12px; color: #a1a1aa; margin: 0 0 8px; }}
  footer {{ margin-top: 32px; padding-top: 14px; border-top: 1px solid #27272a; font-size: 11px; color: #71717a; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
  @media print {{ body {{ background: #fff; color: #111; }} .card, table {{ background: #fff; border-color: #d4d4d8; }} th {{ background: #f4f4f5; color: #333; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Apex_ExecAudit Executive Tear Sheet</h1>
      <div class="sub">Run <code>{esc(run_id)}</code> | Data: <code>{esc(data_label)}</code> | Clock: <code>{esc(findings.clock.source.value)}</code> (calibrated={esc(str(findings.clock.calibrated))})</div>
    </div>
    <div>
      <span class="badge {int_cls}">INTEGRITY {esc(integrity_verdict.value)}</span>
      <span class="badge {rel_cls}">RELEASE {esc(release_verdict.value)}</span>
    </div>
  </header>

  <div class="kpis">
    <div class="card"><div class="k">Realized Cost ({esc(str(findings.observation_span_days))}d)</div><div class="v">${esc(str(findings.total_realized_cost_usd))}</div></div>
    <div class="card"><div class="k">Monthly Leakage vs Best LP</div><div class="v">${esc(str(findings.estimated_monthly_leakage_vs_best_lp_usd))}</div></div>
    <div class="card"><div class="k">Reject Opp. Cost (1s proxy)</div><div class="v">${esc(str(findings.total_estimated_reject_opp_cost_usd))}</div></div>
    <div class="card"><div class="k">Orders / Fills / Rejects</div><div class="v">{findings.total_orders} / {findings.total_fills} / {findings.total_rejects}</div></div>
  </div>

  <section>
    <h2>All-In Round-Trip Cost Comparison (bps / pips)</h2>
    <div class="card">{''.join(bars)}</div>
  </section>

  <section>
    <h2>Liquidity Provider Breakdown</h2>
    <table>
      <thead><tr><th>LP</th><th class="num">Orders</th><th class="num">Fills</th><th class="num">Reject %</th><th class="num">Last-Look</th><th class="num">All-In (pips/RT)</th><th class="num">All-In (bps/RT)</th><th class="num">Cost (USD)</th></tr></thead>
      <tbody>{''.join(lp_rows)}</tbody>
    </table>
  </section>

  {scen_section}
  {ceil_section}

  <footer>
    <span>Apex Growth Systems LLC | Read-only Decimal TCA | No live order routing</span>
    <span>Ledger SHA-256: <code>{esc(ledger_head[:24])}...</code></span>
  </footer>
</div>
</body>
</html>
"""
