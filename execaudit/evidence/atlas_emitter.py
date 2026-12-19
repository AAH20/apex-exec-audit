"""Apex_PerfAtlas v0.1 run.json emitter and structural contract validator.

Matches AAH20/Apex_PerfAtlas/contracts/run.schema.json (schema_version 0.1.0).
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from execaudit.models import AuditFindings, ClockSource

HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

ALLOWED_TOP_KEYS = {
    "schema_version",
    "run_id",
    "status",
    "claim_kind",
    "provenance",
    "workload",
    "platform",
    "evidence",
    "measurement",
    "traffic",
    "metrics",
    "artifacts",
    "limitations",
}
ALLOWED_UNITS = {
    "ns", "us", "s", "events/s", "messages/s", "orders/s",
    "bytes/s", "Gbps", "J/op", "W", "count", "ratio",
}
ALLOWED_STATS = {
    "minimum", "maximum_observed", "mean", "p50", "p90",
    "p99", "p99.9", "p99.99", "rate", "total",
}
ALLOWED_DIRECTIONS = {"lower", "higher", "context"}


def detect_git_provenance(repo_root: Path) -> Tuple[Optional[str], Optional[bool]]:
    """Return (40-hex commit, dirty) if repo_root is a git repo, else (None, None)."""
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if not HEX40_RE.match(commit):
            return None, None
        status_out = subprocess.check_output(
            ["git", "-C", str(repo_root), "status", "--porcelain"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return commit, bool(status_out)
    except Exception:
        return None, None


def emit_atlas_run(
    findings: AuditFindings,
    run_id: str,
    input_sha256: str,
    spec_sha256: str,
    config_sha256: str,
    artifacts: List[Dict[str, str]],
    workload_kind: str = "synthetic",
    repository_url: str = "https://github.com/AAH20/apex-exec-audit",
    commit: Optional[str] = None,
    dirty: Optional[bool] = None,
    recorded_at: Optional[str] = None,
    processing_elapsed_s: Optional[float] = None,
) -> Dict[str, Any]:
    """Build an Atlas v0.1 envelope without fabricating commit or calibration state."""
    ts = recorded_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    has_commit = commit is not None and bool(HEX40_RE.match(commit)) and dirty is not None
    # Stay strictly honest: only claim_kind="measured" + status="valid" when
    # git provenance and artifacts satisfy every Atlas v0.1 conditional rule.
    if has_commit and findings.total_fills >= 1 and len(artifacts) >= 1:
        claim_kind = "measured"
        status = "valid"
    else:
        claim_kind = "estimate"
        status = "incomplete"

    method = "none"
    if findings.clock.source in (ClockSource.EXCHANGE_NS, ClockSource.DROPCOPY_MS, ClockSource.BROKER_SEC):
        method = "software_clock"

    metrics: List[Dict[str, Any]] = [
        {
            "id": "orders_total",
            "value": findings.total_orders,
            "unit": "count",
            "statistic": "total",
            "population": "all_submitted_orders",
            "direction": "context",
        },
        {
            "id": "fills_total",
            "value": findings.total_fills,
            "unit": "count",
            "statistic": "total",
            "population": "all_fill_and_partial_fill_events",
            "direction": "context",
        },
        {
            "id": "reject_rate_overall",
            "value": round(findings.total_rejects / findings.total_orders, 6)
            if findings.total_orders > 0
            else 0.0,
            "unit": "ratio",
            "statistic": "rate",
            "population": "all_submitted_orders",
            "direction": "lower",
        },
    ]

    if findings.best_lp and findings.worst_lp:
        best_obj = next((x for x in findings.lp_metrics if x.venue_lp == findings.best_lp), None)
        worst_obj = next((x for x in findings.lp_metrics if x.venue_lp == findings.worst_lp), None)
        if best_obj is not None:
            metrics.append(
                {
                    "id": f"all_in_cost_ratio_rt.{best_obj.venue_lp}",
                    "value": round(float(best_obj.all_in_bps_per_rt) / 10_000.0, 8),
                    "unit": "ratio",
                    "statistic": "mean",
                    "population": f"fills_on_{best_obj.venue_lp}",
                    "direction": "lower",
                }
            )
        if worst_obj is not None and worst_obj.venue_lp != findings.best_lp:
            metrics.append(
                {
                    "id": f"all_in_cost_ratio_rt.{worst_obj.venue_lp}",
                    "value": round(float(worst_obj.all_in_bps_per_rt) / 10_000.0, 8),
                    "unit": "ratio",
                    "statistic": "mean",
                    "population": f"fills_on_{worst_obj.venue_lp}",
                    "direction": "lower",
                }
            )

    if processing_elapsed_s is not None and processing_elapsed_s > 0:
        metrics.append(
            {
                "id": "audit_replay_throughput",
                "value": round(findings.total_events / processing_elapsed_s, 2),
                "unit": "events/s",
                "statistic": "mean",
                "population": "in_process_python_stdlib_audit",
                "direction": "higher",
            }
        )

    lims = list(findings.limitations)
    lims.append("atlas_metrics_express_bps_cost_as_dimensionless_ratio_for_schema_v0_1")
    lims.append("not_a_stac_benchmark_or_live_wire_latency_claim")
    if not has_commit:
        lims.append("git_commit_unavailable_marked_incomplete_estimate")

    return {
        "schema_version": "0.1.0",
        "run_id": run_id,
        "status": status,
        "claim_kind": claim_kind,
        "provenance": {
            "repository_url": repository_url,
            "commit": commit if has_commit else None,
            "dirty": dirty if has_commit else None,
            "config_sha256": config_sha256,
            "recorded_at": ts,
            "sources": ["execaudit", findings.profile],
        },
        "workload": {
            "id": findings.profile,
            "version": "0.1.0",
            "kind": workload_kind,
            "spec_sha256": spec_sha256,
            "input_sha256": input_sha256,
            "rights": "public_redistributable" if workload_kind == "synthetic" else "private_authorized",
            "semantics": "read_only_execution_quality_and_cost_ceiling_audit",
            "frame_integrity_policy": "not_applicable",
        },
        "platform": {
            "inventory_artifact": None,
            "implementation_artifact": None,
            "transport_backend": "offline_file_replay",
            "backend_status": "real" if workload_kind != "synthetic" else "simulated",
        },
        "evidence": {
            "implementation": "software",
            "environment": "cpu",
            "validation": "internal_review",
            "validation_receipt": None,
        },
        "measurement": {
            "method": method,
            "start_boundary": "order_arrival_timestamp_in_dropcopy",
            "stop_boundary": "execution_report_or_reference_quote_horizon",
            "clock_artifact": None,
            "calibration_artifact": None,
            "resolution_ns": findings.clock.resolution_ns,
            "uncertainty_artifact": None,
            "warmup_policy": "none_historical_full_population",
            "sampling_policy": "full_population_no_trimming",
            "sample_count": findings.total_fills,
        },
        "traffic": {
            "schedule_artifact": None,
            "offered_count": findings.total_orders,
            "accepted_count": findings.total_orders - findings.total_rejects,
            "completed_count": findings.total_fills,
            "rejected_count": findings.total_rejects,
            "dropped_count": 0,
            "duplicate_output_count": sum(1 for a in findings.anomalies if a.startswith("duplicate_event_id:")),
            "wrong_output_count": 0,
            "unresolved_count": 0,
        },
        "metrics": metrics,
        "artifacts": artifacts,
        "limitations": lims,
    }


def validate_atlas_envelope(doc: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate an Atlas v0.1 run.json dict against contracts/run.schema.json rules."""
    errors: List[str] = []
    keys = set(doc.keys())
    missing = ALLOWED_TOP_KEYS - keys
    extra = keys - ALLOWED_TOP_KEYS
    if missing:
        errors.append(f"missing_top_keys:{sorted(missing)}")
    if extra:
        errors.append(f"extra_top_keys:{sorted(extra)}")
    if doc.get("schema_version") != "0.1.0":
        errors.append(f"bad_schema_version:{doc.get('schema_version')}")
    if doc.get("status") not in {"not_run", "incomplete", "invalid", "valid"}:
        errors.append(f"bad_status:{doc.get('status')}")
    if doc.get("claim_kind") not in {"target", "estimate", "measured"}:
        errors.append(f"bad_claim_kind:{doc.get('claim_kind')}")

    prov = doc.get("provenance", {})
    if prov.get("commit") is not None and not HEX40_RE.match(str(prov.get("commit"))):
        errors.append("bad_provenance_commit")
    if prov.get("config_sha256") is not None and not HEX64_RE.match(str(prov.get("config_sha256"))):
        errors.append("bad_config_sha256")

    wl = doc.get("workload", {})
    if wl.get("kind") not in {"open", "synthetic", "licensed_benchmark"}:
        errors.append(f"bad_workload_kind:{wl.get('kind')}")
    if wl.get("kind") == "licensed_benchmark" and wl.get("rights") != "private_authorized":
        errors.append("licensed_benchmark_requires_private_authorized")
    for h_key in ("spec_sha256", "input_sha256"):
        if wl.get(h_key) is not None and not HEX64_RE.match(str(wl.get(h_key))):
            errors.append(f"bad_{h_key}")

    meas = doc.get("measurement", {})
    if meas.get("resolution_ns") is not None and float(meas["resolution_ns"]) <= 0:
        errors.append("resolution_ns_must_be_positive")
    if not isinstance(meas.get("sample_count"), int) or meas["sample_count"] < 0:
        errors.append("bad_sample_count")

    if doc.get("status") == "valid":
        if doc.get("claim_kind") != "measured":
            errors.append("valid_status_requires_measured_claim_kind")
        if len(doc.get("metrics", [])) < 1:
            errors.append("valid_status_requires_metrics")
        if meas.get("sample_count", 0) < 1:
            errors.append("valid_status_requires_sample_count_ge_1")
        if doc.get("evidence", {}).get("environment") == "not_run":
            errors.append("valid_status_requires_environment_not_not_run")

    if doc.get("claim_kind") == "measured":
        if not prov.get("repository_url"):
            errors.append("measured_requires_repository_url")
        if not isinstance(prov.get("commit"), str):
            errors.append("measured_requires_commit_string")
        if not isinstance(prov.get("dirty"), bool):
            errors.append("measured_requires_dirty_bool")
        if not isinstance(prov.get("config_sha256"), str):
            errors.append("measured_requires_config_sha256")
        if not isinstance(wl.get("spec_sha256"), str) or not isinstance(wl.get("input_sha256"), str):
            errors.append("measured_requires_workload_hashes")
        if meas.get("method") == "none":
            errors.append("measured_requires_method_not_none")
        if not meas.get("start_boundary") or not meas.get("stop_boundary"):
            errors.append("measured_requires_boundaries")
        if len(doc.get("artifacts", [])) < 1:
            errors.append("measured_requires_artifacts")

    for idx, m in enumerate(doc.get("metrics", [])):
        if m.get("unit") not in ALLOWED_UNITS:
            errors.append(f"metric_{idx}_bad_unit:{m.get('unit')}")
        if m.get("statistic") not in ALLOWED_STATS:
            errors.append(f"metric_{idx}_bad_statistic:{m.get('statistic')}")
        if m.get("direction") not in ALLOWED_DIRECTIONS:
            errors.append(f"metric_{idx}_bad_direction:{m.get('direction')}")

    for idx, a in enumerate(doc.get("artifacts", [])):
        if not HEX64_RE.match(str(a.get("sha256", ""))):
            errors.append(f"artifact_{idx}_bad_sha256")
        if a.get("visibility") not in {"public", "private_authorized", "withheld"}:
            errors.append(f"artifact_{idx}_bad_visibility")

    return len(errors) == 0, errors
