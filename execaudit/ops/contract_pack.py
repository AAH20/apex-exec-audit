"""Parallel-Close Contract Pack generator (SOW, InfoSec SIG-Lite, NDA checklist, Outreach).

Eliminates per-deal manual drafting so N qualified desks can move through legal,
InfoSec, and signature in parallel within a 48-hour cycle.

All modeled savings and payback numbers are explicitly labeled as estimates, never
guaranteed revenue. Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from execaudit.evidence.ledger import sha256_bytes
from execaudit.ops.benchmark_index import PeerRankReport
from execaudit.ops.icp_qualifier import ICPQualification


@dataclass(frozen=True)
class ContractPackOutcome:
    output_dir: Path
    desk_id: str
    file_hashes: Dict[str, str]


def _render_sow_md(q: ICPQualification, contact_email: str) -> str:
    payback_txt = f"{q.est_payback_days} days" if q.est_payback_days is not None else "n/a"
    blockers = (
        "\n".join(f"- `{b}`" for b in q.blockers)
        if q.blockers
        else "- None detected: cleared for immediate Day 0 start."
    )
    milestones = "\n".join(
        f"| **{m.window}** | {m.owner} | {m.milestone} | `{m.exit_artifact}` |"
        for m in q.mutual_action_plan
    ) or (
        "| **Day 0** | Client Desk | Local HMAC anonymization & clock confirmation | `anonymized.csv` |\n"
        "| **Hour 24** | Apex_ExecAudit | Sealed TCA, oracle check, tear sheet | `SALES_PACKET.html` |\n"
        "| **Hour 48** | Joint COO / Exec | 30-min routing readout & retainer decision | `signed_gate` |"
    )
    return f"""# Statement of Work (Template): `{q.desk_id}`

> **Draft template (subject to mutual review & signature).** Modeled savings below are conservative estimates (`claim_kind="model_estimate"`), not guaranteed trading outcomes.

| Field | Value |
| :--- | :--- |
| **Desk / Client ID** | `{q.desk_id}` |
| **Archetype / Tier** | `{q.archetype.value}` / `{q.icp_tier.value}` |
| **SKU** | `{q.recommended_sku.value}` |
| **Fixed Fee Anchor** | `${q.diagnostic_fee_usd}` USD |
| **Parallel Readiness** | `{q.parallel_readiness.value}` |
| **Target Close SLA** | `{q.est_time_to_contract_hours}h` |
| **Est. Savings Anchor (25% haircut)** | `${q.est_monthly_savings_haircut_usd}/mo` (`${q.est_annual_savings_haircut_usd}/yr`, `{q.value_to_fee_multiple_annual}x` fee, est. payback `{payback_txt}`) |

## 1. Scope & Non-Scope
- **In scope:** Read-only offline analysis of pseudonymized FIX `35=8` drop-copy or MT5/cTrader/CSV exports, Decimal TCA decomposition, LP last-look reject attribution, strategy cost-ceiling gating, independent recomputation oracle, 7 negative fault controls, and `TEARSHEET.html` + `SALES_PACKET.html` delivery.
- **Explicitly out of scope:** Live order routing, execution advice, custody of client funds, PII processing, API keys, or brokerage trading credentials.

## 2. Pre-Signature Blockers
{blockers}

## 3. Parallel 48-Hour Milestone Schedule
| Window | Owner | Milestone | Exit Artifact |
| :--- | :--- | :--- | :--- |
{milestones}

## 4. Objective Acceptance Criteria
1. `execaudit verify <bundle>` exits `0` (`verify_ok: true`).
2. `integrity_verdict: PASS` (independent oracle reconciled + 7/7 negative fault controls detected).
3. All artifacts hashed inside `run.json` (`Apex_PerfAtlas` v0.1 schema) and linked via `ledger.json`.

Commercial contact: `{contact_email}`
"""


def _render_infosec_sig_lite_md(q: ICPQualification) -> str:
    return f"""# InfoSec SIG-Lite Pre-Answered Questionnaire: `{q.desk_id}`

Zero-custody execution diagnostic architecture designed to clear CISO review without multi-week vendor questionnaires.

| # | Security Control | Answer | Verification Evidence |
| ---: | :--- | :--- | :--- |
| 1 | Outbound network egress during runtime | **None** | Pure Python 3.11+ stdlib; no HTTP/socket clients imported |
| 2 | Third-party pip / supply-chain dependencies | **0** | `pyproject.toml` has zero runtime dependencies |
| 3 | Live trading keys or order-routing access | **Never requested** | Read-only offline files only |
| 4 | Client PII / account names / raw order IDs | **Masked client-side** | Prospect runs `execaudit anonymize` (HMAC-SHA256) locally first |
| 5 | True trading volume / notional disclosure | **Optional scaling** | `--volume-scale` preserves bps/RT & reject ratios while hiding USD size |
| 6 | LP / venue name exposure | **Pseudonymized** | `LP_XXXXXX` mapping file stays inside client perimeter |
| 7 | Data retention after bundle seal | **Zero default** | Local-only execution or agreed deletion SLA post-readout |
| 8 | Calculation auditability | **Dual-verified** | Independent naive recomputation oracle shares zero math helpers with TCA |
| 9 | Tamper evidence | **SHA-256 chain** | `ledger.json` + `run.json` artifact hashes re-verified by `execaudit verify` |
| 10 | Negative control testing | **7/7 built-in** | `execaudit fault-check` proves duplicate, reversal, overfill, clock & tamper detection |
| 11 | Cross-tenant isolation (batch runs) | **Isolated directories** | `portfolio_runner.py` isolates each tenant folder and catches tenant faults |
| 12 | License & internal embedding | **AGPL-3.0 / Commercial** | Free OSS evaluation; commercial exemption available for proprietary embedding |
"""


def _render_nda_checklist_md(q: ICPQualification) -> str:
    return f"""# Mutual NDA & Legal Fast-Track Checklist: `{q.desk_id}`

Designed to keep standard mutual NDAs on a **1-pass legal review** (< 24 hours):

- [ ] **Confirm zero PII:** Confirm client will execute `execaudit anonymize` locally before transfer (no natural-person names, emails, KYC, or raw account IDs leave perimeter).
- [ ] **Confirm zero trading authority:** Explicitly record that Apex Growth Systems LLC receives no API keys, FIX order-entry sessions, or broker credentials.
- [ ] **Confirm peer-benchmark opt-in status:** Default is `opt_in: false` inside `peer_digest.json`. No ratios enter any benchmark pool without explicit written opt-in.
- [ ] **Confirm estimate disclaimer:** Acknowledge that `savings_scenarios.json` and `icp_qualification.json` are conservative counterfactual estimates (`claim_kind="model_estimate"`), not performance guarantees or investment advice.
- [ ] **Confirm deletion window:** Agree on retention/deletion window (e.g., 14 days post-readout) for anonymized input copies, while client retains the sealed SHA-256 bundle locally.
- [ ] **Confirm commercial license path (if internal embedding):** Trigger only if `{q.desk_id}` embeds `execaudit` inside proprietary software (`TIER_3` / AGPL exemption).
"""


def _render_outreach_sequence_md(
    q: ICPQualification,
    peer_rank: Optional[PeerRankReport],
    contact_email: str,
) -> str:
    peer_line = (
        f"Against {peer_rank.cohort_size} opted-in verified desks, {peer_rank.summary_headline}"
        if (peer_rank is not None and peer_rank.status == "RANKED")
        else "If you want anonymous quartile comparisons, `peer_digest.json` supports opt-in zero-PII pooling once the cohort meets k >= 5 desks."
    )
    payback_txt = f"{q.est_payback_days} days" if q.est_payback_days is not None else "n/a"
    blocker_clause = (
        f"One pre-flight flag to clear before starting the 48h clock: {', '.join(q.blockers)}."
        if q.blockers
        else "Your sample passed all pre-flight checks (`READY_STANDARD_SOW`)."
    )
    return f"""# Evidence-Anchored 3-Touch Outreach Sequence: `{q.desk_id}`

> Generated strictly from observed qualification fields and explicit `model_estimate` outputs. Review before sending.

## Touch 1: Zero-PII Value Hook (Day 0)
- **Subject:** `{q.desk_id}` execution audit: `{q.active_lp_count}` active LPs, est. `{q.value_to_fee_multiple_annual}x` fee ratio
- **Body:**
  We ran our offline, zero-dependency execution auditor (`Apex_ExecAudit`) on the masked/provided sample for `{q.desk_id}` (`{q.archetype.value}`). Even after a conservative 25% market-impact haircut, reallocating flow away from the highest-cost LP models at ~**${q.est_monthly_savings_haircut_usd}/mo** (~${q.est_annual_savings_haircut_usd}/yr, est. payback **{payback_txt}** against the `${q.diagnostic_fee_usd}` fixed diagnostic fee).

  {blocker_clause}
  {peer_line}

  Everything runs locally with pure Python stdlib and HMAC-SHA256 masking: zero PII, zero live routing keys, zero outbound calls. Attached: `SALES_PACKET.html` and `TEARSHEET.html`. Reply to schedule the 30-min readout ({contact_email}).

## Touch 2: InfoSec & CFO Unblocker (Day 2)
- **Subject:** Re: `{q.desk_id}` - 1-page SIG-Lite & mutual NDA checklist
- **Body:**
  Looping in the pre-answered 12-question `INFOSEC_SIG_LITE.md` and `MUTUAL_NDA_CHECKLIST.md` so InfoSec and Legal don't get stuck reviewing raw trade data. Key fact: your desk runs `execaudit anonymize` on-premise before any file leaves your perimeter, and `execaudit verify` independently re-checks the SHA-256 ledger + Decimal oracle.

## Touch 3: Parallel-Close 48h Window (Day 5)
- **Subject:** Holding a 48h batch slot for `{q.desk_id}` (`{q.recommended_sku.value}`)
- **Body:**
  We run diagnostics in parallel batches (`execaudit batch`), so we can reserve a 48h turnaround slot for `{q.desk_id}` as soon as the standardized SOW (`SOW_TEMPLATE.md`) is countersigned. Should I hold this week's slot or shift to next month?
"""


def write_contract_pack(
    qualification: ICPQualification,
    output_dir: Path,
    peer_rank: Optional[PeerRankReport] = None,
    contact_email: str = "aah@a2zsoc.com",
) -> ContractPackOutcome:
    """Write a complete, hash-manifested parallel-close contract pack."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    docs = {
        "SOW_TEMPLATE.md": _render_sow_md(qualification, contact_email),
        "INFOSEC_SIG_LITE.md": _render_infosec_sig_lite_md(qualification),
        "MUTUAL_NDA_CHECKLIST.md": _render_nda_checklist_md(qualification),
        "OUTREACH_SEQUENCE.md": _render_outreach_sequence_md(
            qualification, peer_rank, contact_email
        ),
    }

    file_hashes: Dict[str, str] = {}
    for fname, content in docs.items():
        path = output_dir / fname
        path.write_text(content, encoding="utf-8")
        file_hashes[fname] = sha256_bytes(path.read_bytes())

    manifest = {
        "schema_version": "0.1.0",
        "claim_kind": "model_estimate",
        "desk_id": qualification.desk_id,
        "icp_tier": qualification.icp_tier.value,
        "parallel_readiness": qualification.parallel_readiness.value,
        "recommended_sku": qualification.recommended_sku.value,
        "peer_rank_status": peer_rank.status if peer_rank is not None else "unavailable",
        "files": file_hashes,
    }
    manifest_path = output_dir / "contract_pack_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    file_hashes["contract_pack_manifest.json"] = sha256_bytes(manifest_path.read_bytes())

    return ContractPackOutcome(
        output_dir=output_dir,
        desk_id=qualification.desk_id,
        file_hashes=file_hashes,
    )
