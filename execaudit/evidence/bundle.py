"""Immutable evidence bundle writer and standalone verifier.

Never overwrites an existing output directory (mirrors Apex_QuantFabric).
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from execaudit.core.tca import PROFILE_ID, run_tca_audit
from execaudit.evidence.atlas_emitter import (
    detect_git_provenance,
    emit_atlas_run,
    validate_atlas_envelope,
)
from execaudit.evidence.ledger import AuditLedger, canonical_json, sha256_bytes, sha256_text, verify_ledger_chain
from execaudit.evidence.report import render_markdown_report
from execaudit.evidence.sales_packet import render_sales_packet_html
from execaudit.evidence.tearsheet import render_executive_tearsheet_html
from execaudit.ingest.broker_csv import write_events_csv, write_quotes_csv
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.ops.icp_qualifier import ICPQualification, qualify_icp
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import simulate_routing_reallocation
from execaudit.models import (
    AuditFindings,
    CeilingVerdict,
    ClockSpec,
    CostCeilingSpec,
    IntegrityVerdict,
    OrderEvent,
    QuoteTick,
    ReleaseVerdict,
)
from execaudit.oracle.fault_controls import run_fault_controls
from execaudit.oracle.independent_oracle import verify_findings_with_oracle


@dataclass(frozen=True)
class BundleOutcome:
    output_dir: Path
    integrity_verdict: IntegrityVerdict
    release_verdict: ReleaseVerdict
    findings: AuditFindings
    atlas_valid: bool
    atlas_errors: Tuple[str, ...]
    ledger_head: str
    icp_qualification: Optional[ICPQualification] = None


def write_evidence_bundle(
    output_dir: Path,
    run_id: str,
    events: List[OrderEvent],
    quotes: List[QuoteTick],
    clock: ClockSpec,
    ceilings: List[CostCeilingSpec],
    workload_kind: str = "synthetic",
    repo_root: Optional[Path] = None,
    raw_input_sha256: Optional[str] = None,
) -> BundleOutcome:
    """Execute TCA + oracle + fault controls and write a sealed evidence bundle."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    tape = QuoteTape(quotes) if quotes else None
    findings = run_tca_audit(events, clock, quote_tape=tape, ceilings=ceilings)
    elapsed_s = time.perf_counter() - t0

    oracle_res = verify_findings_with_oracle(events, findings, quotes=quotes)
    faults_ok, fault_results = run_fault_controls()

    # Persist normalized inputs so `execaudit verify` can independently re-check hashes
    events_path = output_dir / "events.csv"
    quotes_path = output_dir / "quotes.csv"
    write_events_csv(events_path, events)
    write_quotes_csv(quotes_path, quotes)

    events_sha = sha256_bytes(events_path.read_bytes())
    quotes_sha = sha256_bytes(quotes_path.read_bytes())
    input_sha = raw_input_sha256 or sha256_text(f"{events_sha}:{quotes_sha}")
    spec_sha = sha256_text(PROFILE_ID)
    config_sha = sha256_text(canonical_json([c.to_dict() for c in ceilings]))

    integrity_ok = oracle_res.passed and faults_ok
    integrity_verdict = IntegrityVerdict.PASS if integrity_ok else IntegrityVerdict.FAIL

    has_killed = any(ce.verdict is CeilingVerdict.KILLED for ce in findings.ceiling_evaluations)
    has_unmeasured = any(ce.verdict is CeilingVerdict.UNMEASURED for ce in findings.ceiling_evaluations)
    release_ok = integrity_ok and not has_killed and not has_unmeasured and len(findings.anomalies) == 0
    release_verdict = ReleaseVerdict.PASS if release_ok else ReleaseVerdict.REJECT

    ledger = AuditLedger()
    ledger.append("input_sealed", {"events_sha256": events_sha, "quotes_sha256": quotes_sha, "clock": clock.to_dict()})
    ledger.append("tca_computed", {"total_orders": findings.total_orders, "total_fills": findings.total_fills, "total_cost_usd": str(findings.total_realized_cost_usd)})
    ledger.append("oracle_checked", oracle_res.to_dict())
    ledger.append("fault_controls_checked", {"all_detected": faults_ok, "controls": [f.to_dict() for f in fault_results]})
    ledger.append("verdicts_issued", {"integrity": integrity_verdict.value, "release": release_verdict.value})

    ledger_path = output_dir / "ledger.json"
    ledger_path.write_text(json.dumps(ledger.to_list(), indent=2), encoding="utf-8")

    findings_payload: Dict[str, Any] = {
        "run_id": run_id,
        "integrity_verdict": integrity_verdict.value,
        "release_verdict": release_verdict.value,
        "data_label": workload_kind,
        "findings": findings.to_dict(),
        "oracle": oracle_res.to_dict(),
        "fault_controls": [f.to_dict() for f in fault_results],
        "ceilings": [c.to_dict() for c in ceilings],
        "ledger_head_sha256": ledger.head_hash,
    }
    findings_path = output_dir / "findings.json"
    findings_path.write_text(json.dumps(findings_payload, indent=2), encoding="utf-8")

    report_md = render_markdown_report(
        run_id=run_id,
        findings=findings,
        oracle_result=oracle_res,
        fault_results=fault_results,
        integrity_verdict=integrity_verdict,
        release_verdict=release_verdict,
        ledger_head=ledger.head_hash,
        data_label=workload_kind,
    )
    report_path = output_dir / "REPORT.md"
    report_path.write_text(report_md, encoding="utf-8")

    # Executive counterfactual savings estimates, HTML tear sheet, and zero-PII peer digest
    scenarios = simulate_routing_reallocation(findings)
    scenarios_path = output_dir / "savings_scenarios.json"
    scenarios_path.write_text(
        json.dumps([s.to_dict() for s in scenarios], indent=2), encoding="utf-8"
    )
    tearsheet_html = render_executive_tearsheet_html(
        run_id=run_id,
        findings=findings,
        scenarios=scenarios,
        integrity_verdict=integrity_verdict,
        release_verdict=release_verdict,
        ledger_head=ledger.head_hash,
        data_label=workload_kind,
    )
    tearsheet_path = output_dir / "TEARSHEET.html"
    tearsheet_path.write_text(tearsheet_html, encoding="utf-8")

    peer_digest = build_redacted_peer_digest(findings, data_label=workload_kind, opt_in=False)
    digest_path = output_dir / "peer_digest.json"
    digest_path.write_text(json.dumps(peer_digest, indent=2), encoding="utf-8")

    # Deterministic ICP qualification and forwardable parallel-close executive packet
    icp_qual = qualify_icp(desk_id=run_id, findings=findings, scenarios=scenarios)
    icp_path = output_dir / "icp_qualification.json"
    icp_path.write_text(json.dumps(icp_qual.to_dict(), indent=2), encoding="utf-8")
    sales_packet_html = render_sales_packet_html(
        qualification=icp_qual,
        ledger_head=ledger.head_hash,
        data_label=workload_kind,
    )
    sales_packet_path = output_dir / "SALES_PACKET.html"
    sales_packet_path.write_text(sales_packet_html, encoding="utf-8")

    # Detect real git provenance if inside a repo
    commit, dirty = detect_git_provenance(repo_root or Path(__file__).resolve().parents[2])
    visibility = "public" if workload_kind == "synthetic" else "withheld"
    artifacts = [
        {"id": "events_csv", "role": "normalized_events", "sha256": events_sha, "location": "events.csv", "visibility": visibility},
        {"id": "quotes_csv", "role": "reference_quotes", "sha256": quotes_sha, "location": "quotes.csv", "visibility": visibility},
        {"id": "findings_json", "role": "tca_findings", "sha256": sha256_bytes(findings_path.read_bytes()), "location": "findings.json", "visibility": "public"},
        {"id": "ledger_json", "role": "audit_ledger", "sha256": sha256_bytes(ledger_path.read_bytes()), "location": "ledger.json", "visibility": "public"},
        {"id": "report_md", "role": "markdown_report", "sha256": sha256_bytes(report_path.read_bytes()), "location": "REPORT.md", "visibility": "public"},
        {"id": "savings_json", "role": "routing_savings_estimates", "sha256": sha256_bytes(scenarios_path.read_bytes()), "location": "savings_scenarios.json", "visibility": "public"},
        {"id": "tearsheet_html", "role": "executive_tearsheet", "sha256": sha256_bytes(tearsheet_path.read_bytes()), "location": "TEARSHEET.html", "visibility": "public"},
        {"id": "peer_digest_json", "role": "redacted_peer_digest", "sha256": sha256_bytes(digest_path.read_bytes()), "location": "peer_digest.json", "visibility": "public"},
        {"id": "icp_qualification_json", "role": "icp_qualification", "sha256": sha256_bytes(icp_path.read_bytes()), "location": "icp_qualification.json", "visibility": "public"},
        {"id": "sales_packet_html", "role": "parallel_close_packet", "sha256": sha256_bytes(sales_packet_path.read_bytes()), "location": "SALES_PACKET.html", "visibility": "public"},
    ]
    atlas_doc = emit_atlas_run(
        findings=findings,
        run_id=run_id,
        input_sha256=input_sha,
        spec_sha256=spec_sha,
        config_sha256=config_sha,
        artifacts=artifacts,
        workload_kind=workload_kind,
        commit=commit,
        dirty=dirty,
        processing_elapsed_s=elapsed_s,
    )
    atlas_ok, atlas_errors = validate_atlas_envelope(atlas_doc)
    atlas_path = output_dir / "run.json"
    atlas_path.write_text(json.dumps(atlas_doc, indent=2), encoding="utf-8")

    return BundleOutcome(
        output_dir=output_dir,
        integrity_verdict=integrity_verdict,
        release_verdict=release_verdict,
        findings=findings,
        atlas_valid=atlas_ok,
        atlas_errors=tuple(atlas_errors),
        ledger_head=ledger.head_hash,
        icp_qualification=icp_qual,
    )


def verify_evidence_bundle(bundle_dir: Path) -> Tuple[bool, List[str]]:
    """Independently verify artifact hashes, ledger chain, Atlas schema, and oracle agreement."""
    from execaudit.ingest.broker_csv import load_events_csv, load_quotes_csv
    from execaudit.models import ClockSource

    errors: List[str] = []
    required_files = (
        "run.json",
        "findings.json",
        "ledger.json",
        "events.csv",
        "quotes.csv",
        "REPORT.md",
        "savings_scenarios.json",
        "TEARSHEET.html",
        "peer_digest.json",
        "icp_qualification.json",
        "SALES_PACKET.html",
    )
    for fname in required_files:
        if not (bundle_dir / fname).is_file():
            errors.append(f"missing_file:{fname}")
    if errors:
        return False, errors

    atlas_doc = json.loads((bundle_dir / "run.json").read_text(encoding="utf-8"))
    atlas_ok, atlas_errs = validate_atlas_envelope(atlas_doc)
    if not atlas_ok:
        errors.extend([f"atlas:{e}" for e in atlas_errs])

    # Verify every artifact hash on disk
    for art in atlas_doc.get("artifacts", []):
        loc = bundle_dir / art["location"]
        if not loc.is_file():
            errors.append(f"missing_artifact:{art['location']}")
            continue
        actual = sha256_bytes(loc.read_bytes())
        if actual != art["sha256"]:
            errors.append(f"artifact_hash_drift:{art['location']}")

    # Verify ledger hash chain
    ledger_entries = json.loads((bundle_dir / "ledger.json").read_text(encoding="utf-8"))
    chain_ok, chain_msg = verify_ledger_chain(ledger_entries)
    if not chain_ok:
        errors.append(f"ledger:{chain_msg}")

    # Re-run TCA + independent oracle from sealed CSVs and compare core totals
    findings_doc = json.loads((bundle_dir / "findings.json").read_text(encoding="utf-8"))
    clock_raw = findings_doc["findings"]["clock"]
    clock = ClockSpec(
        source=ClockSource(clock_raw["source"]),
        calibrated=bool(clock_raw["calibrated"]),
        timezone_note=clock_raw.get("timezone_note", "UTC"),
        uncertainty_note=clock_raw.get("uncertainty_note", "uncalibrated"),
    )
    events, _, _ = load_events_csv(bundle_dir / "events.csv", declared_clock=clock.source, calibrated=clock.calibrated)
    quotes = load_quotes_csv(bundle_dir / "quotes.csv")
    tape = QuoteTape(quotes) if quotes else None
    recomputed = run_tca_audit(events, clock, quote_tape=tape)
    oracle_res = verify_findings_with_oracle(events, recomputed, quotes=quotes)
    if not oracle_res.passed:
        errors.extend([f"oracle:{m}" for m in oracle_res.mismatches])

    recorded_cost = findings_doc["findings"]["total_realized_cost_usd"]
    if str(recomputed.total_realized_cost_usd) != str(recorded_cost):
        errors.append(f"cost_drift:{recomputed.total_realized_cost_usd}!={recorded_cost}")

    if ledger_entries and findings_doc.get("ledger_head_sha256") != ledger_entries[-1]["entry_hash"]:
        errors.append("ledger_head_mismatch")

    return len(errors) == 0, errors
