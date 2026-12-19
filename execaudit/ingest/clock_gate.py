"""Clock epoch, resolution, and uncertainty classification gate.

Prevents fabricated sub-second markouts on coarse, bar-only, or unknown clocks.
Copyright 2026 Apex Growth Systems LLC. AGPL-3.0-or-later.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Iterable, List, Optional, Tuple

from execaudit.models import ClockSource, ClockSpec, OrderEvent


def parse_timestamp_to_ns(raw: str) -> int:
    """Parse FIX UTC timestamp, ISO-8601 timestamp, or integer epoch ns/ms/s to epoch ns."""
    value = raw.strip()
    if not value:
        raise ValueError("Empty timestamp string")

    # Integer epoch handling (heuristic based on digit count)
    if value.isdigit() or (value.startswith("-") and value[1:].isdigit()):
        iv = int(value)
        av = abs(iv)
        if av >= 10**17:
            return iv  # nanoseconds
        if av >= 10**14:
            return iv * 1_000  # microseconds
        if av >= 10**11:
            return iv * 1_000_000  # milliseconds
        return iv * 1_000_000_000  # seconds

    # FIX format: YYYYMMDD-HH:MM:SS(.frac)
    if len(value) >= 17 and value[8] == "-" and value[11] == ":" and value[14] == ":":
        date_part = value[:8]
        time_part = value[9:]
        frac_ns = 0
        if "." in time_part:
            hms, frac = time_part.split(".", 1)
            frac_digits = "".join(ch for ch in frac if ch.isdigit())
            frac_ns = int((frac_digits + "000000000")[:9])
        else:
            hms = time_part
        dt = datetime.strptime(f"{date_part} {hms}", "%Y%m%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        )
        return int(dt.timestamp()) * 1_000_000_000 + frac_ns

    # ISO-8601 format
    iso = value[:-1] + "+00:00" if value.endswith("Z") else value
    if "." in iso:
        before_dot, after_dot = iso.split(".", 1)
        tz_idx = -1
        for sep in ("+", "-"):
            idx = after_dot.find(sep)
            if idx != -1:
                tz_idx = idx
                break
        if tz_idx != -1:
            frac_part = after_dot[:tz_idx]
            tz_part = after_dot[tz_idx:]
        else:
            frac_part = after_dot
            tz_part = "+00:00"
        frac_digits = "".join(ch for ch in frac_part if ch.isdigit())
        frac_ns = int((frac_digits + "000000000")[:9])
        dt = datetime.fromisoformat(before_dot + tz_part)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp()) * 1_000_000_000 + frac_ns

    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp()) * 1_000_000_000


def parse_decimal_strict(raw: str, field_name: str = "value") -> Decimal:
    """Parse decimal strictly from string; never passes through binary float."""
    text = raw.strip()
    if not text:
        raise ValueError(f"Empty decimal for {field_name}")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal {text!r} for {field_name}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal {text!r} for {field_name}")
    return dec


def infer_clock_spec(
    raw_timestamps: Iterable[str],
    declared_source: Optional[ClockSource] = None,
    calibrated: bool = False,
) -> ClockSpec:
    """Classify effective clock resolution from declared source and raw timestamps."""
    if declared_source is not None:
        note = "externally_calibrated" if calibrated else "declared_without_calibration_artifact"
        return ClockSpec(
            source=declared_source,
            calibrated=calibrated,
            uncertainty_note=note,
        )

    max_frac_digits = -1
    saw_any = False
    for raw in raw_timestamps:
        text = raw.strip()
        if not text:
            continue
        saw_any = True
        if text.isdigit():
            length = len(text)
            if length >= 18:
                max_frac_digits = max(max_frac_digits, 9)
            elif length >= 15:
                max_frac_digits = max(max_frac_digits, 6)
            elif length >= 12:
                max_frac_digits = max(max_frac_digits, 3)
            else:
                max_frac_digits = max(max_frac_digits, 0)
        elif "." in text:
            frac = text.split(".", 1)[1]
            digits = []
            for ch in frac:
                if ch.isdigit():
                    digits.append(ch)
                else:
                    break
            max_frac_digits = max(max_frac_digits, len(digits))
        else:
            max_frac_digits = max(max_frac_digits, 0)

    if not saw_any:
        return ClockSpec(
            source=ClockSource.UNKNOWN,
            calibrated=False,
            uncertainty_note="no_timestamps_observed",
        )
    if max_frac_digits >= 7:
        return ClockSpec(
            source=ClockSource.EXCHANGE_NS,
            calibrated=calibrated,
            uncertainty_note="inferred_from_sub_microsecond_digits_uncalibrated",
        )
    if max_frac_digits >= 3:
        return ClockSpec(
            source=ClockSource.DROPCOPY_MS,
            calibrated=calibrated,
            uncertainty_note="inferred_from_millisecond_digits_uncalibrated",
        )
    return ClockSpec(
        source=ClockSource.BROKER_SEC,
        calibrated=calibrated,
        uncertainty_note="inferred_from_second_level_timestamps_uncalibrated",
    )


def validate_event_timestamps(events: List[OrderEvent]) -> Tuple[List[str], bool]:
    """Detect duplicate event IDs, reversed timestamps per order, and zero epochs."""
    anomalies: List[str] = []
    seen_ids = set()
    last_ts_by_order = {}
    has_reversed = False

    for ev in events:
        if ev.event_id in seen_ids:
            anomalies.append(f"duplicate_event_id:{ev.event_id}")
        else:
            seen_ids.add(ev.event_id)

        if ev.timestamp_ns <= 0:
            anomalies.append(f"invalid_epoch_timestamp:{ev.event_id}")

        prev = last_ts_by_order.get(ev.cl_ord_id)
        if prev is not None and ev.timestamp_ns < prev:
            anomalies.append(
                f"reversed_timestamp:{ev.cl_ord_id}:{ev.event_id}:{ev.timestamp_ns}<{prev}"
            )
            has_reversed = True
        last_ts_by_order[ev.cl_ord_id] = ev.timestamp_ns

    return anomalies, has_reversed
