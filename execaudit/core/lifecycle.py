"""Order lifecycle reconciler and reject/last-look attribution.

Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Tuple

from execaudit.ingest.clock_gate import validate_event_timestamps
from execaudit.models import EventKind, OrderEvent


LAST_LOOK_KEYWORDS = (
    "last_look",
    "last look",
    "hold_time",
    "price_moved",
    "price moved",
    "stale_quote",
    "stale quote",
    "no_liquidity",
)


@dataclass(frozen=True)
class OrderSummary:
    cl_ord_id: str
    symbol: str
    venue_lp: str
    book_id: str
    order_qty: Decimal
    filled_qty: Decimal
    fill_events: int
    reject_events: int
    cancel_events: int
    is_overfilled: bool
    has_last_look_reject: bool


def is_last_look_reject(ev: OrderEvent, threshold_ms: Decimal = Decimal("25")) -> bool:
    if ev.kind is not EventKind.REJECT:
        return False
    reason = ev.reject_reason.lower()
    if any(kw in reason for kw in LAST_LOOK_KEYWORDS):
        return True
    if ev.latency_ms is not None and ev.latency_ms >= threshold_ms:
        return True
    return False


def reconcile_lifecycle(
    events: List[OrderEvent],
    last_look_threshold_ms: Decimal = Decimal("25"),
) -> Tuple[Dict[str, OrderSummary], List[str]]:
    """Reconcile events into order summaries and report structural anomalies."""
    anomalies, _ = validate_event_timestamps(events)
    grouped: Dict[str, List[OrderEvent]] = {}
    for ev in events:
        grouped.setdefault(ev.cl_ord_id, []).append(ev)

    summaries: Dict[str, OrderSummary] = {}
    for oid, rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r.timestamp_ns)
        first = ordered[0]
        order_qty = max((r.order_qty for r in ordered), default=Decimal("0"))
        filled_qty = sum((r.exec_qty for r in ordered if r.is_fill), Decimal("0"))
        fill_events = sum(1 for r in ordered if r.is_fill)
        reject_events = sum(1 for r in ordered if r.kind is EventKind.REJECT)
        cancel_events = sum(1 for r in ordered if r.kind is EventKind.CANCEL)
        overfilled = order_qty > Decimal("0") and filled_qty > order_qty
        if overfilled:
            anomalies.append(f"overfill:{oid}:filled={filled_qty}>order={order_qty}")

        has_new = any(r.kind is EventKind.NEW for r in ordered)
        if not has_new and fill_events > 0 and reject_events > 0:
            anomalies.append(f"fill_and_reject_same_order:{oid}")

        last_look = any(is_last_look_reject(r, last_look_threshold_ms) for r in ordered)
        summaries[oid] = OrderSummary(
            cl_ord_id=oid,
            symbol=first.symbol,
            venue_lp=first.venue_lp,
            book_id=first.book_id,
            order_qty=order_qty,
            filled_qty=filled_qty,
            fill_events=fill_events,
            reject_events=reject_events,
            cancel_events=cancel_events,
            is_overfilled=overfilled,
            has_last_look_reject=last_look,
        )

    return summaries, anomalies
