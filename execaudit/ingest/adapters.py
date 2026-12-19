"""Auto-detecting broker export adapter for MT5, cTrader, and generic fill CSVs.

Normalizes real-world column aliases into OrderEvents without silent zero-filling
for missing arrival mid/spread fields. Unknown formats fail closed with explicit reasons.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from execaudit.ingest.clock_gate import (
    infer_clock_spec,
    parse_decimal_strict,
    parse_timestamp_to_ns,
)
from execaudit.ingest.fix_dropcopy import infer_pip_size, load_fix_file
from execaudit.models import ClockSource, ClockSpec, EventKind, OrderEvent, Side

# Supported schema fingerprints (lowercase normalized header names)
CANONICAL_REQUIRED = {"event_id", "cl_ord_id", "symbol", "side", "timestamp"}
MT5_ALIASES = {
    "time": "timestamp",
    "deal": "event_id",
    "order": "cl_ord_id",
    "symbol": "symbol",
    "type": "side",
    "volume": "exec_qty",
    "price": "price",
    "commission": "commission_usd",
    "swap": "financing_usd",
    "comment": "venue_lp",
}
CTRADER_ALIASES = {
    "closingtime": "timestamp",
    "executiontime": "timestamp",
    "dealid": "event_id",
    "orderid": "cl_ord_id",
    "symbol": "symbol",
    "tradedirection": "side",
    "side": "side",
    "filledvolume": "exec_qty",
    "volume": "exec_qty",
    "executionprice": "price",
    "price": "price",
    "commission": "commission_usd",
    "swap": "financing_usd",
    "lp": "venue_lp",
    "venue": "venue_lp",
}
GENERIC_ALIASES = {
    "ts": "timestamp",
    "transact_time": "timestamp",
    "exec_time": "timestamp",
    "exec_id": "event_id",
    "fill_id": "event_id",
    "order_id": "cl_ord_id",
    "pair": "symbol",
    "instrument": "symbol",
    "ticker": "symbol",
    "direction": "side",
    "buy_sell": "side",
    "qty": "exec_qty",
    "quantity": "exec_qty",
    "fill_qty": "exec_qty",
    "fill_price": "price",
    "avg_price": "price",
    "exec_price": "price",
    "lp": "venue_lp",
    "venue": "venue_lp",
    "provider": "venue_lp",
    "comm_usd": "commission_usd",
    "fee_usd": "commission_usd",
    "commission": "commission_usd",
    "swap_usd": "financing_usd",
    "mid": "arrival_mid",
    "ref_mid": "arrival_mid",
    "spread": "arrival_spread",
    "status": "event_kind",
    "action": "event_kind",
    "reason": "reject_reason",
    "book": "book_id",
}


def _norm_header(name: str) -> str:
    return "".join(ch for ch in name.strip().lower() if ch.isalnum() or ch == "_")


def detect_file_format(path: Path) -> str:
    """Detect input format: fix, canonical_csv, mt5_csv, ctrader_csv, generic_csv, or unknown."""
    suffix = path.suffix.lower()
    if suffix in (".fix", ".log"):
        return "fix"

    with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        first_line = handle.readline()
    if not first_line.strip():
        return "unknown"
    if "8=FIX." in first_line or "35=8" in first_line or "\x01" in first_line:
        return "fix"

    headers = {_norm_header(h) for h in first_line.split(",")}
    if CANONICAL_REQUIRED.issubset(headers):
        return "canonical_csv"
    compact = {h.replace("_", "") for h in headers}
    if {"dealid", "orderid", "executionprice"}.issubset(compact) or {
        "dealid", "tradedirection", "filledvolume"
    }.issubset(compact):
        return "ctrader_csv"
    if {"deal", "order", "symbol", "volume", "price"}.issubset(headers):
        return "mt5_csv"
    mapped = {GENERIC_ALIASES.get(h, h) for h in headers}
    if {"symbol", "side", "timestamp"}.issubset(mapped) and (
        "price" in mapped or "event_kind" in mapped
    ):
        return "generic_csv"
    return "unknown"


def _normalize_side(raw: str) -> Side:
    token = raw.strip().lower()
    if token in ("buy", "b", "1", "long", "bid"):
        return Side.BUY
    if token in ("sell", "s", "2", "short", "ask"):
        return Side.SELL
    raise ValueError(f"unsupported_side:{raw!r}")


def _normalize_kind(raw: str) -> EventKind:
    token = raw.strip().upper()
    if not token or token in ("FILL", "FILLED", "EXECUTED", "DEAL", "2", "F"):
        return EventKind.FILL
    if token in ("PARTIAL_FILL", "PARTIAL", "1"):
        return EventKind.PARTIAL_FILL
    if token in ("REJECT", "REJECTED", "8"):
        return EventKind.REJECT
    if token in ("CANCEL", "CANCELLED", "CANCELED", "4"):
        return EventKind.CANCEL
    if token in ("NEW", "SUBMITTED", "0"):
        return EventKind.NEW
    raise ValueError(f"unsupported_event_kind:{raw!r}")


def _normalize_timestamp(raw: str) -> str:
    """Convert MT5 dotted dates (YYYY.MM.DD HH:MM:SS) to ISO-8601 when needed."""
    text = raw.strip()
    if len(text) >= 10 and text[4] == "." and text[7] == ".":
        text = text[:4] + "-" + text[5:7] + "-" + text[8:]
        text = text.replace(" ", "T", 1)
    return text


def _map_row(row: Dict[str, str], alias_map: Dict[str, str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k, v in row.items():
        if k is None:
            continue
        nk = _norm_header(k)
        ck = nk.replace("_", "")
        target = alias_map.get(nk) or alias_map.get(ck) or nk
        if target not in out or not out[target]:
            out[target] = (v or "").strip()
    return out


def load_auto(
    path: Path,
    declared_clock: Optional[ClockSource] = None,
    calibrated: bool = False,
) -> Tuple[List[OrderEvent], ClockSpec, List[str], str]:
    """Auto-detect file format and normalize into (events, clock, warnings, format_name)."""
    fmt = detect_file_format(path)
    if fmt == "unknown":
        raise ValueError(f"unrecognized_input_format:{path.name}")
    if fmt == "fix":
        events, clock, warns = load_fix_file(path, declared_clock=declared_clock, calibrated=calibrated)
        return events, clock, warns, "fix"

    alias_map = {
        "canonical_csv": {},
        "mt5_csv": MT5_ALIASES,
        "ctrader_csv": CTRADER_ALIASES,
        "generic_csv": GENERIC_ALIASES,
    }[fmt]

    events: List[OrderEvent] = []
    warnings: List[str] = []
    raw_timestamps: List[str] = []
    missing_arrival_count = 0

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_idx, raw_row in enumerate(reader, start=2):
            row = _map_row(raw_row, alias_map)
            ts_raw = _normalize_timestamp(row.get("timestamp", ""))
            raw_timestamps.append(ts_raw)
            try:
                ts_ns = parse_timestamp_to_ns(ts_raw)
                symbol = row.get("symbol", "UNKNOWN").upper().replace("/", "")
                side = _normalize_side(row.get("side", ""))
                kind = _normalize_kind(row.get("event_kind", "FILL"))

                exec_qty = parse_decimal_strict(row.get("exec_qty") or "0", "exec_qty")
                # MT5 exports volume in lots (1 lot FX = 100,000 units)
                if fmt == "mt5_csv" and exec_qty < Decimal("1000") and "XAU" not in symbol:
                    exec_qty = exec_qty * Decimal("100000")
                order_qty_raw = row.get("order_qty", "")
                order_qty = parse_decimal_strict(order_qty_raw, "order_qty") if order_qty_raw else exec_qty

                price = parse_decimal_strict(row.get("price") or "0", "price")
                arr_mid_raw = row.get("arrival_mid", "")
                arr_sp_raw = row.get("arrival_spread", "")
                arrival_mid = parse_decimal_strict(arr_mid_raw, "arrival_mid") if arr_mid_raw else None
                arrival_spread = parse_decimal_strict(arr_sp_raw, "arrival_spread") if arr_sp_raw else None
                if kind in (EventKind.FILL, EventKind.PARTIAL_FILL) and arrival_mid is None:
                    missing_arrival_count += 1

                # MT5/cTrader commissions & swaps are often negative for costs; convert to positive cost
                comm_raw = row.get("commission_usd", "0") or "0"
                fin_raw = row.get("financing_usd", "0") or "0"
                comm_val = parse_decimal_strict(comm_raw, "commission_usd")
                fin_val = parse_decimal_strict(fin_raw, "financing_usd")
                if fmt in ("mt5_csv", "ctrader_csv"):
                    comm_val = -comm_val if comm_val < Decimal("0") else comm_val
                    fin_val = -fin_val if fin_val < Decimal("0") else fin_val

                lat_raw = row.get("latency_ms", "")
                pip_raw = row.get("pip_size", "")
                q2u_raw = row.get("quote_to_usd", "")
                lim_raw = row.get("limit_price", "")

                events.append(
                    OrderEvent(
                        event_id=row.get("event_id") or f"{fmt}-{row_idx}",
                        cl_ord_id=row.get("cl_ord_id") or f"ORD-{row_idx}",
                        symbol=symbol,
                        venue_lp=row.get("venue_lp") or "UNKNOWN_LP",
                        side=side,
                        kind=kind,
                        timestamp_ns=ts_ns,
                        order_qty=order_qty,
                        exec_qty=exec_qty,
                        price=price,
                        limit_price=parse_decimal_strict(lim_raw, "limit_price") if lim_raw else None,
                        arrival_mid=arrival_mid,
                        arrival_spread_price=arrival_spread,
                        commission_usd=comm_val,
                        financing_usd=fin_val,
                        reject_reason=row.get("reject_reason", ""),
                        latency_ms=parse_decimal_strict(lat_raw, "latency_ms") if lat_raw else None,
                        pip_size=parse_decimal_strict(pip_raw, "pip_size") if pip_raw else infer_pip_size(symbol),
                        quote_to_usd=parse_decimal_strict(q2u_raw, "quote_to_usd") if q2u_raw else Decimal("1"),
                        book_id=row.get("book_id") or "default",
                        raw_source=f"{path.name}:{row_idx}",
                    )
                )
            except ValueError as exc:
                warnings.append(f"row_{row_idx}:{exc}")

    if missing_arrival_count > 0:
        warnings.append(f"missing_arrival_mid_fills:{missing_arrival_count}")
    clock = infer_clock_spec(raw_timestamps, declared_source=declared_clock, calibrated=calibrated)
    return events, clock, warnings, fmt
