"""CLI entrypoint for Apex_ExecAudit.

Subcommands:
  demo         Generate synthetic FX/PoP drop-copy audit bundle and verify it.
  audit        Audit a real read-only FIX drop-copy or CSV fill log.
  verify       Independently verify artifact hashes, ledger chain, Atlas schema, and oracle.
  fault-check  Execute all 7 negative fault controls.
  benchmark    Measure offline ingest, TCA, and oracle throughput on synthetic data.
  anonymize    Local-first HMAC anonymizer for zero-PII sharing.
  preflight    Instant zero-write readiness, ICP fit, and anonymize command generator.
  qualify      Inspect ICP fit, buyer-persona hooks, MAP SLA, and Champion Brief.
  batch        Run N isolated client diagnostics in parallel (manifest or --discover-dir).
  gtm-sim      Simulate parallel contract velocity, compounding NRR growth, and SAM/SOM.
  sow          Generate a standardized 14-day read-only diagnostic SOW draft template.
  peer-pool    Aggregate opted-in zero-PII peer_digest.json files with k-anonymity.

Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import events_to_fix_lines, generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.evidence.bundle import verify_evidence_bundle, write_evidence_bundle
from execaudit.evidence.ledger import sha256_bytes
from execaudit.evidence.sow_generator import render_diagnostic_sow_markdown
from execaudit.ingest.adapters import load_auto
from execaudit.ingest.broker_csv import load_events_csv, load_quotes_csv, write_events_csv
from execaudit.ingest.fix_dropcopy import load_fix_file
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec, CostCeilingSpec
from execaudit.ops.anonymizer import anonymize_events
from execaudit.ops.cohort_growth import (
    model_parallel_contract_velocity,
    project_compounding_growth,
    reconcile_market_sizing,
)
from execaudit.ops.icp_qualifier import qualify_icp
from execaudit.ops.peer_pool import (
    DEFAULT_MIN_COHORT_SIZE,
    aggregate_peer_digests,
    render_peer_cohort_markdown,
)
from execaudit.ops.portfolio_runner import (
    TenantSpec,
    discover_tenant_specs,
    run_parallel_portfolio,
)
from execaudit.ops.savings_model import simulate_routing_reallocation
from execaudit.oracle.fault_controls import run_fault_controls


def _load_ceilings(path: Optional[Path]) -> List[CostCeilingSpec]:
    if path is None:
        return default_apex_quant_ceilings()
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        CostCeilingSpec(
            book_id=str(item["book_id"]),
            symbol=str(item["symbol"]).upper(),
            gross_edge_pips_rt=Decimal(str(item["gross_edge_pips_rt"])),
            breakeven_ir_pips_rt=Decimal(str(item["breakeven_ir_pips_rt"])),
            ci_lower_pips_rt=Decimal(str(item["ci_lower_pips_rt"])),
            working_margin_pips_rt=Decimal(str(item["working_margin_pips_rt"])),
            min_round_trips=int(item.get("min_round_trips", 20)),
            max_reject_rate=Decimal(str(item.get("max_reject_rate", "0.05"))),
            source_ref=str(item.get("source_ref", path.name)),
        )
        for item in raw
    ]


def cmd_demo(args: argparse.Namespace) -> int:
    output = Path(args.output)
    events, quotes = generate_synthetic_dataset(
        seed=args.seed,
        orders_per_pair=args.orders_per_pair,
        span_days=args.days,
    )
    clock = ClockSpec(
        source=ClockSource.DROPCOPY_MS,
        calibrated=False,
        uncertainty_note="synthetic_clock_fixture_uncalibrated",
    )
    ceilings = _load_ceilings(Path(args.ceilings) if args.ceilings else None)
    outcome = write_evidence_bundle(
        output_dir=output,
        run_id=f"demo-seed{args.seed}",
        events=events,
        quotes=quotes,
        clock=clock,
        ceilings=ceilings,
        workload_kind="synthetic",
    )
    fix_path = output / "sample_dropcopy.fix"
    fix_path.write_text("\n".join(events_to_fix_lines(events)) + "\n", encoding="utf-8")

    ok, errs = verify_evidence_bundle(output)
    qual = outcome.icp_qualification
    print(f"output_dir: {output}")
    print(f"integrity_verdict: {outcome.integrity_verdict.value}")
    print(f"release_verdict: {outcome.release_verdict.value}")
    print(f"atlas_v0_1_valid: {outcome.atlas_valid}")
    print(f"verify_ok: {ok}")
    print(f"total_realized_cost_usd: {outcome.findings.total_realized_cost_usd}")
    print(f"best_lp: {outcome.findings.best_lp} | worst_lp: {outcome.findings.worst_lp}")
    print(f"estimated_monthly_leakage_vs_best_lp_usd: {outcome.findings.estimated_monthly_leakage_vs_best_lp_usd}")
    if qual is not None:
        print(
            f"icp_tier: {qual.icp_tier.value} ({qual.total_score}/100) | "
            f"readiness: {qual.parallel_readiness.value} | sku: {qual.recommended_sku.value}"
        )
    print(f"sales_packet: {output / 'SALES_PACKET.html'}")
    if errs:
        print(f"verify_errors: {errs}")
    return 0 if (ok and outcome.atlas_valid) else 1


def cmd_audit(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    declared = ClockSource(args.clock) if args.clock else None
    raw_sha = sha256_bytes(input_path.read_bytes())

    if args.format == "fix":
        events, clock, warnings = load_fix_file(input_path, declared_clock=declared, calibrated=args.calibrated)
        fmt = "fix"
    elif args.format == "csv":
        events, clock, warnings = load_events_csv(input_path, declared_clock=declared, calibrated=args.calibrated)
        fmt = "canonical_csv"
    else:
        events, clock, warnings, fmt = load_auto(input_path, declared_clock=declared, calibrated=args.calibrated)

    print(f"detected_format: {fmt}")
    if warnings:
        print(f"ingest_warnings: {len(warnings)} (first={warnings[0]})", file=sys.stderr)

    quotes = load_quotes_csv(Path(args.quotes)) if args.quotes else []
    ceilings = _load_ceilings(Path(args.ceilings) if args.ceilings else None)
    outcome = write_evidence_bundle(
        output_dir=Path(args.output),
        run_id=args.run_id or input_path.stem,
        events=events,
        quotes=quotes,
        clock=clock,
        ceilings=ceilings,
        workload_kind="open" if args.public else "synthetic",
        raw_input_sha256=raw_sha,
    )
    print(f"output_dir: {outcome.output_dir}")
    print(f"integrity_verdict: {outcome.integrity_verdict.value}")
    print(f"release_verdict: {outcome.release_verdict.value}")
    print(f"atlas_v0_1_valid: {outcome.atlas_valid}")
    if outcome.icp_qualification is not None:
        q = outcome.icp_qualification
        print(f"icp_tier: {q.icp_tier.value} ({q.total_score}/100) | readiness: {q.parallel_readiness.value}")
    return 0 if outcome.integrity_verdict.value == "PASS" and outcome.atlas_valid else 1


def cmd_verify(args: argparse.Namespace) -> int:
    ok, errors = verify_evidence_bundle(Path(args.bundle))
    print(f"verify_ok: {ok}")
    if errors:
        for err in errors:
            print(f"  - {err}")
        return 1
    print("all artifact hashes, ledger chain, Atlas v0.1 rules, and Decimal oracle checks passed.")
    return 0


def cmd_fault_check(_: argparse.Namespace) -> int:
    ok, results = run_fault_controls()
    for r in results:
        mark = "PASS" if r.detected else "FAIL"
        print(f"[{mark}] {r.name}: {r.detail}")
    print(f"fault_controls_passed: {ok} ({sum(1 for r in results if r.detected)}/{len(results)})")
    return 0 if ok else 1


def cmd_benchmark(args: argparse.Namespace) -> int:
    import time

    from execaudit.oracle.independent_oracle import verify_findings_with_oracle

    events, quotes = generate_synthetic_dataset(seed=args.seed, orders_per_pair=args.orders_per_pair, span_days=30)
    clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
    ceilings = default_apex_quant_ceilings()

    t0 = time.perf_counter()
    tape = QuoteTape(quotes)
    t1 = time.perf_counter()
    findings = run_tca_audit(events, clock, quote_tape=tape, ceilings=ceilings)
    t2 = time.perf_counter()
    oracle = verify_findings_with_oracle(events, findings, quotes=quotes)
    t3 = time.perf_counter()

    total_s = t3 - t0
    print(f"events: {len(events)} | quotes: {len(quotes)} | fills: {findings.total_fills}")
    print(f"quote_index_ms: {(t1 - t0) * 1000:.2f}")
    print(f"tca_audit_ms: {(t2 - t1) * 1000:.2f}")
    print(f"oracle_check_ms: {(t3 - t2) * 1000:.2f}")
    print(f"total_events_per_s: {len(events) / total_s:.1f}")
    print(f"oracle_passed: {oracle.passed}")
    return 0 if oracle.passed else 1


def cmd_anonymize(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    out_path = Path(args.output)
    declared = ClockSource(args.clock) if args.clock else None
    events, _clock, warnings, fmt = load_auto(input_path, declared_clock=declared)
    masked, summary = anonymize_events(
        events,
        secret_key=args.key,
        volume_scale=Decimal(str(args.volume_scale)),
        mask_books=not args.keep_books,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_events_csv(out_path, masked)
    print(f"detected_format: {fmt}")
    print(f"events_anonymized: {summary.events_processed}")
    print(f"unique_lps_masked: {summary.unique_lps_masked}")
    print(f"unique_orders_masked: {summary.unique_orders_masked}")
    print(f"volume_scale: {summary.volume_scale}")
    print(f"key_fingerprint_sha256: {summary.key_fingerprint_sha256}")
    if args.map_out:
        Path(args.map_out).write_text(
            json.dumps(summary.lp_mapping_local_only, indent=2), encoding="utf-8"
        )
        print(f"local_only_lp_map_written: {args.map_out}")
    if warnings:
        print(f"ingest_warnings: {len(warnings)} (first={warnings[0]})", file=sys.stderr)
    return 0


def cmd_preflight(args: argparse.Namespace) -> int:
    """Zero-write readiness & ICP preflight check on a raw or anonymized log."""
    input_path = Path(args.input)
    declared = ClockSource(args.clock) if args.clock else None
    events, clock, warnings, fmt = load_auto(
        input_path, declared_clock=declared, calibrated=args.calibrated
    )
    quotes = load_quotes_csv(Path(args.quotes)) if args.quotes else []
    ceilings = _load_ceilings(Path(args.ceilings) if args.ceilings else None)
    tape = QuoteTape(quotes) if quotes else None
    findings = run_tca_audit(events, clock, quote_tape=tape, ceilings=ceilings)
    fee = Decimal(str(args.fee))
    scenarios = simulate_routing_reallocation(findings, diagnostic_fee_usd=fee)
    qual = qualify_icp(
        desk_id=args.desk_id or input_path.stem,
        findings=findings,
        scenarios=scenarios,
        diagnostic_fee_usd=fee,
    )
    anon_cmd = (
        f"python3 -m execaudit.cli anonymize --input {input_path} "
        f"--output anonymized_{input_path.stem}.csv --volume-scale 0.37 "
        f"--map-out KEEP_LOCAL_{input_path.stem}_lp_map.json"
    )
    payload = qual.to_dict()
    payload["detected_format"] = fmt
    payload["clock_source"] = clock.source.value
    payload["ingest_warnings_count"] = len(warnings)
    payload["recommended_anonymize_cmd"] = anon_cmd

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"desk_id: {qual.desk_id} | format: {fmt} | clock: {clock.source.value}")
        print(f"icp_tier: {qual.icp_tier.value} ({qual.total_score}/100) | archetype: {qual.archetype.value}")
        print(f"parallel_readiness: {qual.parallel_readiness.value} | sku: {qual.recommended_sku.value}")
        print(f"close_sla: {qual.est_time_to_contract_hours}h ({qual.cycle_compression_vs_legacy}x vs 28d legacy)")
        print(f"est_annual_savings_haircut_usd: ${qual.est_annual_savings_haircut_usd} ({qual.value_to_fee_multiple_annual}x fee)")
        if qual.blockers:
            print(f"blockers: {', '.join(qual.blockers)}")
        else:
            print("blockers: none (ready for standard 48h parallel SOW)")
        print(f"next_local_anonymize_cmd: {anon_cmd}")
    return 0


def cmd_qualify(args: argparse.Namespace) -> int:
    """Inspect ICP qualification, buyer-persona hooks, and Champion Brief from a bundle or input."""
    target = Path(args.target)
    fee = Decimal(str(args.fee))

    if target.is_dir() and (target / "events.csv").is_file():
        findings_doc = json.loads((target / "findings.json").read_text(encoding="utf-8"))
        clk_raw = findings_doc["findings"]["clock"]
        clock = ClockSpec(
            source=ClockSource(clk_raw["source"]),
            calibrated=bool(clk_raw["calibrated"]),
        )
        events, _, _ = load_events_csv(target / "events.csv", declared_clock=clock.source, calibrated=clock.calibrated)
        quotes = load_quotes_csv(target / "quotes.csv") if (target / "quotes.csv").is_file() else []
        findings = run_tca_audit(events, clock, QuoteTape(quotes) if quotes else None, default_apex_quant_ceilings())
        scenarios = simulate_routing_reallocation(findings, diagnostic_fee_usd=fee)
        qual = qualify_icp(desk_id=findings_doc.get("run_id", target.name), findings=findings, scenarios=scenarios, diagnostic_fee_usd=fee)
    else:
        declared = ClockSource(args.clock) if args.clock else None
        events, clock, _warns, _fmt = load_auto(target, declared_clock=declared)
        quotes = load_quotes_csv(Path(args.quotes)) if args.quotes else []
        findings = run_tca_audit(events, clock, QuoteTape(quotes) if quotes else None, default_apex_quant_ceilings())
        scenarios = simulate_routing_reallocation(findings, diagnostic_fee_usd=fee)
        qual = qualify_icp(desk_id=target.stem, findings=findings, scenarios=scenarios, diagnostic_fee_usd=fee)

    if args.champion_brief_out:
        Path(args.champion_brief_out).write_text(qual.champion_brief_md + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(qual.to_dict(), indent=2))
    else:
        print(qual.champion_brief_md)
        print("\n## Buying-Committee Hooks")
        for h in qual.persona_hooks:
            print(f"- [{h.persona}] {h.headline} | Proof: {h.proof_anchor}")
    return 0


def cmd_gtm_sim(args: argparse.Namespace) -> int:
    """Simulate parallel contract velocity, compounding NRR growth, and optional SAM reconciliation."""
    vel = model_parallel_contract_velocity(
        target_contracts=args.contracts,
        parallel_workers=args.workers,
    )
    comp = project_compounding_growth(
        months=args.months,
        parallel_workers=args.workers,
        base_sprints_per_month=Decimal(str(args.sprints_per_month)),
        partner_multiplier=Decimal(str(args.partner_mult)),
        sprint_to_retainer_rate=Decimal(str(args.retainer_conv)),
        monthly_desk_expansion=Decimal(str(args.expansion)),
    )
    sam_check = None
    if args.top_down_tam and args.target_desks and args.blended_arpu:
        sam_check = reconcile_market_sizing(
            top_down_tam_usd=Decimal(str(args.top_down_tam)),
            serviceable_fraction=Decimal(str(args.serviceable_frac)),
            target_desk_count=args.target_desks,
            blended_annual_arpu_usd=Decimal(str(args.blended_arpu)),
        )

    out: dict = {
        "claim_kind": "model_estimate",
        "disclaimer": "Modeled capacity & growth arithmetic: NOT observed customer revenue.",
        "parallel_velocity": vel.to_dict(),
        "compounding_growth": comp.to_dict(),
    }
    if sam_check is not None:
        out["market_sizing_check"] = sam_check.to_dict()

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print("[model_estimate] Parallel-Contract Velocity & Compounding Growth")
        print(
            f"Time to {vel.target_contracts} contracts: {vel.serial_days_to_target}d serial -> "
            f"{vel.parallel_days_to_target}d parallel ({vel.velocity_multiplier}x faster, {vel.days_saved}d saved)"
        )
        print(
            f"{comp.months}-Month Model: ending ARR=${comp.ending_arr_usd} | ending MRR=${comp.ending_mrr_usd} | "
            f"NRR={comp.nrr_annual_pct}% | CMGR={comp.cmgr_pct}% | peer moat month={comp.peer_moat_unlocked_month}"
        )
        if sam_check is not None:
            print(
                f"SAM Triangulation: Top-Down=${sam_check.top_down_sam_usd} vs Bottoms-Up=${sam_check.bottoms_up_sam_usd} "
                f"| divergence={sam_check.divergence_ratio * 100:.1f}% | <=30% pass={sam_check.passes_30pct_threshold}"
            )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    if args.discover_dir and args.manifest:
        raise ValueError("Specify either --manifest or --discover-dir, not both.")
    if not args.discover_dir and not args.manifest:
        raise ValueError("Either --manifest or --discover-dir is required.")

    if args.discover_dir:
        specs = discover_tenant_specs(
            input_dir=Path(args.discover_dir),
            quotes_dir=Path(args.quotes_dir) if args.quotes_dir else None,
            ceilings_path=Path(args.ceilings) if args.ceilings else None,
        )
        if not specs:
            raise ValueError(f"No .fix/.log/.csv fill files discovered in {args.discover_dir}")
    else:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        base_dir = Path(args.manifest).resolve().parent
        specs = []
        for item in manifest:
            inp = Path(item["input"])
            if not inp.is_absolute():
                inp = base_dir / inp
            qp = Path(item["quotes"]) if item.get("quotes") else None
            if qp is not None and not qp.is_absolute():
                qp = base_dir / qp
            cp = Path(item["ceilings"]) if item.get("ceilings") else None
            if cp is not None and not cp.is_absolute():
                cp = base_dir / cp
            specs.append(
                TenantSpec(
                    tenant_id=str(item["tenant_id"]),
                    input_path=inp,
                    quotes_path=qp,
                    ceilings_path=cp,
                    clock_source=ClockSource(item["clock"]) if item.get("clock") else None,
                    calibrated=bool(item.get("calibrated", False)),
                    workload_kind=str(item.get("workload_kind", "synthetic")),
                )
            )

    out_dir = Path(args.output)
    outcomes, wall_ms = run_parallel_portfolio(
        specs=specs,
        output_dir=out_dir,
        max_workers=args.workers,
    )
    ok_n = sum(1 for o in outcomes if o.ok)
    print(f"tenants_passed_integrity: {ok_n}/{len(outcomes)} | wall_time_ms: {wall_ms:.1f}")
    print(f"command_center: {out_dir / 'PORTFOLIO_COMMAND_CENTER.html'}")
    for o in outcomes:
        print(
            f"  - {o.tenant_id} [{o.input_format}]: integrity={o.integrity_verdict} "
            f"release={o.release_verdict} icp={o.icp_tier}({o.icp_score}) "
            f"ready={o.parallel_readiness} leakage=${o.monthly_leakage_usd}"
            + (f" error={o.error}" if o.error else "")
        )
    return 0 if ok_n == len(outcomes) else 1


def cmd_sow(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    declared = ClockSource(args.clock) if args.clock else None
    raw_sha = sha256_bytes(input_path.read_bytes())
    events, clock, _warnings, _fmt = load_auto(input_path, declared_clock=declared)
    quotes = load_quotes_csv(Path(args.quotes)) if args.quotes else []
    ceilings = _load_ceilings(Path(args.ceilings) if args.ceilings else None)
    tape = QuoteTape(quotes) if quotes else None
    findings = run_tca_audit(events, clock, quote_tape=tape, ceilings=ceilings)
    scenarios = simulate_routing_reallocation(findings)
    fee = Decimal(str(args.fee)) if args.fee else Decimal("7500")
    qual = qualify_icp(desk_id=args.desk_id or input_path.stem, findings=findings, scenarios=scenarios, diagnostic_fee_usd=fee)
    sow_md = render_diagnostic_sow_markdown(
        qualification=qual,
        client_legal_name=args.client_name,
        client_contact=args.client_contact,
        input_sha256=raw_sha,
        fee_override_usd=fee,
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(sow_md, encoding="utf-8")
    print(f"sow_written: {out_path}")
    print(f"desk_id: {qual.desk_id} | readiness: {qual.parallel_readiness.value} | score: {qual.total_score}/100")
    print(f"input_sha256: {raw_sha}")
    return 0


def cmd_peer_pool(args: argparse.Namespace) -> int:
    pool_dir = Path(args.digests_dir)
    digests = []
    for p in sorted(pool_dir.glob("*.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            digests.append((p.name, {"digest_type": f"invalid_json:{exc}"}))
            continue
        digests.append((p.name, doc))

    target = json.loads(Path(args.target).read_text(encoding="utf-8")) if args.target else None
    report = aggregate_peer_digests(
        digests=digests,
        expected_classification=args.classification,
        min_cohort_size=args.min_cohort,
        target_digest=target,
    )
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "peer_cohort_report.json").write_text(
        json.dumps(report.to_dict(), indent=2), encoding="utf-8"
    )
    (out_dir / "PEER_BENCHMARK.md").write_text(
        render_peer_cohort_markdown(report), encoding="utf-8"
    )
    print(f"status: {report.status} | accepted: {report.accepted_count} | rejected: {len(report.rejected)}")
    print(f"report_dir: {out_dir}")
    return 0 if report.status == "PUBLISHED" else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="execaudit",
        description="Read-only FIX drop-copy & broker fill execution-quality auditor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run synthetic PoP/LP leakage demo and seal bundle")
    p_demo.add_argument("--output", required=True, help="New output directory")
    p_demo.add_argument("--seed", type=int, default=42)
    p_demo.add_argument("--orders-per-pair", type=int, default=200)
    p_demo.add_argument("--days", type=int, default=30)
    p_demo.add_argument("--ceilings", default=None, help="Optional JSON ceilings spec")
    p_demo.set_defaults(func=cmd_demo)

    p_audit = sub.add_parser("audit", help="Audit a FIX drop-copy or CSV fill log")
    p_audit.add_argument("--input", required=True, help="Path to FIX or CSV event log")
    p_audit.add_argument("--quotes", default=None, help="Optional reference quotes CSV")
    p_audit.add_argument("--ceilings", default=None, help="Optional JSON ceilings spec")
    p_audit.add_argument("--output", required=True, help="New output directory")
    p_audit.add_argument("--format", choices=["auto", "fix", "csv"], default="auto")
    p_audit.add_argument("--clock", choices=[c.value for c in ClockSource], default=None)
    p_audit.add_argument("--calibrated", action="store_true")
    p_audit.add_argument("--run-id", default=None)
    p_audit.add_argument("--public", action="store_true")
    p_audit.set_defaults(func=cmd_audit)

    p_verify = sub.add_parser("verify", help="Verify an existing evidence bundle")
    p_verify.add_argument("bundle", help="Path to bundle directory")
    p_verify.set_defaults(func=cmd_verify)

    p_fault = sub.add_parser("fault-check", help="Run negative fault controls")
    p_fault.set_defaults(func=cmd_fault_check)

    p_bench = sub.add_parser("benchmark", help="Measure replay and oracle throughput")
    p_bench.add_argument("--seed", type=int, default=42)
    p_bench.add_argument("--orders-per-pair", type=int, default=1000)
    p_bench.set_defaults(func=cmd_benchmark)

    p_anon = sub.add_parser("anonymize", help="Local-first HMAC anonymizer for zero-PII sharing")
    p_anon.add_argument("--input", required=True, help="Raw FIX, MT5, cTrader, or CSV export")
    p_anon.add_argument("--output", required=True, help="Output anonymized CSV path")
    p_anon.add_argument("--key", default=None, help="Optional HMAC passphrase (random if omitted)")
    p_anon.add_argument("--volume-scale", default="1", help="Optional positive scaling factor")
    p_anon.add_argument("--map-out", default=None, help="Optional local-only LP alias map JSON")
    p_anon.add_argument("--clock", choices=[c.value for c in ClockSource], default=None)
    p_anon.add_argument("--keep-books", action="store_true")
    p_anon.set_defaults(func=cmd_anonymize)

    p_pre = sub.add_parser("preflight", help="Zero-write ICP readiness check and anonymize helper")
    p_pre.add_argument("--input", required=True, help="Path to raw FIX, MT5, cTrader, or CSV file")
    p_pre.add_argument("--quotes", default=None, help="Optional reference quotes CSV")
    p_pre.add_argument("--ceilings", default=None, help="Optional JSON ceilings spec")
    p_pre.add_argument("--clock", choices=[c.value for c in ClockSource], default=None)
    p_pre.add_argument("--calibrated", action="store_true")
    p_pre.add_argument("--desk-id", default=None)
    p_pre.add_argument("--fee", default="7500", help="Diagnostic fee anchor in USD")
    p_pre.add_argument("--json", action="store_true")
    p_pre.set_defaults(func=cmd_preflight)

    p_qual = sub.add_parser("qualify", help="Print ICP score, persona hooks, and Champion Brief")
    p_qual.add_argument("target", help="Bundle directory or raw FIX/CSV fill file")
    p_qual.add_argument("--quotes", default=None, help="Optional reference quotes CSV (if raw file)")
    p_qual.add_argument("--clock", choices=[c.value for c in ClockSource], default=None)
    p_qual.add_argument("--fee", default="7500", help="Diagnostic fee anchor in USD")
    p_qual.add_argument("--champion-brief-out", default=None, help="Optional Markdown file path")
    p_qual.add_argument("--json", action="store_true")
    p_qual.set_defaults(func=cmd_qualify)

    p_gtm = sub.add_parser("gtm-sim", help="Simulate parallel contract velocity and compounding NRR growth")
    p_gtm.add_argument("--contracts", type=int, default=12)
    p_gtm.add_argument("--workers", type=int, default=4)
    p_gtm.add_argument("--months", type=int, default=24)
    p_gtm.add_argument("--sprints-per-month", default="2.5")
    p_gtm.add_argument("--partner-mult", default="1.25")
    p_gtm.add_argument("--retainer-conv", default="0.40")
    p_gtm.add_argument("--expansion", default="0.035")
    p_gtm.add_argument("--top-down-tam", default=None)
    p_gtm.add_argument("--serviceable-frac", default="0.35")
    p_gtm.add_argument("--target-desks", type=int, default=None)
    p_gtm.add_argument("--blended-arpu", default=None)
    p_gtm.add_argument("--json", action="store_true")
    p_gtm.set_defaults(func=cmd_gtm_sim)

    p_batch = sub.add_parser("batch", help="Run N isolated client diagnostics in parallel")
    p_batch.add_argument("--manifest", default=None, help="JSON list of tenant specs")
    p_batch.add_argument("--discover-dir", default=None, help="Directory of FIX/CSV logs to auto-discover")
    p_batch.add_argument("--quotes-dir", default=None, help="Optional quotes directory for --discover-dir")
    p_batch.add_argument("--ceilings", default=None, help="Optional shared ceilings JSON for --discover-dir")
    p_batch.add_argument("--output", required=True, help="New portfolio output directory")
    p_batch.add_argument("--workers", type=int, default=4)
    p_batch.set_defaults(func=cmd_batch)

    p_sow = sub.add_parser("sow", help="Generate a standardized 14-day read-only diagnostic SOW draft")
    p_sow.add_argument("--input", required=True, help="Anonymized FIX or CSV event log")
    p_sow.add_argument("--client-name", required=True, help="Client legal entity name")
    p_sow.add_argument("--client-contact", default="[Authorized Signatory]")
    p_sow.add_argument("--quotes", default=None)
    p_sow.add_argument("--ceilings", default=None)
    p_sow.add_argument("--clock", choices=[c.value for c in ClockSource], default=None)
    p_sow.add_argument("--desk-id", default=None)
    p_sow.add_argument("--fee", default=None, help="Override diagnostic fee USD (default 7500)")
    p_sow.add_argument("--output", required=True, help="Output SOW Markdown path")
    p_sow.set_defaults(func=cmd_sow)

    p_pool = sub.add_parser("peer-pool", help="Aggregate opted-in zero-PII peer digests with k-anonymity")
    p_pool.add_argument("--digests-dir", required=True, help="Directory of peer_digest*.json files")
    p_pool.add_argument("--target", default=None, help="Optional single desk digest JSON to rank")
    p_pool.add_argument("--classification", default="open", help="Required data_classification match")
    p_pool.add_argument("--min-cohort", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_pool.add_argument("--output", required=True, help="Output directory for cohort report")
    p_pool.set_defaults(func=cmd_peer_pool)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
