"""Whole pipeline (severity -> pattern -> route) on a temp database, plus the CLI."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from triage_mcp.triage import connect, list_open_alerts, triage_alert

LAB = Path(__file__).resolve().parents[1]

EXPECTED = {  # alert_id -> (rule, route)
    "ALERT-1001": (3, "human_and_diagnostic"),
    "ALERT-1002": (2, "diagnostic_only"),
    "ALERT-1003": (1, "human_and_diagnostic"),   # high severity
    "ALERT-1004": (2, "diagnostic_only"),        # zero matches
    "ALERT-1005": (1, "human_and_diagnostic"),   # telemetry missing
    "ALERT-1006": (2, "diagnostic_only"),        # < 5 matches
    "ALERT-1007": (3, "human_and_diagnostic"),   # gaps, still enough evidence
}


@pytest.mark.parametrize("alert_id", sorted(EXPECTED))
def test_each_scenario_takes_its_documented_route(con, alert_id):
    rule, route = EXPECTED[alert_id]
    r = triage_alert(con, alert_id)["routing"]
    assert (r["rule"], r["route"]) == (rule, route)


def test_every_route_and_rule_is_demonstrated(con):
    rules = {triage_alert(con, a["alert_id"])["routing"]["rule"] for a in list_open_alerts(con)}
    assert rules == {1, 2, 3}


def test_pattern_tool_failure_routes_safely(con, monkeypatch):
    import triage_mcp.triage as t

    def boom(*a, **k):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(t, "compute_pattern", boom)
    result = triage_alert(con, "ALERT-1002")  # would be diagnostic_only if the tool worked
    assert result["pattern"] is None
    assert "database is locked" in result["alert"]["pattern_error"]
    assert result["routing"]["rule"] == 1 and result["routing"]["page_human"] is True


def test_unknown_open_alert_rejected(con):
    with pytest.raises(ValueError):
        triage_alert(con, "INC-0001")  # resolved history, not an open alert


def test_connection_is_read_only(db_file):
    import sqlite3

    c = connect(db_file)
    with pytest.raises(sqlite3.OperationalError):
        c.execute("DELETE FROM alerts")
    c.close()


def test_missing_database_gives_actionable_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="seed_db.py"):
        connect(tmp_path / "nope.db")


def run_cli(db_file, *args):
    return subprocess.run(
        [sys.executable, "-m", "triage_mcp.triage", "--db", str(db_file), *args],
        capture_output=True, text=True, cwd=LAB, timeout=30,
    )


def test_cli_prints_route_and_skill_input(db_file):
    res = run_cli(db_file, "ALERT-1002")
    assert res.returncode == 0, res.stderr
    assert "diagnostic_only" in res.stdout and "skill input" in res.stdout
    assert "false_positive_rate:" in res.stdout and "History suggests" in res.stdout


def test_cli_json_and_all(db_file):
    res = run_cli(db_file, "ALERT-1005", "--json")
    assert json.loads(res.stdout)["routing"]["rule"] == 1
    res = run_cli(db_file, "--all")
    assert res.stdout.count("===") == 14  # two per alert header, seven alerts


def test_seed_script_cli(tmp_path):
    out = tmp_path / "cli.db"
    res = subprocess.run([sys.executable, "triage_mcp/seed_db.py", "--db", str(out)],
                         capture_output=True, text=True, cwd=LAB, timeout=30)
    assert res.returncode == 0 and out.exists() and "open_alerts" in res.stdout
