"""Tests for Decimal TCA decomposition, LP ranking, markouts, and cost-ceiling gate."""

from __future__ import annotations

import unittest
from decimal import Decimal

from execaudit.core.cost_ceiling import default_apex_quant_ceilings, evaluate_cost_ceiling
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import CeilingVerdict, ClockSource, ClockSpec, EventKind, OrderEvent, Side


class TestTCAAndCeiling(unittest.TestCase):
    def test_synthetic_lp_ranking_identifies_alpha_best_toxic_worst(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=150, span_days=30)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())
        self.assertEqual(findings.best_lp, "LP_ALPHA")
        self.assertEqual(findings.worst_lp, "LP_TOXIC")
        self.assertGreater(findings.estimated_monthly_leakage_vs_best_lp_usd, Decimal("0"))
        toxic = next(lp for lp in findings.lp_metrics if lp.venue_lp == "LP_TOXIC")
        self.assertGreater(toxic.reject_rate, Decimal("0.05"))
        self.assertGreater(toxic.last_look_reject_count, 0)

    def test_exact_manual_decimal_shortfall_decomposition(self) -> None:
        ts = 1_767_225_600_000_000_000
        ev_new = OrderEvent(
            event_id="E1",
            cl_ord_id="O1",
            symbol="EURUSD",
            venue_lp="LP1",
            side=Side.BUY,
            kind=EventKind.NEW,
            timestamp_ns=ts,
            order_qty=Decimal("1000000"),
            exec_qty=Decimal("0"),
            price=Decimal("1.10010"),
            limit_price=Decimal("1.10010"),
            arrival_mid=Decimal("1.10000"),
            arrival_spread_price=Decimal("0.00020"),
        )
        # Fill at 1.10015: half-spread = 1.0 pip ($100), slippage = 0.5 pip ($50), comm = $20
        ev_fill = OrderEvent(
            event_id="E2",
            cl_ord_id="O1",
            symbol="EURUSD",
            venue_lp="LP1",
            side=Side.BUY,
            kind=EventKind.FILL,
            timestamp_ns=ts + 10_000_000,
            order_qty=Decimal("1000000"),
            exec_qty=Decimal("1000000"),
            price=Decimal("1.10015"),
            limit_price=Decimal("1.10010"),
            arrival_mid=Decimal("1.10000"),
            arrival_spread_price=Decimal("0.00020"),
            commission_usd=Decimal("20.00"),
        )
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=True)
        findings = run_tca_audit([ev_new, ev_fill], clock)
        lp = findings.lp_metrics[0]
        self.assertEqual(lp.half_spread_pips_per_side, Decimal("1.0000"))
        self.assertEqual(lp.slippage_pips_per_side, Decimal("0.5000"))
        self.assertEqual(lp.commission_pips_per_side, Decimal("0.2000"))
        self.assertEqual(lp.all_in_pips_per_rt, Decimal("3.4000"))
        self.assertEqual(lp.total_cost_usd, Decimal("170.00"))

    def test_cost_ceiling_verdict_ordering(self) -> None:
        spec = default_apex_quant_ceilings()[1]  # GBPUSD: BE=0.739, CI=0.241
        # Killed outranks unmeasured even with small sample
        self.assertEqual(
            evaluate_cost_ceiling(spec, 3, Decimal("0.960"), Decimal("0.01"), Decimal("10")).verdict,
            CeilingVerdict.KILLED,
        )
        # Unmeasured when sample below floor and not killed
        self.assertEqual(
            evaluate_cost_ceiling(spec, 3, Decimal("0.200"), Decimal("0.01"), Decimal("0")).verdict,
            CeilingVerdict.UNMEASURED,
        )
        # Marginal when clearing BE but above CI floor
        self.assertEqual(
            evaluate_cost_ceiling(spec, 50, Decimal("0.450"), Decimal("0.01"), Decimal("0")).verdict,
            CeilingVerdict.MARGINAL,
        )
        # Marginal when reject rate exceeds cap
        self.assertEqual(
            evaluate_cost_ceiling(spec, 50, Decimal("0.200"), Decimal("0.09"), Decimal("0")).verdict,
            CeilingVerdict.MARGINAL,
        )
        # Clear when below CI floor and within reject cap
        self.assertEqual(
            evaluate_cost_ceiling(spec, 50, Decimal("0.200"), Decimal("0.02"), Decimal("0")).verdict,
            CeilingVerdict.CLEAR,
        )


if __name__ == "__main__":
    unittest.main()
