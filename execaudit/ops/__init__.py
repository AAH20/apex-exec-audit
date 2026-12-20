"""Commercial ops, anonymization, ICP qualification, counterfactual savings, and parallel batch tooling."""

from execaudit.ops.anonymizer import AnonymizationSummary, anonymize_events
from execaudit.ops.cohort_growth import (
    CohortGrowthReport,
    CompoundingGrowthProjection,
    GrowthScenario,
    MarketSizingCheck,
    MonthlyGrowthPoint,
    ParallelVelocityResult,
    model_cohort_growth,
    model_parallel_contract_velocity,
    project_compounding_growth,
    reconcile_market_sizing,
    render_cohort_growth_markdown,
)
from execaudit.ops.icp_qualifier import (
    GateCheck,
    ICPArchetype,
    ICPQualification,
    ICPTier,
    MutualActionStep,
    ParallelReadiness,
    PersonaHook,
    RecommendedSKU,
    qualify_icp,
)
from execaudit.ops.peer_pool import (
    DEFAULT_MIN_COHORT_SIZE,
    MetricDistribution,
    PeerCohortReport,
    RejectedDigest,
    aggregate_peer_digests,
    render_peer_cohort_markdown,
    verify_peer_digest,
)
from execaudit.ops.portfolio_runner import (
    TenantOutcome,
    TenantSpec,
    discover_tenant_specs,
    run_parallel_portfolio,
)
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import RoutingScenario, simulate_routing_reallocation

__all__ = [
    "AnonymizationSummary",
    "CohortGrowthReport",
    "CompoundingGrowthProjection",
    "DEFAULT_MIN_COHORT_SIZE",
    "GateCheck",
    "GrowthScenario",
    "ICPArchetype",
    "ICPQualification",
    "ICPTier",
    "MarketSizingCheck",
    "MetricDistribution",
    "MonthlyGrowthPoint",
    "MutualActionStep",
    "ParallelReadiness",
    "ParallelVelocityResult",
    "PeerCohortReport",
    "PersonaHook",
    "RecommendedSKU",
    "RejectedDigest",
    "RoutingScenario",
    "TenantOutcome",
    "TenantSpec",
    "aggregate_peer_digests",
    "anonymize_events",
    "build_redacted_peer_digest",
    "discover_tenant_specs",
    "model_cohort_growth",
    "model_parallel_contract_velocity",
    "project_compounding_growth",
    "qualify_icp",
    "reconcile_market_sizing",
    "render_cohort_growth_markdown",
    "render_peer_cohort_markdown",
    "run_parallel_portfolio",
    "simulate_routing_reallocation",
    "verify_peer_digest",
]
