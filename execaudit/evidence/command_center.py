"""Single-file HTML Parallel-Contract Command Center (zero external assets).

Aggregates N isolated tenant diagnostics into an interactive deal war room
showing readiness triage queues, serial-vs-parallel contract compression,
24-month compounding ARR/NRR trajectory, and direct links to each tenant's
TEARSHEET.html and SALES_PACKET.html.

All dynamic strings are HTML-escaped via html.escape.
Pure Python 3.11+ standard library.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import html
from decimal import Decimal
from typing import Any, List, Sequence

from execaudit.ops.cohort_growth import CohortGrowthReport


def render_portfolio_command_center_html(
    outcomes: Sequence[Any],
    cohort_report: CohortGrowthReport,
    wall_time_ms: float,
) -> str:
    """Render an interactive, print-ready multi-desk war-room HTML dashboard."""
    esc = html.escape
    total_leakage = sum(
        (Decimal(str(o.monthly_leakage_usd)) for o in outcomes if o.ok), Decimal("0.00")
    )

    vel = cohort_report.velocity_12_contracts
    vel_txt = (
        f"{vel.serial_days_to_target}d -> {vel.parallel_days_to_target}d ({vel.velocity_multiplier}x)"
        if vel is not None
        else f"{cohort_report.serial_delivery_days}d -> {cohort_report.parallel_delivery_days}d"
    )
    comp = cohort_report.compounding_24m
    arr_txt = f"${comp.ending_arr_usd}" if comp is not None else "n/a"
    nrr_txt = f"{comp.nrr_annual_pct}% NRR · {comp.cmgr_pct}% CMGR" if comp is not None else "n/a"

    tenant_rows: List[str] = []
    for o in outcomes:
        ready = str(getattr(o, "parallel_readiness", "n/a"))
        badge_cls = "pass" if ready == "READY_STANDARD_SOW" else ("warn" if ready == "CONDITIONAL_PREFLIGHT" else "fail")
        links = (
            f"<a href='{esc(o.tenant_id)}/SALES_PACKET.html'>Sales Packet</a> · "
            f"<a href='{esc(o.tenant_id)}/TEARSHEET.html'>Tear Sheet</a>"
            if o.ok
            else f"<span class='err'>{esc(o.error or 'failed')}</span>"
        )
        payback = getattr(o, "est_payback_days", None)
        payback_str = f"{payback}d" if payback is not None else "n/a"
        close_hrs = getattr(o, "est_time_to_contract_hours", "n/a")
        tenant_rows.append(
            f"<tr data-readiness='{esc(ready)}'>"
            f"<td><code>{esc(o.tenant_id)}</code><div class='muted'>{esc(str(getattr(o, 'archetype', 'n/a')))}</div></td>"
            f"<td><code>{esc(str(o.icp_tier))}</code></td>"
            f"<td class='num'><strong>{o.icp_score}</strong>/100</td>"
            f"<td><span class='badge {badge_cls}'>{esc(ready)}</span></td>"
            f"<td class='num'><strong>${esc(str(o.monthly_leakage_usd))}</strong></td>"
            f"<td class='num'>{esc(payback_str)}</td>"
            f"<td class='num'>{esc(str(close_hrs))}h</td>"
            f"<td>{links}</td>"
            "</tr>"
        )

    traj_rows: List[str] = []
    if comp is not None:
        milestones_months = {1, 3, 6, 12, 18, 24}
        for pt in comp.trajectory:
            if pt.month in milestones_months or pt.month == comp.months:
                moat = "ACTIVE" if pt.peer_flywheel_active else f"{pt.cumulative_peer_digests}/10"
                traj_rows.append(
                    "<tr>"
                    f"<td>Month {pt.month}</td>"
                    f"<td class='num'>{pt.sprints_closed}</td>"
                    f"<td class='num'>{pt.active_retainers}</td>"
                    f"<td class='num'>{pt.active_enterprise}</td>"
                    f"<td class='num'><code>{esc(moat)}</code></td>"
                    f"<td class='num'>${esc(str(pt.recurring_mrr_usd))}</td>"
                    f"<td class='num'><strong>${esc(str(pt.arr_run_rate_usd))}</strong></td>"
                    "</tr>"
                )

    traj_section = (
        "<section><h2>24-Month Compounding Growth &amp; NRR Trajectory (<code>model_estimate</code>)</h2>"
        "<p class='note'>Modeled template assuming capacity-bounded parallel sprints, multi-desk expansion, "
        "and peer-benchmark flywheel activation at 10 opted-in digests. Not observed revenue.</p>"
        "<table><thead><tr><th>Horizon</th><th class='num'>Sprints/Mo</th><th class='num'>Active Retainers</th>"
        "<th class='num'>Enterprise</th><th class='num'>Peer Moat</th><th class='num'>MRR (Est.)</th>"
        "<th class='num'>ARR (Est.)</th></tr></thead>"
        f"<tbody>{''.join(traj_rows)}</tbody></table></section>"
        if traj_rows
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit Parallel Portfolio Command Center</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.5; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; padding: 32px 24px 56px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #27272a; padding-bottom: 16px; gap: 16px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  h2 {{ margin: 28px 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #a1a1aa; }}
  .sub, .note, .muted {{ font-size: 12px; color: #a1a1aa; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 18px; }}
  .card {{ background: #18181b; border: 1px solid #27272a; border-radius: 10px; padding: 14px 16px; }}
  .card .k {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #a1a1aa; }}
  .card .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
  .f-btn {{ background: #18181b; color: #d4d4d8; border: 1px solid #27272a; border-radius: 8px; padding: 6px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .f-btn.active {{ background: #064e3b; color: #6ee7b7; border-color: #10b981; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .badge.pass {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }}
  .badge.warn {{ background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }}
  .badge.fail {{ background: rgba(239,68,68,0.16); color: #f87171; border: 1px solid rgba(239,68,68,0.4); }}
  .err {{ color: #f87171; font-size: 12px; }}
  a {{ color: #38bdf8; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; background: #18181b; border: 1px solid #27272a; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #27272a; text-align: left; vertical-align: middle; }}
  th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #a1a1aa; background: #111113; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #e4e4e7; }}
  footer {{ margin-top: 32px; border-top: 1px solid #27272a; padding-top: 14px; font-size: 12px; color: #71717a; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
  @media print {{ body {{ background: #fff; color: #111; }} .card, table {{ background: #fafafa; border-color: #d4d4d8; }} .filters {{ display: none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Apex_ExecAudit &middot; Parallel Portfolio Command Center</h1>
      <div class="sub">Desks evaluated: <code>{len(outcomes)}</code> &middot; Batch wall time: <code>{wall_time_ms:.1f} ms</code> &middot; Growth figures: <code>model_estimate</code></div>
    </div>
    <div><span class="badge pass">PARALLEL BATCH ACTIVE</span></div>
  </header>

  <div class="kpis">
    <div class="card"><div class="k">Total Monthly Leakage</div><div class="v">${esc(str(total_leakage))}</div><div class="sub">Observed across passing desks</div></div>
    <div class="card"><div class="k">Parallel SOW Queue</div><div class="v">{cohort_report.ready_now_count} Ready / {cohort_report.preflight_fix_count} Pre-Flight</div><div class="sub">{cohort_report.blocked_count} OSS self-serve</div></div>
    <div class="card"><div class="k">12-Contract Velocity</div><div class="v">{esc(vel_txt)}</div><div class="sub">Serial vs. zero-PII parallel</div></div>
    <div class="card"><div class="k">24-Mo Modeled ARR</div><div class="v">{esc(arr_txt)}</div><div class="sub">{esc(nrr_txt)}</div></div>
  </div>

  <section>
    <h2>Parallel Deal Triage Queue (Ranked by Readiness &amp; Monthly Leakage)</h2>
    <div class="filters">
      <button type="button" class="f-btn active" onclick="filterRows('ALL', this)">All ({len(outcomes)})</button>
      <button type="button" class="f-btn" onclick="filterRows('READY_STANDARD_SOW', this)">Ready Standard SOW ({cohort_report.ready_now_count})</button>
      <button type="button" class="f-btn" onclick="filterRows('CONDITIONAL_PREFLIGHT', this)">Conditional Pre-Flight ({cohort_report.preflight_fix_count})</button>
      <button type="button" class="f-btn" onclick="filterRows('BLOCKED_DATA_FIX', this)">OSS Self-Serve ({cohort_report.blocked_count})</button>
    </div>
    <table>
      <thead><tr><th>Desk &amp; Archetype</th><th>ICP Tier</th><th class="num">Fit Score</th><th>Readiness</th><th class="num">Monthly Leakage</th><th class="num">Est. Payback</th><th class="num">Close SLA</th><th>Artifacts</th></tr></thead>
      <tbody>{''.join(tenant_rows)}</tbody>
    </table>
  </section>

  {traj_section}

  <footer>
    <span>Apex Growth Systems LLC &middot; Read-only multi-tenant fault isolation</span>
    <span>Commercial scenarios are model estimates, not observed revenue.</span>
  </footer>
</div>
<script>
function filterRows(status, btn) {{
  document.querySelectorAll('.f-btn').forEach(function(b) {{ b.classList.remove('active'); }});
  btn.classList.add('active');
  document.querySelectorAll('tbody tr[data-readiness]').forEach(function(row) {{
    var r = row.getAttribute('data-readiness');
    row.style.display = (status === 'ALL' || r === status) ? '' : 'none';
  }});
}}
</script>
</body>
</html>
"""
