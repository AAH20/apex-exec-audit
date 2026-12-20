"""Tests for k-anonymous peer benchmark pooling, contract pack generation, and ROI landing page."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.evidence.landing_page import render_roi_landing_html
from execaudit.evidence.ledger import sha256_bytes
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec
from execaudit.ops.benchmark_index import (
    pool_peer_digests,
    rank_digest_against_pool,
    render_benchmark_report_html,
    validate_digest_integrity,
)
from execaudit.ops.contract_pack import write_contract_pack
from execaudit.ops.icp_qualifier import qualify_icp
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import simulate_routing_reallocation


def _resign(digest: dict) -> dict:
    body = {k: v for k, v in digest.items() if k != "digest_sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    out = dict(body)
    out["digest_sha256"] = hashlib.sha256(raw).hexdigest()
    return out


class TestMoatAndAcquisition(unittest.TestCase):
    def _make_digest(
        self,
        seed: int,
        opt_in: bool = True,
        data_label: str = "open",
    ) -> dict:
        events, quotes = generate_synthetic_dataset(seed=seed, orders_per_pair=30, span_days=15)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=True)
        findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())
        return build_redacted_peer_digest(findings, data_label=data_label, opt_in=opt_in)

    def test_validate_digest_rejects_opt_out_tamper_pii_and_synthetic(self) -> None:
        good = self._make_digest(seed=1, opt_in=True, data_label="open")
        self.assertEqual(validate_digest_integrity(good), (True, "ok"))

        opt_out = self._make_digest(seed=2, opt_in=False, data_label="open")
        self.assertEqual(validate_digest_integrity(opt_out), (False, "opt_in_not_true"))

        syn = self._make_digest(seed=3, opt_in=True, data_label="synthetic")
        self.assertEqual(validate_digest_integrity(syn), (False, "synthetic_excluded"))
        self.assertEqual(
            validate_digest_integrity(syn, include_synthetic=True), (True, "ok")
        )

        tampered = dict(good)
        tampered["lp_cost_dispersion_bps_rt"] = 99.9
        self.assertEqual(
            validate_digest_integrity(tampered), (False, "digest_sha256_mismatch")
        )

        pii = dict(good)
        pii["pii_present"] = True
        pii = _resign(pii)
        self.assertEqual(validate_digest_integrity(pii), (False, "pii_flag_unsafe"))

    def test_pool_enforces_k_anonymity_and_deduplicates(self) -> None:
        d1 = self._make_digest(seed=10, opt_in=True, data_label="open")
        d2 = self._make_digest(seed=11, opt_in=True, data_label="open")
        d3 = self._make_digest(seed=12, opt_in=True, data_label="open")
        d4 = self._make_digest(seed=13, opt_in=True, data_label="open")
        d5 = self._make_digest(seed=14, opt_in=True, data_label="open")

        small = pool_peer_digests([d1, d2, d3, d4, d1], min_cohort_size=5)
        self.assertEqual(small.status, "INSUFFICIENT_COHORT")
        self.assertEqual(small.accepted_count, 4)
        self.assertEqual(small.rejection_reasons.get("duplicate_digest"), 1)
        self.assertEqual(small.metrics, ())
        locked_html = render_benchmark_report_html(small)
        self.assertIn("k-anonymity", locked_html)
        self.assertIn("INSUFFICIENT_COHORT", locked_html)

        active = pool_peer_digests([d1, d2, d3, d4, d5], min_cohort_size=5)
        self.assertEqual(active.status, "ACTIVE")
        self.assertEqual(active.accepted_count, 5)
        self.assertIn("lp_cost_dispersion_bps_rt", active.metric_map())

        # Verify quartile ranking works cleanly (synthetic target with ultra-low dispersion -> top quartile)
        best_target = dict(d1)
        best_target["lp_cost_dispersion_bps_rt"] = 0.01
        best_target = _resign(best_target)
        rank = rank_digest_against_pool(best_target, [d1, d2, d3, d4, d5], min_cohort_size=5)
        self.assertEqual(rank.status, "RANKED")
        disp_rank = next(r for r in rank.ranks if r.metric == "lp_cost_dispersion_bps_rt")
        self.assertEqual(disp_rank.quartile, "top_quartile")
        self.assertEqual(disp_rank.worse_or_equal_pct, Decimal("100.0"))

        esc_html = render_benchmark_report_html(
            active, rank_report=rank, desk_label="<script>x</script>"
        )
        self.assertNotIn("<script>x</script>", esc_html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", esc_html)

    def test_contract_pack_writes_hashed_files_and_fails_closed(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=60, span_days=30)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=True)
        findings = run_tca_audit(events, clock, QuoteTape(quotes), default_apex_quant_ceilings())
        scenarios = simulate_routing_reallocation(findings)
        qual = qualify_icp("desk_alpha", findings, scenarios)

        # Build a valid peer rank for inclusion in Touch 1 outreach
        cohort = [self._make_digest(seed=100 + i, opt_in=True, data_label="open") for i in range(5)]
        target = build_redacted_peer_digest(findings, data_label="open", opt_in=False)
        rank = rank_digest_against_pool(target, cohort, min_cohort_size=5)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "pack"
            res = write_contract_pack(qual, out, peer_rank=rank)
            expected_files = (
                "SOW_TEMPLATE.md",
                "INFOSEC_SIG_LITE.md",
                "MUTUAL_NDA_CHECKLIST.md",
                "OUTREACH_SEQUENCE.md",
                "contract_pack_manifest.json",
            )
            for fname in expected_files:
                self.assertTrue((out / fname).is_file(), fname)
                self.assertEqual(
                    res.file_hashes[fname], sha256_bytes((out / fname).read_bytes())
                )

            outreach = (out / "OUTREACH_SEQUENCE.md").read_text(encoding="utf-8")
            self.assertIn("desk_alpha", outreach)
            self.assertIn("5 opted-in verified desks", outreach)

            # Fail-closed guard against overwriting non-empty directory
            with self.assertRaises(FileExistsError):
                write_contract_pack(qual, out)

    def test_landing_page_html_escapes_and_contains_interactive_roi(self) -> None:
        page = render_roi_landing_html(
            contact_email="aah@a2zsoc.com",
            repo_url="https://example.com/<bad>",
            default_fee_usd=7500,
        )
        self.assertNotIn("https://example.com/<bad>", page)
        self.assertIn("https://example.com/&lt;bad&gt;", page)
        self.assertIn("recalc()", page)
        self.assertIn("showPersona", page)
        self.assertIn("execaudit.cli preflight", page)
        self.assertIn("k >= 5", page)


if __name__ == "__main__":
    unittest.main()
