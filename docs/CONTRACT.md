# Frozen Contract: `apex.execaudit.tca@0.1`

## 1. Accounting Invariants

- All prices, quantities, notionals, spreads, slippages, commissions, financing charges, markouts, and USD totals use `decimal.Decimal` parsed strictly from strings. Binary `float` values never enter accounting calculations.
- `NaN`, `Inf`, and empty numeric strings fail parsing explicitly.
- Reference `arrival_mid` and `arrival_spread_price` come from drop-copy enrichment tags (`9001`, `9002`) when present, otherwise from `QuoteTape.at_or_before(symbol, timestamp_ns)` with a 5-second staleness ceiling.

## 2. Exact Per-Fill Cost Formulas

For a fill event with side sign $s \in \{+1, -1\}$, execution quantity $q$, fill price $p$, pip size $\pi$, and quote-to-USD factor $u$:

$$\text{notional}_{\text{USD}} = q \cdot p \cdot u, \qquad \text{pip\_val}_{\text{USD}} = q \cdot \pi \cdot u$$

$$\text{half\_spread}_{\text{USD}} = \frac{\text{spread}/2}{\pi} \cdot \text{pip\_val}_{\text{USD}}, \qquad \text{slippage}_{\text{USD}} = \left(\frac{s(p - \text{mid}) - \text{spread}/2}{\pi}\right) \cdot \text{pip\_val}_{\text{USD}}$$

$$\text{cost}_{\text{USD}} = \text{half\_spread}_{\text{USD}} + \text{slippage}_{\text{USD}} + \text{commission}_{\text{USD}} + \text{financing}_{\text{USD}}$$

Per-LP round-trip metrics (2 sides):

$$\text{all\_in\_pips\_rt} = 2 \cdot \frac{\sum \text{cost}_{\text{USD}}}{\sum \text{pip\_val}_{\text{USD}}}, \qquad \text{all\_in\_bps\_rt} = 2 \cdot \frac{\sum \text{cost}_{\text{USD}}}{\sum \text{notional}_{\text{USD}}} \cdot 10000$$

## 3. Markout Sign Convention & Clock Gate

For horizon $h$ ms, if a future quote exists within `[t + h, t + h + 2s]`:

$$\text{markout\_pips}(h) = \frac{s \cdot (\text{mid}_{t+h} - p)}{\pi}$$

- Positive markout: market moved in the order's direction after the fill (adverse to liquidity provider).
- Negative markout: immediate adverse move against the taker (spread/impact cost).

A horizon $h$ is measured **only** if clock resolution $r$ satisfies $5r \le h$ and clock source is neither `bar_only` nor `unknown`. Otherwise the cell emits `UNMEASURED` with the exact refusal reason.

## 4. Cost-Ceiling Verdict Ordering

Fail-closed precedence:

1. `KILLED`: realized `all_in_pips_rt > breakeven_ir_pips_rt` (outranks `UNMEASURED` so an already-losing execution path stays blocked even on small samples).
2. `UNMEASURED`: `round_trips_observed < min_round_trips` or arrival reference quotes are missing.
3. `MARGINAL`: clears point break-even, but either `reject_rate > max_reject_rate` or `all_in_pips_rt > ci_lower_pips_rt`.
4. `CLEAR`: clears CI lower floor and reject budget with sufficient sample size.

## 5. Atlas v0.1 Compatibility

`execaudit/evidence/atlas_emitter.py` emits `run.json` matching `AAH20/Apex_PerfAtlas/contracts/run.schema.json` (`0.1.0`):
- Only sets `claim_kind: "measured"` and `status: "valid"` when a real 40-hex git commit, dirty flag, hashes, boundaries, and artifacts exist. Otherwise emits `claim_kind: "estimate"` and `status: "incomplete"`.
- Expresses bps cost as dimensionless `ratio` to stay strictly inside the Atlas v0.1 `unit` enum.
- Never sets `validation: "independent_measurement"` or `"published_stac_report"` without an external receipt.
