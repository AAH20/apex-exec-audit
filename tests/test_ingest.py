"""Tests for FIX drop-copy parser, CSV loader, and QuoteTape frozen-price guard."""

from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execaudit.core.synthetic import events_to_fix_lines, generate_synthetic_dataset
from execaudit.ingest.broker_csv import load_events_csv, write_events_csv
from execaudit.ingest.fix_dropcopy import parse_fix_lines
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import EventKind, QuoteTick


class TestIngest(unittest.TestCase):
    def test_fix_roundtrip_soh_and_pipe(self) -> None:
        events, _ = generate_synthetic_dataset(seed=11, orders_per_pair=5, span_days=2)
        pipe_lines = events_to_fix_lines(events, sep="|")
        parsed_pipe, clock_p, warns_p = parse_fix_lines(pipe_lines)
        self.assertEqual(len(warns_p), 0)
        self.assertEqual(len(parsed_pipe), len(events))
        self.assertEqual(clock_p.source.value, "exchange_ns")

        soh_lines = events_to_fix_lines(events, sep="\x01")
        parsed_soh, _, warns_s = parse_fix_lines(soh_lines)
        self.assertEqual(len(warns_s), 0)
        self.assertEqual(len(parsed_soh), len(events))
        self.assertEqual(parsed_soh[0].cl_ord_id, events[0].cl_ord_id)

    def test_fix_parser_warns_on_malformed_line_without_crashing(self) -> None:
        lines = [
            "8=FIX.4.4|35=8|11=O1|17=E1|150=2|39=2|55=EURUSD|54=1|38=100|32=100|31=BAD_PX|60=1767225600000",
            "8=FIX.4.4|35=8|11=O2|17=E2|150=8|39=8|55=EURUSD|54=2|38=100|32=0|31=0|60=1767225600000|58=last_look",
        ]
        events, _, warns = parse_fix_lines(lines)
        self.assertEqual(len(warns), 1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, EventKind.REJECT)

    def test_csv_roundtrip_exact_decimal(self) -> None:
        events, _ = generate_synthetic_dataset(seed=3, orders_per_pair=4, span_days=1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "events.csv"
            write_events_csv(p, events)
            loaded, _, warns = load_events_csv(p)
            self.assertEqual(len(warns), 0)
            self.assertEqual(len(loaded), len(events))
            self.assertEqual(loaded[1].price, events[1].price)
            self.assertEqual(loaded[1].commission_usd, events[1].commission_usd)

    def test_quote_tape_detects_frozen_price_block(self) -> None:
        base = 1_767_225_600_000_000_000
        quotes = [
            QuoteTick("US500", base + i * 1_000_000_000, Decimal("5900.00"), Decimal("5900.50"))
            for i in range(7)
        ]
        tape = QuoteTape(quotes, frozen_run_threshold=5)
        self.assertEqual(tape.frozen_quote_blocks, 1)
        self.assertEqual(tape.frozen_symbols, ["US500"])


if __name__ == "__main__":
    unittest.main()
