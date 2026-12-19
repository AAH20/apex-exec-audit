"""Tests for multi-broker adapters, HMAC anonymizer, savings model, peer digest, tear sheet, and batch runner."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import events_to_fix_lines, generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.evidence.tearsheet import render_executive_tearsheet_html
from execaudit.ingest.adapters import detect_file_format, load_auto
from execaudit.ingest.broker_csv import write_events_csv, write_quotes_csv
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec, IntegrityVerdict, ReleaseVerdict
from execaudit.ops.anonymizer import anonymize_events
from execaudit.ops.portfolio_runner import TenantSpec, run_parallel_portfolio
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import simulate_routing_reallocation

ROOT = Path(__file__).resolve().parents[1]


class TestAdaptersAndOps(unittest.TestCase):
    def test_auto_detect_mt5_ctrader_generic_and_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            mt5 = base / "mt5.csv"
            mt5.write_text(
                "Time,Deal,Order,Symbol,Type,Volume,Price,Commission,Swap,Comment\n"
                "2026.01.02 10:00:00,101,201,EURUSD,buy,1.00,1.08510,-3.50,-0.20,LP_ONE\n",
                encoding="utf-8",
            )
            self.assertEqual(detect_file_format(mt5), "mt5_csv")
            evs, clock, warns, fmt = load_auto(mt5)
            self.assertEqual(fmt, "mt5_csv")
            self.assertEqual(len(evs), 1)
            self.assertEqual(evs[0].exec_qty, Decimal("100000"))
            self.assertEqual(evs[0].commission_usd, Decimal("3.50"))
            self.assertEqual(evs[0].financing_usd, Decimal("0.20"))
            self.assertEqual(clock.source, ClockSource.BROKER_SEC)
            self.assertTrue(any("missing_arrival_mid_fills:1" in w for w in warns))

            ct = base / "ctrader.csv"
            ct.write_text(
                "DealID,OrderID,ClosingTime,Symbol,TradeDirection,FilledVolume,ExecutionPrice,Commission,LP\n"
                "D1,O1,2026-01-02T10:00:00.125Z,GBPUSD,SELL,500000,1.26400,-10.00,LP_TWO\n",
                encoding="utf-8",
            )
            self.assertEqual(detect_file_format(ct), "ctrader_csv")
            evs_ct, clock_ct, _, _ = load_auto(ct)
            self.assertEqual(len(evs_ct), 1)
            self.assertEqual(evs_ct[0].commission_usd, Decimal("10.00"))
            self.assertEqual(clock_ct.source, ClockSource.DROPCOPY_MS)

            gen = base / "generic.csv"
            gen.write_text(
                "ts,pair,direction,qty,fill_price,lp,ref_mid,spread\n"
                "2026-01-02T10:00:00.500Z,EURUSD,BUY,1000000,1.08512,LP_X,1.08500,0.00020\n",
                encoding="utf-8",
            )
            self.assertEqual(detect_file_format(gen), "generic_csv")
            evs_g, _, _, _ = load_auto(gen)
            self.assertEqual(len(evs_g), 1)
            self.assertEqual(evs_g[0].arrival_mid, Decimal("1.08500"))

            unk = base / "bad.csv"
            unk.write_text("foo,bar,baz\n1,2,3\n", encoding="utf-8")
            self.assertEqual(detect_file_format(unk), "unknown")
            with self.assertRaises(ValueError):
                load_auto(unk)

    def test_anonymizer_hides_pii_and_preserves_bps_and_reject_rates(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=60, span_days=15)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        masked, summary = anonymize_events(
            events, secret_key="unit-test-secret", volume_scale=Decimal("0.40")
        )
        self.assertEqual(summary.unique_lps_masked, 3)
        for ev in masked:
            self.assertNotIn("LP_ALPHA", ev.venue_lp)
            self.assertNotIn("LP_TOXIC", ev.venue_lp)
            self.assertNotIn("SYN-", ev.cl_ord_id)
            self.assertEqual(ev.raw_source, "anonymized")
            self.assertTrue(ev.book_id.startswith("BOOK_"))

        orig_f = run_tca_audit(events, clock, QuoteTape(quotes))
        mask_f = run_tca_audit(masked, clock, QuoteTape(quotes))
        orig_bps = sorted(lp.all_in_bps_per_rt for lp in orig_f.lp_metrics)
        mask_bps = sorted(lp.all_in_bps_per_rt for lp in mask_f.lp_metrics)
        for a, b in zip(orig_bps, mask_bps):
            self.assertLess(abs(a - b), Decimal("0.005"))
        orig_rr = sorted(lp.reject_rate for lp in orig_f.lp_metrics)
        mask_rr = sorted(lp.reject_rate for lp in mask_f.lp_metrics)
        self.assertEqual(orig_rr, mask_rr)

    def test_savings_model_and_peer_digest_and_tearsheet_escaping(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=80, span_days=30)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())

        scenarios = simulate_routing_reallocation(findings)
        self.assertEqual(len(scenarios), 3)
        self.assertGreater(scenarios[-1].est_monthly_savings_haircut_usd, Decimal("0"))
        self.assertLess(
            scenarios[-1].est_monthly_savings_haircut_usd,
            scenarios[-1].est_monthly_savings_gross_usd,
        )

        digest = build_redacted_peer_digest(findings, data_label="synthetic", opt_in=False)
        self.assertFalse(digest["opt_in"])
        self.assertFalse(digest["pii_present"])
        self.assertFalse(digest["lp_names_present"])
        self.assertFalse(digest["absolute_usd_present"])
        serialized = json.dumps(digest)
        self.assertNotIn("LP_ALPHA", serialized)
        self.assertNotIn("LP_TOXIC", serialized)

        html_out = render_executive_tearsheet_html(
            run_id="<script>alert(1)</script>",
            findings=findings,
            scenarios=scenarios,
            integrity_verdict=IntegrityVerdict.PASS,
            release_verdict=ReleaseVerdict.REJECT,
            ledger_head="a" * 64,
            data_label="synthetic",
        )
        self.assertNotIn("<script>alert(1)</script>", html_out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)

    def test_parallel_batch_isolates_failing_tenant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            e1, q1 = generate_synthetic_dataset(seed=1, orders_per_pair=30, span_days=10)
            e2, q2 = generate_synthetic_dataset(seed=2, orders_per_pair=30, span_days=10)
            f1 = base / "desk1.fix"
            f1.write_text("\n".join(events_to_fix_lines(e1)) + "\n", encoding="utf-8")
            qp1 = base / "q1.csv"
            write_quotes_csv(qp1, q1)

            f2 = base / "desk2.csv"
            write_events_csv(f2, e2)
            qp2 = base / "q2.csv"
            write_quotes_csv(qp2, q2)

            bad = base / "bad.csv"
            bad.write_text("col_a,col_b\n1,2\n", encoding="utf-8")

            out = base / "cohort"
            outcomes, wall_ms = run_parallel_portfolio(
                specs=[
                    TenantSpec("desk_fix", f1, qp1),
                    TenantSpec("desk_csv", f2, qp2),
                    TenantSpec("desk_bad", bad),
                ],
                output_dir=out,
                max_workers=3,
            )
            self.assertGreater(wall_ms, 0)
            by_id = {o.tenant_id: o for o in outcomes}
            self.assertTrue(by_id["desk_fix"].ok)
            self.assertTrue(by_id["desk_csv"].ok)
            self.assertFalse(by_id["desk_bad"].ok)
            self.assertTrue((out / "PORTFOLIO_SUMMARY.md").is_file())
            self.assertTrue((out / "desk_fix" / "TEARSHEET.html").is_file())
            self.assertTrue((out / "desk_csv" / "peer_digest.json").is_file())

    def test_cli_anonymize_and_batch_e2e(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            e, q = generate_synthetic_dataset(seed=9, orders_per_pair=25, span_days=10)
            raw = base / "raw.csv"
            anon = base / "anon.csv"
            lpmap = base / "map.json"
            qp = base / "quotes.csv"
            write_events_csv(raw, e)
            write_quotes_csv(qp, q)

            r_a = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "anonymize", "--input", str(raw), "--output", str(anon), "--key", "k123", "--volume-scale", "0.5", "--map-out", str(lpmap)],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_a.returncode, 0, r_a.stdout + r_a.stderr)
            self.assertTrue(anon.is_file() and lpmap.is_file())

            manifest = base / "manifest.json"
            manifest.write_text(
                json.dumps([{"tenant_id": "pilot_1", "input": str(anon), "quotes": str(qp)}]),
                encoding="utf-8",
            )
            batch_out = base / "batch_out"
            r_b = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "batch", "--manifest", str(manifest), "--output", str(batch_out), "--workers", "2"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_b.returncode, 0, r_b.stdout + r_b.stderr)
            self.assertIn("tenants_passed_integrity: 1/1", r_b.stdout)


if __name__ == "__main__":
    unittest.main()
