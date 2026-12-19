"""Deterministic synthetic FX/PoP drop-copy & quote-tape generator.

EXPLICITLY SYNTHETIC: used for reproducible demos, fault testing, and benchmarks.
Not real broker data and not a profitability claim.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import random
from decimal import Decimal
from typing import Dict, List, Tuple

from execaudit.models import EventKind, OrderEvent, QuoteTick, Side

BASE_EPOCH_NS = 1_767_225_600_000_000_000  # 2026-01-01T00:00:00Z

# Synthetic LP profiles modelling realistic PoP execution dispersion:
# - LP_ALPHA: tight direct-ish pricing, low reject rate, clean fills
# - LP_BETA: moderate spread, slightly higher slippage
# - LP_TOXIC: appears tight on screen, hides last-look rejects + adverse slippage
SYNTHETIC_LP_PROFILES: Dict[str, Dict[str, object]] = {
    "LP_ALPHA": {
        "half_spread_pips": "0.08",
        "slippage_mean_pips": "0.03",
        "slippage_std_pips": "0.05",
        "comm_usd_per_m": "12.00",
        "buy_reject_prob": 0.015,
        "sell_reject_prob": 0.015,
        "lat_ms_base": "4.2",
        "post_fill_drift_pips": "0.02",
    },
    "LP_BETA": {
        "half_spread_pips": "0.14",
        "slippage_mean_pips": "0.11",
        "slippage_std_pips": "0.09",
        "comm_usd_per_m": "18.00",
        "buy_reject_prob": 0.035,
        "sell_reject_prob": 0.030,
        "lat_ms_base": "9.5",
        "post_fill_drift_pips": "0.08",
    },
    "LP_TOXIC": {
        "half_spread_pips": "0.10",
        "slippage_mean_pips": "0.34",
        "slippage_std_pips": "0.14",
        "comm_usd_per_m": "25.00",
        "buy_reject_prob": 0.140,
        "sell_reject_prob": 0.045,
        "lat_ms_base": "38.0",
        "post_fill_drift_pips": "0.42",
    },
}

SYMBOLS: Dict[str, Tuple[Decimal, Decimal, Decimal]] = {
    # symbol: (base_mid, pip_size, quote_to_usd)
    "EURUSD": (Decimal("1.08500"), Decimal("0.0001"), Decimal("1")),
    "GBPUSD": (Decimal("1.26400"), Decimal("0.0001"), Decimal("1")),
    "USDCHF": (Decimal("0.88200"), Decimal("0.0001"), Decimal("1.1338")),
}


def generate_synthetic_dataset(
    seed: int = 42,
    orders_per_pair: int = 120,
    span_days: int = 30,
) -> Tuple[List[OrderEvent], List[QuoteTick]]:
    """Generate deterministic drop-copy events and aligned reference quotes."""
    rng = random.Random(seed)
    events: List[OrderEvent] = []
    quotes: List[QuoteTick] = []
    lps = list(SYNTHETIC_LP_PROFILES.keys())
    lp_weights = [0.35, 0.35, 0.30]

    total_orders = orders_per_pair * len(SYMBOLS)
    step_ns = (span_days * 86_400_000_000_000) // max(1, total_orders)
    order_idx = 0

    for symbol, (base_mid, pip_size, q2u) in SYMBOLS.items():
        mid = base_mid
        for _ in range(orders_per_pair):
            order_idx += 1
            ts_ns = BASE_EPOCH_NS + order_idx * step_ns
            lp = rng.choices(lps, weights=lp_weights, k=1)[0]
            prof = SYNTHETIC_LP_PROFILES[lp]
            side = Side.BUY if rng.random() < 0.5 else Side.SELL

            # Random walk mid
            step_pips = Decimal(str(round(rng.uniform(-0.8, 0.8), 2)))
            mid = (mid + step_pips * pip_size).quantize(Decimal("0.00001"))

            half_sp_pips = Decimal(str(prof["half_spread_pips"]))
            spread_price = (half_sp_pips * Decimal("2") * pip_size).quantize(Decimal("0.00001"))
            half_sp_price = spread_price / Decimal("2")
            bid = (mid - half_sp_price).quantize(Decimal("0.00001"))
            ask = (mid + half_sp_price).quantize(Decimal("0.00001"))

            # Arrival quote tick
            quotes.append(QuoteTick(symbol=symbol, timestamp_ns=ts_ns, bid=bid, ask=ask))

            # Order size in base units (0.5M to 2.0M notional-scale)
            qty = Decimal(str(rng.choice([500_000, 1_000_000, 1_500_000, 2_000_000])))
            cl_ord_id = f"SYN-{order_idx:06d}"
            lat_ms = Decimal(str(prof["lat_ms_base"])) + Decimal(
                str(round(rng.uniform(0.1, 3.0), 2))
            )

            # Submit NEW event
            events.append(
                OrderEvent(
                    event_id=f"EV-{order_idx:06d}-N",
                    cl_ord_id=cl_ord_id,
                    symbol=symbol,
                    venue_lp=lp,
                    side=side,
                    kind=EventKind.NEW,
                    timestamp_ns=ts_ns,
                    order_qty=qty,
                    exec_qty=Decimal("0"),
                    price=ask if side is Side.BUY else bid,
                    limit_price=ask if side is Side.BUY else bid,
                    arrival_mid=mid,
                    arrival_spread_price=spread_price,
                    pip_size=pip_size,
                    quote_to_usd=q2u,
                    book_id="m5_mr",
                    raw_source="synthetic",
                )
            )

            rej_prob = float(
                prof["buy_reject_prob"] if side is Side.BUY else prof["sell_reject_prob"]
            )
            exec_ts_ns = ts_ns + int(lat_ms * Decimal("1000000"))

            if rng.random() < rej_prob:
                reason = "last_look_price_moved" if lp == "LP_TOXIC" else "liquidity_exhausted"
                events.append(
                    OrderEvent(
                        event_id=f"EV-{order_idx:06d}-R",
                        cl_ord_id=cl_ord_id,
                        symbol=symbol,
                        venue_lp=lp,
                        side=side,
                        kind=EventKind.REJECT,
                        timestamp_ns=exec_ts_ns,
                        order_qty=qty,
                        exec_qty=Decimal("0"),
                        price=ask if side is Side.BUY else bid,
                        limit_price=ask if side is Side.BUY else bid,
                        arrival_mid=mid,
                        arrival_spread_price=spread_price,
                        reject_reason=reason,
                        latency_ms=lat_ms,
                        pip_size=pip_size,
                        quote_to_usd=q2u,
                        book_id="m5_mr",
                        raw_source="synthetic",
                    )
                )
                # Adverse post-reject drift
                drift_pips = Decimal(str(prof["post_fill_drift_pips"])) + Decimal("0.20")
            else:
                sl_mean = float(str(prof["slippage_mean_pips"]))
                sl_std = float(str(prof["slippage_std_pips"]))
                sl_pips = Decimal(str(round(rng.gauss(sl_mean, sl_std), 3)))
                fill_px = (
                    mid + side.sign * (half_sp_pips + sl_pips) * pip_size
                ).quantize(Decimal("0.00001"))
                notional_m = (qty * fill_px * q2u) / Decimal("1000000")
                comm_usd = (notional_m * Decimal(str(prof["comm_usd_per_m"]))).quantize(
                    Decimal("0.01")
                )
                events.append(
                    OrderEvent(
                        event_id=f"EV-{order_idx:06d}-F",
                        cl_ord_id=cl_ord_id,
                        symbol=symbol,
                        venue_lp=lp,
                        side=side,
                        kind=EventKind.FILL,
                        timestamp_ns=exec_ts_ns,
                        order_qty=qty,
                        exec_qty=qty,
                        price=fill_px,
                        limit_price=ask if side is Side.BUY else bid,
                        arrival_mid=mid,
                        arrival_spread_price=spread_price,
                        commission_usd=comm_usd,
                        financing_usd=Decimal("0"),
                        latency_ms=lat_ms,
                        pip_size=pip_size,
                        quote_to_usd=q2u,
                        book_id="m5_mr",
                        raw_source="synthetic",
                    )
                )
                drift_pips = Decimal(str(prof["post_fill_drift_pips"]))

            # Future quote ticks for markout horizons (+50ms, +250ms, +1s, +5s, +60s)
            for h_ms, mult in (
                (50, Decimal("0.25")),
                (250, Decimal("0.55")),
                (1000, Decimal("1.00")),
                (5000, Decimal("1.35")),
                (60000, Decimal("1.60")),
            ):
                noise = Decimal(str(round(rng.gauss(0.0, 0.08), 3)))
                fut_mid = (
                    mid + side.sign * (drift_pips * mult + noise) * pip_size
                ).quantize(Decimal("0.00001"))
                fut_ts = exec_ts_ns + h_ms * 1_000_000
                quotes.append(
                    QuoteTick(
                        symbol=symbol,
                        timestamp_ns=fut_ts,
                        bid=(fut_mid - half_sp_price).quantize(Decimal("0.00001")),
                        ask=(fut_mid + half_sp_price).quantize(Decimal("0.00001")),
                    )
                )

    return events, quotes


def events_to_fix_lines(events: List[OrderEvent], sep: str = "|") -> List[str]:
    """Serialize normalized OrderEvents to FIX 4.4 ExecutionReport lines."""
    lines: List[str] = []
    for ev in events:
        if ev.kind is EventKind.NEW:
            exec_type, ord_status = "0", "0"
        elif ev.kind is EventKind.PARTIAL_FILL:
            exec_type, ord_status = "1", "1"
        elif ev.kind is EventKind.FILL:
            exec_type, ord_status = "2", "2"
        elif ev.kind is EventKind.REJECT:
            exec_type, ord_status = "8", "8"
        else:
            exec_type, ord_status = "4", "4"
        fields = [
            "8=FIX.4.4",
            "35=8",
            f"11={ev.cl_ord_id}",
            f"17={ev.event_id}",
            f"150={exec_type}",
            f"39={ord_status}",
            f"55={ev.symbol}",
            f"30={ev.venue_lp}",
            f"54={'1' if ev.side is Side.BUY else '2'}",
            f"38={format(ev.order_qty, 'f')}",
            f"32={format(ev.exec_qty, 'f')}",
            f"31={format(ev.price, 'f')}",
            f"60={ev.timestamp_ns}",
            f"12={format(ev.commission_usd, 'f')}",
        ]
        if ev.limit_price is not None:
            fields.append(f"44={format(ev.limit_price, 'f')}")
        if ev.arrival_mid is not None:
            fields.append(f"9001={format(ev.arrival_mid, 'f')}")
        if ev.arrival_spread_price is not None:
            fields.append(f"9002={format(ev.arrival_spread_price, 'f')}")
        if ev.financing_usd != Decimal("0"):
            fields.append(f"9003={format(ev.financing_usd, 'f')}")
        if ev.latency_ms is not None:
            fields.append(f"9004={format(ev.latency_ms, 'f')}")
        fields.append(f"9005={ev.book_id}")
        if ev.quote_to_usd != Decimal("1"):
            fields.append(f"9006={format(ev.quote_to_usd, 'f')}")
        if ev.reject_reason:
            fields.append(f"58={ev.reject_reason}")
        lines.append(sep.join(fields))
    return lines
