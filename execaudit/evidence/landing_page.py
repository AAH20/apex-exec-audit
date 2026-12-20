"""Self-contained interactive ICP acquisition & ROI calculator landing page.

Zero external assets, zero tracking, zero outbound requests. Ready to drop onto
GitHub Pages or share directly with Heads of Dealing, CFOs, CISOs, and FX
bridge partners.

All dynamic strings are HTML-escaped via html.escape.
Pure Python 3.11+ standard library.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import html


def render_roi_landing_html(
    contact_email: str = "aah@a2zsoc.com",
    repo_url: str = "https://github.com/AAH20/Apex_ExecAudit",
    default_fee_usd: int = 7500,
) -> str:
    """Render a standalone zero-PII ROI & parallel-close acquisition landing page."""
    esc = html.escape
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit - Zero-PII FX/PoP Execution Auditor</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.5; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 36px 24px 64px; }}
  .hero {{ border-bottom: 1px solid #27272a; padding-bottom: 28px; }}
  .eyebrow {{ display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #34d399; background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.35); padding: 4px 10px; border-radius: 999px; }}
  h1 {{ font-size: clamp(26px, 4vw, 40px); line-height: 1.15; letter-spacing: -0.025em; margin: 14px 0 12px; }}
  .lead {{ font-size: 16px; color: #a1a1aa; max-width: 720px; margin: 0 0 20px; }}
  .cta-row {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  .btn {{ display: inline-block; padding: 10px 18px; border-radius: 8px; font-size: 13px; font-weight: 700; text-decoration: none; cursor: pointer; border: 1px solid #27272a; background: #18181b; color: #f4f4f5; }}
  .btn.primary {{ background: #10b981; color: #052e16; border-color: #10b981; }}
  h2 {{ margin: 36px 0 12px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #a1a1aa; }}
  .calc-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }}
  .panel {{ background: #18181b; border: 1px solid #27272a; border-radius: 12px; padding: 20px; }}
  .field {{ margin-bottom: 14px; }}
  .field label {{ display: flex; justify-content: space-between; font-size: 12px; color: #d4d4d8; margin-bottom: 6px; }}
  input[type=range], input[type=number] {{ width: 100%; accent-color: #10b981; }}
  input[type=number] {{ background: #09090b; color: #f4f4f5; border: 1px solid #3f3f46; border-radius: 6px; padding: 8px 10px; font-size: 14px; font-variant-numeric: tabular-nums; }}
  .kpis {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }}
  .kpi {{ background: #111113; border: 1px solid #27272a; border-radius: 10px; padding: 14px; }}
  .kpi .k {{ font-size: 11px; text-transform: uppercase; color: #a1a1aa; letter-spacing: 0.05em; }}
  .kpi .v {{ font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .kpi .v.pos {{ color: #34d399; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .tab {{ background: #18181b; color: #d4d4d8; border: 1px solid #27272a; border-radius: 8px; padding: 7px 14px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .tab[aria-selected="true"] {{ background: #064e3b; color: #6ee7b7; border-color: #10b981; }}
  pre {{ background: #09090b; border: 1px solid #27272a; border-radius: 8px; padding: 14px; overflow-x: auto; font-size: 12px; color: #e4e4e7; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; margin: 10px 0 0; }}
  .trust-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 22px; }}
  .trust {{ background: #111113; border: 1px solid #27272a; border-radius: 10px; padding: 12px 14px; font-size: 12px; color: #d4d4d8; }}
  .trust strong {{ display: block; color: #f4f4f5; margin-bottom: 2px; }}
  .note {{ font-size: 11px; color: #71717a; margin-top: 10px; }}
  footer {{ margin-top: 40px; border-top: 1px solid #27272a; padding-top: 16px; font-size: 12px; color: #71717a; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <span class="eyebrow">Read-Only &middot; Zero PII &middot; Pure Python Stdlib &middot; 48h Parallel SOW</span>
    <h1>Find LP Execution Leakage Without Sending Raw Trade Data.</h1>
    <p class="lead">
      Mask FIX <code>35=8</code> drop-copy or MT5/cTrader fills locally with HMAC-SHA256, run a
      Decimal-exact TCA + independent oracle audit, and hand your COO, CFO, and CISO a sealed,
      SHA-256-verified executive tear sheet in under 10 minutes.
    </p>
    <div class="cta-row">
      <a class="btn primary" href="#calculator">Estimate Your Payback</a>
      <a class="btn" href="#quickstart">Run Local Zero-PII Pilot</a>
      <a class="btn" href="{esc(repo_url)}">View Open-Source CLI</a>
      <a class="btn" href="mailto:{esc(contact_email)}">Book 48h Diagnostic</a>
    </div>
    <div class="trust-strip">
      <div class="trust"><strong>0 External Dependencies</strong>Python 3.11+ stdlib only; zero pip installs.</div>
      <div class="trust"><strong>0 Outbound Network Calls</strong>Runs completely air-gapped on your desk.</div>
      <div class="trust"><strong>Independent Decimal Oracle</strong>Separate naive recomputation + 7/7 fault controls.</div>
      <div class="trust"><strong>k-Anonymous Peer Moat</strong>Opt-in ratio-only pool; percentiles locked below k=5.</div>
    </div>
  </header>

  <section id="calculator">
    <h2>Interactive Client-Side ROI &amp; Payback Calculator (Runs 100% In Browser)</h2>
    <div class="calc-grid">
      <div class="panel">
        <div class="field">
          <label for="notional"><span>Monthly Reallocated Flow ($M)</span><strong id="notionalVal">$150M</strong></label>
          <input id="notional" type="range" min="10" max="1000" step="10" value="150" oninput="recalc()">
        </div>
        <div class="field">
          <label for="bps"><span>Excess All-In Cost vs Best LP (bps/RT)</span><strong id="bpsVal">0.90 bps</strong></label>
          <input id="bps" type="range" min="0.1" max="3.0" step="0.05" value="0.90" oninput="recalc()">
        </div>
        <div class="field">
          <label for="haircut"><span>Market-Impact Haircut (%)</span><strong id="haircutVal">25%</strong></label>
          <input id="haircut" type="range" min="0" max="60" step="5" value="25" oninput="recalc()">
        </div>
        <div class="field">
          <label for="fee"><span>Diagnostic Fee Anchor (USD)</span></label>
          <input id="fee" type="number" min="500" max="100000" step="500" value="{int(default_fee_usd)}" oninput="recalc()">
        </div>
        <p class="note">Calculator performs local browser math only (`claim_kind="model_estimate"`). Savings are not guaranteed trading revenue.</p>
      </div>
      <div class="panel" aria-live="polite">
        <div class="kpis">
          <div class="kpi"><div class="k">Monthly Gross (Est.)</div><div class="v" id="outGross">$0</div></div>
          <div class="kpi"><div class="k">Monthly Net (Haircut)</div><div class="v pos" id="outNet">$0</div></div>
          <div class="kpi"><div class="k">Annualized Net (Est.)</div><div class="v pos" id="outAnnual">$0</div></div>
          <div class="kpi"><div class="k">Est. Payback Period</div><div class="v" id="outPayback">0d</div></div>
        </div>
        <div class="kpi" style="margin-top:12px">
          <div class="k">Annual Value / Fee Multiple &amp; Suggested Tier</div>
          <div class="v" id="outMult">0.0x</div>
          <div class="note" id="outTier"></div>
        </div>
      </div>
    </div>
  </section>

  <section id="personas">
    <h2>Built For Every Seat On The Buying Committee</h2>
    <div class="tabs" role="tablist">
      <button type="button" class="tab" role="tab" aria-selected="true" onclick="showPersona('dealing', this)">Head of Dealing</button>
      <button type="button" class="tab" role="tab" aria-selected="false" onclick="showPersona('cfo', this)">CFO / COO</button>
      <button type="button" class="tab" role="tab" aria-selected="false" onclick="showPersona('ciso', this)">CISO / Legal</button>
      <button type="button" class="tab" role="tab" aria-selected="false" onclick="showPersona('partner', this)">FX Bridge Partner</button>
    </div>
    <div class="panel" id="personaBox"></div>
  </section>

  <section id="quickstart">
    <h2>10-Minute Local Zero-PII Pilot (Copy &amp; Run Air-Gapped)</h2>
    <div class="panel">
      <button type="button" class="btn" onclick="copyCmd()">Copy Commands</button>
      <span id="copyState" class="note" style="margin-left:8px"></span>
      <pre id="cliCmd">python3 -m execaudit.cli preflight --input raw_export.csv
python3 -m execaudit.cli anonymize --input raw_export.csv --output anon.csv --volume-scale 0.37 --map-out KEEP_LOCAL_lp_map.json
python3 -m execaudit.cli audit --input anon.csv --quotes ref_quotes.csv --output output/pilot-01 --clock dropcopy_ms
python3 -m execaudit.cli verify output/pilot-01</pre>
    </div>
  </section>

  <footer>
    <span>Apex Growth Systems LLC &middot; AGPL-3.0-or-later OSS core; commercial terms for internal embedding &amp; retainers.</span>
    <span>Diagnostics: <code>{esc(contact_email)}</code></span>
  </footer>
</div>
<script>
const PERSONAS = {{
  dealing: {{
    title: "Stop Guessing Which LP Is Taxing Your Flow",
    body: "Separate half-spread, slippage, last-look reject asymmetry, and 5-horizon markouts per LP with Decimal exactness. Clock-gated: refuses sub-second markouts on coarse broker_sec timestamps.",
    proof: "Pre-built auto-adapters for FIX 35=8, MT5, cTrader, and generic CSV exports."
  }},
  cfo: {{
    title: "Conservative 25%-Haircut Payback Before Signing",
    body: "Model capping your highest-cost LP at 10%, 5%, or 0% flow share with explicit impact haircuts, diagnostic payback days, and a standardized 48-hour fixed-fee SOW (no unpredictable usage spikes).",
    proof: "Every bundle ships TEARSHEET.html + SALES_PACKET.html ready for IC/board distribution."
  }},
  ciso: {{
    title: "Clear Security Review In One Pass",
    body: "Zero pip dependencies, zero outbound sockets, zero live order-routing keys, and client-side HMAC-SHA256 masking before any file leaves your network. Includes pre-answered 12-question SIG-Lite & SHA-256 tamper chain.",
    proof: "Verify every artifact offline with execaudit verify + 7/7 negative fault controls."
  }},
  partner: {{
    title: "Run N Client Audits Simultaneously",
    body: "FX bridge integrators and execution consultants process entire client books concurrently via execaudit batch --discover-dir, ranking desks by readiness and monthly leakage in one command center.",
    proof: "Strict per-tenant fault isolation plus opt-in k-anonymous (k >= 5) peer quartile reports."
  }}
}};

function showPersona(key, btn) {{
  document.querySelectorAll('.tab').forEach(function(b) {{ b.setAttribute('aria-selected', 'false'); }});
  btn.setAttribute('aria-selected', 'true');
  var p = PERSONAS[key];
  document.getElementById('personaBox').innerHTML =
    '<strong style="font-size:16px">' + p.title + '</strong>' +
    '<p style="color:#d4d4d8;margin:8px 0">' + p.body + '</p>' +
    '<div class="note">' + p.proof + '</div>';
}}

function fmtUsd(n) {{
  return '$' + Math.round(n).toLocaleString('en-US');
}}

function recalc() {{
  var notionalM = parseFloat(document.getElementById('notional').value) || 0;
  var bpsRt = parseFloat(document.getElementById('bps').value) || 0;
  var haircutPct = parseFloat(document.getElementById('haircut').value) || 0;
  var fee = Math.max(500, parseFloat(document.getElementById('fee').value) || 7500);

  document.getElementById('notionalVal').textContent = '$' + notionalM + 'M';
  document.getElementById('bpsVal').textContent = bpsRt.toFixed(2) + ' bps';
  document.getElementById('haircutVal').textContent = haircutPct + '%';

  // bps/RT divided by 2 for one-way notional reallocated
  var grossMo = (notionalM * 1e6) * ((bpsRt / 2) / 10000);
  var netMo = grossMo * (1 - haircutPct / 100);
  var annualNet = netMo * 12;
  var mult = annualNet / fee;
  var payback = netMo > 0 ? (fee / (netMo / 30)) : Infinity;

  document.getElementById('outGross').textContent = fmtUsd(grossMo);
  document.getElementById('outNet').textContent = fmtUsd(netMo);
  document.getElementById('outAnnual').textContent = fmtUsd(annualNet);
  document.getElementById('outPayback').textContent = isFinite(payback) ? payback.toFixed(1) + 'd' : 'n/a';
  document.getElementById('outMult').textContent = mult.toFixed(1) + 'x';
  document.getElementById('outTier').textContent =
    mult >= 10 ? 'Strong 10x+ fit - Tier 1 14-day Sprint / Tier 3 Enterprise' :
    (mult >= 3 ? 'Viable 3x-10x fit - Tier 1 Sprint or Tier 2 Retainer' : 'Below 3x floor - stay on free AGPL OSS self-serve');
}}

function copyCmd() {{
  var txt = document.getElementById('cliCmd').textContent;
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(txt).then(function() {{
      document.getElementById('copyState').textContent = 'Copied.';
    }});
  }} else {{
    document.getElementById('copyState').textContent = 'Select and copy above.';
  }}
}}

showPersona('dealing', document.querySelector('.tab'));
recalc();
</script>
</body>
</html>
"""
