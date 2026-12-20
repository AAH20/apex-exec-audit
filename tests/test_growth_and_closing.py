"""Tests for peer_pool k-anonymity, SOW draft generator, command center, and new CLI commands."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.evidence.sow_generator import render_diagnostic_sow_markdown
from execaudit.ingest.broker_csv import write_events_csv, write_quotes_csv
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec
from execaudit.ops.icp_qualifier import qualify_icp
from execaudit.ops.peer_pool import (
    aggregate_peer_digests,
    render_peer_cohort_markdown,
    verify_peer_digest,
)
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import simulate_routing_reallocation

ROOT = Path(__file__).resolve().parents[1]


def _make_opted_in_digest(seed: int, data_label: str = "open") -> dict:
    events, quotes = generate_synthetic_dataset(seed=seed, orders_per_pair=25, span_days=15)
    clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
    findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())
    return build_redacted_peer_digest(findings, data_label=data_label, opt_in=True)


class TestGrowthAndClosingEngine(unittest.TestCase):
    def test_peer_pool_enforces_opt_in_tamper_separation_and_k_anonymity(self) -> None:
        d1 = _make_opted_in_digest(1, "open")
        d2 = _make_opted_in_digest(2, "open")
        d3 = _make_opted_in_digest(3, "open")
        d4 = _make_opted_in_digest(4, "open")
        d5 = _make_opted_in_digest(5, "open")

        # Opt-out digest must be rejected
        opt_out = _make_opted_in_digest(6, "open")
        opt_out["opt_in"] = False
        ok_o, reason_o = verify_peer_digest(opt_out)
        self.assertFalse(ok_o)
        self.assertEqual(reason_o, "digest_not_opted_in")

        # Tampered digest must be rejected
        tampered = dict(d1)
        tampered["best_lp_all_in_bps_rt"] = 0.01
        ok_t, reason_t = verify_peer_digest(tampered)
        self.assertFalse(ok_t)
        self.assertEqual(reason_t, "digest_sha256_mismatch")

        # Synthetic digest cannot enter open pool
        syn = _make_opted_in_digest(7, "synthetic")

        # Under k=5 floor (only 4 unique valid open digests) -> INSUFFICIENT_COHORT
        under = aggregate_peer_digests(
            [("1", d1), ("2", d2), ("3", d3), ("4", d4), ("dup", d1), ("syn", syn), ("opt", opt_out), ("bad", tampered)],
            expected_classification="open",
            min_cohort_size=5,
        )
        self.assertEqual(under.status, "INSUFFICIENT_COHORT")
        self.assertEqual(under.accepted_count, 4)
        self.assertEqual(len(under.distributions), 0)
        self.assertEqual(len(under.rejected), 4)

        # At k=5 with target desk -> PUBLISHED with percentile ranks
        pub = aggregate_peer_digests(
            [("1", d1), ("2", d2), ("3", d3), ("4", d4), ("5", d5)],
            expected_classification="open",
            min_cohort_size=5,
            target_digest=d3,
        )
        self.assertEqual(pub.status, "PUBLISHED")
        self.assertEqual(pub.accepted_count, 5)
        self.assertGreater(len(pub.distributions), 0)
        self.assertIsNotNone(pub.distributions[0].target_percentile_rank)
        md = render_peer_cohort_markdown(pub)
        self.assertIn("PUBLISHED", md)
        self.assertIn("best_lp_all_in_bps_rt", md)

    def test_sow_generator_binds_sha_and_acceptance_criteria(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=40, span_days=30)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())
        scenarios = simulate_routing_reallocation(findings)
        qual = qualify_icp("desk_acme", findings, scenarios)
        sow = render_diagnostic_sow_markdown(
            qualification=qual,
            client_legal_name="Acme FX Ltd",
            input_sha256="a" * 64,
            fee_override_usd=Decimal("9000"),
            generated_at="2026-12-20",
        )
        self.assertIn("DRAFT_TEMPLATE_NOT_LEGAL_ADVICE", sow)
        self.assertIn("Acme FX Ltd", sow)
        self.assertIn("a" * 64, sow)
        self.assertIn("$9000", sow)
        self.assertIn("opt_in: false", sow)
        self.assertNotIn("\u2014", sow)

    def test_cli_preflight_qualify_gtmsim_sow_and_peer_pool_e2e(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            e, q = generate_synthetic_dataset(seed=15, orders_per_pair=30, span_days=15)
            ev_path = base / "fills.csv"
            q_path = base / "quotes.csv"
            write_events_csv(ev_path, e)
            write_quotes_csv(q_path, q)

            def _cli(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, "-m", "execaudit.cli", *args],
                    cwd=str(ROOT), capture_output=True, text=True, check=False,
                )

            r_pre = _cli("preflight", "--input", str(ev_path), "--quotes", str(q_path))
            self.assertEqual(r_pre.returncode, 0, r_pre.stdout + r_pre.stderr)

            r_qual = _cli("qualify", str(ev_path), "--quotes", str(q_path), "--json")
            self.assertEqual(r_qual.returncode, 0, r_qual.stdout + r_qual.stderr)
            qual_json = json.loads(r_qual.stdout)
            self.assertIn("icp_tier", qual_json)

            r_gtm = _cli("gtm-sim", "--contracts", "12", "--workers", "4", "--json")
            self.assertEqual(r_gtm.returncode, 0, r_gtm.stdout + r_gtm.stderr)
            gtm_json = json.loads(r_gtm.stdout)
            self.assertIn("disclaimer", gtm_json)

            sow_out = base / "SOW_DRAFT.md"
            r_sow = _cli("sow", "--input", str(ev_path), "--quotes", str(q_path), "--client-name", "Demo Desk LLC", "--output", str(sow_out))
            self.assertEqual(r_sow.returncode, 0, r_sow.stdout + r_sow.stderr)
            self.assertTrue(sow_out.is_file())
            self.assertIn("Demo Desk LLC", sow_out.read_text(encoding="utf-8"))

            digests_dir = base / "pool_in"
            digests_dir.mkdir()
            for seed in range(1, 6):
                (digests_dir / f"d{seed}.json").write_text(
                    json.dumps(_make_opted_in_digest(seed, "open")), encoding="utf-8"
                )
            pool_out = base / "pool_out"
            r_pool = _cli("peer-pool", "--digests-dir", str(digests_dir), "--classification", "open", "--min-cohort", "5", "--output", str(pool_out))
            self.assertEqual(r_pool.returncode, 0, r_pool.stdout + r_pool.stderr)
            self.assertIn("status: PUBLISHED", r_pool.stdout)
            self.assertTrue((pool_out / "PEER_BENCHMARK.md").is_file())


if __name__ == "__main__":
    unittest.main()
