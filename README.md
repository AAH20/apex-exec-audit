# Apex_ExecAudit

[![CI](https://github.com/AAH20/apex-exec-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/AAH20/apex-exec-audit/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20stdlib%20only-brightgreen.svg)](#quickstart)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-orange.svg)](https://www.gnu.org/licenses/agpl-3.0.html)

**Read-only FIX drop-copy and broker fill execution-quality auditor.** Decimal-exact cost decomposition, multi-horizon markout scoring, LP last-look reject attribution, strategy cost-ceiling gating, local-first HMAC anonymization, multi-tenant parallel batch execution, executive HTML tear sheets, an independent recomputation oracle, and [Apex_PerfAtlas](https://github.com/AAH20/Apex_PerfAtlas) v0.1 evidence emission.

Pure Python 3.11+ standard library. Zero external dependencies. Zero live order routing.

> **Evidence boundary:** The bundled demo dataset and case study are **explicitly synthetic**. Nothing in this repository is real broker telemetry, a live trading engine, a licensed STAC report, or investment advice.

---

## Why This Exists

Across [AAH20/apex-quant](https://github.com/AAH20/apex-quant) and [AAH20/Apex_ULL](https://github.com/AAH20/Apex_ULL), two facts stand out:

1. In `apex-quant`, a 20-bar M5 mean-reversion signal on GBPUSD produced **+0.4947 pips/RT gross** (95% CI `[0.052, 0.938]`) against **0.960 pips/RT retail cost**. Break-even on EURUSD/GBPUSD/USDCHF sits at **0.733 to 0.743 pips/RT** (`EXECUTION_QUALITY_SPEC.md`). Execution cost decides whether a real edge survives.
2. In `Apex_ULL`, `docs/implementation-status.md` flags the gap between synthetic in-memory benchmarks and audited, timestamp-honest execution records.

`Apex_ExecAudit` sits directly between those two repos. It takes **read-only** FIX `35=8` drop-copy logs or broker/MT5/cTrader CSV exports and emits a hash-chained leakage report, an independent oracle check, and an Atlas v0.1 manifest.

## Quickstart

Requires Python 3.11+. No pip installs required.

```bash
cd projects/apex_exec_audit
make test        # 20 unit, oracle, fault-control, Atlas, and CLI E2E tests
make demo        # Generate synthetic 30-day PoP/LP bundle + raw FIX sample
make verify      # Re-hash every artifact, check ledger chain, re-run oracle
make faults      # Execute all 7 negative fault controls
make benchmark   # Measure offline replay + TCA + oracle throughput
```

Audit a real read-only file (auto-detects FIX `35=8`, MT5 CSV, cTrader CSV, canonical CSV, or generic CSV):

```bash
# 1. Optional: run locally BEFORE sharing files (zero PII, optional volume scaling)
python3 -m execaudit.cli anonymize \
  --input raw_broker_export.csv \
  --output anonymized_fills.csv \
  --volume-scale 0.37 \
  --map-out KEEP_LOCAL_lp_map.json

# 2. Audit one desk and emit REPORT.md, TEARSHEET.html, run.json, ledger.json, peer_digest.json
python3 -m execaudit.cli audit \
  --input anonymized_fills.csv \
  --quotes reference_quotes.csv \
  --output output/client-audit-01 \
  --clock dropcopy_ms

# 3. Pre-flight check any raw export (0 writes, emits ICP score + copy-ready anonymize cmd)
python3 -m execaudit.cli preflight --input raw_broker_export.csv --quotes reference_quotes.csv

# 4. Run N isolated client diagnostics in parallel (explicit manifest or auto-discovered folder)
python3 -m execaudit.cli batch --manifest clients.json --output output/cohort-01 --workers 4
python3 -m execaudit.cli batch --discover-dir ./client_exports --output output/cohort-02 --workers 8

# 5. Simulate parallel-contract velocity, compounding NRR growth, and SAM triangulation
python3 -m execaudit.cli gtm-sim --contracts 12 --workers 4 --months 24
```

Output directory creation fails closed if the target already contains files.

## What It Checks

| Capability | Module | Failure Mode Caught |
| :--- | :--- | :--- |
| Clock epoch & resolution gate | `execaudit/ingest/clock_gate.py` | Refuses sub-second markouts on `broker_sec`, `bar_only`, or `unknown` clocks |
| FIX 4.2/4.4/5.0 drop-copy parser | `execaudit/ingest/fix_dropcopy.py` | Parses SOH, pipe, or semicolon `35=8`/`35=D` logs; warns on malformed lines |
| Broker/MT5 CSV + quote tape | `execaudit/ingest/broker_csv.py`, `quote_tape.py` | Strict `Decimal` parsing; flags frozen-price blocks (`>=5` unchanged ticks) |
| Lifecycle reconciliation | `execaudit/core/lifecycle.py` | Duplicate `ExecID`, reversed timestamps, overfills, last-look reject attribution |
| Decimal TCA & markouts | `execaudit/core/tca.py` | Half-spread, slippage, commission, financing, USD leakage vs best LP, 5 horizons |
| Cost-ceiling gate | `execaudit/core/cost_ceiling.py` | Fail-closed ordering: `KILLED > UNMEASURED > MARGINAL > CLEAR` |
| Independent oracle | `execaudit/oracle/independent_oracle.py` | Separate naive recomputation sharing zero math helpers with `tca.py` |
| Negative fault controls | `execaudit/oracle/fault_controls.py` | 7 injected faults proving duplicate, reversal, overfill, clock, and tamper detection |
| Evidence bundle & ledger | `execaudit/evidence/ledger.py`, `bundle.py` | SHA-256 hash chain, immutable output dir, standalone `verify` re-check |
| Atlas v0.1 emitter & validator | `execaudit/evidence/atlas_emitter.py` | Matches `Apex_PerfAtlas/contracts/run.schema.json` (`0.1.0`) without fake commits |
| Multi-broker auto-adapter | `execaudit/ingest/adapters.py` | Auto-detects FIX, MT5, cTrader, canonical, and generic fill CSV exports |
| Local-first HMAC anonymizer | `execaudit/ops/anonymizer.py` | Pseudonymizes IDs/LPs/books and scales volume locally before sharing |
| Routing savings simulator | `execaudit/ops/savings_model.py` | Counterfactual LP share caps (`10%`/`5%`/`0%`) with 25% impact haircut |
| Executive HTML tear sheet | `execaudit/evidence/tearsheet.py` | Single-file dark-slate print-ready `TEARSHEET.html` for COO/CFO/IC review |
| Parallel batch runner & war room | `execaudit/ops/portfolio_runner.py`, `evidence/command_center.py` | Runs N isolated client diagnostics concurrently (`manifest` or `--discover-dir`), emitting `PORTFOLIO_COMMAND_CENTER.html` |
| ICP attraction & MAP engine | `execaudit/ops/icp_qualifier.py`, `evidence/sales_packet.py` | Kotler 5-gate scoring, buyer-persona hooks, 10s Champion Brief, and 48h parallel `SALES_PACKET.html` |
| Parallel velocity & growth engine | `execaudit/ops/cohort_growth.py` | Time-to-parallel-contracts SLA, 24m compounding NRR trajectory, peer-moat flywheel, SAM check |
| Opt-in peer digest | `execaudit/ops/redacted_digest.py` | Ratio-only zero-PII `peer_digest.json` (`opt_in: false` by default) |
| K-anonymous peer pool | `execaudit/ops/peer_pool.py` | `execaudit peer-pool` enforces opt-in, zero-PII, SHA-256, separation, and `k>=5` |
| Diagnostic SOW draft | `execaudit/evidence/sow_generator.py` | `execaudit sow` emits a SHA-256-bound 14-day read-only SOW template |
| War-room command center | `execaudit/evidence/command_center.py` | `COMMAND_CENTER.html` aggregates parallel tenants, readiness, and 24m model |

## Split Verdicts

Following [Apex_QuantFabric](https://github.com/AAH20/Apex_QuantFabric), every bundle keeps two verdicts separate:

- **`integrity_verdict` (`PASS` / `FAIL`)**: Oracle reconciled every LP count, notional, USD cost, and pip/bps figure; all 7 fault controls were detected.
- **`release_verdict` (`PASS` / `REJECT`)**: Integrity passed, zero structural anomalies, and zero books/symbols returned `KILLED` or `UNMEASURED` against their declared cost ceiling.

## Measured Demo Snapshot (`seed=42`, Synthetic)

Full breakdown: [`docs/CASE_STUDY_SYNTHETIC.md`](docs/CASE_STUDY_SYNTHETIC.md).

- Dataset: 30 days (29.95 span), 600 orders, 1,200 FIX events, 582 fills, 18 rejects, 3 LPs (`LP_ALPHA`, `LP_BETA`, `LP_TOXIC`).
- Realized cost: **$34,694.05** (`LP_ALPHA`: **0.4828 pips/RT**, `LP_BETA`: **0.8930 pips/RT**, `LP_TOXIC`: **1.4448 pips/RT** with 7.57% reject rate and 14 last-look rejects).
- Estimated monthly leakage vs best LP: **$16,282.16**.
- Reference `apex-quant` M5 mean-reversion ceilings: `EURUSD`, `GBPUSD`, and `USDCHF` all evaluate to **`KILLED`** (`integrity_verdict: PASS`, `release_verdict: REJECT`).
- Offline throughput on Apple Silicon (Python 3.14.7, pure stdlib, single thread):

| Orders/Pair | Events | Quotes | Fills | Index (ms) | TCA (ms) | Oracle (ms) | Events/s | Oracle |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 200 | 1,200 | 3,600 | 582 | 0.65 | 69.26 | 6.39 | 15,727.3 | PASS |
| 1,000 | 6,000 | 18,000 | 2,878 | 4.21 | 93.42 | 22.04 | 50,140.4 | PASS |
| 2,500 | 15,000 | 45,000 | 7,183 | 13.31 | 171.50 | 19.12 | 73,552.2 | PASS |

*(Full process timing excludes disk serialization; not a wire-latency or STAC claim.)*

## Architecture & Pilot Docs

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): Archify V2 component graph, sequence diagram, and module map.
- [`docs/CONTRACT.md`](docs/CONTRACT.md): Exact Decimal formulas, clock-gating rules, and Atlas v0.1 invariants.
- [`docs/SELF_SERVE_PILOT.md`](docs/SELF_SERVE_PILOT.md): 10-minute zero-PII onboarding checklist for brokers, PoP desks, and funds.
- [`docs/COMMERCIAL_PLAYBOOK.md`](docs/COMMERCIAL_PLAYBOOK.md): Offer ladder, parallel batch manifest, and growth loop.

## Portfolio Integration

- **[Apex_ULL](https://github.com/AAH20/Apex_ULL)**: Native C++20/Rust queue, matching, and feed baselines; shares the Atlas v0.1 evidence model.
- **[apex-quant](https://github.com/AAH20/apex-quant)**: Supplies the empirical M5 FX cost-ceiling specs cited in `default_apex_quant_ceilings()`.
- **[Apex_PerfAtlas](https://github.com/AAH20/Apex_PerfAtlas)**: Schema contract (`run.schema.json` v0.1.0) implemented by `execaudit/evidence/atlas_emitter.py`.
- **[Apex_QuantFabric](https://github.com/AAH20/Apex_QuantFabric)**: Independent oracle, fault-control, and split-verdict pattern.

## License and Commercial Diagnostics

Copyright 2026 Ahmed Hassan / Apex Growth Systems LLC. `AGPL-3.0-or-later`.
For scoped read-only FX/PoP execution-quality diagnostics or custom drop-copy adapters: `aah@a2zsoc.com`.
