"""Indexed reference mid-quote tape with frozen-price block detection.

Inspired by apex-quant's US500 frozen-price block guard.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Dict, Iterable, List, Optional

from execaudit.models import QuoteTick


class QuoteTape:
    """Per-symbol time-sorted quote index for O(log N) arrival and markout lookups."""

    def __init__(self, quotes: Iterable[QuoteTick], frozen_run_threshold: int = 5):
        grouped: Dict[str, List[QuoteTick]] = {}
        for q in quotes:
            grouped.setdefault(q.symbol, []).append(q)

        self._ticks: Dict[str, List[QuoteTick]] = {}
        self._times: Dict[str, List[int]] = {}
        self.frozen_quote_blocks: int = 0
        self.frozen_symbols: List[str] = []

        for sym, rows in grouped.items():
            ordered = sorted(rows, key=lambda r: r.timestamp_ns)
            self._ticks[sym] = ordered
            self._times[sym] = [r.timestamp_ns for r in ordered]
            blocks = self._count_frozen_blocks(ordered, frozen_run_threshold)
            if blocks > 0:
                self.frozen_quote_blocks += blocks
                self.frozen_symbols.append(sym)

    @staticmethod
    def _count_frozen_blocks(rows: List[QuoteTick], threshold: int) -> int:
        if len(rows) < threshold:
            return 0
        blocks = 0
        run = 1
        in_block = False
        for i in range(1, len(rows)):
            if rows[i].bid == rows[i - 1].bid and rows[i].ask == rows[i - 1].ask:
                run += 1
                if run >= threshold and not in_block:
                    blocks += 1
                    in_block = True
            else:
                run = 1
                in_block = False
        return blocks

    def __len__(self) -> int:
        return sum(len(v) for v in self._ticks.values())

    def at_or_before(
        self, symbol: str, timestamp_ns: int, max_staleness_ns: int = 5_000_000_000
    ) -> Optional[QuoteTick]:
        times = self._times.get(symbol)
        if not times:
            return None
        idx = bisect_right(times, timestamp_ns) - 1
        if idx < 0:
            return None
        tick = self._ticks[symbol][idx]
        if timestamp_ns - tick.timestamp_ns > max_staleness_ns:
            return None
        return tick

    def at_or_after(
        self, symbol: str, timestamp_ns: int, max_lag_ns: int = 2_000_000_000
    ) -> Optional[QuoteTick]:
        times = self._times.get(symbol)
        if not times:
            return None
        idx = bisect_left(times, timestamp_ns)
        if idx >= len(times):
            return None
        tick = self._ticks[symbol][idx]
        if tick.timestamp_ns - timestamp_ns > max_lag_ns:
            return None
        return tick
