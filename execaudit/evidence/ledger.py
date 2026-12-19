"""SHA-256 hash-chained audit ledger and tamper verifier.

Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

GENESIS_HASH = "0" * 64


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class LedgerEntry:
    seq: int
    prev_hash: str
    event_type: str
    recorded_at: str
    payload: Dict[str, Any]
    entry_hash: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seq": self.seq,
            "prev_hash": self.prev_hash,
            "event_type": self.event_type,
            "recorded_at": self.recorded_at,
            "payload": self.payload,
            "entry_hash": self.entry_hash,
        }


class AuditLedger:
    """Append-only SHA-256 hash-chained journal for evidence provenance."""

    def __init__(self) -> None:
        self._entries: List[LedgerEntry] = []

    def append(
        self,
        event_type: str,
        payload: Dict[str, Any],
        recorded_at: str | None = None,
    ) -> LedgerEntry:
        seq = len(self._entries)
        prev_hash = self._entries[-1].entry_hash if self._entries else GENESIS_HASH
        ts = recorded_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        body = {
            "seq": seq,
            "prev_hash": prev_hash,
            "event_type": event_type,
            "recorded_at": ts,
            "payload": payload,
        }
        entry_hash = sha256_text(canonical_json(body))
        entry = LedgerEntry(
            seq=seq,
            prev_hash=prev_hash,
            event_type=event_type,
            recorded_at=ts,
            payload=payload,
            entry_hash=entry_hash,
        )
        self._entries.append(entry)
        return entry

    def to_list(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._entries]

    @property
    def head_hash(self) -> str:
        return self._entries[-1].entry_hash if self._entries else GENESIS_HASH


def verify_ledger_chain(entries: List[Dict[str, Any]]) -> Tuple[bool, str]:
    """Recompute every entry hash and verify unbroken linkage from genesis."""
    expected_prev = GENESIS_HASH
    for idx, entry in enumerate(entries):
        if entry.get("seq") != idx:
            return False, f"seq_mismatch_at_{idx}:got={entry.get('seq')}"
        if entry.get("prev_hash") != expected_prev:
            return False, f"broken_prev_hash_at_{idx}"
        body = {
            "seq": entry["seq"],
            "prev_hash": entry["prev_hash"],
            "event_type": entry["event_type"],
            "recorded_at": entry["recorded_at"],
            "payload": entry["payload"],
        }
        recomputed = sha256_text(canonical_json(body))
        if entry.get("entry_hash") != recomputed:
            return False, f"entry_hash_mismatch_at_{idx}"
        expected_prev = recomputed
    return True, "ok"
