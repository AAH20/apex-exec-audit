"""Tests for clock epoch parsing, inference, and horizon gating."""

from __future__ import annotations

import unittest

from execaudit.ingest.clock_gate import (
    infer_clock_spec,
    parse_decimal_strict,
    parse_timestamp_to_ns,
)
from execaudit.models import ClockSource, ClockSpec


class TestClockGate(unittest.TestCase):
    def test_parse_fix_and_iso_timestamps(self) -> None:
        ns_fix = parse_timestamp_to_ns("20260101-12:00:00.123456")
        ns_iso = parse_timestamp_to_ns("2026-01-01T12:00:00.123456Z")
        self.assertEqual(ns_fix, ns_iso)

    def test_parse_epoch_units(self) -> None:
        s = parse_timestamp_to_ns("1767225600")
        ms = parse_timestamp_to_ns("1767225600000")
        us = parse_timestamp_to_ns("1767225600000000")
        ns = parse_timestamp_to_ns("1767225600000000000")
        self.assertEqual(s, ms)
        self.assertEqual(ms, us)
        self.assertEqual(us, ns)

    def test_coarse_clock_refuses_subsec_horizons(self) -> None:
        sec_clock = ClockSpec(source=ClockSource.BROKER_SEC, calibrated=False)
        ok50, reason50 = sec_clock.can_measure_horizon_ms(50)
        ok1000, _ = sec_clock.can_measure_horizon_ms(1000)
        ok5000, _ = sec_clock.can_measure_horizon_ms(5000)
        self.assertFalse(ok50)
        self.assertIn("too_coarse", reason50)
        self.assertFalse(ok1000)
        self.assertTrue(ok5000)

    def test_bar_and_unknown_refuse_all_horizons(self) -> None:
        for src in (ClockSource.BAR_ONLY, ClockSource.UNKNOWN):
            clock = ClockSpec(source=src, calibrated=False)
            ok, _ = clock.can_measure_horizon_ms(60000)
            self.assertFalse(ok)

    def test_infer_clock_resolution(self) -> None:
        self.assertEqual(infer_clock_spec(["1767225600000000000"]).source, ClockSource.EXCHANGE_NS)
        self.assertEqual(infer_clock_spec(["20260101-12:00:00.250"]).source, ClockSource.DROPCOPY_MS)
        self.assertEqual(infer_clock_spec(["20260101-12:00:00"]).source, ClockSource.BROKER_SEC)
        self.assertEqual(infer_clock_spec([]).source, ClockSource.UNKNOWN)

    def test_parse_decimal_strict_rejects_nan(self) -> None:
        with self.assertRaises(ValueError):
            parse_decimal_strict("NaN", "price")
        with self.assertRaises(ValueError):
            parse_decimal_strict("", "price")


if __name__ == "__main__":
    unittest.main()
