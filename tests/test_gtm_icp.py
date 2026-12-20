"""Tests for ICP qualification, parallel cohort growth modeling, and sales packet HTML."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.evidence.bundle import verify_evidence_bundle, write_evidence_bundle
from execaudit.evidence.sales_packet import render_sales_packet_html
from execaudit.ingest.broker_csv import write_events_csv, write_quotes_csv
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec, EventKind, OrderEvent, Side
from execaudit.ops.cohort_growth import (
    model_cohort_growth,
    model_parallel_contract_velocity,
    project_compounding_growth,
    reconcile_market_sizing,
    render_cohort_growth_markdown,
)
from execaudit.ops.icp_qualifier import (
    ICPArchetype,
    ICPTier,
    ParallelReadiness,
    RecommendedSKU,
    qualify_icp,
)
from execaudit.ops.portfolio_runner import (
    TenantSpec,
    discover_tenant_specs,
    run_parallel_portfolio,
)
from execaudit.ops.savings_model import simulate_routing_reallocation

ROOT = Path(__file__).resolve().parents[1]


class TestGTMICP(unittest.TestCase):
    def _synthetic_findings_and_scenarios(self, orders_per_pair: int = 200):
        events, quotes = generate_synthetic_dataset(
            seed=42, orders_per_pair=orders_per_pair, span_days=30
        )
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=True)
        findings = run_tca_audit(
            events, clock, QuoteTape(quotes), default_apex_quant_ceilings()
        )
        scenarios = simulate_routing_reallocation(findings)
        return findings, scenarios

    def test_synthetic_demo_qualifies_and_flags_frozen_quote_blocks(self) -> None:
        findings, scenarios = self._synthetic_findings_and_scenarios(200)
        q = qualify_icp("demo_desk", findings, scenarios)
        self.assertEqual(q.parallel_readiness, ParallelReadiness.CONDITIONAL_PREFLIGHT)
        self.assertEqual(q.icp_tier, ICPTier.TIER_3_CUSTOM_ENTERPRISE)
        self.assertEqual(q.total_score, 95)
        self.assertEqual(q.value_band, "strong_10x_plus")
        self.assertIsNotNone(q.est_payback_days)
        self.assertTrue(q.peer_benchmark_eligible)
        self.assertTrue(q.partner_white_label_candidate)
        self.assertIn("13_frozen_quote_blocks", q.blockers)
        self.assertEqual(q.to_dict()["claim_kind"], "model_estimate")

        clean_findings = replace(findings, frozen_quote_blocks=0)
        q_clean = qualify_icp("clean_demo_desk", clean_findings, scenarios)
        self.assertEqual(q_clean.parallel_readiness, ParallelReadiness.READY_STANDARD_SOW)
        self.assertEqual(q_clean.total_score, 100)
        self.assertEqual(q_clean.blockers, ())

    def test_single_lp_small_sample_routes_to_anti_icp_and_blocked(self) -> None:
        ts = 1_767_225_600_000_000_000
        events = [
            OrderEvent(
                event_id="E1",
                cl_ord_id="O1",
                symbol="EURUSD",
                venue_lp="SINGLE_LP",
                side=Side.BUY,
                kind=EventKind.NEW,
                timestamp_ns=ts,
                order_qty=Decimal("10000"),
                exec_qty=Decimal("0"),
                price=Decimal("1.1000"),
                limit_price=Decimal("1.1000"),
                arrival_mid=Decimal("1.1000"),
                arrival_spread_price=Decimal("0.0002"),
            ),
            OrderEvent(
                event_id="E2",
                cl_ord_id="O1",
                symbol="EURUSD",
                venue_lp="SINGLE_LP",
                side=Side.BUY,
                kind=EventKind.FILL,
                timestamp_ns=ts + 10_000_000,
                order_qty=Decimal("10000"),
                exec_qty=Decimal("10000"),
                price=Decimal("1.1001"),
                limit_price=Decimal("1.1000"),
                arrival_mid=Decimal("1.1000"),
                arrival_spread_price=Decimal("0.0002"),
            ),
        ]
        clock = ClockSpec(source=ClockSource.BAR_ONLY, calibrated=False)
        findings = run_tca_audit(events, clock, QuoteTape([]), [])
        q = qualify_icp("solo_mt5", findings, [])
        self.assertEqual(q.icp_tier, ICPTier.ANTI_ICP_SELF_SERVE)
        self.assertEqual(q.recommended_sku, RecommendedSKU.TIER_0_OSS_SELF_SERVE)
        self.assertEqual(q.parallel_readiness, ParallelReadiness.BLOCKED_DATA_FIX)
        self.assertFalse(q.peer_benchmark_eligible)
        self.assertIn("insufficient_fills_below_20", q.blockers)
        self.assertIn("single_or_zero_active_lp_no_reallocation_leverage", q.blockers)
        self.assertIn("clock_bar_only_blocks_execution_markouts", q.blockers)

    def test_broker_sec_clock_triggers_conditional_preflight(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=60, span_days=30)
        clock = ClockSpec(source=ClockSource.BROKER_SEC, calibrated=False)
        findings = run_tca_audit(
            events, clock, QuoteTape(quotes), default_apex_quant_ceilings()
        )
        scenarios = simulate_routing_reallocation(findings)
        q = qualify_icp("sec_clock_desk", findings, scenarios)
        self.assertEqual(q.parallel_readiness, ParallelReadiness.CONDITIONAL_PREFLIGHT)
        self.assertIn("clock_broker_sec_limits_sub_second_markouts", q.blockers)

    def test_invalid_fee_raises_value_error(self) -> None:
        findings, scenarios = self._synthetic_findings_and_scenarios(50)
        with self.assertRaises(ValueError):
            qualify_icp("bad_fee", findings, scenarios, diagnostic_fee_usd=Decimal("0"))

    def test_cohort_growth_parallel_compression_and_markdown(self) -> None:
        findings, scenarios = self._synthetic_findings_and_scenarios(200)
        clean_findings = replace(findings, frozen_quote_blocks=0)
        quals = [qualify_icp(f"desk_{i}", clean_findings, scenarios) for i in range(8)]
        report = model_cohort_growth(quals, parallel_workers=4)
        self.assertEqual(report.total_desks_evaluated, 8)
        self.assertEqual(report.ready_now_count, 8)
        self.assertEqual(report.preflight_fix_count, 0)
        self.assertGreater(report.serial_delivery_days, report.parallel_delivery_days)
        self.assertGreater(report.time_compression_ratio, Decimal("1"))
        self.assertEqual(report.to_dict()["claim_kind"], "model_estimate")
        md = render_cohort_growth_markdown(report)
        self.assertIn("model_estimate", md)
        self.assertIn("partner_led", md)
        self.assertIn("not realized customer revenue", md)

    def test_sales_packet_html_escapes_dynamic_strings_and_includes_attestation(self) -> None:
        findings, scenarios = self._synthetic_findings_and_scenarios(100)
        q = qualify_icp("<script>alert(1)</script>", findings, scenarios)
        out = render_sales_packet_html(q, ledger_head="abcdef1234567890" * 4)
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)
        self.assertIn("HMAC-SHA256", out)
        self.assertIn("model_estimate", out)
        self.assertIn("AGPL-3.0-or-later", out)

    def test_bundle_emits_and_hashes_icp_and_sales_packet(self) -> None:
        events, quotes = generate_synthetic_dataset(seed=42, orders_per_pair=60, span_days=30)
        clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=True)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bundle_icp"
            outcome = write_evidence_bundle(
                output_dir=out,
                run_id="icp-e2e-test",
                events=events,
                quotes=quotes,
                clock=clock,
                ceilings=default_apex_quant_ceilings(),
            )
            self.assertIsNotNone(outcome.icp_qualification)
            self.assertTrue((out / "icp_qualification.json").is_file())
            self.assertTrue((out / "SALES_PACKET.html").is_file())
            icp_doc = json.loads((out / "icp_qualification.json").read_text(encoding="utf-8"))
            self.assertEqual(icp_doc["claim_kind"], "model_estimate")

            ok, errs = verify_evidence_bundle(out)
            self.assertTrue(ok, errs)

            # Tamper check ensures SALES_PACKET.html is covered by SHA-256 manifest
            packet_path = out / "SALES_PACKET.html"
            packet_path.write_text(packet_path.read_text(encoding="utf-8") + "<!-- tamper -->", encoding="utf-8")
            ok_after, errs_after = verify_evidence_bundle(out)
            self.assertFalse(ok_after)
            self.assertIn("artifact_hash_drift:SALES_PACKET.html", errs_after)

    def test_portfolio_runner_emits_cohort_growth_and_icp_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            e1, q1 = generate_synthetic_dataset(seed=11, orders_per_pair=40, span_days=15)
            e2, q2 = generate_synthetic_dataset(seed=22, orders_per_pair=40, span_days=15)
            f1, qp1 = base / "d1.csv", base / "q1.csv"
            f2, qp2 = base / "d2.csv", base / "q2.csv"
            write_events_csv(f1, e1)
            write_quotes_csv(qp1, q1)
            write_events_csv(f2, e2)
            write_quotes_csv(qp2, q2)

            out = base / "cohort"
            outcomes, _ = run_parallel_portfolio(
                specs=[TenantSpec("desk_1", f1, qp1), TenantSpec("desk_2", f2, qp2)],
                output_dir=out,
                max_workers=2,
            )
            self.assertEqual(len(outcomes), 2)
            for o in outcomes:
                self.assertTrue(o.ok)
                self.assertNotEqual(o.icp_tier, "n/a")
                self.assertGreater(o.icp_score, 0)
                self.assertNotEqual(o.parallel_readiness, "n/a")

            self.assertTrue((out / "cohort_growth.json").is_file())
            self.assertTrue((out / "COHORT_GROWTH.md").is_file())
            self.assertTrue((out / "PORTFOLIO_COMMAND_CENTER.html").is_file())
            cc_html = (out / "PORTFOLIO_COMMAND_CENTER.html").read_text(encoding="utf-8")
            self.assertIn("Parallel Portfolio Command Center", cc_html)
            self.assertIn("desk_1/SALES_PACKET.html", cc_html)
            cg = json.loads((out / "cohort_growth.json").read_text(encoding="utf-8"))
            self.assertEqual(cg["claim_kind"], "model_estimate")
            self.assertEqual(cg["total_desks_evaluated"], 2)
            self.assertIn("velocity_12_contracts", cg)
            self.assertIn("compounding_24m", cg)
            ps_md = (out / "PORTFOLIO_SUMMARY.md").read_text(encoding="utf-8")
            self.assertIn("ICP Tier", ps_md)
            self.assertIn("Parallel-Contract Cohort & Growth Model", ps_md)

    def test_persona_hooks_archetype_map_and_champion_brief(self) -> None:
        findings, scenarios = self._synthetic_findings_and_scenarios(200)
        clean_findings = replace(findings, frozen_quote_blocks=0)
        q = qualify_icp("alpha_desk", clean_findings, scenarios)
        self.assertEqual(q.archetype, ICPArchetype.SYSTEMATIC_QUANT_PROP)
        self.assertEqual(q.est_time_to_contract_hours, Decimal("48.0"))
        self.assertEqual(q.cycle_compression_vs_legacy, Decimal("14.0"))
        self.assertEqual(len(q.persona_hooks), 3)
        self.assertEqual(len(q.mutual_action_plan), 4)
        personas = {h.persona for h in q.persona_hooks}
        self.assertIn("Head of Dealing / Execution", personas)
        self.assertIn("CFO / Commercial Approver", personas)
        self.assertIn("CISO / InfoSec & Legal", personas)
        self.assertIn("Executive Champion Brief", q.champion_brief_md)

        html_out = render_sales_packet_html(q)
        self.assertIn("Copy Champion Brief", html_out)
        self.assertIn("Buying-Committee Attraction Playbook", html_out)
        self.assertIn("Standardized Parallel Mutual Action Plan", html_out)

    def test_parallel_velocity_compounding_growth_and_sam_reconciliation(self) -> None:
        vel = model_parallel_contract_velocity(target_contracts=12, parallel_workers=4)
        self.assertEqual(vel.waves_required, 3)
        self.assertGreater(vel.velocity_multiplier, Decimal("30"))
        self.assertGreater(vel.contracts_per_month_parallel, vel.contracts_per_month_serial)

        comp = project_compounding_growth(months=24, parallel_workers=4)
        self.assertEqual(len(comp.trajectory), 24)
        self.assertGreater(comp.nrr_annual_pct, Decimal("100"))
        self.assertGreater(comp.ending_arr_usd, Decimal("0"))
        self.assertIsNotNone(comp.peer_moat_unlocked_month)

        sam_ok = reconcile_market_sizing(
            top_down_tam_usd=Decimal("100000000"),
            serviceable_fraction=Decimal("0.30"),
            target_desk_count=600,
            blended_annual_arpu_usd=Decimal("45000"),
        )
        self.assertTrue(sam_ok.passes_30pct_threshold)

        sam_bad = reconcile_market_sizing(
            top_down_tam_usd=Decimal("500000000"),
            serviceable_fraction=Decimal("0.50"),
            target_desk_count=100,
            blended_annual_arpu_usd=Decimal("20000"),
        )
        self.assertFalse(sam_bad.passes_30pct_threshold)

    def test_cli_preflight_qualify_gtm_sim_and_discover_dir_batch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            exports = base / "exports"
            exports.mkdir()
            e1, q1 = generate_synthetic_dataset(seed=7, orders_per_pair=35, span_days=15)
            e2, _ = generate_synthetic_dataset(seed=8, orders_per_pair=35, span_days=15)
            write_events_csv(exports / "desk_alpha.csv", e1)
            write_quotes_csv(exports / "desk_alpha_quotes.csv", q1)
            write_events_csv(exports / "desk_beta.csv", e2)
            write_quotes_csv(exports / "quotes.csv", q1)

            specs = discover_tenant_specs(exports)
            self.assertEqual([s.tenant_id for s in specs], ["desk_alpha", "desk_beta"])

            r_pre = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "preflight", "--input", str(exports / "desk_alpha.csv"), "--quotes", str(exports / "desk_alpha_quotes.csv"), "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_pre.returncode, 0, r_pre.stdout + r_pre.stderr)
            pre_doc = json.loads(r_pre.stdout)
            self.assertIn("recommended_anonymize_cmd", pre_doc)

            r_qual = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "qualify", str(exports / "desk_alpha.csv"), "--quotes", str(exports / "desk_alpha_quotes.csv")],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_qual.returncode, 0, r_qual.stdout + r_qual.stderr)
            self.assertIn("Executive Champion Brief", r_qual.stdout)

            r_gtm = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "gtm-sim", "--contracts", "12", "--workers", "4", "--months", "24", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_gtm.returncode, 0, r_gtm.stdout + r_gtm.stderr)
            gtm_doc = json.loads(r_gtm.stdout)
            self.assertEqual(gtm_doc["claim_kind"], "model_estimate")
            self.assertEqual(gtm_doc["parallel_velocity"]["waves_required"], 3)

            batch_out = base / "discovered_cohort"
            r_batch = subprocess.run(
                [sys.executable, "-m", "execaudit.cli", "batch", "--discover-dir", str(exports), "--output", str(batch_out), "--workers", "2"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_batch.returncode, 0, r_batch.stdout + r_batch.stderr)
            self.assertIn("tenants_passed_integrity: 2/2", r_batch.stdout)
            self.assertTrue((batch_out / "PORTFOLIO_COMMAND_CENTER.html").is_file())


if __name__ == "__main__":
    unittest.main()
