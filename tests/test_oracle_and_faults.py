"""Tests for independent Decimal oracle and all 7 negative fault controls."""

from __future__ import annotations

import unittest

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec
from execaudit.oracle.fault_controls import run_fault_controls
from execaudit.oracle.independent_oracle import verify_findings_with_oracle


class TestOracleAndFaults(unittest.TestCase):
    def test_oracle_agrees_with_tca_across_seeds(self) -> None:
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        ceilings = default_apex_quant_ceilings()
        for seed in (1, 42, 99):
            events, quotes = generate_synthetic_dataset(seed=seed, orders_per_pair=60, span_days=15)
            findings = run_tca_audit(events, clock, QuoteTape(quotes), ceilings)
            oracle = verify_findings_with_oracle(events, findings, quotes=quotes)
            self.assertTrue(oracle.passed, f"seed={seed} mismatches={oracle.mismatches}")

    def test_all_seven_negative_fault_controls_detected(self) -> None:
        ok, results = run_fault_controls()
        self.assertEqual(len(results), 7)
        for r in results:
            self.assertTrue(r.detected, f"fault control missed: {r.name} ({r.detail})")
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
