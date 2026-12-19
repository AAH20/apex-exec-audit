"""Read-only FIX 4.2/4.4/5.0 drop-copy parser (ExecutionReport 35=8 and orders).

Supports SOH (\x01), pipe (|), and semicolon (;) tag delimiters.
Custom Apex_ExecAudit tags (9001..9006) carry optional arrival mid, spread,
commission USD, financing USD, ack latency ms, and book_id when present.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from execaudit.ingest.clock_gate import (
    infer_clock_spec,
    parse_decimal_strict,
    parse_timestamp_to_ns,
)
from execaudit.models import ClockSource, ClockSpec, EventKind, OrderEvent, Side

# Standard FIX tag numbers
TAG_CL_ORD_ID = "11"
TAG_COMMISSION = "12"
TAG_EXEC_ID = "17"
TAG_LAST_PX = "31"
TAG_LAST_QTY = "32"
TAG_MSG_TYPE = "35"
TAG_ORDER_QTY = "38"
TAG_ORD_STATUS = "39"
TAG_PRICE = "44"
TAG_SIDE = "54"
TAG_SYMBOL = "55"
TAG_TEXT = "58"
TAG_TRANSACT_TIME = "60"
TAG_EXEC_TYPE = "150"
TAG_SECURITY_EXCHANGE = "207"
TAG_LAST_MKT = "30"

# Optional drop-copy enrichment tags (read-only audit metadata)
TAG_ARRIVAL_MID = "9001"
TAG_ARRIVAL_SPREAD = "9002"
TAG_FINANCING_USD = "9003"
TAG_ACK_LATENCY_MS = "9004"
TAG_BOOK_ID = "9005"
TAG_QUOTE_TO_USD = "9006"

DEFAULT_PIP_BY_SUFFIX = {
    "JPY": Decimal("0.01"),
    "XAU": Decimal("0.01"),
}


def infer_pip_size(symbol: str) -> Decimal:
    sym = symbol.upper().replace("/", "")
    if "XAU" in sym or sym.endswith("JPY"):
        return Decimal("0.01")
    return Decimal("0.0001")


def _split_fix_line(line: str) -> Dict[str, str]:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return {}
    if "\x01" in stripped:
        sep = "\x01"
    elif "|" in stripped:
        sep = "|"
    else:
        sep = ";"
    tags: Dict[str, str] = {}
    for token in stripped.split(sep):
        if "=" not in token:
            continue
        k, v = token.split("=", 1)
        tags[k.strip()] = v.strip()
    return tags


def _parse_side(raw: str) -> Side:
    if raw == "1" or raw.upper() == "BUY":
        return Side.BUY
    if raw == "2" or raw.upper() == "SELL":
        return Side.SELL
    raise ValueError(f"Unsupported FIX side tag 54={raw!r}")


def _parse_event_kind(tags: Dict[str, str]) -> Optional[EventKind]:
    msg_type = tags.get(TAG_MSG_TYPE, "")
    if msg_type == "D":
        return EventKind.NEW
    if msg_type != "8":
        return None
    exec_type = tags.get(TAG_EXEC_TYPE, "")
    ord_status = tags.get(TAG_ORD_STATUS, "")
    if exec_type == "0" or (not exec_type and ord_status == "0"):
        return EventKind.NEW
    if exec_type == "1" or (exec_type == "F" and ord_status == "1"):
        return EventKind.PARTIAL_FILL
    if exec_type in ("2", "F"):
        return EventKind.FILL
    if exec_type == "8" or ord_status == "8":
        return EventKind.REJECT
    if exec_type == "4" or ord_status == "4":
        return EventKind.CANCEL
    return None


def parse_fix_lines(
    lines: List[str],
    declared_clock: Optional[ClockSource] = None,
    calibrated: bool = False,
    source_name: str = "fix_dropcopy",
) -> Tuple[List[OrderEvent], ClockSpec, List[str]]:
    """Parse FIX drop-copy lines into normalized OrderEvents and ClockSpec."""
    events: List[OrderEvent] = []
    warnings: List[str] = []
    raw_timestamps: List[str] = []

    for line_no, line in enumerate(lines, start=1):
        tags = _split_fix_line(line)
        if not tags:
            continue
        kind = _parse_event_kind(tags)
        if kind is None:
            continue

        raw_ts = tags.get(TAG_TRANSACT_TIME, tags.get("52", ""))
        raw_timestamps.append(raw_ts)
        try:
            ts_ns = parse_timestamp_to_ns(raw_ts)
            cl_ord_id = tags.get(TAG_CL_ORD_ID, f"ORD-{line_no}")
            event_id = tags.get(TAG_EXEC_ID, f"{cl_ord_id}-{kind.value}-{line_no}")
            symbol = tags.get(TAG_SYMBOL, "UNKNOWN").upper().replace("/", "")
            venue_lp = tags.get(TAG_LAST_MKT) or tags.get(TAG_SECURITY_EXCHANGE) or "UNKNOWN_LP"
            side = _parse_side(tags.get(TAG_SIDE, "1"))
            order_qty = parse_decimal_strict(tags.get(TAG_ORDER_QTY, "0"), "order_qty")
            exec_qty = parse_decimal_strict(tags.get(TAG_LAST_QTY, "0"), "exec_qty")
            price_raw = tags.get(TAG_LAST_PX) if kind in (EventKind.FILL, EventKind.PARTIAL_FILL) else tags.get(TAG_PRICE, "0")
            price = parse_decimal_strict(price_raw or "0", "price")
            limit_price = (
                parse_decimal_strict(tags[TAG_PRICE], "limit_price")
                if TAG_PRICE in tags and tags[TAG_PRICE]
                else None
            )
            arrival_mid = (
                parse_decimal_strict(tags[TAG_ARRIVAL_MID], "arrival_mid")
                if TAG_ARRIVAL_MID in tags and tags[TAG_ARRIVAL_MID]
                else None
            )
            arrival_spread = (
                parse_decimal_strict(tags[TAG_ARRIVAL_SPREAD], "arrival_spread")
                if TAG_ARRIVAL_SPREAD in tags and tags[TAG_ARRIVAL_SPREAD]
                else None
            )
            commission_usd = (
                parse_decimal_strict(tags[TAG_COMMISSION], "commission_usd")
                if TAG_COMMISSION in tags and tags[TAG_COMMISSION]
                else Decimal("0")
            )
            financing_usd = (
                parse_decimal_strict(tags[TAG_FINANCING_USD], "financing_usd")
                if TAG_FINANCING_USD in tags and tags[TAG_FINANCING_USD]
                else Decimal("0")
            )
            ack_latency_ms = (
                parse_decimal_strict(tags[TAG_ACK_LATENCY_MS], "ack_latency_ms")
                if TAG_ACK_LATENCY_MS in tags and tags[TAG_ACK_LATENCY_MS]
                else None
            )
            quote_to_usd = (
                parse_decimal_strict(tags[TAG_QUOTE_TO_USD], "quote_to_usd")
                if TAG_QUOTE_TO_USD in tags and tags[TAG_QUOTE_TO_USD]
                else Decimal("1")
            )
            book_id = tags.get(TAG_BOOK_ID, "default")
            reject_reason = tags.get(TAG_TEXT, "")

            events.append(
                OrderEvent(
                    event_id=event_id,
                    cl_ord_id=cl_ord_id,
                    symbol=symbol,
                    venue_lp=venue_lp,
                    side=side,
                    kind=kind,
                    timestamp_ns=ts_ns,
                    order_qty=order_qty,
                    exec_qty=exec_qty,
                    price=price,
                    limit_price=limit_price,
                    arrival_mid=arrival_mid,
                    arrival_spread_price=arrival_spread,
                    commission_usd=commission_usd,
                    financing_usd=financing_usd,
                    reject_reason=reject_reason,
                    latency_ms=ack_latency_ms,
                    pip_size=infer_pip_size(symbol),
                    quote_to_usd=quote_to_usd,
                    book_id=book_id,
                    raw_source=f"{source_name}:{line_no}",
                )
            )
        except ValueError as exc:
            warnings.append(f"line_{line_no}:{exc}")

    clock = infer_clock_spec(raw_timestamps, declared_source=declared_clock, calibrated=calibrated)
    return events, clock, warnings


def load_fix_file(
    path: Path,
    declared_clock: Optional[ClockSource] = None,
    calibrated: bool = False,
) -> Tuple[List[OrderEvent], ClockSpec, List[str]]:
    text = path.read_text(encoding="utf-8")
    return parse_fix_lines(
        text.splitlines(),
        declared_clock=declared_clock,
        calibrated=calibrated,
        source_name=path.name,
    )
