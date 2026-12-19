# Apex_ExecAudit Architecture (Archify V2)

Read-only execution-quality auditor, independent Decimal oracle, and Atlas v0.1 evidence emitter.

## 1. Macro Component Topology

```mermaid
flowchart TD
    classDef baseBox fill:#18181b,stroke:#3f3f46,stroke-width:1.5px,color:#f4f4f5;
    classDef accentBox fill:#09090b,stroke:#71717a,stroke-width:2px,color:#fafafa;
    classDef highlightBox fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc;
    classDef safeBox fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#f8fafc;
    classDef ledgerBox fill:#121215,stroke:#a855f7,stroke-width:2px,color:#ffffff;

    subgraph INGRESS["1. Read-Only Fill & Quote Ingress"]
        FIX_DC["FIX 4.2/4.4/5.0 Drop-Copy Parser"]:::baseBox
        BROKER_CSV["MT5 / cTrader / Generic CSV Loader"]:::baseBox
        QUOTE_TAPE["Indexed QuoteTape & Frozen-Block Guard"]:::baseBox
        CLOCK_GATE["Clock Epoch & Resolution Gate"]:::highlightBox
        FIX_DC --> CLOCK_GATE
        BROKER_CSV --> CLOCK_GATE
    end

    subgraph TCA_CORE["2. Decimal TCA & Cost-Ceiling Core"]
        LIFECYCLE["Order Lifecycle & Last-Look Reconciler"]:::baseBox
        TCA_ENGINE["Decimal Cost & Markout Engine"]:::accentBox
        CEIL_GATE["Cost-Ceiling Gate"]:::accentBox
        CLOCK_GATE --> LIFECYCLE
        QUOTE_TAPE --> TCA_ENGINE
        LIFECYCLE --> TCA_ENGINE
        TCA_ENGINE --> CEIL_GATE
    end

    subgraph VERIFY_LAYER["3. Independent Verification Layer"]
        ORACLE["Separate Pure-Stdlib Decimal Oracle"]:::safeBox
        FAULTS["7 Negative Fault Controls"]:::safeBox
        CEIL_GATE --> ORACLE
        ORACLE --> FAULTS
    end

    subgraph EVIDENCE_LAYER["4. Evidence Bundle & Atlas v0.1 Output"]
        LEDGER["SHA-256 Hash-Chained AuditLedger"]:::ledgerBox
        REPORT["GFM Leakage & Best-Ex REPORT.md"]:::highlightBox
        ATLAS["Apex_PerfAtlas v0.1 run.json"]:::highlightBox
        FAULTS -->|Oracle Passed| REPORT
        FAULTS -->|Schema Validated| ATLAS
        REPORT --> LEDGER
        ATLAS --> LEDGER
    end
```

## 2. Arbitration & Verification Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Desk as 1. Trading Desk
    participant Ingest as 2. Ingest & Clock Gate
    participant TCA as 3. Decimal TCA Core
    participant Oracle as 4. Independent Oracle
    participant Bundle as 5. Evidence Bundle

    Desk->>Ingest: Supply Read-Only FIX 35=8 or CSV
    Ingest->>Ingest: Classify Clock Source & Validate Epochs
    Ingest->>TCA: Normalized Decimal Orders, Fills & Rejects
    TCA->>TCA: Compute Costs, Markouts, Rejects & Ceilings
    TCA->>Oracle: Candidate Findings & Raw Events
    alt Oracle Agrees & Faults Caught
        Oracle->>Bundle: Seal CSVs, Ledger, REPORT.md & run.json
        Bundle-->>Desk: Integrity PASS + Split Release Verdict
    else Mismatch or Tamper Detected
        Oracle-->>Bundle: Emit Integrity FAIL & Refuse Release
    end
```

## 3. Repository Layout

```
projects/apex_exec_audit/
├── Makefile                    # test, demo, verify, faults, benchmark, quality
├── pyproject.toml              # PEP 621 pure-stdlib metadata (0 dependencies)
├── README.md                   # Entry point, measured numbers, quickstart
├── execaudit/
│   ├── __init__.py             # Public exports
│   ├── cli.py                  # demo, audit, verify, fault-check, benchmark
│   ├── models.py               # Decimal dataclasses, ClockSpec, verdict enums
│   ├── ingest/
│   │   ├── clock_gate.py       # Epoch parser, resolution inference, anomaly scan
│   │   ├── fix_dropcopy.py     # FIX 4.2/4.4/5.0 SOH/pipe/semicolon parser
│   │   ├── broker_csv.py       # CSV reader/writer for events and quotes
│   │   └── quote_tape.py       # O(log N) quote lookup + frozen-price detector
│   ├── core/
│   │   ├── lifecycle.py        # Order grouping, overfills, last-look detection
│   │   ├── tca.py              # Cost decomposition, markouts, LP leakage
│   │   ├── cost_ceiling.py     # Fail-closed gate + apex-quant FX reference specs
│   │   └── synthetic.py        # Seeded synthetic drop-copy and quote generator
│   ├── oracle/
│   │   ├── independent_oracle.py  # Disjoint naive Decimal recomputation oracle
│   │   └── fault_controls.py      # 7 negative controls
│   └── evidence/
│       ├── ledger.py           # SHA-256 hash chain + verify_ledger_chain()
│       ├── atlas_emitter.py    # Atlas v0.1 run.json emitter + validator
│       ├── report.py           # GFM Markdown report generator
│       └── bundle.py           # Write-once bundle emitter + standalone verifier
├── benchmarks/
│   └── bench_throughput.py     # Offline replay throughput matrix
├── docs/
│   ├── ARCHITECTURE.md
│   ├── CONTRACT.md
│   └── CASE_STUDY_SYNTHETIC.md
└── tests/
    ├── test_clock_gate.py
    ├── test_ingest.py
    ├── test_tca_and_ceiling.py
    ├── test_oracle_and_faults.py
    ├── test_evidence_and_atlas.py
    └── test_cli_e2e.py
```
