"""K-anonymous aggregator for opted-in zero-PII peer_digest.json artifacts.

Enforces four strict invariants before pooling or publishing cohort percentiles:
1. Explicit opt-in: rejects any digest where opt_in is not True.
2. Zero-PII attestation: rejects digests missing pii_present=False,
   lp_names_present=False, or absolute_usd_present=False.
3. Tamper integrity: recomputes digest_sha256 over the canonical digest body.
4. Separation + k-anonymity: refuses to mix synthetic with real cohorts, and
   refuses to emit cohort percentiles when fewer than min_cohort_size unique
   digests qualify (preventing de-identification of small cohorts).

Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_MIN_COHORT_SIZE = 5


@dataclass(frozen=True)
class RejectedDigest:
    source: str
    reason: str

    def to_dict(self) -> Dict[str, str]:
        return {"source": self.source, "reason": self.reason}


@dataclass(frozen=True)
class MetricDistribution:
    metric: str
    sample_count: int
    p25: float
    p50: float
    p75: float
    p90: float
    target_value: Optional[float] = None
    target_percentile_rank: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric,
            "sample_count": self.sample_count,
            "p25": self.p25,
            "p50": self.p50,
            "p75": self.p75,
            "p90": self.p90,
            "target_value": self.target_value,
            "target_percentile_rank": self.target_percentile_rank,
        }


@dataclass(frozen=True)
class PeerCohortReport:
    status: str  # "PUBLISHED" or "INSUFFICIENT_COHORT"
    data_classification: str
    min_cohort_size: int
    accepted_count: int
    rejected: Tuple[RejectedDigest, ...]
    distributions: Tuple[MetricDistribution, ...]
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "0.1.0",
            "report_type": "apex.execaudit.peer_cohort_report",
            "status": self.status,
            "data_classification": self.data_classification,
            "min_cohort_size": self.min_cohort_size,
            "accepted_count": self.accepted_count,
            "rejected_count": len(self.rejected),
            "rejected": [r.to_dict() for r in self.rejected],
            "distributions": [d.to_dict() for d in self.distributions],
            "reason": self.reason,
        }


def verify_peer_digest(doc: Dict[str, Any]) -> Tuple[bool, str]:
    """Validate opt-in flag, zero-PII flags, and canonical SHA-256 fingerprint."""
    if doc.get("digest_type") != "apex.execaudit.redacted_peer_digest":
        return False, "unexpected_digest_type"
    if doc.get("opt_in") is not True:
        return False, "digest_not_opted_in"
    if doc.get("pii_present") is not False:
        return False, "pii_flag_not_false"
    if doc.get("lp_names_present") is not False:
        return False, "lp_names_flag_not_false"
    if doc.get("absolute_usd_present") is not False:
        return False, "absolute_usd_flag_not_false"

    recorded_sha = doc.get("digest_sha256")
    if not isinstance(recorded_sha, str) or len(recorded_sha) != 64:
        return False, "missing_or_invalid_digest_sha256"

    body = {k: v for k, v in doc.items() if k != "digest_sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    actual_sha = hashlib.sha256(canonical).hexdigest()
    if actual_sha != recorded_sha:
        return False, "digest_sha256_mismatch"
    return True, "ok"


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        raise ValueError("empty sample")
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 4)
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 4)


def _rank_lower_is_better(sorted_vals: List[float], target: float) -> float:
    """Fraction of peers whose cost/reject value is <= target (0=best, 100=worst)."""
    if not sorted_vals:
        return 0.0
    le_count = sum(1 for v in sorted_vals if v <= target)
    return round((le_count / len(sorted_vals)) * 100.0, 1)


def aggregate_peer_digests(
    digests: List[Tuple[str, Dict[str, Any]]],
    expected_classification: str = "open",
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE,
    target_digest: Optional[Dict[str, Any]] = None,
) -> PeerCohortReport:
    """Aggregate opted-in, verified, classification-matched digests with k-anonymity."""
    if min_cohort_size < 1:
        raise ValueError("min_cohort_size must be >= 1")

    accepted: List[Dict[str, Any]] = []
    seen_shas = set()
    rejected: List[RejectedDigest] = []

    for src, doc in digests:
        ok, reason = verify_peer_digest(doc)
        if not ok:
            rejected.append(RejectedDigest(src, reason))
            continue
        cls = str(doc.get("data_classification", ""))
        if cls != expected_classification:
            rejected.append(
                RejectedDigest(src, f"classification_mismatch:{cls}!={expected_classification}")
            )
            continue
        sha = doc["digest_sha256"]
        if sha in seen_shas:
            rejected.append(RejectedDigest(src, "duplicate_digest_sha256"))
            continue
        seen_shas.add(sha)
        accepted.append(doc)

    if len(accepted) < min_cohort_size:
        return PeerCohortReport(
            status="INSUFFICIENT_COHORT",
            data_classification=expected_classification,
            min_cohort_size=min_cohort_size,
            accepted_count=len(accepted),
            rejected=tuple(rejected),
            distributions=(),
            reason=(
                f"accepted_{len(accepted)}_below_k_anonymity_floor_{min_cohort_size}"
            ),
        )

    metric_keys = (
        "best_lp_all_in_bps_rt",
        "median_lp_all_in_bps_rt",
        "worst_lp_all_in_bps_rt",
        "lp_cost_dispersion_bps_rt",
        "max_lp_reject_rate",
    )
    dists: List[MetricDistribution] = []
    for mk in metric_keys:
        vals = sorted(float(d[mk]) for d in accepted if d.get(mk) is not None)
        if len(vals) < min_cohort_size:
            continue
        t_val: Optional[float] = None
        t_rank: Optional[float] = None
        if target_digest is not None and target_digest.get(mk) is not None:
            t_val = round(float(target_digest[mk]), 4)
            t_rank = _rank_lower_is_better(vals, t_val)
        dists.append(
            MetricDistribution(
                metric=mk,
                sample_count=len(vals),
                p25=_percentile(vals, 25),
                p50=_percentile(vals, 50),
                p75=_percentile(vals, 75),
                p90=_percentile(vals, 90),
                target_value=t_val,
                target_percentile_rank=t_rank,
            )
        )

    return PeerCohortReport(
        status="PUBLISHED",
        data_classification=expected_classification,
        min_cohort_size=min_cohort_size,
        accepted_count=len(accepted),
        rejected=tuple(rejected),
        distributions=tuple(dists),
        reason="ok",
    )


def render_peer_cohort_markdown(report: PeerCohortReport) -> str:
    """Render a clean GFM Markdown peer benchmark report."""
    lines = [
        "# Apex_ExecAudit Opt-In Peer Benchmark Cohort",
        "",
        f"> **Status:** `{report.status}` | **Classification:** `{report.data_classification}`  ",
        f"> **Accepted digests:** {report.accepted_count} (k-anonymity floor: {report.min_cohort_size}) | **Rejected:** {len(report.rejected)}",
        "",
    ]
    if report.status != "PUBLISHED":
        lines.extend([
            f"Cohort percentiles withheld: `{report.reason}`.",
            "",
        ])
    else:
        lines.extend([
            "Percentiles are lower-is-better execution ratios. Zero PII, zero LP names, zero USD totals.",
            "",
            "| Metric | N | P25 | P50 (Median) | P75 | P90 | Desk Value | Desk Rank (% <=) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for d in report.distributions:
            tv = str(d.target_value) if d.target_value is not None else "n/a"
            tr = f"{d.target_percentile_rank}%" if d.target_percentile_rank is not None else "n/a"
            lines.append(
                f"| `{d.metric}` | {d.sample_count} | {d.p25} | {d.p50} | {d.p75} | {d.p90} | {tv} | {tr} |"
            )
        lines.append("")

    if report.rejected:
        lines.extend([
            "## Rejected Digests",
            "",
            "| Source | Reason |",
            "| :--- | :--- |",
        ])
        for r in report.rejected:
            lines.append(f"| `{r.source}` | `{r.reason}` |")
        lines.append("")
    return "\n".join(lines)
