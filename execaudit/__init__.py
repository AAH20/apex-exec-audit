"""Apex_ExecAudit: read-only execution-quality and cost-ceiling auditor."""

from execaudit.core.cost_ceiling import default_apex_quant_ceilings, evaluate_cost_ceiling
from execaudit.core.tca import PROFILE_ID, run_tca_audit
from execaudit.evidence.bundle import verify_evidence_bundle, write_evidence_bundle
from execaudit.models import (
    AuditFindings,
    CeilingVerdict,
    ClockSource,
    ClockSpec,
    CostCeilingSpec,
    IntegrityVerdict,
    OrderEvent,
    QuoteTick,
    ReleaseVerdict,
)
from execaudit.oracle.fault_controls import run_fault_controls
from execaudit.oracle.independent_oracle import verify_findings_with_oracle

__version__ = "0.1.0"

__all__ = [
    "AuditFindings",
    "CeilingVerdict",
    "ClockSource",
    "ClockSpec",
    "CostCeilingSpec",
    "IntegrityVerdict",
    "OrderEvent",
    "PROFILE_ID",
    "QuoteTick",
    "ReleaseVerdict",
    "__version__",
    "default_apex_quant_ceilings",
    "evaluate_cost_ceiling",
    "run_fault_controls",
    "run_tca_audit",
    "verify_evidence_bundle",
    "verify_findings_with_oracle",
    "write_evidence_bundle",
]
