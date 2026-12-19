"""Zero-PII opt-in peer benchmark fingerprint schema.

Strips all order IDs, venue/LP names, timestamps, and absolute USD notionals,
retaining only dimensionless execution-quality ratios for voluntary peer pooling.
Never pre-populated with synthetic/fake peer cohorts.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

from execaudit.models import AuditFindings


def build_redacted_peer_digest(
    findings: AuditFindings,
    data_label: str = "synthetic",
    opt_in: bool = False,
) -> Dict[str, Any]:
    """Emit a strictly anonymized ratio-only digest safe for cross-desk comparison."""
    active_bps = sorted(
        float(lp.all_in_bps_per_rt)
        for lp in findings.lp_metrics
        if (lp.fills_count + lp.partial_fills_count) > 0
    )
    active_rr = sorted(
        float(lp.reject_rate)
        for lp in findings.lp_metrics
        if lp.orders_submitted > 0
    )

    best_bps = active_bps[0] if active_bps else None
    median_bps = active_bps[len(active_bps) // 2] if active_bps else None
    worst_bps = active_bps[-1] if active_bps else None
    dispersion_bps = round(worst_bps - best_bps, 4) if (best_bps is not None and worst_bps is not None) else None

    body: Dict[str, Any] = {
        "schema_version": "0.1.0",
        "digest_type": "apex.execaudit.redacted_peer_digest",
        "opt_in": opt_in,
        "data_classification": data_label,
        "pii_present": False,
        "absolute_usd_present": False,
        "lp_names_present": False,
        "clock_source": findings.clock.source.value,
        "clock_calibrated": findings.clock.calibrated,
        "observation_span_days_bucket": (
            "<7d" if findings.observation_span_days < 7 else ("7-29d" if findings.observation_span_days < 30 else "30d+")
        ),
        "active_lp_count": len(active_bps),
        "best_lp_all_in_bps_rt": best_bps,
        "median_lp_all_in_bps_rt": median_bps,
        "worst_lp_all_in_bps_rt": worst_bps,
        "lp_cost_dispersion_bps_rt": dispersion_bps,
        "max_lp_reject_rate": max(active_rr) if active_rr else None,
        "frozen_quote_blocks_present": findings.frozen_quote_blocks > 0,
        "ceiling_verdict_counts": {
            "CLEAR": sum(1 for c in findings.ceiling_evaluations if c.verdict.value == "CLEAR"),
            "MARGINAL": sum(1 for c in findings.ceiling_evaluations if c.verdict.value == "MARGINAL"),
            "UNMEASURED": sum(1 for c in findings.ceiling_evaluations if c.verdict.value == "UNMEASURED"),
            "KILLED": sum(1 for c in findings.ceiling_evaluations if c.verdict.value == "KILLED"),
        },
    }
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body["digest_sha256"] = hashlib.sha256(raw).hexdigest()
    return body
