"""Commercial ops, anonymization, counterfactual savings, and parallel batch tooling."""

from execaudit.ops.anonymizer import AnonymizationSummary, anonymize_events
from execaudit.ops.cohort_growth import (
    CohortGrowthReport,
    GrowthScenario,
    model_cohort_growth,
    render_cohort_growth_markdown,
)
from execaudit.ops.icp_qualifier import (
    GateCheck,
    ICPQualification,
    ICPTier,
    ParallelReadiness,
    RecommendedSKU,
    qualify_icp,
)
from execaudit.ops.portfolio_runner import TenantOutcome, TenantSpec, run_parallel_portfolio
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import RoutingScenario, simulate_routing_reallocation

__all__ = [
    "AnonymizationSummary",
    "CohortGrowthReport",
    "GateCheck",
    "GrowthScenario",
    "ICPQualification",
    "ICPTier",
    "ParallelReadiness",
    "RecommendedSKU",
    "RoutingScenario",
    "TenantOutcome",
    "TenantSpec",
    "anonymize_events",
    "build_redacted_peer_digest",
    "model_cohort_growth",
    "qualify_icp",
    "render_cohort_growth_markdown",
    "run_parallel_portfolio",
    "simulate_routing_reallocation",
]
