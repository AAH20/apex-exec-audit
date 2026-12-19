"""CLI entrypoint for Apex_ExecAudit.

Subcommands:
  demo         Generate synthetic FX/PoP drop-copy audit bundle and verify it.
  audit        Audit a real read-only FIX drop-copy or CSV fill log.
  verify       Independently verify artifact hashes, ledger chain, Atlas schema, and oracle.
  fault-check  Execute all 7 negative fault controls.
  benchmark    Measure offline ingest, TCA, and oracle throughput on synthetic data.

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
from execaudit.evidence.bundle import verify_evidence_bundle, write_evidence_bundle
from execaudit.evidence.ledger import sha256_bytes
from execaudit.ingest.adapters import load_auto
from execaudit.ingest.broker_csv import load_events_csv, load_quotes_csv, write_events_csv
from execaudit.ingest.fix_dropcopy import load_fix_file
from execaudit.models import ClockSource, ClockSpec, CostCeilingSpec
from execaudit.ops.anonymizer import anonymize_events
from execaudit.ops.portfolio_runner import TenantSpec, run_parallel_portfolio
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
    # Also write raw FIX drop-copy sample alongside bundle for inspection
    fix_path = output / "sample_dropcopy.fix"
    fix_path.write_text("\n".join(events_to_fix_lines(events)) + "\n", encoding="utf-8")

    ok, errs = verify_evidence_bundle(output)
    print(f"output_dir: {output}")
    print(f"integrity_verdict: {outcome.integrity_verdict.value}")
    print(f"release_verdict: {outcome.release_verdict.value}")
    print(f"atlas_v0_1_valid: {outcome.atlas_valid}")
    print(f"verify_ok: {ok}")
    print(f"total_realized_cost_usd: {outcome.findings.total_realized_cost_usd}")
    print(f"best_lp: {outcome.findings.best_lp} | worst_lp: {outcome.findings.worst_lp}")
    print(f"estimated_monthly_leakage_vs_best_lp_usd: {outcome.findings.estimated_monthly_leakage_vs_best_lp_usd}")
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

    from execaudit.core.tca import run_tca_audit
    from execaudit.ingest.quote_tape import QuoteTape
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


def cmd_batch(args: argparse.Namespace) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    base_dir = Path(args.manifest).resolve().parent
    specs: List[TenantSpec] = []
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
    outcomes, wall_ms = run_parallel_portfolio(
        specs=specs,
        output_dir=Path(args.output),
        max_workers=args.workers,
    )
    ok_n = sum(1 for o in outcomes if o.ok)
    print(f"tenants_passed_integrity: {ok_n}/{len(outcomes)} | wall_time_ms: {wall_ms:.1f}")
    for o in outcomes:
        print(
            f"  - {o.tenant_id} [{o.input_format}]: integrity={o.integrity_verdict} "
            f"release={o.release_verdict} leakage=${o.monthly_leakage_usd}"
            + (f" error={o.error}" if o.error else "")
        )
    return 0 if ok_n == len(outcomes) else 1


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

    p_batch = sub.add_parser("batch", help="Run N isolated client diagnostics in parallel")
    p_batch.add_argument("--manifest", required=True, help="JSON list of tenant specs")
    p_batch.add_argument("--output", required=True, help="New portfolio output directory")
    p_batch.add_argument("--workers", type=int, default=4)
    p_batch.set_defaults(func=cmd_batch)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
