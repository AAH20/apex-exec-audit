"""Local-first HMAC-SHA256 anonymizer for zero-PII drop-copy & CSV sharing.

Prospects run this on their own machine BEFORE sending files for a diagnostic:
- Pseudonymizes cl_ord_id, event_id, venue_lp, book_id, and raw_source consistently
  so per-LP grouping, order lifecycles, and reject asymmetry remain intact.
- Optionally scales order/exec quantities and USD commissions/financing by a secret
  positive factor so desks never disclose true trading volume or absolute P&L.
- Emits a local-only key fingerprint (never writes the secret key to the output).
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from execaudit.models import OrderEvent


@dataclass(frozen=True)
class AnonymizationSummary:
    events_processed: int
    unique_lps_masked: int
    unique_orders_masked: int
    volume_scale: str
    key_fingerprint_sha256: str
    lp_mapping_local_only: Dict[str, str]


def _token(secret_key: bytes, namespace: str, value: str, length: int = 10) -> str:
    digest = hmac.new(
        secret_key, f"{namespace}:{value}".encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return digest[:length].upper()


def anonymize_events(
    events: List[OrderEvent],
    secret_key: Optional[str] = None,
    volume_scale: Decimal = Decimal("1"),
    mask_books: bool = True,
) -> Tuple[List[OrderEvent], AnonymizationSummary]:
    """Deterministically pseudonymize client identifiers and optionally scale notionals."""
    if volume_scale <= Decimal("0"):
        raise ValueError("volume_scale must be strictly positive")

    key_bytes = (
        secret_key.encode("utf-8") if secret_key else secrets.token_bytes(32)
    )
    key_fp = hashlib.sha256(key_bytes).hexdigest()

    lp_map: Dict[str, str] = {}
    orders_seen = set()
    masked: List[OrderEvent] = []

    for ev in events:
        if ev.venue_lp not in lp_map:
            lp_map[ev.venue_lp] = f"LP_{_token(key_bytes, 'lp', ev.venue_lp, 6)}"
        orders_seen.add(ev.cl_ord_id)

        new_order_qty = (ev.order_qty * volume_scale).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        new_exec_qty = (ev.exec_qty * volume_scale).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        new_comm = (ev.commission_usd * volume_scale).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        new_fin = (ev.financing_usd * volume_scale).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        new_book = (
            f"BOOK_{_token(key_bytes, 'book', ev.book_id, 6)}"
            if mask_books
            else ev.book_id
        )

        masked.append(
            replace(
                ev,
                event_id=f"EV_{_token(key_bytes, 'ev', ev.event_id, 12)}",
                cl_ord_id=f"ORD_{_token(key_bytes, 'ord', ev.cl_ord_id, 12)}",
                venue_lp=lp_map[ev.venue_lp],
                order_qty=new_order_qty,
                exec_qty=new_exec_qty,
                commission_usd=new_comm,
                financing_usd=new_fin,
                book_id=new_book,
                raw_source="anonymized",
            )
        )

    summary = AnonymizationSummary(
        events_processed=len(masked),
        unique_lps_masked=len(lp_map),
        unique_orders_masked=len(orders_seen),
        volume_scale=format(volume_scale, "f"),
        key_fingerprint_sha256=key_fp,
        lp_mapping_local_only=dict(sorted(lp_map.items())),
    )
    return masked, summary
