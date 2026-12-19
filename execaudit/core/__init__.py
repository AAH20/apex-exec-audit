"""Core TCA, lifecycle, cost-ceiling, and synthetic fixtures."""

from execaudit.core.cost_ceiling import default_apex_quant_ceilings, evaluate_cost_ceiling
from execaudit.core.lifecycle import OrderSummary, is_last_look_reject, reconcile_lifecycle
from execaudit.core.synthetic import (
    SYNTHETIC_LP_PROFILES,
    events_to_fix_lines,
    generate_synthetic_dataset,
)
from execaudit.core.tca import DEFAULT_MARKOUT_HORIZONS_MS, PROFILE_ID, run_tca_audit

__all__ = [
    "DEFAULT_MARKOUT_HORIZONS_MS",
    "OrderSummary",
    "PROFILE_ID",
    "SYNTHETIC_LP_PROFILES",
    "default_apex_quant_ceilings",
    "evaluate_cost_ceiling",
    "events_to_fix_lines",
    "generate_synthetic_dataset",
    "is_last_look_reject",
    "reconcile_lifecycle",
    "run_tca_audit",
]
