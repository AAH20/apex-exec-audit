"""Single-file HTML parallel-close executive packet (zero external assets).

Combines ICP qualification, buyer-persona attraction hooks, zero-PII offline
security attestation, conservative payback math, packaging expansion ladder,
a 1-click forwardable Champion Brief, and a standardized parallel Mutual Action
Plan into one interactive, print-ready artifact.

All dynamic strings are HTML-escaped via html.escape.
Pure Python 3.11+ standard library.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import html
from typing import List

from execaudit.ops.icp_qualifier import ICPQualification, ParallelReadiness, RecommendedSKU


def render_sales_packet_html(
    qualification: ICPQualification,
    ledger_head: str = "unsealed-pre-flight",
    contact_email: str = "aah@a2zsoc.com",
    data_label: str = "synthetic_or_anonymized",
) -> str:
    """Render an interactive, print-ready HTML parallel-close executive packet."""
    esc = html.escape
    q = qualification

    if q.parallel_readiness is ParallelReadiness.READY_STANDARD_SOW:
        readiness_cls = "pass"
    elif q.parallel_readiness is ParallelReadiness.CONDITIONAL_PREFLIGHT:
        readiness_cls = "warn"
    else:
        readiness_cls = "fail"

    payback_txt = f"{q.est_payback_days} days" if q.est_payback_days is not None else "n/a"
    close_txt = (
        f"{q.est_time_to_contract_hours}h ({q.cycle_compression_vs_legacy}x vs 28d legacy)"
        if q.est_time_to_contract_hours > 0
        else "Self-serve remediation"
    )

    gate_rows: List[str] = []
    for g in q.gates:
        g_cls = "pass" if g.passed else "warn"
        g_lbl = "PASS" if g.passed else "REVIEW"
        pct = int((g.score_awarded / g.max_score) * 100) if g.max_score > 0 else 0
        bar_col = "#10b981" if g.passed else "#f59e0b"
        gate_rows.append(
            "<tr>"
            f"<td><code>{esc(g.gate_id)}</code></td>"
            f"<td><span class='badge {g_cls}'>{g_lbl}</span></td>"
            f"<td class='num'>{g.score_awarded}/{g.max_score}"
            f"<div class='mini-track'><div class='mini-fill' style='width:{pct}%;background:{bar_col}'></div></div></td>"
            f"<td>{esc(g.evidence)}</td>"
            "</tr>"
        )

    persona_cards: List[str] = []
    for idx, hook in enumerate(q.persona_hooks):
        active_cls = " active" if idx == 0 else ""
        persona_cards.append(
            f"<div class='persona-panel{active_cls}' data-panel='p{idx}'>"
            f"<div class='p-head'>{esc(hook.headline)}</div>"
            f"<div class='p-row'><strong>Observed Proof Anchor:</strong> {esc(hook.proof_anchor)}</div>"
            f"<div class='p-row'><strong>Objection Pre-emptor:</strong> {esc(hook.objection_preemptor)}</div>"
            f"<div class='p-cta'><strong>Next Step:</strong> {esc(hook.cta)}</div>"
            "</div>"
        )

    persona_tabs: List[str] = []
    for idx, hook in enumerate(q.persona_hooks):
        active_cls = " active" if idx == 0 else ""
        persona_tabs.append(
            f"<button type='button' class='tab-btn{active_cls}' data-target='p{idx}' onclick=\"showPersona('p{idx}', this)\">"
            f"{esc(hook.persona)}</button>"
        )

    map_rows: List[str] = []
    for step in q.mutual_action_plan:
        map_rows.append(
            "<tr>"
            f"<td><strong>{esc(step.window)}</strong></td>"
            f"<td>{esc(step.milestone)}</td>"
            f"<td><code>{esc(step.exit_artifact)}</code></td>"
            f"<td>{esc(step.owner)}</td>"
            "</tr>"
        )

    ladder_specs = [
        (RecommendedSKU.TIER_0_OSS_SELF_SERVE, "Tier 0: OSS Wedge", "$0 (AGPL-3.0)", "10 min", "Solo / Pre-flight check & local HMAC anonymization"),
        (RecommendedSKU.TIER_1_DIAGNOSTIC_14D, "Tier 1: 14-Day Diagnostic", "$7.5k Sprint", "48 hrs", "Full LP cost, last-look & savings scenario pack"),
        (RecommendedSKU.TIER_2_CONTINUOUS_RETAINER, "Tier 2: Weekly Release Gate", "$4k/mo Retainer", "Weekly CI", "Automated drift gate, best-ex ledger & multi-desk rollup"),
        (RecommendedSKU.TIER_3_ON_PREM_ENTERPRISE, "Tier 3: On-Prem / Bridge License", "Custom Annual", "4-8 wks", "Proprietary FIX/SBE adapter, Apex_ULL bridge & commercial license"),
    ]
    ladder_rows: List[str] = []
    for sku_enum, title, price, sla, scope in ladder_specs:
        is_match = q.recommended_sku is sku_enum
        row_cls = " class='rec-row'" if is_match else ""
        tag = "<span class='badge pass'>RECOMMENDED</span>" if is_match else "<span class='muted'>Path</span>"
        ladder_rows.append(
            f"<tr{row_cls}>"
            f"<td><strong>{esc(title)}</strong> {tag}</td>"
            f"<td><code>{esc(price)}</code></td>"
            f"<td>{esc(sla)}</td>"
            f"<td>{esc(scope)}</td>"
            "</tr>"
        )

    if q.blockers:
        blockers_html = "<ul>" + "".join(f"<li><code>{esc(b)}</code></li>" for b in q.blockers) + "</ul>"
    else:
        blockers_html = "<p class='ok-note'>Zero pre-flight blockers detected. Ready for immediate parallel SOW execution.</p>"

    actions_html = "".join(f"<li>{esc(a)}</li>" for a in q.next_actions)
    brief_escaped = esc(q.champion_brief_md)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit Parallel-Close Packet - {esc(q.desk_id)}</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.5; }}
  .wrap {{ max-width: 1020px; margin: 0 auto; padding: 32px 24px 56px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #27272a; padding-bottom: 16px; gap: 16px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  h2 {{ margin: 28px 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #a1a1aa; }}
  .sub {{ font-size: 12px; color: #a1a1aa; margin-top: 4px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 12px; margin-top: 18px; }}
  .card {{ background: #18181b; border: 1px solid #27272a; border-radius: 10px; padding: 14px 16px; }}
  .card .k {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #a1a1aa; }}
  .card .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .card .note {{ font-size: 11px; color: #71717a; margin-top: 2px; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
  .badge.pass {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }}
  .badge.warn {{ background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }}
  .badge.fail {{ background: rgba(239,68,68,0.16); color: #f87171; border: 1px solid rgba(239,68,68,0.4); }}
  .muted {{ font-size: 11px; color: #71717a; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; background: #18181b; border: 1px solid #27272a; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #27272a; text-align: left; vertical-align: top; }}
  th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #a1a1aa; background: #111113; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .rec-row {{ background: rgba(16,185,129,0.08); }}
  .mini-track {{ height: 5px; background: #27272a; border-radius: 4px; margin-top: 5px; overflow: hidden; }}
  .mini-fill {{ height: 100%; border-radius: 4px; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
  .tab-btn {{ background: #18181b; color: #d4d4d8; border: 1px solid #27272a; border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .tab-btn.active {{ background: #064e3b; color: #6ee7b7; border-color: #10b981; }}
  .persona-panel {{ display: none; background: #18181b; border: 1px solid #27272a; border-radius: 10px; padding: 16px 18px; font-size: 13px; }}
  .persona-panel.active {{ display: block; }}
  .p-head {{ font-size: 15px; font-weight: 700; margin-bottom: 10px; color: #fafafa; }}
  .p-row {{ margin-bottom: 8px; color: #d4d4d8; }}
  .p-cta {{ margin-top: 10px; padding-top: 10px; border-top: 1px solid #27272a; color: #34d399; }}
  .brief-wrap {{ background: #111113; border: 1px solid #27272a; border-radius: 10px; padding: 14px 16px; }}
  .brief-top {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 8px; }}
  .copy-btn {{ background: #27272a; color: #f4f4f5; border: 1px solid #3f3f46; border-radius: 6px; padding: 6px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .copy-btn:hover {{ background: #3f3f46; }}
  textarea.brief-box {{ width: 100%; min-height: 125px; background: #09090b; color: #e4e4e7; border: 1px solid #27272a; border-radius: 6px; padding: 10px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; box-sizing: border-box; resize: vertical; }}
  .sec-box {{ background: #111113; border: 1px solid #27272a; border-radius: 10px; padding: 14px 18px; font-size: 13px; }}
  .ok-note {{ color: #34d399; font-size: 13px; margin: 6px 0; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #e4e4e7; }}
  footer {{ margin-top: 32px; border-top: 1px solid #27272a; padding-top: 14px; font-size: 12px; color: #71717a; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
  @media print {{ body {{ background: #ffffff; color: #09090b; }} .card, table, .sec-box, .persona-panel, .brief-wrap {{ background: #fafafa; border-color: #d4d4d8; }} .persona-panel {{ display: block !important; margin-bottom: 10px; }} .tabs, .copy-btn {{ display: none; }} th {{ background: #f4f4f5; color: #3f3f46; }} code {{ color: #18181b; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Apex_ExecAudit &middot; Parallel-Close Executive Packet</h1>
      <div class="sub">Desk: <code>{esc(q.desk_id)}</code> &middot; Archetype: <code>{esc(q.archetype.value)}</code> &middot; Data: <code>{esc(data_label)}</code> &middot; Claim kind: <code>model_estimate</code></div>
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
      <div class="note">Close path: {esc(close_txt)}</div>
    </div>
  </div>

  <section>
    <h2>Buying-Committee Attraction Playbook (Switch Role)</h2>
    <div class="tabs">{''.join(persona_tabs)}</div>
    {''.join(persona_cards)}
  </section>

  <section>
    <h2>10-Second Forwardable Champion Brief</h2>
    <div class="brief-wrap">
      <div class="brief-top">
        <span class="muted">Forward directly to COO / CFO / Head of Dealing for same-day sprint sign-off.</span>
        <button type="button" class="copy-btn" onclick="copyBrief(this)">Copy Champion Brief</button>
      </div>
      <textarea id="champion-brief" class="brief-box" readonly>{brief_escaped}</textarea>
    </div>
  </section>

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
    <h2>Standardized Parallel Mutual Action Plan (MAP)</h2>
    <table>
      <thead><tr><th>Window</th><th>Milestone</th><th>Exit Artifact</th><th>Owner</th></tr></thead>
      <tbody>{''.join(map_rows)}</tbody>
    </table>
  </section>

  <section>
    <h2>Commercial Packaging &amp; NRR Expansion Ladder</h2>
    <table>
      <thead><tr><th>Tier</th><th>Price Anchor (Hyp.)</th><th>SLA / Cadence</th><th>Scope &amp; Upgrade Trigger</th></tr></thead>
      <tbody>{''.join(ladder_rows)}</tbody>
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
<script>
function showPersona(panelId, btn) {{
  document.querySelectorAll('.persona-panel').forEach(function(el) {{
    el.classList.toggle('active', el.getAttribute('data-panel') === panelId);
  }});
  document.querySelectorAll('.tab-btn').forEach(function(b) {{
    b.classList.toggle('active', b === btn);
  }});
}}
function copyBrief(btn) {{
  var box = document.getElementById('champion-brief');
  if (!box) return;
  box.select();
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(box.value).then(function() {{
      btn.textContent = 'Copied!';
      setTimeout(function() {{ btn.textContent = 'Copy Champion Brief'; }}, 1800);
    }}).catch(function() {{ document.execCommand('copy'); btn.textContent = 'Copied!'; }});
  }} else {{
    document.execCommand('copy');
    btn.textContent = 'Copied!';
    setTimeout(function() {{ btn.textContent = 'Copy Champion Brief'; }}, 1800);
  }}
}}
</script>
</body>
</html>
"""
