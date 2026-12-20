# Commercial Playbook: Parallel Diagnostics & Compounding Growth

> **Note:** Prices, conversion steps, and payback examples below are commercial offer hypotheses and model templates, not observed customer revenue.

## 1. Offer Ladder (Designed for Fast Signature)

| Tier | Scope | Friction to Buy | Turnaround | Target Buyer |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 0: OSS Wedge** | Public CLI, synthetic case study, `anonymize`, `audit`, `verify`, `TEARSHEET.html` | Zero (self-serve, 0 deps) | 10 min | Quant engineers, Heads of Execution |
| **Tier 1: 14-Day Read-Only Diagnostic** | Up to 90 days of anonymized drop-copy/MT5/cTrader fills, custom ceiling specs, LP routing call, sealed bundle + tear sheet | Low (read-only, zero-PII, no colo) | 48 hrs after file receipt | FX/CFD brokers, PoP desks, prop firms |
| **Tier 2: Monthly Retainer / Release Gate** | Automated weekly LP drift reports, CI gate before LP/router changes, signed best-ex compliance packs | Medium (recurring ops) | Ongoing | Multi-LP desks, small quant funds |
| **Tier 3: Custom Adapter / On-Prem License** | Proprietary FIX/SBE/ITCH parsers, C++20/Rust batch replay (`Apex_ULL` bridge), dedicated internal deployment | Higher (procurement) | 4 to 8 weeks | Larger brokers, institutional funds |

## 2. Why Parallel Contract Velocity Compounds

1. **Zero integration bottleneck:** `execaudit/ingest/adapters.py` auto-detects FIX `35=8`, MT5, cTrader, canonical CSV, and generic CSV exports.
2. **Zero security-review deadlock:** Prospects run `execaudit anonymize` locally before transmitting data; no order-routing keys, no PII, no true notional disclosure.
3. **Pre-flight & persona attraction:** `execaudit preflight` and `execaudit qualify` turn every audit into `SALES_PACKET.html` with role-specific buying-committee hooks (`Head of Dealing`, `CFO`, `CISO`) and a 1-click forwardable Champion Brief.
4. **N-way simultaneous execution:** `execaudit batch --discover-dir ./exports --output output/cohort-01 --workers 8` (or `--manifest clients.json`) processes independent client desks concurrently with strict per-tenant isolation, ranking desks by close readiness + monthly USD leakage in `PORTFOLIO_COMMAND_CENTER.html`.
5. **Same-week internal buy-in:** Every bundle emits `TEARSHEET.html` alongside conservative (25% haircut) reallocation scenarios, payback days, and a standardized 48h Mutual Action Plan (`SALES_PACKET.html`).
6. **Compounding NRR + opt-in peer flywheel:** Every desk receives `peer_digest.json` (`opt_in: false`, zero PII, zero LP names, zero USD totals). Simulated 24-month compounding growth and parallel velocity are exposed via `execaudit gtm-sim`.

## 3. Parallel Batch Manifest & Zero-Config Discovery

```json
[
  {"tenant_id": "desk_a", "input": "desk_a.fix", "quotes": "desk_a_quotes.csv", "clock": "dropcopy_ms"},
  {"tenant_id": "desk_b", "input": "desk_b_mt5.csv", "clock": "broker_sec"}
]
```

Run all desks concurrently via manifest or automatic directory discovery:

```bash
python3 -m execaudit.cli batch --manifest clients.json --output output/cohort-01 --workers 4
python3 -m execaudit.cli batch --discover-dir ./exports --output output/cohort-02 --workers 8
python3 -m execaudit.cli gtm-sim --contracts 12 --workers 4 --months 24
```

Contact for scoped read-only diagnostics: `aah@a2zsoc.com`.
