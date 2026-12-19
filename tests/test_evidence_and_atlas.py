"""Tests for hash-chained ledger, Atlas v0.1 validation, and bundle tampering checks."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.evidence.atlas_emitter import validate_atlas_envelope
from execaudit.evidence.bundle import verify_evidence_bundle, write_evidence_bundle
from execaudit.evidence.ledger import AuditLedger, verify_ledger_chain
from execaudit.models import ClockSource, ClockSpec, IntegrityVerdict


class TestEvidenceAndAtlas(unittest.TestCase):
    def test_ledger_chain_detects_tampering(self) -> None:
        ledger = AuditLedger()
        ledger.append("step1", {"x": 1})
        ledger.append("step2", {"x": 2})
        entries = ledger.to_list()
        ok, _ = verify_ledger_chain(entries)
        self.assertTrue(ok)

        entries[0]["payload"]["x"] = 999
        ok_bad, msg = verify_ledger_chain(entries)
        self.assertFalse(ok_bad)
        self.assertIn("entry_hash_mismatch", msg)

    def test_bundle_roundtrip_and_tamper_detection(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=21, orders_per_pair=30, span_days=10)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bundle"
            outcome = write_evidence_bundle(
                output_dir=out,
                run_id="unit-test-21",
                events=events,
                quotes=quotes,
                clock=clock,
                ceilings=default_apex_quant_ceilings(),
                workload_kind="synthetic",
            )
            self.assertEqual(outcome.integrity_verdict, IntegrityVerdict.PASS)
            self.assertTrue(outcome.atlas_valid, f"atlas errors: {outcome.atlas_errors}")

            ok, errs = verify_evidence_bundle(out)
            self.assertTrue(ok, f"verify errors: {errs}")

            # Ensure bundle refuses to overwrite existing directory
            with self.assertRaises(FileExistsError):
                write_evidence_bundle(
                    output_dir=out,
                    run_id="overwrite",
                    events=events,
                    quotes=quotes,
                    clock=clock,
                    ceilings=default_apex_quant_ceilings(),
                )

            # Tamper REPORT.md -> verifier must catch hash drift
            (out / "REPORT.md").write_text("# tampered\n", encoding="utf-8")
            ok_tampered, errs_t = verify_evidence_bundle(out)
            self.assertFalse(ok_tampered)
            self.assertTrue(any("artifact_hash_drift:REPORT.md" in e for e in errs_t))

    def test_atlas_validator_rejects_extra_top_key_and_bad_metric_unit(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=5, orders_per_pair=10, span_days=5)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "b"
            write_evidence_bundle(out, "r1", events, quotes, clock, default_apex_quant_ceilings())
            doc = json.loads((out / "run.json").read_text(encoding="utf-8"))
            doc["extra_field"] = 123
            doc["metrics"][0]["unit"] = "pips"  # not in Atlas v0.1 enum
            ok, errs = validate_atlas_envelope(doc)
            self.assertFalse(ok)
            self.assertTrue(any("extra_top_keys" in e for e in errs))
            self.assertTrue(any("bad_unit" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
