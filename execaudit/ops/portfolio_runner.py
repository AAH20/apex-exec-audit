"""Multi-tenant parallel diagnostic runner for executing N client desks concurrently.

Supports explicit manifests or zero-config folder discovery (`discover_tenant_specs`),
per-tenant fault isolation, ICP qualification, parallel-close packet generation,
cohort velocity/growth modeling, and the PORTFOLIO_COMMAND_CENTER.html war room.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.evidence.command_center import render_portfolio_command_center_html
from execaudit.evidence.ledger import sha256_bytes
from execaudit.ingest.adapters import load_auto
from execaudit.ingest.broker_csv import load_quotes_csv
from execaudit.models import ClockSource, CostCeilingSpec
from execaudit.ops.cohort_growth import model_cohort_growth, render_cohort_growth_markdown
from execaudit.ops.icp_qualifier import ICPQualification


@dataclass(frozen=True)
class TenantSpec:
    tenant_id: str
    input_path: Path
    quotes_path: Optional[Path] = None
    ceilings_path: Optional[Path] = None
    clock_source: Optional[ClockSource] = None
    calibrated: bool = False
    workload_kind: str = "synthetic"


@dataclass(frozen=True)
class TenantOutcome:
    tenant_id: str
    ok: bool
    input_format: str
    integrity_verdict: str
    release_verdict: str
    monthly_leakage_usd: str
    best_lp: str
    worst_lp: str
    elapsed_ms: float
    error: str = ""
    icp_tier: str = "n/a"
    icp_score: int = 0
    parallel_readiness: str = "n/a"
    archetype: str = "n/a"
    recommended_sku: str = "n/a"
    est_time_to_contract_hours: str = "n/a"
    est_payback_days: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "tenant_id": self.tenant_id,
            "ok": self.ok,
            "input_format": self.input_format,
            "integrity_verdict": self.integrity_verdict,
            "release_verdict": self.release_verdict,
            "monthly_leakage_usd": self.monthly_leakage_usd,
            "best_lp": self.best_lp,
            "worst_lp": self.worst_lp,
            "icp_tier": self.icp_tier,
            "icp_score": self.icp_score,
            "parallel_readiness": self.parallel_readiness,
            "archetype": self.archetype,
            "recommended_sku": self.recommended_sku,
            "est_time_to_contract_hours": self.est_time_to_contract_hours,
            "est_payback_days": self.est_payback_days,
            "elapsed_ms": round(self.elapsed_ms, 2),
            "error": self.error,
        }


def discover_tenant_specs(
    input_dir: Path,
    quotes_dir: Optional[Path] = None,
    ceilings_path: Optional[Path] = None,
) -> List[TenantSpec]:
    """Auto-discover raw/anonymized FIX/CSV files in a directory for zero-config parallel onboarding."""
    if not input_dir.is_dir():
        raise NotADirectoryError(f"Not a directory: {input_dir}")

    quote_lookup_dir = quotes_dir or input_dir
    shared_quotes = quote_lookup_dir / "quotes.csv"
    specs: List[TenantSpec] = []
    seen_ids: set[str] = set()

    for path in sorted(input_dir.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file():
            continue
        low = path.name.lower()
        if path.suffix.lower() not in (".fix", ".log", ".csv"):
            continue
        if low == "quotes.csv" or low.endswith("_quotes.csv") or low.startswith("quotes_"):
            continue

        stem = path.stem
        safe_id = "".join(ch for ch in stem if ch.isalnum() or ch in ("-", "_")) or f"desk_{len(specs)+1}"
        base_id = safe_id
        suffix = 2
        while safe_id in seen_ids:
            safe_id = f"{base_id}_{suffix}"
            suffix += 1
        seen_ids.add(safe_id)

        cand_quotes = quote_lookup_dir / f"{stem}_quotes.csv"
        matched_quotes: Optional[Path] = (
            cand_quotes if cand_quotes.is_file() else (shared_quotes if shared_quotes.is_file() else None)
        )
        specs.append(
            TenantSpec(
                tenant_id=safe_id,
                input_path=path,
                quotes_path=matched_quotes,
                ceilings_path=ceilings_path,
            )
        )
    return specs


def _load_ceilings_file(path: Optional[Path]) -> List[CostCeilingSpec]:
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


def _run_one_tenant(spec: TenantSpec, root_out: Path) -> Tuple[TenantOutcome, Optional[ICPQualification]]:
    t0 = time.perf_counter()
    safe_id = "".join(ch for ch in spec.tenant_id if ch.isalnum() or ch in ("-", "_"))
    if not safe_id:
        return (
            TenantOutcome(spec.tenant_id, False, "none", "FAIL", "REJECT", "0.00", "n/a", "n/a", 0.0, "invalid_tenant_id"),
            None,
        )
    try:
        from execaudit.evidence.bundle import write_evidence_bundle

        raw_sha = sha256_bytes(spec.input_path.read_bytes())
        events, clock, _warns, fmt = load_auto(
            spec.input_path, declared_clock=spec.clock_source, calibrated=spec.calibrated
        )
        quotes = load_quotes_csv(spec.quotes_path) if spec.quotes_path else []
        ceilings = _load_ceilings_file(spec.ceilings_path)
        bundle = write_evidence_bundle(
            output_dir=root_out / safe_id,
            run_id=f"{safe_id}-diagnostic",
            events=events,
            quotes=quotes,
            clock=clock,
            ceilings=ceilings,
            workload_kind=spec.workload_kind,
            raw_input_sha256=raw_sha,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        qual = bundle.icp_qualification
        return (
            TenantOutcome(
                tenant_id=safe_id,
                ok=bundle.atlas_valid and bundle.integrity_verdict.value == "PASS",
                input_format=fmt,
                integrity_verdict=bundle.integrity_verdict.value,
                release_verdict=bundle.release_verdict.value,
                monthly_leakage_usd=str(bundle.findings.estimated_monthly_leakage_vs_best_lp_usd),
                best_lp=bundle.findings.best_lp or "n/a",
                worst_lp=bundle.findings.worst_lp or "n/a",
                elapsed_ms=elapsed_ms,
                icp_tier=qual.icp_tier.value if qual is not None else "n/a",
                icp_score=qual.total_score if qual is not None else 0,
                parallel_readiness=qual.parallel_readiness.value if qual is not None else "n/a",
                archetype=qual.archetype.value if qual is not None else "n/a",
                recommended_sku=qual.recommended_sku.value if qual is not None else "n/a",
                est_time_to_contract_hours=(
                    format(qual.est_time_to_contract_hours, "f") if qual is not None else "n/a"
                ),
                est_payback_days=(
                    format(qual.est_payback_days, "f")
                    if (qual is not None and qual.est_payback_days is not None)
                    else None
                ),
            ),
            qual,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return (
            TenantOutcome(
                tenant_id=safe_id,
                ok=False,
                input_format="error",
                integrity_verdict="FAIL",
                release_verdict="REJECT",
                monthly_leakage_usd="0.00",
                best_lp="n/a",
                worst_lp="n/a",
                elapsed_ms=elapsed_ms,
                error=str(exc),
            ),
            None,
        )


def run_parallel_portfolio(
    specs: List[TenantSpec],
    output_dir: Path,
    max_workers: int = 4,
) -> Tuple[List[TenantOutcome], float]:
    """Execute N isolated tenant audits concurrently and write cross-portfolio summary + command center."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    outcomes: List[TenantOutcome] = []
    qualifications: List[ICPQualification] = []
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futs = [pool.submit(_run_one_tenant, s, output_dir) for s in specs]
        for fut in as_completed(futs):
            outcome, qual = fut.result()
            outcomes.append(outcome)
            if qual is not None:
                qualifications.append(qual)
    wall_ms = (time.perf_counter() - t0) * 1000.0

    readiness_rank = {
        "READY_STANDARD_SOW": 0,
        "CONDITIONAL_PREFLIGHT": 1,
        "BLOCKED_DATA_FIX": 2,
    }
    # Sort ok=True first, then close readiness, then descending monthly leakage
    outcomes.sort(
        key=lambda o: (
            0 if o.ok else 1,
            readiness_rank.get(o.parallel_readiness, 3),
            -Decimal(o.monthly_leakage_usd),
        )
    )

    cohort_report = model_cohort_growth(qualifications, parallel_workers=max(1, max_workers))
    (output_dir / "cohort_growth.json").write_text(
        json.dumps(cohort_report.to_dict(), indent=2), encoding="utf-8"
    )
    cohort_md = render_cohort_growth_markdown(cohort_report)
    (output_dir / "COHORT_GROWTH.md").write_text(cohort_md, encoding="utf-8")

    command_center_html = render_portfolio_command_center_html(
        outcomes=outcomes,
        cohort_report=cohort_report,
        wall_time_ms=wall_ms,
    )
    (output_dir / "PORTFOLIO_COMMAND_CENTER.html").write_text(
        command_center_html, encoding="utf-8"
    )

    summary_json = {
        "tenants_total": len(outcomes),
        "tenants_ok": sum(1 for o in outcomes if o.ok),
        "wall_time_ms": round(wall_ms, 2),
        "cohort_growth_claim_kind": "model_estimate",
        "outcomes": [o.to_dict() for o in outcomes],
    }
    (output_dir / "portfolio_summary.json").write_text(
        json.dumps(summary_json, indent=2), encoding="utf-8"
    )

    lines = [
        "# Apex_ExecAudit Parallel Portfolio Summary",
        "",
        f"> **Tenants:** {len(outcomes)} | **Passed integrity:** {summary_json['tenants_ok']}/{len(outcomes)} | **Wall time:** {wall_ms:.1f} ms | **War room:** `PORTFOLIO_COMMAND_CENTER.html`",
        "",
        "| Tenant | Format | Integrity | Release | ICP Tier | Score | Readiness | Best LP | Worst LP | Monthly Leakage (USD) | Time (ms) | Error |",
        "| :--- | :--- | :---: | :---: | :--- | ---: | :--- | :--- | :--- | ---: | ---: | :--- |",
    ]
    for o in outcomes:
        lines.append(
            f"| `{o.tenant_id}` | `{o.input_format}` | {o.integrity_verdict} | {o.release_verdict} | "
            f"`{o.icp_tier}` | {o.icp_score} | `{o.parallel_readiness}` | "
            f"`{o.best_lp}` | `{o.worst_lp}` | ${o.monthly_leakage_usd} | {o.elapsed_ms:.1f} | `{o.error}` |"
        )
    lines.append("")
    lines.append(cohort_md)
    (output_dir / "PORTFOLIO_SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    return outcomes, wall_ms
