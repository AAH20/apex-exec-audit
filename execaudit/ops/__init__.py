"""Commercial ops, anonymization, counterfactual savings, and parallel batch tooling."""

from execaudit.ops.anonymizer import AnonymizationSummary, anonymize_events
from execaudit.ops.portfolio_runner import TenantOutcome, TenantSpec, run_parallel_portfolio
from execaudit.ops.redacted_digest import build_redacted_peer_digest
from execaudit.ops.savings_model import RoutingScenario, simulate_routing_reallocation

__all__ = [
    "AnonymizationSummary",
    "RoutingScenario",
    "TenantOutcome",
    "TenantSpec",
    "anonymize_events",
    "build_redacted_peer_digest",
    "run_parallel_portfolio",
    "simulate_routing_reallocation",
]
