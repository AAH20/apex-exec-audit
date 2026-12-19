# Synthetic Case Study: 30-Day Multi-LP PoP Leakage Audit (`demo-seed42`)

> **EXPLICITLY SYNTHETIC:** Generated deterministically by `execaudit/core/synthetic.py` (`seed=42`, `orders_per_pair=200`, `span_days=30`). No real broker, LP, or client data is represented here.

## Scenario

A Prime-of-Prime desk routes an M5 mean-reversion FX flow (`EURUSD`, `GBPUSD`, `USDCHF`) across three liquidity providers:
- `LP_ALPHA` (35% target share): tight pricing, low rejects, low latency.
- `LP_BETA` (35% target share): wider spread, moderate slippage.
- `LP_TOXIC` (30% target share): quotes a tight top-of-book screen spread (0.10 pip half-spread, matching `LP_ALPHA`), but applies asymmetric last-look rejects (14% buy vs 4.5% sell) and adverse fill slippage.

The desk checks realized execution against the three published `EXECUTION_QUALITY_SPEC.md` cost ceilings from [AAH20/apex-quant](https://github.com/AAH20/apex-quant).

## Reproducing the Numbers

```bash
cd projects/apex_exec_audit
python3 -m execaudit.cli demo --output output/demo --orders-per-pair 200 --seed 42
python3 -m execaudit.cli verify output/demo
```

## Measured Output

| LP | Orders | Fills | Rejects | Reject % | Buy/Sell Asym | Half-Spd | Slip | Comm | All-In (pips/RT) | All-In (bps/RT) | Cost (USD) | Last-Look | Reject Opp (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LP_ALPHA` | 212 | 212 | 0 | 0.00% | 0.00% | 0.1000 | 0.0137 | 0.1277 | **0.4828** | 0.4538 | $6,433.08 | 0 | $0.00 |
| `LP_BETA` | 203 | 199 | 4 | 1.97% | 0.14% | 0.1500 | 0.1003 | 0.1962 | **0.8930** | 0.8191 | $11,806.70 | 0 | $144.01 |
| `LP_TOXIC` | 185 | 171 | 14 | 7.57% | 5.92% | 0.1000 | 0.3581 | 0.2643 | **1.4448** | 1.3665 | $16,454.27 | 14 | $1,198.66 |

### Post-Fill Markouts (pips, + = move in order direction)

| LP | +50ms | +250ms | +1s | +5s | +60s |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `LP_ALPHA` | -0.1130 | -0.0984 | -0.1036 | -0.0952 | -0.0939 |
| `LP_BETA` | -0.2287 | -0.2126 | -0.1695 | -0.1462 | -0.1232 |
| `LP_TOXIC` | -0.3617 | -0.2363 | -0.0324 | 0.1125 | 0.2086 |

### Cost-Ceiling Gate Verdicts (`apex-quant` Reference Ceilings)

| Book | Symbol | Verdict | RTs | Realized (pips/RT) | Break-even IR | CI Floor | Reject % | Excess vs Best LP (USD) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `m5_mr` | `EURUSD` | **KILLED** | 98 | 0.9584 | 0.743 | 0.317 | 2.00% | $6,009.58 |
| `m5_mr` | `GBPUSD` | **KILLED** | 98 | 0.9573 | 0.739 | 0.241 | 2.00% | $5,086.09 |
| `m5_mr` | `USDCHF` | **KILLED** | 95 | 0.8336 | 0.733 | 0.347 | 5.00% | $5,218.68 |

## Why This Matters to a Desk

- Comparing LPs on **screen spread alone** would rate `LP_TOXIC` tied with `LP_ALPHA` (0.10 pip half-spread).
- Including slippage, commission, and last-look rejects shows `LP_TOXIC` costs **3.0x more per round trip** (1.4448 vs 0.4828 pips/RT) plus **$1,198.66** in 1s reject opportunity cost.
- Re-routing synthetic flow to `LP_ALPHA`'s cost profile saves **$16,282.16/month** (and drops all three pairs close to the `apex-quant` working margin rather than killing every book).
- Independent Decimal oracle: **PASS** (3 LPs, 582 fills, 0 mismatches). Fault controls: **7/7 detected**.
- `integrity_verdict: PASS` | `release_verdict: REJECT` (because all three books hit `KILLED`).
