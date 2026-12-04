"""Deterministic routing rules. Plain Python, no model, fully unit tested.

First matching rule wins:

  1. severity is high, OR severity is unknown, OR the pattern data is missing,
     failed or malformed                       -> human + diagnostic
  2. match_count < min_match_count OR
     false_positive_rate >= threshold          -> diagnostic only, with a verify note
  3. otherwise                                 -> human + diagnostic

"Never fall through silently": every input that is not clearly valid is sent
to rule 1 (the cautious route) with a reason that says why. Python's
`None >= 0.5` raises and `float('nan') >= 0.5` is just False, so both are
checked explicitly rather than trusted to a comparison.

Zero matches is valid data (status "ok", match_count 0). It goes to rule 2,
not rule 1, because there is simply not enough history to trust.
"""

from __future__ import annotations

import math
from typing import Any

from .config import Config, load_config

HUMAN_AND_DIAGNOSTIC = "human_and_diagnostic"
DIAGNOSTIC_ONLY = "diagnostic_only"

VERIFY_NOTE = (
    "History suggests this may be a false alarm. Verify carefully before closing it: "
    "similar past alerts were often harmless, but this one has not been confirmed."
)


def _decision(route: str, rule: int, reason: str, note: str | None = None) -> dict:
    return {
        "route": route,
        "page_human": route == HUMAN_AND_DIAGNOSTIC,
        "run_diagnostic": True,
        "rule": rule,
        "reason": reason,
        "note": note,
    }


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_rate(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and 0 <= value <= 1
    )


def route_alert(severity: Any, pattern: Any, cfg: Config | None = None) -> dict:
    """Decide the route for one alert.

    severity: the severity string computed upstream by code (never by the model).
    pattern:  the dict from compute_pattern(), or None if the tool failed.
    """
    cfg = cfg or load_config()
    sev = severity.strip().lower() if isinstance(severity, str) else None

    # ---- rule 1: high severity, or anything we cannot trust -> cautious route
    if sev in cfg.high_severities:
        return _decision(HUMAN_AND_DIAGNOSTIC, 1, f"severity is {sev}")
    if sev not in cfg.known_severities:
        return _decision(HUMAN_AND_DIAGNOSTIC, 1, f"severity is missing or unknown ({severity!r}); failing safe")
    if not isinstance(pattern, dict):
        return _decision(HUMAN_AND_DIAGNOSTIC, 1, "pattern tool failed or returned nothing; failing safe")
    if pattern.get("status") != "ok":
        why = pattern.get("reason") or pattern.get("error") or f"status {pattern.get('status')!r}"
        return _decision(HUMAN_AND_DIAGNOSTIC, 1, f"pattern data unavailable ({why}); failing safe")
    match_count = pattern.get("match_count")
    if not _is_count(match_count):
        return _decision(HUMAN_AND_DIAGNOSTIC, 1, f"match_count is missing or invalid ({match_count!r}); failing safe")
    fp_rate = pattern.get("false_positive_rate")
    if match_count > 0 and not _is_rate(fp_rate):
        return _decision(
            HUMAN_AND_DIAGNOSTIC, 1,
            f"false_positive_rate is missing or invalid ({fp_rate!r}) although there are {match_count} matches; failing safe",
        )

    # ---- rule 2: weak history, or history says false alarm -> diagnostic only
    if match_count < cfg.min_match_count:
        return _decision(
            DIAGNOSTIC_ONLY, 2,
            f"only {match_count} similar past alert(s), fewer than {cfg.min_match_count}; history is too thin to trust",
            VERIFY_NOTE,
        )
    if fp_rate >= cfg.false_positive_rate_threshold:
        return _decision(
            DIAGNOSTIC_ONLY, 2,
            f"false_positive_rate {fp_rate:.0%} is at or above {cfg.false_positive_rate_threshold:.0%} over {match_count} matches",
            VERIFY_NOTE,
        )

    # ---- rule 3: usually a real incident
    return _decision(
        HUMAN_AND_DIAGNOSTIC, 3,
        f"{match_count} matches with false_positive_rate {fp_rate:.0%}: usually a real incident",
    )
