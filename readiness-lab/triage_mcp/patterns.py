"""Pattern matching over the SQLite alert history. Pure code, no model.

compute_pattern() answers: "have we seen an alert like this before, and what
turned out to be true?" It returns a compact summary, never raw telemetry, so
only a few hundred tokens ever reach the agent.

How a match is decided
  1. Candidates: resolved alerts of the same alert_type fired inside the
     window (window_days before this alert).
  2. Each alert is reduced to one number per metric: how much the metric rose
     in the last 15 minutes compared with the first hour of the 2-hour window
     ("change", relative to the early level).
  3. Similarity = mean, over every metric that moved in either alert
     (|change| >= 0.1), of 1 - |a - b| / max(|a|, |b|). A metric that moved
     in one alert but was never recorded in the other scores 0. A metric
     that is unusable in either alert because of telemetry gaps is left out
     of the comparison (not scored as a mismatch) and reported in data_gaps.
  4. A candidate is a match when similarity >= min_similarity.
"""

from __future__ import annotations

import sqlite3
import statistics
from datetime import datetime, timedelta, timezone

from .config import Config, load_config

EARLY_MIN_BEFORE = 60      # samples at >= 60 minutes before the alert are the baseline
LATE_MAX_BEFORE = 10       # samples at <= 10 minutes before the alert are "now"
MIN_EARLY_SAMPLES = 3
MIN_LATE_SAMPLES = 2
LEVEL_FLOOR = 0.1          # avoids dividing by ~0 for metrics that sit at 0
ACTIVE = 0.1               # |change| below this counts as flat
TOP_OUTCOMES = 5


def _parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _load_telemetry(con: sqlite3.Connection, alert_ids: list[str]) -> dict[str, dict[str, dict[int, float | None]]]:
    out: dict[str, dict[str, dict[int, float | None]]] = {a: {} for a in alert_ids}
    if not alert_ids:
        return out
    marks = ",".join("?" * len(alert_ids))
    rows = con.execute(
        f"SELECT alert_id, metric, minutes_before_alert, value FROM telemetry WHERE alert_id IN ({marks})",
        alert_ids,
    )
    for alert_id, metric, minutes, value in rows:
        out[alert_id].setdefault(metric, {})[minutes] = value
    return out


def _features(series_by_metric: dict[str, dict[int, float | None]]) -> tuple[dict[str, float], list[str], float, int]:
    """Return (change per usable metric, unusable metrics, gap ratio, sample count)."""
    changes: dict[str, float] = {}
    unusable: list[str] = []
    total = gaps = 0
    for metric, samples in series_by_metric.items():
        total += len(samples)
        gaps += sum(1 for v in samples.values() if v is None)
        early = [v for m, v in samples.items() if m >= EARLY_MIN_BEFORE and v is not None]
        late = [v for m, v in samples.items() if m <= LATE_MAX_BEFORE and v is not None]
        if len(early) < MIN_EARLY_SAMPLES or len(late) < MIN_LATE_SAMPLES:
            unusable.append(metric)
            continue
        early_level = statistics.fmean(early)
        changes[metric] = (statistics.fmean(late) - early_level) / max(abs(early_level), LEVEL_FLOOR)
    return changes, sorted(unusable), (gaps / total if total else 0.0), total


def _similarity(current: dict[str, float], past: dict[str, float], skip: set[str]) -> float:
    active = {m for m, v in current.items() if abs(v) >= ACTIVE} | {m for m, v in past.items() if abs(v) >= ACTIVE}
    active -= skip
    if not active:
        return 0.0  # nothing moved in either alert: no evidence of a shared pattern
    scores = []
    for metric in active:
        if metric not in current or metric not in past:
            scores.append(0.0)
            continue
        a, b = current[metric], past[metric]
        scores.append(max(0.0, 1 - abs(a - b) / max(abs(a), abs(b), 1e-9)))
    return statistics.fmean(scores)


def compute_pattern(
    con: sqlite3.Connection,
    alert_id: str,
    window_days: int | None = None,
    cfg: Config | None = None,
) -> dict:
    """Summarise how similar past alerts turned out.

    Raises ValueError for an unknown alert_id. Everything else is reported in
    the returned dict, so a caller can tell "no matches" (status "ok",
    match_count 0) from "cannot compute" (status "no_data").
    """
    cfg = cfg or load_config()
    window = int(window_days if window_days is not None else cfg.window_days)
    if window <= 0:
        raise ValueError("window_days must be positive")

    row = con.execute("SELECT alert_type, fired_at FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown alert_id: {alert_id}")
    alert_type, fired_at = row

    base = {"alert_id": alert_id, "alert_type": alert_type, "window_days": window, "min_similarity": cfg.min_similarity}

    current_series = _load_telemetry(con, [alert_id])[alert_id]
    current, unusable_now, gap_now, n_now = _features(current_series)
    if not current:
        return {
            **base,
            "status": "no_data",
            "reason": "no usable telemetry for this alert" if n_now else "no telemetry recorded for this alert",
            "match_count": None,
            "false_positive_rate": None,
            "data_gaps": {"current_gap_ratio": gap_now if n_now else None, "unusable_metrics": unusable_now},
        }

    cutoff = (_parse(fired_at) - timedelta(days=window)).strftime("%Y-%m-%dT%H:%M:%SZ")
    candidates = con.execute(
        """SELECT alert_id, fired_at, outcome, is_false_positive, root_cause FROM alerts
           WHERE status = 'resolved' AND alert_type = ? AND fired_at >= ? AND fired_at < ? AND alert_id != ?
           ORDER BY fired_at DESC""",
        (alert_type, cutoff, fired_at, alert_id),
    ).fetchall()
    past_series = _load_telemetry(con, [c[0] for c in candidates])

    matches = []
    gappy_matches = 0
    for cand_id, cand_fired, outcome, is_fp, cause in candidates:
        past, unusable_past, gap_past, _ = _features(past_series[cand_id])
        sim = _similarity(current, past, set(unusable_now) | set(unusable_past))
        if gap_past > 0:
            gappy_matches += sim >= cfg.min_similarity
        if sim >= cfg.min_similarity:
            matches.append({"incident_id": cand_id, "fired_at": cand_fired, "outcome": outcome,
                            "is_false_positive": bool(is_fp), "root_cause": cause,
                            "similarity": round(sim, 2), "_changes": past})

    match_count = len(matches)
    fp_count = sum(m["is_false_positive"] for m in matches)

    shared = []
    for metric, change in sorted(current.items()):
        if abs(change) < ACTIVE:
            continue
        past_changes = [m["_changes"][metric] for m in matches if metric in m["_changes"]]
        same_direction = sum(1 for v in past_changes if abs(v) >= ACTIVE and (v > 0) == (change > 0))
        shared.append({
            "metric": metric,
            "current_change": round(change, 2),
            "typical_past_change": round(statistics.median(past_changes), 2) if past_changes else None,
            "matches_with_same_signal": same_direction,
        })

    matches.sort(key=lambda m: m["similarity"], reverse=True)
    for m in matches:
        del m["_changes"]

    return {
        **base,
        "status": "ok",
        "candidates_in_window": len(candidates),
        "match_count": match_count,
        "false_positive_count": fp_count,
        # None only when there is nothing to compute a rate from (zero matches)
        "false_positive_rate": round(fp_count / match_count, 3) if match_count else None,
        "mean_similarity": round(statistics.fmean(m["similarity"] for m in matches), 2) if matches else None,
        "past_outcomes": matches[:TOP_OUTCOMES],
        "shared_signals": shared,
        "data_gaps": {
            "current_gap_ratio": round(gap_now, 2),
            "unusable_metrics": unusable_now,
            "matches_with_gaps": gappy_matches,
        },
    }
