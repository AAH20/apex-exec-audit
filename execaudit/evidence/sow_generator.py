"""Standardized 14-day read-only diagnostic SOW draft generator.

Removes procurement/scoping turnaround friction for parallel contracts by
binding the client's ICPQualification, anonymized input SHA-256, fixed
48-hour delivery milestones, objective technical acceptance criteria, and
zero-PII scope into a single plain-Markdown template.

Explicitly tagged as a draft template (not legal advice).
Pure Python 3.11+ standard library. Zero external dependencies.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from execaudit.ops.icp_qualifier import ICPQualification


def render_diagnostic_sow_markdown(
    qualification: ICPQualification,
    client_legal_name: str,
    client_contact: str = "[Authorized Signatory]",
    provider_legal_name: str = "Apex Growth Systems LLC",
    provider_contact: str = "aah@a2zsoc.com",
    input_sha256: Optional[str] = None,
    fee_override_usd: Optional[Decimal] = None,
    generated_at: Optional[str] = None,
) -> str:
    """Render a deterministic, SHA-bound diagnostic SOW draft."""
    q = qualification
    fee = fee_override_usd if fee_override_usd is not None else q.diagnostic_fee_usd
    ts = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sha_txt = input_sha256 or "[PENDING_CLIENT_LOCAL_ANONYMIZE_SHA256]"
    payback_txt = f"{q.est_payback_days} days" if q.est_payback_days is not None else "n/a"

    blockers_md = (
        "\n".join(f"- `{b}`" for b in q.blockers)
        if q.blockers
        else "- None detected in pre-flight scoring."
    )

    return f"""# Statement of Work (Draft Template): Read-Only Execution-Quality Diagnostic

> **Status:** `DRAFT_TEMPLATE_NOT_LEGAL_ADVICE`  
> **Date:** {ts}  
> **Desk ID:** `{q.desk_id}` | **Recommended SKU:** `{q.recommended_sku.value}`  
> **Readiness Gate:** `{q.parallel_readiness.value}` | **ICP Score:** `{q.total_score}/100` (`{q.icp_tier.value}`)

---

## 1. Parties

- **Provider:** {provider_legal_name} (`{provider_contact}`)
- **Client:** {client_legal_name} (`{client_contact}`)

## 2. Scope & Zero-PII Technical Boundary

Provider will perform a **read-only, offline** execution-quality diagnostic on anonymized historical fill/order records supplied by Client.

- **Included:** FIX `35=8` / MT5 / cTrader / CSV ingestion, clock-resolution gating, Decimal cost decomposition (half-spread, slippage, commission, financing), last-look reject attribution, multi-horizon markout scoring (where clock resolution permits), strategy cost-ceiling gating, independent recomputation oracle check, and 7 negative fault controls.
- **Explicitly Excluded:** Live order routing, API trading keys, colocation access, brokerage/investment advice, profitability guarantees, STAC-licensed benchmark claims, or processing of raw client PII.
- **Data Minimization:** Client runs `execaudit anonymize` locally before transmission. Input SHA-256 reference: `{sha_txt}`.

## 3. Fixed Fee & Value Context (Estimates Only)

| Item | Value | Basis |
| :--- | ---: | :--- |
| Fixed Diagnostic Fee | **${fee}** | One-time flat fee (desk-tier, unlimited internal readers) |
| Modeled Annual Reallocation Savings (25% haircut) | ${q.est_annual_savings_haircut_usd} | `model_estimate` (not guaranteed revenue) |
| Modeled Annual Value / Fee Multiple | {q.value_to_fee_multiple_annual}x | `value_band`: `{q.value_band}` |
| Modeled Payback Period | {payback_txt} | Based on 25%-haircut modeled scenario |

## 4. Standardized 48-Hour Delivery Milestones

| Window | Milestone | Deliverable | Owner |
| :--- | :--- | :--- | :--- |
| Day 0 | NDA + Anonymized Upload | Local HMAC-anonymized file + clock declaration | Client |
| Hour 12 | Parallel Audit Run | Decimal TCA, reject attribution, oracle reconciliation | Provider |
| Hour 24 | Sealed Bundle Delivery | `REPORT.md`, `TEARSHEET.html`, `SALES_PACKET.html`, `run.json`, `ledger.json`, `savings_scenarios.json`, `peer_digest.json`, `icp_qualification.json` | Provider |
| Hour 48 | Executive Readout (30 min) | LP routing actions + optional Tier 2 retainer decision | Joint |

## 5. Objective Technical Acceptance Criteria

Delivery is complete when Provider supplies a sealed evidence bundle passing standalone verification (`python3 -m execaudit.cli verify <bundle_dir>`):

1. All 10 artifact SHA-256 hashes match `run.json` (`Apex_PerfAtlas` schema `0.1.0`).
2. `ledger.json` SHA-256 hash chain verifies unbroken from genesis.
3. Independent Decimal oracle check returns `PASS` with zero mismatches on LP counts, notionals, and realized USD cost.
4. All 7 negative fault controls return `PASS`.
5. `clock_source`, `calibrated` flag, and all limitations are disclosed verbatim.

## 6. Pre-Flight Items / Blockers Noted

{blockers_md}

## 7. Data Handling, Retention & Optional Peer Pool

- Provider deletes Client's anonymized input files within 14 calendar days of written acceptance unless Client enters a recurring Tier 2 retainer.
- `peer_digest.json` is generated with **`opt_in: false`**. Provider never pools Client ratios into any peer benchmark without separate written opt-in.

## 8. Disclaimers & Non-Advice

This diagnostic measures historical execution records only. It is not investment advice, legal advice, regulatory certification, or a guarantee of future trading costs or savings. Counterfactual reallocation estimates assume observed per-LP unit costs remain constant after moving volume.

## 9. Signatures

| For Provider ({provider_legal_name}) | For Client ({client_legal_name}) |
| :--- | :--- |
| Name / Title: _______________________ | Name / Title: _______________________ |
| Signature: __________________________ | Signature: __________________________ |
| Date: _______________________________ | Date: _______________________________ |
"""
