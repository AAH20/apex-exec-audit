"""Fail-closed, k-anonymous zero-PII peer benchmark pool and percentile ranker.

Turns opt-in `peer_digest.json` artifacts emitted by `Apex_ExecAudit` into a
defensible data moat:
- Recomputes and verifies `digest_sha256` on every incoming digest.
- Rejects any digest where `opt_in` is not strictly True.
- Rejects any digest flagging PII, LP names, or absolute USD presence.
- Excludes synthetic fixtures by default unless `include_synthetic=True`.
- Enforces k-anonymity (`min_cohort_size >= 5`) before publishing percentiles.

Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Sequence, Tuple

Q4 = Decimal("0.0001")
Q2 = Decimal("0.01")
Q1 = Decimal("0.1")

DIGEST_TYPE = "apex.execaudit.redacted_peer_digest"
METRIC_FIELDS: Tuple[str, ...] = (
    "best_lp_all_in_bps_rt",
    "median_lp_all_in_bps_rt",
    "worst_lp_all_in_bps_rt",
    "lp_cost_dispersion_bps_rt",
    "max_lp_reject_rate",
)


@dataclass(frozen=True)
class MetricPercentiles:
    metric: str
    sample_count: int
    p25: Decimal
    p50: Decimal
    p75: Decimal
    p90: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "metric": self.metric,
            "sample_count": self.sample_count,
            "p25": format(self.p25, "f"),
            "p50": format(self.p50, "f"),
            "p75": format(self.p75, "f"),
            "p90": format(self.p90, "f"),
        }


@dataclass(frozen=True)
class PeerBenchmarkPool:
    status: str  # "ACTIVE" | "INSUFFICIENT_COHORT"
    min_cohort_size: int
    accepted_count: int
    rejected_count: int
    rejection_reasons: Dict[str, int]
    synthetic_included: bool
    metrics: Tuple[MetricPercentiles, ...]

    def metric_map(self) -> Dict[str, MetricPercentiles]:
        return {m.metric: m for m in self.metrics}

    def to_dict(self) -> Dict[str, object]:
        return {
            "schema_version": "0.1.0",
            "status": self.status,
            "min_cohort_size": self.min_cohort_size,
            "accepted_count": self.accepted_count,
            "rejected_count": self.rejected_count,
            "rejection_reasons": dict(sorted(self.rejection_reasons.items())),
            "synthetic_included": self.synthetic_included,
            "pii_present": False,
            "metrics": [m.to_dict() for m in self.metrics],
        }


@dataclass(frozen=True)
class MetricRank:
    metric: str
    value: Decimal
    cohort_p50: Decimal
    # Lower bps/reject rate is better -> percentile_rank = % of peers worse or equal
    worse_or_equal_pct: Decimal
    quartile: str  # "top_quartile" | "second_quartile" | "third_quartile" | "bottom_quartile"

    def to_dict(self) -> Dict[str, object]:
        return {
            "metric": self.metric,
            "value": format(self.value, "f"),
            "cohort_p50": format(self.cohort_p50, "f"),
            "better_or_equal_than_pct": format(self.worse_or_equal_pct, "f"),
            "quartile": self.quartile,
        }


@dataclass(frozen=True)
class PeerRankReport:
    status: str  # "RANKED" | "INSUFFICIENT_COHORT" | "INVALID_TARGET"
    cohort_size: int
    ranks: Tuple[MetricRank, ...]
    summary_headline: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "status": self.status,
            "cohort_size": self.cohort_size,
            "summary_headline": self.summary_headline,
            "ranks": [r.to_dict() for r in self.ranks],
        }


def validate_digest_integrity(
    digest: Dict[str, Any],
    require_opt_in: bool = True,
    include_synthetic: bool = False,
) -> Tuple[bool, str]:
    """Fail-closed privacy, opt-in, and SHA-256 verification for one peer digest."""
    if not isinstance(digest, dict):
        return False, "not_a_dict"
    if digest.get("digest_type") != DIGEST_TYPE:
        return False, "invalid_digest_type"
    if require_opt_in and digest.get("opt_in") is not True:
        return False, "opt_in_not_true"
    if digest.get("pii_present") is not False:
        return False, "pii_flag_unsafe"
    if digest.get("lp_names_present") is not False:
        return False, "lp_names_flag_unsafe"
    if digest.get("absolute_usd_present") is not False:
        return False, "absolute_usd_flag_unsafe"
    if not include_synthetic and digest.get("data_classification") == "synthetic":
        return False, "synthetic_excluded"

    recorded = digest.get("digest_sha256")
    if not isinstance(recorded, str) or len(recorded) != 64:
        return False, "missing_digest_sha256"
    body = {k: v for k, v in digest.items() if k != "digest_sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected = hashlib.sha256(raw).hexdigest()
    if recorded != expected:
        return False, "digest_sha256_mismatch"
    return True, "ok"


def _percentile_decimal(sorted_vals: List[Decimal], pct: Decimal) -> Decimal:
    """Linear-interpolated percentile using exact Decimal math."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0].quantize(Q4, rounding=ROUND_HALF_UP)
    rank = (pct / Decimal("100")) * Decimal(n - 1)
    lo = int(rank)
    hi = min(lo + 1, n - 1)
    frac = rank - Decimal(lo)
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac
    return val.quantize(Q4, rounding=ROUND_HALF_UP)


def pool_peer_digests(
    digests: Sequence[Dict[str, Any]],
    min_cohort_size: int = 5,
    include_synthetic: bool = False,
) -> PeerBenchmarkPool:
    """Validate and aggregate opted-in zero-PII digests with k-anonymity gating."""
    if min_cohort_size < 3:
        raise ValueError("min_cohort_size must be >= 3 to protect peer anonymity")

    accepted: List[Dict[str, Any]] = []
    seen_hashes = set()
    reasons: Dict[str, int] = {}
    rejected = 0

    for d in digests:
        ok, reason = validate_digest_integrity(
            d, require_opt_in=True, include_synthetic=include_synthetic
        )
        if not ok:
            rejected += 1
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        sha = d["digest_sha256"]
        if sha in seen_hashes:
            rejected += 1
            reasons["duplicate_digest"] = reasons.get("duplicate_digest", 0) + 1
            continue
        seen_hashes.add(sha)
        accepted.append(d)

    if len(accepted) < min_cohort_size:
        return PeerBenchmarkPool(
            status="INSUFFICIENT_COHORT",
            min_cohort_size=min_cohort_size,
            accepted_count=len(accepted),
            rejected_count=rejected,
            rejection_reasons=reasons,
            synthetic_included=include_synthetic,
            metrics=(),
        )

    out_metrics: List[MetricPercentiles] = []
    for field in METRIC_FIELDS:
        vals: List[Decimal] = []
        for d in accepted:
            raw_v = d.get(field)
            if raw_v is not None:
                vals.append(Decimal(str(raw_v)))
        if len(vals) < min_cohort_size:
            continue
        vals.sort()
        out_metrics.append(
            MetricPercentiles(
                metric=field,
                sample_count=len(vals),
                p25=_percentile_decimal(vals, Decimal("25")),
                p50=_percentile_decimal(vals, Decimal("50")),
                p75=_percentile_decimal(vals, Decimal("75")),
                p90=_percentile_decimal(vals, Decimal("90")),
            )
        )

    return PeerBenchmarkPool(
        status="ACTIVE",
        min_cohort_size=min_cohort_size,
        accepted_count=len(accepted),
        rejected_count=rejected,
        rejection_reasons=reasons,
        synthetic_included=include_synthetic,
        metrics=tuple(out_metrics),
    )


def _quartile_from_better_pct(pct: Decimal) -> str:
    if pct >= Decimal("75"):
        return "top_quartile"
    if pct >= Decimal("50"):
        return "second_quartile"
    if pct >= Decimal("25"):
        return "third_quartile"
    return "bottom_quartile"


def rank_digest_against_pool(
    target_digest: Dict[str, Any],
    accepted_cohort_digests: Sequence[Dict[str, Any]],
    min_cohort_size: int = 5,
    include_synthetic: bool = False,
) -> PeerRankReport:
    """Rank one target digest (lower bps/reject rate = better) against an opted-in cohort."""
    ok_target, reason = validate_digest_integrity(
        target_digest, require_opt_in=False, include_synthetic=True
    )
    if not ok_target:
        return PeerRankReport(
            status="INVALID_TARGET",
            cohort_size=0,
            ranks=(),
            summary_headline=f"Target digest failed integrity check: {reason}",
        )

    pool = pool_peer_digests(
        accepted_cohort_digests,
        min_cohort_size=min_cohort_size,
        include_synthetic=include_synthetic,
    )
    if pool.status != "ACTIVE":
        return PeerRankReport(
            status="INSUFFICIENT_COHORT",
            cohort_size=pool.accepted_count,
            ranks=(),
            summary_headline=(
                f"Need {min_cohort_size} opted-in verified digests before publishing peer ranks "
                f"(currently {pool.accepted_count})."
            ),
        )

    valid_peers = [
        d
        for d in accepted_cohort_digests
        if validate_digest_integrity(
            d, require_opt_in=True, include_synthetic=include_synthetic
        )[0]
    ]
    pmap = pool.metric_map()
    ranks: List[MetricRank] = []
    for field in METRIC_FIELDS:
        raw_t = target_digest.get(field)
        mp = pmap.get(field)
        if raw_t is None or mp is None:
            continue
        t_val = Decimal(str(raw_t)).quantize(Q4, rounding=ROUND_HALF_UP)
        peer_vals = [
            Decimal(str(d[field]))
            for d in valid_peers
            if d.get(field) is not None
        ]
        if not peer_vals:
            continue
        # Lower cost / lower reject rate is strictly better
        worse_or_equal = sum(1 for v in peer_vals if t_val <= v)
        pct = ((Decimal(worse_or_equal) / Decimal(len(peer_vals))) * Decimal("100")).quantize(
            Q1, rounding=ROUND_HALF_UP
        )
        ranks.append(
            MetricRank(
                metric=field,
                value=t_val,
                cohort_p50=mp.p50,
                worse_or_equal_pct=pct,
                quartile=_quartile_from_better_pct(pct),
            )
        )

    disp = next((r for r in ranks if r.metric == "lp_cost_dispersion_bps_rt"), None)
    if disp is not None:
        headline = (
            f"LP cost dispersion is {disp.quartile} ({disp.value} vs P50 {disp.cohort_p50} bps/RT; "
            f"better than or equal to {disp.worse_or_equal_pct}% of {pool.accepted_count} verified desks)."
        )
    else:
        headline = f"Ranked across {len(ranks)} execution metrics against {pool.accepted_count} verified desks."

    return PeerRankReport(
        status="RANKED",
        cohort_size=pool.accepted_count,
        ranks=tuple(ranks),
        summary_headline=headline,
    )


def render_benchmark_report_html(
    pool: PeerBenchmarkPool,
    rank_report: Optional[PeerRankReport] = None,
    desk_label: str = "target_desk",
) -> str:
    """Render a zero-external-asset HTML peer benchmark card."""
    esc = html.escape
    status_cls = "pass" if pool.status == "ACTIVE" else "warn"

    rows = []
    for m in pool.metrics:
        rows.append(
            "<tr>"
            f"<td><code>{esc(m.metric)}</code></td>"
            f"<td class='num'>{m.sample_count}</td>"
            f"<td class='num'>{esc(str(m.p25))}</td>"
            f"<td class='num'><strong>{esc(str(m.p50))}</strong></td>"
            f"<td class='num'>{esc(str(m.p75))}</td>"
            f"<td class='num'>{esc(str(m.p90))}</td>"
            "</tr>"
        )

    rank_section = ""
    if rank_report is not None and rank_report.ranks:
        r_rows = []
        for r in rank_report.ranks:
            q_cls = "pass" if r.quartile == "top_quartile" else ("warn" if r.quartile in ("second_quartile", "third_quartile") else "fail")
            r_rows.append(
                "<tr>"
                f"<td><code>{esc(r.metric)}</code></td>"
                f"<td class='num'><strong>{esc(str(r.value))}</strong></td>"
                f"<td class='num'>{esc(str(r.cohort_p50))}</td>"
                f"<td class='num'>{esc(str(r.worse_or_equal_pct))}%</td>"
                f"<td><span class='badge {q_cls}'>{esc(r.quartile)}</span></td>"
                "</tr>"
            )
        rank_section = (
            f"<section><h2>Desk Standing: <code>{esc(desk_label)}</code></h2>"
            f"<p class='sub'>{esc(rank_report.summary_headline)}</p>"
            "<table><thead><tr><th>Metric</th><th class='num'>Desk</th><th class='num'>Peer P50</th>"
            "<th class='num'>Better/Eq %</th><th>Quartile</th></tr></thead>"
            f"<tbody>{''.join(r_rows)}</tbody></table></section>"
        )

    cohort_body = (
        "<table><thead><tr><th>Metric (lower is better)</th><th class='num'>n</th>"
        "<th class='num'>P25</th><th class='num'>P50</th><th class='num'>P75</th><th class='num'>P90</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        if rows
        else (
            f"<p class='warn-box'>Cohort locked for k-anonymity: accepted {pool.accepted_count} "
            f"opted-in verified digests (minimum required: {pool.min_cohort_size}). "
            f"No percentiles are published below k.</p>"
        )
    )
    syn_note = "SYNTHETIC FIXTURE TEST DATA" if pool.synthetic_included else "OPT-IN ZERO-PII VERIFIED COHORT"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apex_ExecAudit Peer Benchmark Index</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #09090b; color: #f4f4f5; line-height: 1.5; }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 32px 24px 48px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #27272a; padding-bottom: 16px; gap: 16px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 22px; }}
  h2 {{ margin: 26px 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #a1a1aa; }}
  .sub {{ font-size: 12px; color: #a1a1aa; margin-top: 4px; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .badge.pass {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }}
  .badge.warn {{ background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }}
  .badge.fail {{ background: rgba(239,68,68,0.16); color: #f87171; border: 1px solid rgba(239,68,68,0.4); }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; background: #18181b; border: 1px solid #27272a; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #27272a; text-align: left; }}
  th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #a1a1aa; background: #111113; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .warn-box {{ background: #18181b; border: 1px solid rgba(245,158,11,0.4); border-radius: 8px; padding: 14px 16px; color: #fcd34d; font-size: 13px; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #e4e4e7; }}
  footer {{ margin-top: 28px; border-top: 1px solid #27272a; padding-top: 12px; font-size: 12px; color: #71717a; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Apex_ExecAudit &middot; Zero-PII Peer Benchmark Index</h1>
      <div class="sub">{esc(syn_note)} &middot; Accepted: <code>{pool.accepted_count}</code> &middot; Rejected: <code>{pool.rejected_count}</code> &middot; k-anonymity floor: <code>{pool.min_cohort_size}</code></div>
    </div>
    <span class="badge {status_cls}">{esc(pool.status)}</span>
  </header>
  {rank_section}
  <section>
    <h2>Cohort Percentiles (Dimensionless Ratios Only)</h2>
    {cohort_body}
  </section>
  <footer>Apex Growth Systems LLC &middot; No order IDs, client PII, LP names, or absolute USD notionals are retained.</footer>
</div>
</body>
</html>
"""
