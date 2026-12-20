"""Single-file HTML parallel-close executive packet (zero external assets).

Combines ICP qualification, zero-PII offline security attestation, conservative
payback math, and a standardized 48-hour SOW milestone schedule into one
forwardable artifact so a technical champion can align COO, CFO, and InfoSec
without multi-week back-and-forth.

All dynamic strings are HTML-escaped via html.escape.
Pure Python 3.11+ standard library.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import html
from typing import List

from execaudit.ops.icp_qualifier import ICPQualification, ParallelReadiness


def render_sales_packet_html(
    qualification: ICPQualification,
    ledger_head: str = "unsealed-pre-flight",
    contact_email: str = "aah@a2zsoc.com",
    data_label: str = "synthetic_or_anonymized",
) -> str:
    """Render a print-ready HTML parallel-close executive packet."""
    esc = html.escape
    q = qualification

    if q.parallel_readiness is ParallelReadiness.READY_STANDARD_SOW:
        readiness_cls = "pass"
    elif q.parallel_readiness is ParallelReadiness.CONDITIONAL_PREFLIGHT:
        readiness_cls = "warn"
    else:
        readiness_cls = "fail"

    payback_txt = f"{q.est_payback_days} days" if q.est_payback_days is not None else "n/a"

    gate_rows: List[str] = []
    for g in q.gates:
        g_cls = "pass" if g.passed else "warn"
        g_lbl = "PASS" if g.passed else "REVIEW"
        gate_rows.append(
            "<tr>"
            f"<td><code>{esc(g.gate_id)}</code></td>"
            f"<td><span class='badge {g_cls}'>{g_lbl}</span></td>"
            f"<td class='num'>{g.score_awarded}/{g.max_score}</td>"
            f"<td>{esc(g.evidence)}</td>"
            "</tr>"
        )

    if q.blockers:
        blockers_html = "<ul>" + "".join(f"<li><code>{esc(b)}</code></li>" for b in q.blockers) + "</ul>"
    else:
        blockers_html = "<p class='ok-note'>Zero pre-flight blockers detected. Ready for standardized SOW execution.</p>"

    actions_html = "".join(f"<li>{esc(a)}</li>" for a in q.next_actions)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit Parallel-Close Packet - {esc(q.desk_id)}</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.5; }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 32px 24px 48px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #27272a; padding-bottom: 16px; gap: 16px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  h2 {{ margin: 28px 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #a1a1aa; }}
  .sub {{ font-size: 12px; color: #a1a1aa; margin-top: 4px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 18px; }}
  .card {{ background: #18181b; border: 1px solid #27272a; border-radius: 10px; padding: 14px 16px; }}
  .card .k {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #a1a1aa; }}
  .card .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
  .card .note {{ font-size: 11px; color: #71717a; margin-top: 2px; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
  .badge.pass {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }}
  .badge.warn {{ background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }}
  .badge.fail {{ background: rgba(239,68,68,0.16); color: #f87171; border: 1px solid rgba(239,68,68,0.4); }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; background: #18181b; border: 1px solid #27272a; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #27272a; text-align: left; vertical-align: top; }}
  th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #a1a1aa; background: #111113; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .sec-box {{ background: #111113; border: 1px solid #27272a; border-radius: 10px; padding: 14px 18px; font-size: 13px; }}
  .ok-note {{ color: #34d399; font-size: 13px; margin: 6px 0; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #e4e4e7; }}
  footer {{ margin-top: 32px; border-top: 1px solid #27272a; padding-top: 14px; font-size: 12px; color: #71717a; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
  @media print {{ body {{ background: #ffffff; color: #09090b; }} .card, table, .sec-box {{ background: #fafafa; border-color: #d4d4d8; }} th {{ background: #f4f4f5; color: #3f3f46; }} code {{ color: #18181b; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Apex_ExecAudit &middot; Parallel-Close Executive Packet</h1>
      <div class="sub">Desk: <code>{esc(q.desk_id)}</code> &middot; Data: <code>{esc(data_label)}</code> &middot; Claim kind: <code>model_estimate</code></div>
    </div>
    <div>
      <span class="badge {readiness_cls}">{esc(q.parallel_readiness.value)}</span>
    </div>
  </header>

  <div class="grid">
    <div class="card">
      <div class="k">ICP Fit Score</div>
      <div class="v">{q.total_score} / 100</div>
      <div class="note">{esc(q.icp_tier.value)}</div>
    </div>
    <div class="card">
      <div class="k">Recommended SKU</div>
      <div class="v" style="font-size:15px"><code>{esc(q.recommended_sku.value)}</code></div>
      <div class="note">Fee anchor: ${esc(str(q.diagnostic_fee_usd))}</div>
    </div>
    <div class="card">
      <div class="k">Est. Annual Savings (25% Haircut)</div>
      <div class="v">${esc(str(q.est_annual_savings_haircut_usd))}</div>
      <div class="note">{esc(str(q.value_to_fee_multiple_annual))}x fee ({esc(q.value_band)})</div>
    </div>
    <div class="card">
      <div class="k">Est. Diagnostic Payback</div>
      <div class="v">{esc(payback_txt)}</div>
      <div class="note">Not guaranteed revenue</div>
    </div>
  </div>

  <section>
    <h2>Kotler-Gated Qualification Scorecard</h2>
    <table>
      <thead><tr><th>Gate</th><th>Status</th><th class="num">Score</th><th>Observed Evidence</th></tr></thead>
      <tbody>{''.join(gate_rows)}</tbody>
    </table>
  </section>

  <section>
    <h2>Zero-PII InfoSec &amp; Procurement Attestation</h2>
    <div class="sec-box">
      <ul>
        <li><strong>Read-only &amp; offline:</strong> Pure Python 3.11+ standard library, zero external packages, zero outbound network calls, zero live order routing.</li>
        <li><strong>Local anonymization first:</strong> Prospect runs <code>execaudit anonymize</code> on-premise before sharing any file: masking LP names, order IDs, event IDs, and book IDs via HMAC-SHA256 and optionally scaling volumes.</li>
        <li><strong>Cryptographic integrity:</strong> Sealed SHA-256 ledger chain (<code>{esc(ledger_head[:24])}...</code>) plus independent naive recomputation oracle and 7 negative fault controls.</li>
        <li><strong>Licensing clarity:</strong> Core CLI is <code>AGPL-3.0-or-later</code> for evaluation; commercial diagnostic/retainer includes optional internal-embedding license terms.</li>
      </ul>
    </div>
  </section>

  <section>
    <h2>Standardized 48-Hour Parallel Sprint SOW</h2>
    <table>
      <thead><tr><th>Window</th><th>Milestone</th><th>Deliverable</th><th>Owner</th></tr></thead>
      <tbody>
        <tr><td><strong>Day 0</strong></td><td>Pre-flight &amp; mutual NDA</td><td>Local HMAC-anonymized file + clock confirmation</td><td>Client Desk</td></tr>
        <tr><td><strong>Hour 12</strong></td><td>Parallel batch execution</td><td>Decimal TCA, LP last-look attribution, oracle check</td><td>Apex_ExecAudit</td></tr>
        <tr><td><strong>Hour 24</strong></td><td>Verification &amp; tear sheet</td><td>Sealed ledger bundle + <code>TEARSHEET.html</code> + scenarios</td><td>Apex_ExecAudit</td></tr>
        <tr><td><strong>Hour 48</strong></td><td>Executive readout (30 min)</td><td>Routing actions + optional Tier 2 retainer decision</td><td>Joint COO / Exec</td></tr>
      </tbody>
    </table>
  </section>

  <section>
    <h2>Pre-Signature Blockers &amp; Recommended Next Actions</h2>
    {blockers_html}
    <ul>{actions_html}</ul>
  </section>

  <footer>
    <span>Apex Growth Systems LLC &middot; Modeled values are estimates, not observed revenue.</span>
    <span>Diagnostics &amp; commercial terms: <code>{esc(contact_email)}</code></span>
  </footer>
</div>
</body>
</html>
"""
