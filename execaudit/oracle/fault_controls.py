"""Negative fault controls verifying the auditor catches bad inputs and tampering.

Mirrors Apex_QuantFabric's qualification control suite: each injected fault must
be detected by the corresponding check, never silently ignored.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Dict, List, Tuple

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import CeilingVerdict, ClockSource, ClockSpec, QuoteTick
from execaudit.oracle.independent_oracle import verify_findings_with_oracle


@dataclass(frozen=True)
class FaultControlResult:
    name: str
    detected: bool
    detail: str

    def to_dict(self) -> Dict[str, object]:
        return {"name": self.name, "detected": self.detected, "detail": self.detail}


def run_fault_controls() -> Tuple[bool, List[FaultControlResult]]:
    """Run all 6 negative fault controls and confirm every one is caught."""
    results: List[FaultControlResult] = []
    base_events, base_quotes = generate_synthetic_dataset(seed=7, orders_per_pair=25, span_days=10)
    ms_clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
    sec_clock = ClockSpec(source=ClockSource.BROKER_SEC, calibrated=False)
    ceilings = default_apex_quant_ceilings()

    # Control 1: Duplicate ExecID must trigger anomaly
    dup_events = list(base_events) + [base_events[1]]
    f1 = run_tca_audit(dup_events, ms_clock, QuoteTape(base_quotes), ceilings)
    det1 = any(a.startswith("duplicate_event_id:") for a in f1.anomalies)
    results.append(FaultControlResult("duplicate_exec_id", det1, f"anomalies={len(f1.anomalies)}"))

    # Control 2: Reversed timestamp on an order must trigger anomaly
    rev_events = list(base_events)
    first_fill = next(e for e in rev_events if e.is_fill)
    bad_fill = replace(first_fill, event_id="EV-REV-BAD", timestamp_ns=first_fill.timestamp_ns - 500_000_000)
    rev_events.append(bad_fill)
    f2 = run_tca_audit(rev_events, ms_clock, QuoteTape(base_quotes), ceilings)
    det2 = any(a.startswith("reversed_timestamp:") for a in f2.anomalies)
    results.append(FaultControlResult("reversed_timestamp", det2, f"anomalies={len(f2.anomalies)}"))

    # Control 3: Overfill (filled_qty > order_qty) must trigger anomaly
    over_events = list(base_events)
    over_fill = replace(first_fill, event_id="EV-OVER-BAD", exec_qty=first_fill.order_qty * Decimal("2"))
    over_events.append(over_fill)
    f3 = run_tca_audit(over_events, ms_clock, QuoteTape(base_quotes), ceilings)
    det3 = any(a.startswith("overfill:") for a in f3.anomalies)
    results.append(FaultControlResult("overfill_detection", det3, f"anomalies={len(f3.anomalies)}"))

    # Control 4: Frozen quote block must be detected
    frozen_quotes = list(base_quotes)
    base_ts = base_quotes[0].timestamp_ns
    for i in range(6):
        frozen_quotes.append(
            QuoteTick(
                symbol="US500",
                timestamp_ns=base_ts + i * 1_000_000_000,
                bid=Decimal("5900.00"),
                ask=Decimal("5900.50"),
            )
        )
    tape4 = QuoteTape(frozen_quotes)
    f4 = run_tca_audit(base_events, ms_clock, tape4, ceilings)
    det4 = f4.frozen_quote_blocks >= 1 and "US500" in tape4.frozen_symbols
    results.append(
        FaultControlResult(
            "frozen_quote_block",
            det4,
            f"blocks={f4.frozen_quote_blocks};symbols={','.join(tape4.frozen_symbols)}",
        )
    )

    # Control 5: Coarse clock (1s) must refuse sub-second markout horizons (+50ms, +250ms)
    f5 = run_tca_audit(base_events, sec_clock, QuoteTape(base_quotes), ceilings)
    refused = all(
        m.status == "UNMEASURED"
        for lp in f5.lp_metrics
        for m in lp.markouts
        if m.horizon_ms in (50, 250)
    )
    results.append(
        FaultControlResult("coarse_clock_refuses_subsec_markout", refused, f"clock={sec_clock.source.value}")
    )

    # Control 6: Tampered findings USD cost must be caught by independent oracle
    f6 = run_tca_audit(base_events, ms_clock, QuoteTape(base_quotes), ceilings)
    tampered = replace(f6, total_realized_cost_usd=f6.total_realized_cost_usd + Decimal("25.00"))
    oc6 = verify_findings_with_oracle(base_events, tampered, base_quotes)
    results.append(
        FaultControlResult("oracle_catches_tampered_cost", not oc6.passed, f"mismatches={oc6.mismatches}")
    )

    # Control 7: Unreachable cost ceiling must fail closed as KILLED (even on small sample)
    small_events = [e for e in base_events if e.symbol == "EURUSD"]
    # Inflate commission to force cost far above EURUSD breakeven (0.743 pips/RT)
    expensive = [
        replace(e, commission_usd=Decimal("500.00")) if e.is_fill else e for e in small_events
    ]
    tight_ceiling = [replace(c, min_round_trips=10_000) for c in ceilings if c.symbol == "EURUSD"]
    f7 = run_tca_audit(expensive, ms_clock, QuoteTape(base_quotes), tight_ceiling)
    det7 = len(f7.ceiling_evaluations) == 1 and f7.ceiling_evaluations[0].verdict is CeilingVerdict.KILLED
    results.append(
        FaultControlResult(
            "killed_outranks_unmeasured",
            det7,
            f"verdict={f7.ceiling_evaluations[0].verdict.value if f7.ceiling_evaluations else 'none'}",
        )
    )

    all_detected = all(r.detected for r in results)
    return all_detected, results
