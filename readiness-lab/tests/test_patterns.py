"""Pattern matching against a seeded temp SQLite database."""

import sqlite3

import pytest

from triage_mcp.config import Config
from triage_mcp.patterns import compute_pattern
from triage_mcp.seed_db import seed


def test_seed_is_deterministic(tmp_path):
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    assert seed(a) == seed(b)
    dump = lambda p: list(sqlite3.connect(p).iterdump())
    assert dump(a) == dump(b)


def test_seed_schema_and_counts(con):
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"alerts", "telemetry", "meta"} <= tables
    assert con.execute("SELECT COUNT(*) FROM alerts WHERE status='open'").fetchone()[0] == 7
    # resolved alerts always carry an outcome and a flag consistent with it
    bad = con.execute(
        "SELECT COUNT(*) FROM alerts WHERE status='resolved' AND "
        "(outcome IS NULL OR is_false_positive != (outcome = 'false_positive'))"
    ).fetchone()[0]
    assert bad == 0
    # telemetry is linked to alerts
    orphans = con.execute("SELECT COUNT(*) FROM telemetry WHERE alert_id NOT IN (SELECT alert_id FROM alerts)").fetchone()[0]
    assert orphans == 0


def test_seed_contains_gaps_and_a_telemetry_less_alert(con):
    assert con.execute("SELECT COUNT(*) FROM telemetry WHERE value IS NULL").fetchone()[0] > 0
    assert con.execute("SELECT COUNT(*) FROM telemetry WHERE alert_id = 'ALERT-1005'").fetchone()[0] == 0


def test_low_false_positive_rate_with_enough_matches(con):
    p = compute_pattern(con, "ALERT-1001")
    assert p["status"] == "ok"
    assert p["match_count"] >= 5 and p["false_positive_rate"] == 0.0
    assert all(o["outcome"] == "confirmed_incident" for o in p["past_outcomes"])
    assert {s["metric"] for s in p["shared_signals"]} == {"db_active_connections", "p95_latency_ms"}


def test_high_false_positive_rate(con):
    p = compute_pattern(con, "ALERT-1002")
    assert p["match_count"] >= 5 and p["false_positive_rate"] >= 0.5
    assert p["false_positive_count"] == round(p["false_positive_rate"] * p["match_count"])


def test_fewer_than_five_matches(con):
    p = compute_pattern(con, "ALERT-1006")
    assert 0 < p["match_count"] < 5


def test_zero_matches_is_ok_status_with_null_rate(con):
    p = compute_pattern(con, "ALERT-1004")
    assert p["status"] == "ok"
    assert p["match_count"] == 0 and p["false_positive_rate"] is None
    assert p["candidates_in_window"] == 0 and p["past_outcomes"] == []


def test_no_telemetry_is_no_data_not_zero_matches(con):
    p = compute_pattern(con, "ALERT-1005")
    assert p["status"] == "no_data"
    assert p["match_count"] is None and p["false_positive_rate"] is None


def test_gaps_are_reported_and_do_not_break_matching(con):
    p = compute_pattern(con, "ALERT-1007")
    assert p["status"] == "ok" and p["match_count"] >= 5
    assert p["data_gaps"]["current_gap_ratio"] > 0.1
    assert p["data_gaps"]["matches_with_gaps"] >= 1


def test_window_days_is_configurable(con):
    narrow = compute_pattern(con, "ALERT-1002", window_days=60)
    default = compute_pattern(con, "ALERT-1002")
    wide = compute_pattern(con, "ALERT-1002", window_days=365)
    assert narrow["match_count"] < default["match_count"] < wide["match_count"]
    assert wide["window_days"] == 365


def test_min_similarity_is_configurable(con):
    strict = compute_pattern(con, "ALERT-1001", cfg=Config(min_similarity=0.999))
    assert strict["match_count"] < compute_pattern(con, "ALERT-1001")["match_count"]


def test_dissimilar_alerts_of_same_type_are_not_matched(con):
    # batch_spike past alerts share the alert type with ALERT-1001 but a different shape
    p = compute_pattern(con, "ALERT-1001")
    assert p["candidates_in_window"] > p["match_count"]
    assert all(o["root_cause"] == "connection leak after deploy" for o in p["past_outcomes"])


def test_unknown_alert_raises(con):
    with pytest.raises(ValueError, match="Unknown alert_id"):
        compute_pattern(con, "ALERT-9999")


def test_invalid_window_raises(con):
    with pytest.raises(ValueError):
        compute_pattern(con, "ALERT-1001", window_days=0)


def test_summary_is_compact(con):
    import json

    assert len(json.dumps(compute_pattern(con, "ALERT-1001"))) < 3000
