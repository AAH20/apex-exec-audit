"""End-to-end CLI tests covering demo, audit (FIX), verify, fault-check, and benchmark."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestCLIE2E(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "execaudit.cli", *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_demo_verify_and_audit_fix_e2e(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            demo_dir = Path(tmp) / "demo"
            r_demo = self._run("demo", "--output", str(demo_dir), "--orders-per-pair", "40", "--seed", "42")
            self.assertEqual(r_demo.returncode, 0, r_demo.stdout + r_demo.stderr)
            self.assertIn("integrity_verdict: PASS", r_demo.stdout)
            self.assertIn("verify_ok: True", r_demo.stdout)

            r_ver = self._run("verify", str(demo_dir))
            self.assertEqual(r_ver.returncode, 0, r_ver.stdout + r_ver.stderr)

            # Re-audit the exported raw FIX drop-copy file using the audit subcommand
            fix_out = Path(tmp) / "fix_audit"
            r_fix = self._run(
                "audit",
                "--input", str(demo_dir / "sample_dropcopy.fix"),
                "--quotes", str(demo_dir / "quotes.csv"),
                "--output", str(fix_out),
                "--run-id", "fix-replay-check",
            )
            self.assertEqual(r_fix.returncode, 0, r_fix.stdout + r_fix.stderr)
            self.assertIn("integrity_verdict: PASS", r_fix.stdout)
            r_fix_ver = self._run("verify", str(fix_out))
            self.assertEqual(r_fix_ver.returncode, 0, r_fix_ver.stdout + r_fix_ver.stderr)

    def test_fault_check_and_benchmark_cli(self) -> None:
        r_f = self._run("fault-check")
        self.assertEqual(r_f.returncode, 0, r_f.stdout + r_f.stderr)
        self.assertIn("7/7", r_f.stdout)

        r_b = self._run("benchmark", "--orders-per-pair", "200")
        self.assertEqual(r_b.returncode, 0, r_b.stdout + r_b.stderr)
        self.assertIn("oracle_passed: True", r_b.stdout)


if __name__ == "__main__":
    unittest.main()
