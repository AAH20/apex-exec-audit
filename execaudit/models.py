"""Decimal-exact domain models, clock metadata, and verdict contracts.

Zero external dependencies: pure Python 3.11+ standard library.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ClockSource(str, Enum):
    EXCHANGE_NS = "exchange_ns"
    DROPCOPY_MS = "dropcopy_ms"
    BROKER_SEC = "broker_sec"
    BAR_ONLY = "bar_only"
    UNKNOWN = "unknown"


CLOCK_RESOLUTION_MS: Dict[ClockSource, Optional[Decimal]] = {
    ClockSource.EXCHANGE_NS: Decimal("0.000001"),
    ClockSource.DROPCOPY_MS: Decimal("1"),
    ClockSource.BROKER_SEC: Decimal("1000"),
    ClockSource.BAR_ONLY: Decimal("60000"),
    ClockSource.UNKNOWN: None,
}

CLOCK_RESOLUTION_NS: Dict[ClockSource, Optional[float]] = {
    ClockSource.EXCHANGE_NS: 1.0,
    ClockSource.DROPCOPY_MS: 1_000_000.0,
    ClockSource.BROKER_SEC: 1_000_000_000.0,
    ClockSource.BAR_ONLY: 60_000_000_000.0,
    ClockSource.UNKNOWN: None,
}


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def sign(self) -> Decimal:
        return Decimal("1") if self is Side.BUY else Decimal("-1")


class EventKind(str, Enum):
    NEW = "NEW"
    FILL = "FILL"
    PARTIAL_FILL = "PARTIAL_FILL"
    REJECT = "REJECT"
    CANCEL = "CANCEL"


class CeilingVerdict(str, Enum):
    """Fail-closed cost-ceiling verdict ordering: KILLED > UNMEASURED > MARGINAL > CLEAR."""

    CLEAR = "CLEAR"
    MARGINAL = "MARGINAL"
    UNMEASURED = "UNMEASURED"
    KILLED = "KILLED"


class IntegrityVerdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"


class ReleaseVerdict(str, Enum):
    PASS = "PASS"
    REJECT = "REJECT"


@dataclass(frozen=True)
class ClockSpec:
    source: ClockSource
    calibrated: bool
    timezone_note: str = "UTC"
    uncertainty_note: str = "uncalibrated"

    @property
    def resolution_ms(self) -> Optional[Decimal]:
        return CLOCK_RESOLUTION_MS[self.source]

    @property
    def resolution_ns(self) -> Optional[float]:
        return CLOCK_RESOLUTION_NS[self.source]

    def can_measure_horizon_ms(self, horizon_ms: int) -> Tuple[bool, str]:
        if self.source is ClockSource.UNKNOWN:
            return False, "clock_source_unknown"
        if self.source is ClockSource.BAR_ONLY:
            return False, "bar_only_timestamps_cannot_measure_sub_minute_markouts"
        res = self.resolution_ms
        if res is None:
            return False, "clock_resolution_unavailable"
        # Require resolution strictly finer than or equal to 1/5th of the horizon
        # to keep rounding error below 20% of the markout interval.
        if res * Decimal("5") > Decimal(horizon_ms):
            return False, f"clock_resolution_{res}ms_too_coarse_for_{horizon_ms}ms_horizon"
        return True, "ok"

    def to_dict(self) -> Dict[str, object]:
        return {
            "source": self.source.value,
            "calibrated": self.calibrated,
            "resolution_ms": str(self.resolution_ms) if self.resolution_ms is not None else None,
            "timezone_note": self.timezone_note,
            "uncertainty_note": self.uncertainty_note,
        }


@dataclass(frozen=True)
class OrderEvent:
    """Normalized execution lifecycle event from FIX drop-copy or broker CSV."""

    event_id: str
    cl_ord_id: str
    symbol: str
    venue_lp: str
    side: Side
    kind: EventKind
    timestamp_ns: int
    order_qty: Decimal
    exec_qty: Decimal
    price: Decimal
    limit_price: Optional[Decimal]
    arrival_mid: Optional[Decimal]
    arrival_spread_price: Optional[Decimal]
    commission_usd: Decimal = Decimal("0")
    financing_usd: Decimal = Decimal("0")
    reject_reason: str = ""
    latency_ms: Optional[Decimal] = None
    pip_size: Decimal = Decimal("0.0001")
    quote_to_usd: Decimal = Decimal("1")
    book_id: str = "default"
    raw_source: str = ""

    @property
    def is_fill(self) -> bool:
        return self.kind in (EventKind.FILL, EventKind.PARTIAL_FILL)


@dataclass(frozen=True)
class QuoteTick:
    symbol: str
    timestamp_ns: int
    bid: Decimal
    ask: Decimal

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / Decimal("2")

    @property
    def spread(self) -> Decimal:
        return self.ask - self.bid


@dataclass(frozen=True)
class CostCeilingSpec:
    """Break-even cost ceiling imported from a strategy certification run."""

    book_id: str
    symbol: str
    gross_edge_pips_rt: Decimal
    breakeven_ir_pips_rt: Decimal
    ci_lower_pips_rt: Decimal
    working_margin_pips_rt: Decimal
    min_round_trips: int = 20
    max_reject_rate: Decimal = Decimal("0.05")
    source_ref: str = "declared"

    def to_dict(self) -> Dict[str, str]:
        return {
            "book_id": self.book_id,
            "symbol": self.symbol,
            "gross_edge_pips_rt": str(self.gross_edge_pips_rt),
            "breakeven_ir_pips_rt": str(self.breakeven_ir_pips_rt),
            "ci_lower_pips_rt": str(self.ci_lower_pips_rt),
            "working_margin_pips_rt": str(self.working_margin_pips_rt),
            "min_round_trips": str(self.min_round_trips),
            "max_reject_rate": str(self.max_reject_rate),
            "source_ref": self.source_ref,
        }


@dataclass(frozen=True)
class MarkoutResult:
    horizon_ms: int
    status: str  # "measured" or "UNMEASURED"
    reason: str
    sample_count: int
    mean_pips: Optional[Decimal]
    mean_bps: Optional[Decimal]

    def to_dict(self) -> Dict[str, object]:
        return {
            "horizon_ms": self.horizon_ms,
            "status": self.status,
            "reason": self.reason,
            "sample_count": self.sample_count,
            "mean_pips": format(self.mean_pips, "f") if self.mean_pips is not None else None,
            "mean_bps": format(self.mean_bps, "f") if self.mean_bps is not None else None,
        }


@dataclass(frozen=True)
class LPMetrics:
    venue_lp: str
    orders_submitted: int
    fills_count: int
    partial_fills_count: int
    rejects_count: int
    cancels_count: int
    reject_rate: Decimal
    buy_reject_rate: Decimal
    sell_reject_rate: Decimal
    reject_asymmetry: Decimal
    filled_notional_usd: Decimal
    half_spread_pips_per_side: Decimal
    slippage_pips_per_side: Decimal
    commission_pips_per_side: Decimal
    financing_pips_per_side: Decimal
    all_in_pips_per_rt: Decimal
    all_in_bps_per_rt: Decimal
    total_cost_usd: Decimal
    last_look_reject_count: int
    estimated_reject_opp_cost_usd: Decimal
    mean_ack_latency_ms: Optional[Decimal]
    markouts: Tuple[MarkoutResult, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            "venue_lp": self.venue_lp,
            "orders_submitted": self.orders_submitted,
            "fills_count": self.fills_count,
            "partial_fills_count": self.partial_fills_count,
            "rejects_count": self.rejects_count,
            "cancels_count": self.cancels_count,
            "reject_rate": format(self.reject_rate, "f"),
            "buy_reject_rate": format(self.buy_reject_rate, "f"),
            "sell_reject_rate": format(self.sell_reject_rate, "f"),
            "reject_asymmetry": format(self.reject_asymmetry, "f"),
            "filled_notional_usd": format(self.filled_notional_usd, "f"),
            "half_spread_pips_per_side": format(self.half_spread_pips_per_side, "f"),
            "slippage_pips_per_side": format(self.slippage_pips_per_side, "f"),
            "commission_pips_per_side": format(self.commission_pips_per_side, "f"),
            "financing_pips_per_side": format(self.financing_pips_per_side, "f"),
            "all_in_pips_per_rt": format(self.all_in_pips_per_rt, "f"),
            "all_in_bps_per_rt": format(self.all_in_bps_per_rt, "f"),
            "total_cost_usd": format(self.total_cost_usd, "f"),
            "last_look_reject_count": self.last_look_reject_count,
            "estimated_reject_opp_cost_usd": format(self.estimated_reject_opp_cost_usd, "f"),
            "mean_ack_latency_ms": format(self.mean_ack_latency_ms, "f") if self.mean_ack_latency_ms is not None else None,
            "markouts": [m.to_dict() for m in self.markouts],
        }


@dataclass(frozen=True)
class CeilingEvaluation:
    book_id: str
    symbol: str
    verdict: CeilingVerdict
    reason: str
    round_trips_observed: int
    realized_all_in_pips_rt: Optional[Decimal]
    breakeven_ir_pips_rt: Decimal
    ci_lower_pips_rt: Decimal
    working_margin_pips_rt: Decimal
    gap_vs_breakeven_pips_rt: Optional[Decimal]
    reject_rate: Decimal
    max_reject_rate: Decimal
    excess_cost_usd_vs_best_lp: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "book_id": self.book_id,
            "symbol": self.symbol,
            "verdict": self.verdict.value,
            "reason": self.reason,
            "round_trips_observed": self.round_trips_observed,
            "realized_all_in_pips_rt": (
                format(self.realized_all_in_pips_rt, "f")
                if self.realized_all_in_pips_rt is not None
                else None
            ),
            "breakeven_ir_pips_rt": format(self.breakeven_ir_pips_rt, "f"),
            "ci_lower_pips_rt": format(self.ci_lower_pips_rt, "f"),
            "working_margin_pips_rt": format(self.working_margin_pips_rt, "f"),
            "gap_vs_breakeven_pips_rt": (
                format(self.gap_vs_breakeven_pips_rt, "f")
                if self.gap_vs_breakeven_pips_rt is not None
                else None
            ),
            "reject_rate": format(self.reject_rate, "f"),
            "max_reject_rate": format(self.max_reject_rate, "f"),
            "excess_cost_usd_vs_best_lp": format(self.excess_cost_usd_vs_best_lp, "f"),
        }


@dataclass(frozen=True)
class AuditFindings:
    profile: str
    clock: ClockSpec
    total_events: int
    total_orders: int
    total_fills: int
    total_rejects: int
    total_cancels: int
    frozen_quote_blocks: int
    anomalies: Tuple[str, ...]
    lp_metrics: Tuple[LPMetrics, ...]
    ceiling_evaluations: Tuple[CeilingEvaluation, ...]
    total_realized_cost_usd: Decimal
    total_estimated_reject_opp_cost_usd: Decimal
    best_lp: Optional[str]
    worst_lp: Optional[str]
    estimated_monthly_leakage_vs_best_lp_usd: Decimal
    observation_span_days: Decimal
    limitations: Tuple[str, ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            "profile": self.profile,
            "clock": self.clock.to_dict(),
            "total_events": self.total_events,
            "total_orders": self.total_orders,
            "total_fills": self.total_fills,
            "total_rejects": self.total_rejects,
            "total_cancels": self.total_cancels,
            "frozen_quote_blocks": self.frozen_quote_blocks,
            "anomalies": list(self.anomalies),
            "lp_metrics": [lp.to_dict() for lp in self.lp_metrics],
            "ceiling_evaluations": [ce.to_dict() for ce in self.ceiling_evaluations],
            "total_realized_cost_usd": format(self.total_realized_cost_usd, "f"),
            "total_estimated_reject_opp_cost_usd": format(
                self.total_estimated_reject_opp_cost_usd, "f"
            ),
            "best_lp": self.best_lp,
            "worst_lp": self.worst_lp,
            "estimated_monthly_leakage_vs_best_lp_usd": format(
                self.estimated_monthly_leakage_vs_best_lp_usd, "f"
            ),
            "observation_span_days": format(self.observation_span_days, "f"),
            "limitations": list(self.limitations),
        }
