"""Offline throughput benchmark for Apex_ExecAudit.

Measures quote indexing, Decimal TCA, and independent oracle recomputation
on synthetic drop-copy datasets of increasing size.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

import time
from typing import List, Tuple

from execaudit.core.cost_ceiling import default_apex_quant_ceilings
from execaudit.core.synthetic import generate_synthetic_dataset
from execaudit.core.tca import run_tca_audit
from execaudit.ingest.quote_tape import QuoteTape
from execaudit.models import ClockSource, ClockSpec
from execaudit.oracle.independent_oracle import verify_findings_with_oracle


def run_benchmark_matrix(sizes: Tuple[int, ...] = (200, 1000, 2500)) -> List[dict]:
    clock = ClockSpec(source=ClockSource.DROPCOPY_MS, calibrated=False)
    ceilings = default_apex_quant_ceilings()
    rows: List[dict] = []

    for orders_per_pair in sizes:
        events, quotes = generate_synthetic_dataset(
            seed=42, orders_per_pair=orders_per_pair, span_days=30
        )
        t0 = time.perf_counter()
        tape = QuoteTape(quotes)
        t1 = time.perf_counter()
        findings = run_tca_audit(events, clock, quote_tape=tape, ceilings=ceilings)
        t2 = time.perf_counter()
        oracle = verify_findings_with_oracle(events, findings, quotes=quotes)
        t3 = time.perf_counter()

        total_s = t3 - t0
        rows.append(
            {
                "orders_per_pair": orders_per_pair,
                "events": len(events),
                "quotes": len(quotes),
                "fills": findings.total_fills,
                "index_ms": round((t1 - t0) * 1000, 2),
                "tca_ms": round((t2 - t1) * 1000, 2),
                "oracle_ms": round((t3 - t2) * 1000, 2),
                "events_per_s": round(len(events) / total_s, 1),
                "oracle_passed": oracle.passed,
            }
        )
    return rows


def main() -> int:
    rows = run_benchmark_matrix()
    print("| Orders/Pair | Events | Quotes | Fills | Index (ms) | TCA (ms) | Oracle (ms) | Events/s | Oracle |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |")
    for r in rows:
        print(
            f"| {r['orders_per_pair']} | {r['events']} | {r['quotes']} | {r['fills']} | "
            f"{r['index_ms']} | {r['tca_ms']} | {r['oracle_ms']} | {r['events_per_s']} | "
            f"{'PASS' if r['oracle_passed'] else 'FAIL'} |"
        )
    return 0 if all(r["oracle_passed"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
