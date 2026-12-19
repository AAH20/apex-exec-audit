# Self-Serve Pilot Onboarding (Zero-PII, Read-Only)

This checklist lets any FX/CFD broker, Prime-of-Prime desk, prop firm, or quant fund evaluate `Apex_ExecAudit` in under 10 minutes without sharing raw client IDs, live routing keys, or true trading volumes.

## 1. Local Anonymization (Runs Entirely On Your Machine)

`execaudit` uses Python 3.11+ standard library only and makes zero network calls. Run it on any FIX `35=8` drop-copy log or MT5/cTrader/generic CSV export:

```bash
python3 -m execaudit.cli anonymize \
  --input raw_broker_export.csv \
  --output anonymized_fills.csv \
  --volume-scale 0.37 \
  --map-out KEEP_LOCAL_lp_map.json
```

What leaves your machine:
- Pseudonymized `EV_*`, `ORD_*`, `LP_*`, and `BOOK_*` HMAC-SHA256 tokens.
- Scaled quantities and USD commissions (ratios, bps/RT, pips/RT, and reject rates stay exact).
- Keep `KEEP_LOCAL_lp_map.json` strictly inside your perimeter to translate `LP_XXXXXX` back to real venue names after reviewing the report.

## 2. Generate Your Sealed Diagnostic Bundle

```bash
python3 -m execaudit.cli audit \
  --input anonymized_fills.csv \
  --quotes reference_quotes.csv \
  --output output/pilot-run-01 \
  --clock dropcopy_ms
```

Verify every artifact independently:

```bash
python3 -m execaudit.cli verify output/pilot-run-01
```

## 3. Deliverables Produced Per Run

| Artifact | Purpose | Audience |
| :--- | :--- | :--- |
| `TEARSHEET.html` | Single-file print-ready executive summary with cost bars and payback estimates | COO / CFO / IC |
| `REPORT.md` | Full LP cost decomposition, 5-horizon markouts, ceiling verdicts, and limitations | Head of Execution / PM |
| `savings_scenarios.json` | Counterfactual LP share caps (`10%`, `5%`, `0%`) with 25% impact haircut | Routing Desk |
| `findings.json` | Machine-readable Decimal-formatted metrics, oracle check, and fault controls | Quant / Engineering |
| `run.json` | `Apex_PerfAtlas` v0.1 manifest (`schema_version: 0.1.0`) | Evidence / Audit |
| `ledger.json` | Append-only SHA-256 hash chain linking inputs, TCA, oracle, and verdicts | Compliance / Risk |
| `peer_digest.json` | Optional zero-PII ratio-only digest (`opt_in: false` by default) | Peer Comparison |
