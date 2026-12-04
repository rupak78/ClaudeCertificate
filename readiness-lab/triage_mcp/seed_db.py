"""Create and seed the SQLite database behind the triage simulator.

Run from readiness-lab/:
    python triage_mcp/seed_db.py                 # writes triage_mcp/triage.db
    python triage_mcp/seed_db.py --db /tmp/x.db  # somewhere else

The seed is fixed, so every run produces identical data. All data is invented.

Schema
  alerts     one row per alert. status='resolved' rows are history, with a
             confirmed outcome and an is_false_positive flag. status='open'
             rows are the incoming alerts you triage in the demo.
  telemetry  samples for the 2 hours before each alert, one every 5 minutes,
             linked by alert_id. value NULL marks a gap. An alert with no
             telemetry rows at all simulates a telemetry feed that is down.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DB = HERE / "triage.db"
AS_OF = datetime(2026, 12, 1, tzinfo=timezone.utc)
SAMPLES = 24  # 2 hours at 5-minute intervals
rng = random.Random(42)

# Baselines per metric, used to build the series.
BASE = {
    "db_active_connections": 120.0,
    "p95_latency_ms": 180.0,
    "disk_used_pct": 62.0,
    "log_lines_per_s": 900.0,
    "http_5xx_rate": 0.4,
    "deploys_last_hour": 0.0,
}

# Each profile is how metrics move before the alert: {metric: fractional rise at the end}.
PROFILES = {
    "pool_leak": {"db_active_connections": 0.45, "p95_latency_ms": 0.60},
    "batch_spike": {"db_active_connections": 0.25},
    "log_rotation_lag": {"disk_used_pct": 0.22},
    "debug_logging": {"disk_used_pct": 0.30, "log_lines_per_s": 1.50},
    "bad_config_push": {"http_5xx_rate": 6.0, "deploys_last_hour": 1.0},
    "probe_misconfig": {"http_5xx_rate": 2.0},
}

# (alert_type, service, profile, outcome, root_cause, count, days_ago_range)
PLAN = [
    ("db_connection_pool_exhausted", "orders-api", "pool_leak", "confirmed_incident", "connection leak after deploy", 7, (8, 170)),
    ("db_connection_pool_exhausted", "orders-api", "batch_spike", "false_positive", "nightly batch spike", 2, (20, 160)),
    ("disk_usage_high", "log-ingest", "log_rotation_lag", "false_positive", "log rotation lag", 7, (5, 175)),
    ("disk_usage_high", "log-ingest", "debug_logging", "confirmed_incident", "runaway debug logging", 2, (30, 150)),
    ("http_5xx_rate_high", "checkout-web", "bad_config_push", "confirmed_incident", "bad config push", 3, (10, 120)),
    ("http_5xx_rate_high", "checkout-web", "probe_misconfig", "false_positive", "synthetic probe misconfigured", 1, (40, 90)),
    # older than the default 180-day window: only visible with a wider window_days
    ("disk_usage_high", "log-ingest", "log_rotation_lag", "false_positive", "log rotation lag", 2, (200, 300)),
]


def series(metric: str, rise: float, gap_prob: float = 0.0) -> list[float | None]:
    """Flat baseline for the first hour, then a ramp to baseline*(1+rise), with noise."""
    base = BASE[metric]
    out: list[float | None] = []
    for i in range(SAMPLES):
        ramp = max(0.0, (i - 11) / (SAMPLES - 12))  # starts rising after ~1 hour
        if base == 0.0:
            value = rise * ramp
        else:
            value = base * (1 + rise * ramp) * (1 + rng.uniform(-0.03, 0.03))
        out.append(None if rng.random() < gap_prob else round(value, 2))
    return out


def telemetry(profile: str, gap_prob: float = 0.0) -> dict[str, list[float | None]]:
    rises = PROFILES[profile]
    # always include the profile's metrics plus one unrelated, flat metric
    metrics = dict(rises)
    for extra in ("p95_latency_ms", "deploys_last_hour"):
        metrics.setdefault(extra, 0.0)
    return {m: series(m, r, gap_prob) for m, r in sorted(metrics.items())}


def build_past() -> list[dict]:
    incidents = []
    for alert_type, service, profile, outcome, cause, count, (lo, hi) in PLAN:
        for k in range(count):
            fired = AS_OF - timedelta(days=rng.randint(lo, hi), minutes=rng.randint(0, 1439))
            gap = 0.35 if (k == 0 and profile in ('pool_leak', 'log_rotation_lag')) else 0.0  # patchy telemetry, on purpose
            incidents.append(
                {
                    "alert_type": alert_type,
                    "service": service,
                    "fired_at": fired.strftime("%Y-%m-%dT%H:%M:00Z"),
                    "outcome": outcome,
                    "root_cause": cause,
                    "telemetry_before": telemetry(profile, gap),
                }
            )
    incidents.sort(key=lambda r: r["fired_at"])
    for n, inc in enumerate(incidents, 1):
        inc["incident_id"] = f"INC-{n:04d}"
    return [{"incident_id": i.pop("incident_id"), **i} for i in incidents]


def build_current() -> list[dict]:
    """One sample alert per routing path, so each rule can be demonstrated."""
    fired = AS_OF.strftime("%Y-%m-%dT%H:%M:00Z")
    return [
        {
            "alert_id": "ALERT-1001",
            "scenario": "medium severity, looks like past confirmed leaks -> human + diagnostic (rule 3)",
            "alert_type": "db_connection_pool_exhausted",
            "service": "orders-api",
            "severity": "medium",
            "fired_at": fired,
            "telemetry_before": telemetry("pool_leak"),
        },
        {
            "alert_id": "ALERT-1002",
            "scenario": "medium severity, history is mostly false alarms -> diagnostic only (rule 2)",
            "alert_type": "disk_usage_high",
            "service": "log-ingest",
            "severity": "medium",
            "fired_at": fired,
            "telemetry_before": telemetry("log_rotation_lag"),
        },
        {
            "alert_id": "ALERT-1003",
            "scenario": "high severity -> human + diagnostic regardless of history (rule 1)",
            "alert_type": "http_5xx_rate_high",
            "service": "checkout-web",
            "severity": "high",
            "fired_at": fired,
            "telemetry_before": telemetry("bad_config_push"),
        },
        {
            "alert_id": "ALERT-1006",
            "scenario": "medium severity, only 3 similar past alerts -> diagnostic only (rule 2, too little history)",
            "alert_type": "http_5xx_rate_high",
            "service": "checkout-web",
            "severity": "medium",
            "fired_at": fired,
            "telemetry_before": telemetry("bad_config_push"),
        },
        {
            "alert_id": "ALERT-1007",
            "scenario": "medium severity, this alert's own telemetry has gaps; pattern still computes and reports the gaps",
            "alert_type": "db_connection_pool_exhausted",
            "service": "orders-api",
            "severity": "medium",
            "fired_at": fired,
            "telemetry_before": telemetry("pool_leak", gap_prob=0.35),
        },
        {
            "alert_id": "ALERT-1004",
            "scenario": "new alert type, zero history (valid data, not missing) -> diagnostic only (rule 2)",
            "alert_type": "cache_eviction_spike",
            "service": "session-cache",
            "severity": "low",
            "fired_at": fired,
            "telemetry_before": {"cache_evictions_per_s": series("db_active_connections", 0.8)},
        },
        {
            "alert_id": "ALERT-1005",
            "scenario": "telemetry feed down, pattern cannot be computed -> human + diagnostic (rule 1, fail safe)",
            "alert_type": "db_connection_pool_exhausted",
            "service": "orders-api",
            "severity": "low",
            "fired_at": fired,
            "telemetry_before": None,
        },
    ]


SCHEMA = """
CREATE TABLE alerts (
    alert_id          TEXT PRIMARY KEY,
    alert_type        TEXT NOT NULL,
    service           TEXT NOT NULL,
    severity          TEXT,                -- set by upstream code for open alerts
    fired_at          TEXT NOT NULL,       -- ISO 8601 UTC
    status            TEXT NOT NULL CHECK (status IN ('resolved', 'open')),
    outcome           TEXT CHECK (outcome IN ('confirmed_incident', 'false_positive')),
    is_false_positive INTEGER CHECK (is_false_positive IN (0, 1)),
    root_cause        TEXT,
    scenario          TEXT                 -- demo hint for open alerts
);
CREATE TABLE telemetry (
    alert_id              TEXT NOT NULL REFERENCES alerts(alert_id),
    metric                TEXT NOT NULL,
    minutes_before_alert  INTEGER NOT NULL,  -- 115, 110, ... 0
    value                 REAL,              -- NULL = gap
    PRIMARY KEY (alert_id, metric, minutes_before_alert)
);
CREATE INDEX idx_alerts_type_time ON alerts(alert_type, status, fired_at);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def seed(db_path: Path | str = DEFAULT_DB) -> dict:
    """(Re)create the database at db_path. Returns row counts."""
    global rng
    rng = random.Random(42)  # reset so repeated calls give identical data
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    with con:
        con.executescript(SCHEMA)
        con.execute("INSERT INTO meta VALUES ('as_of', ?)", (AS_OF.strftime("%Y-%m-%dT%H:%M:00Z"),))
        rows = [(p, "resolved") for p in build_past()] + [(c, "open") for c in build_current()]
        for rec, status in rows:
            aid = rec.get("incident_id") or rec["alert_id"]
            outcome = rec.get("outcome")
            con.execute(
                "INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?,?)",
                (aid, rec["alert_type"], rec["service"], rec.get("severity"), rec["fired_at"], status,
                 outcome, None if outcome is None else int(outcome == "false_positive"),
                 rec.get("root_cause"), rec.get("scenario")),
            )
            for metric, values in (rec.get("telemetry_before") or {}).items():
                con.executemany(
                    "INSERT INTO telemetry VALUES (?,?,?,?)",
                    [(aid, metric, (SAMPLES - 1 - i) * 5, v) for i, v in enumerate(values)],
                )
    counts = {
        "resolved_alerts": con.execute("SELECT COUNT(*) FROM alerts WHERE status='resolved'").fetchone()[0],
        "open_alerts": con.execute("SELECT COUNT(*) FROM alerts WHERE status='open'").fetchone()[0],
        "telemetry_samples": con.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0],
    }
    con.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite file to (re)create")
    args = parser.parse_args()
    counts = seed(args.db)
    print(f"Seeded {args.db}: {counts}")


if __name__ == "__main__":
    main()
