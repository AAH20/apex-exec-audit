# GTM & ICP Playbook: Qualification, Parallel Contracts & Growth Rate

Companion to [`COMMERCIAL_PLAYBOOK.md`](COMMERCIAL_PLAYBOOK.md) and [`SELF_SERVE_PILOT.md`](SELF_SERVE_PILOT.md). Defines the **upstream ICP gates**, **triangulated market-sizing template**, **parallel-close SLA**, and **growth-loop metrics** backed by:

- `execaudit/ops/icp_qualifier.py` (`qualify_icp`, buyer-persona hooks, Champion Brief, 48h Mutual Action Plan)
- `execaudit/ops/cohort_growth.py` (`model_cohort_growth`, `model_parallel_contract_velocity`, `project_compounding_growth`, `reconcile_market_sizing`)
- `execaudit/evidence/sales_packet.py` (`render_sales_packet_html`) & `execaudit/evidence/command_center.py` (`render_portfolio_command_center_html`)
- CLI entrypoints: `execaudit preflight`, `execaudit qualify`, `execaudit batch --discover-dir`, `execaudit gtm-sim`

> **Evidence boundary:** All price anchors, conversion rates, and growth scenarios are explicit commercial hypotheses (`claim_kind="model_estimate"`), **not** observed customer revenue or sourced market claims.

---

## 1. Kotler-Gated ICP Scorecard

Every candidate segment must pass **substantiality** and **accessibility** before outbound spend or custom engineering is allocated:

| Segment | Measurable | Substantial | Accessible | Differentiable | Actionable | Decision |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Mid-market FX/CFD Prime-of-Prime & multi-LP brokers** | High (`FIX 35=8`, reject rates) | High (multi-LP flow) | High (bridge ecosystem, Head of Dealing) | High (offline zero-PII + independent oracle) | High (LP cap/re-route lever) | **Primary ICP (`TIER_1` / `TIER_3`)** |
| **Systematic FX & prop-trading desks** | High (tick/drop-copy cost vs. edge) | Med-High | High (GitHub/quant channels) | High (`apex-quant` ceiling gate) | High (execution blocks/re-routes) | **Primary ICP (`TIER_1` / `TIER_2`)** |
| **FX bridge integrators & execution consultants** | Med (client roster count) | High (multi-desk multiplier) | Med-High (named vendor lists) | High (white-label sealed tear sheet) | High (channel partnership) | **Channel Multiplier (Partner)** |
| **Solo retail MT5 traders** | Low (single broker, coarse clock) | Low (low notional/WTP) | High | Low | Low (no LP routing power) | **Anti-ICP (OSS self-serve only)** |

### Automated Scoring Map (`icp_qualifier.py`)

| Gate | Max Pts | Signal Checked in `AuditFindings` |
| :--- | ---: | :--- |
| `measurable_sample` | 20 | Fill count (`>= 100` full score; `>= 20` partial) |
| `substantial_multi_lp` | 25 | Active LP count (`>= 2` required; `>= 3` max) + monthly filled notional |
| `actionable_economics` | 30 | Annualized 25%-haircut savings ÷ diagnostic fee (`>= 10x` full, `>= 3x` viable) + `KILLED` ceilings + high-reject LP (`> 5%`) |
| `clock_readiness` | 15 | `exchange_ns` / `dropcopy_ms` (`15`), `broker_sec` (`8`), `bar_only` / `unknown` (`0`) |
| `data_cleanliness` | 10 | Zero structural anomalies & zero frozen quote blocks |

---

## 2. Triangulated Market Sizing Template (Fill Before Quoting TAM/SAM/SOM)

Never quote a single unsourced market number. Populate **both** tracks side-by-side and reconcile divergence before presenting to investors or partners:

### Top-Down Track (Inputs Required)
- `Global FX/CFD broker, PoP, & systematic execution analytics spend` = `[insert cited source + year]`
- `× Serviceable fraction (multi-LP FX/CFD desks without bespoke in-house TCA)` = `[% assumption + rationale]`
- `= Top-Down SAM`

### Bottoms-Up Track (Inputs Required)
- `Count of active multi-LP FX/CFD brokers + PoP desks + prop desks in target regions` = `[count from regulator/bridge registries]`
- `× Average annual revenue per desk` (e.g., mix of Tier 1 `$7.5k` sprints + Tier 2 `$48k/yr` retainers + Tier 3 custom) = `[$ blend]`
- `= Bottoms-Up SAM`
- **Triangulation Check:** `|Top-Down SAM - Bottoms-Up SAM| / max(Top-Down, Bottoms-Up)`: flag and fix assumptions if divergence exceeds `30%`.

---

## 3. Value Metric & Packaging Rules

- **Why usage/desk-tier instead of per-seat:** Execution auditing delivers **machine/desk-level economic value** (lower all-in bps/RT, fewer last-look rejects). Charging per seat penalizes sharing the tear sheet with COO, CFO, and Risk: the exact people who approve the contract.
- **Free-to-paid line (`AGPL-3.0-or-later`):** Individual evaluation, synthetic demo, local `anonymize`, and `audit`/`verify` stay free to maximize trust and OSS distribution. Companies pay for **speed, scale, recurring automation, custom adapters, and commercial internal-embedding rights** (AGPL exemption).
- **Value-to-fee health bands (modeled in `icp_qualifier.py`):**
  - `strong_10x_plus` (`>= 10x` annual haircut savings / fee): Healthy B2B anchor; fast approval.
  - `viable_3x_to_10x`: Approvable with clear LP-reject urgency.
  - `weak_below_3x`: Churn risk at budget review; route to OSS self-serve unless strategic multi-LP expansion exists.

---

## 4. Time-to-Parallel-Contracts SLA (Eliminating Serial Bottlenecks)

| Serial Bottleneck | Productized Fix | Owner / Artifact |
| :--- | :--- | :--- |
| InfoSec stalls on raw trade data | Local HMAC-SHA256 masking + optional volume scaling before file leaves client | Client runs `anonymize` + reads `sales_packet.html` attestation |
| Mid-audit stalls on bad timestamps | Automated `clock_readiness` + `measurable_sample` pre-flight check | `qualify_icp()` blocks SOW clock until `READY_STANDARD_SOW` |
| Bespoke scoping & pricing per call | Standardized 3-tier offer ladder + fixed 48-hour sprint SOW | `sales_packet.html` milestone table |
| Single-threaded analyst reporting | Concurrent multi-tenant `execaudit batch --workers N` + automated HTML readout | `portfolio_runner.py` + `tearsheet.py` |

---

## 5. Compounding Growth Loops & KPIs

1. **Zero-Trust OSS Wedge:** Engineers test `make demo` in < 10 minutes with zero pip installs → bring `TEARSHEET.html` + `sales_packet.html` internally.
2. **Partner White-Label Loop:** Bridge integrators and execution consultants run `batch` across their book → one partnership unlocks `N` parallel audits.
3. **Opt-In Zero-PII Peer Benchmark Index:** Every run emits `peer_digest.json` (`opt_in: false` default). Once enough real desks opt in, percentile rankings become a compounding data moat.

**Core Weekly Funnel Metrics to Track:**
- `Time-to-First-Anonymized-Sample` (days from first touch to local masked file)
- `Pre-flight Pass Rate` (`READY_STANDARD_SOW` ÷ total qualified uploads)
- `Concurrent Active Sprints` (parallel desks per week without adding analyst headcount)
- `Time Compression Ratio` (`serial_delivery_days ÷ parallel_delivery_days` from `cohort_growth.py`)
- `Sprint → Retainer Conversion %` (track actual vs. model assumptions)
- `Realized vs. Modeled Savings Ratio` (calibrates the 25% haircut empirically over time)
- `Peer Digest Opt-In %` (feeds the benchmark moat)
