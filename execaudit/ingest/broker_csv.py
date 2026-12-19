"""Read-only CSV loader for broker/MT5/cTrader/PoP fills and reference quotes.

Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import List, Optional, Tuple

from execaudit.ingest.clock_gate import (
    infer_clock_spec,
    parse_decimal_strict,
    parse_timestamp_to_ns,
)
from execaudit.ingest.fix_dropcopy import infer_pip_size
from execaudit.models import ClockSource, ClockSpec, EventKind, OrderEvent, QuoteTick, Side


def load_events_csv(
    path: Path,
    declared_clock: Optional[ClockSource] = None,
    calibrated: bool = False,
) -> Tuple[List[OrderEvent], ClockSpec, List[str]]:
    events: List[OrderEvent] = []
    warnings: List[str] = []
    raw_timestamps: List[str] = []

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_idx, row in enumerate(reader, start=2):
            raw_ts = (row.get("timestamp") or "").strip()
            raw_timestamps.append(raw_ts)
            try:
                ts_ns = parse_timestamp_to_ns(raw_ts)
                symbol = (row.get("symbol") or "UNKNOWN").strip().upper().replace("/", "")
                side_raw = (row.get("side") or "BUY").strip().upper()
                side = Side.BUY if side_raw in ("BUY", "B", "1") else Side.SELL
                kind_raw = (row.get("event_kind") or "FILL").strip().upper()
                kind = EventKind(kind_raw)
                arrival_mid_raw = (row.get("arrival_mid") or "").strip()
                arrival_spread_raw = (row.get("arrival_spread") or "").strip()
                limit_raw = (row.get("limit_price") or "").strip()
                lat_raw = (row.get("latency_ms") or "").strip()
                pip_raw = (row.get("pip_size") or "").strip()
                q2u_raw = (row.get("quote_to_usd") or "").strip()
                comm_raw = (row.get("commission_usd") or "0").strip()
                fin_raw = (row.get("financing_usd") or "0").strip()

                events.append(
                    OrderEvent(
                        event_id=(row.get("event_id") or f"EV-{row_idx}").strip(),
                        cl_ord_id=(row.get("cl_ord_id") or f"ORD-{row_idx}").strip(),
                        symbol=symbol,
                        venue_lp=(row.get("venue_lp") or "UNKNOWN_LP").strip(),
                        side=side,
                        kind=kind,
                        timestamp_ns=ts_ns,
                        order_qty=parse_decimal_strict(row.get("order_qty") or "0", "order_qty"),
                        exec_qty=parse_decimal_strict(row.get("exec_qty") or "0", "exec_qty"),
                        price=parse_decimal_strict(row.get("price") or "0", "price"),
                        limit_price=parse_decimal_strict(limit_raw, "limit_price") if limit_raw else None,
                        arrival_mid=parse_decimal_strict(arrival_mid_raw, "arrival_mid") if arrival_mid_raw else None,
                        arrival_spread_price=(
                            parse_decimal_strict(arrival_spread_raw, "arrival_spread")
                            if arrival_spread_raw
                            else None
                        ),
                        commission_usd=parse_decimal_strict(comm_raw, "commission_usd") if comm_raw else Decimal("0"),
                        financing_usd=parse_decimal_strict(fin_raw, "financing_usd") if fin_raw else Decimal("0"),
                        reject_reason=(row.get("reject_reason") or "").strip(),
                        latency_ms=parse_decimal_strict(lat_raw, "latency_ms") if lat_raw else None,
                        pip_size=parse_decimal_strict(pip_raw, "pip_size") if pip_raw else infer_pip_size(symbol),
                        quote_to_usd=parse_decimal_strict(q2u_raw, "quote_to_usd") if q2u_raw else Decimal("1"),
                        book_id=(row.get("book_id") or "default").strip(),
                        raw_source=f"{path.name}:{row_idx}",
                    )
                )
            except (ValueError, KeyError) as exc:
                warnings.append(f"row_{row_idx}:{exc}")

    clock = infer_clock_spec(raw_timestamps, declared_source=declared_clock, calibrated=calibrated)
    return events, clock, warnings


def load_quotes_csv(path: Path) -> List[QuoteTick]:
    quotes: List[QuoteTick] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            symbol = (row.get("symbol") or "").strip().upper().replace("/", "")
            if not symbol:
                continue
            quotes.append(
                QuoteTick(
                    symbol=symbol,
                    timestamp_ns=parse_timestamp_to_ns(row.get("timestamp") or ""),
                    bid=parse_decimal_strict(row.get("bid") or "", "bid"),
                    ask=parse_decimal_strict(row.get("ask") or "", "ask"),
                )
            )
    return quotes


def write_events_csv(path: Path, events: List[OrderEvent]) -> None:
    fieldnames = [
        "event_id",
        "cl_ord_id",
        "symbol",
        "venue_lp",
        "side",
        "event_kind",
        "timestamp",
        "order_qty",
        "exec_qty",
        "price",
        "limit_price",
        "arrival_mid",
        "arrival_spread",
        "commission_usd",
        "financing_usd",
        "reject_reason",
        "latency_ms",
        "pip_size",
        "quote_to_usd",
        "book_id",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for ev in events:
            writer.writerow(
                {
                    "event_id": ev.event_id,
                    "cl_ord_id": ev.cl_ord_id,
                    "symbol": ev.symbol,
                    "venue_lp": ev.venue_lp,
                    "side": ev.side.value,
                    "event_kind": ev.kind.value,
                    "timestamp": str(ev.timestamp_ns),
                    "order_qty": format(ev.order_qty, "f"),
                    "exec_qty": format(ev.exec_qty, "f"),
                    "price": format(ev.price, "f"),
                    "limit_price": format(ev.limit_price, "f") if ev.limit_price is not None else "",
                    "arrival_mid": format(ev.arrival_mid, "f") if ev.arrival_mid is not None else "",
                    "arrival_spread": format(ev.arrival_spread_price, "f") if ev.arrival_spread_price is not None else "",
                    "commission_usd": format(ev.commission_usd, "f"),
                    "financing_usd": format(ev.financing_usd, "f"),
                    "reject_reason": ev.reject_reason,
                    "latency_ms": format(ev.latency_ms, "f") if ev.latency_ms is not None else "",
                    "pip_size": format(ev.pip_size, "f"),
                    "quote_to_usd": format(ev.quote_to_usd, "f"),
                    "book_id": ev.book_id,
                }
            )


def write_quotes_csv(path: Path, quotes: List[QuoteTick]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["symbol", "timestamp", "bid", "ask"])
        writer.writeheader()
        for q in quotes:
            writer.writerow(
                {
                    "symbol": q.symbol,
                    "timestamp": str(q.timestamp_ns),
                    "bid": format(q.bid, "f"),
                    "ask": format(q.ask, "f"),
                }
            )
