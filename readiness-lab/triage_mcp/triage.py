"""Run triage end to end, with no model involved.

    python -m triage_mcp.triage --list
    python -m triage_mcp.triage ALERT-1002
    python -m triage_mcp.triage --all
    python -m triage_mcp.triage ALERT-1002 --window-days 365 --json

Pipeline: read the alert's severity (set upstream by code) -> compute the
pattern -> apply the routing rules. The printed "skill input" is exactly what
the triage-playbook skill expects, so you can paste it into Claude Code.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from .config import Config, load_config
from .patterns import compute_pattern
from .routing import route_alert

DEFAULT_DB = Path(__file__).resolve().parent / "triage.db"


def db_path() -> Path:
    return Path(os.environ.get("TRIAGE_DB") or DEFAULT_DB)


def connect(path: str | os.PathLike | None = None) -> sqlite3.Connection:
    path = Path(path or db_path())
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {path}. Seed it first: python triage_mcp/seed_db.py")
    # read-only connection: nothing in triage may modify history
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def list_open_alerts(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute(
        "SELECT alert_id, alert_type, service, severity, fired_at, scenario FROM alerts "
        "WHERE status = 'open' ORDER BY alert_id"
    )
    keys = ("alert_id", "alert_type", "service", "severity", "fired_at", "scenario")
    return [dict(zip(keys, r)) for r in rows]


def triage_alert(con: sqlite3.Connection, alert_id: str, cfg: Config | None = None, window_days: int | None = None) -> dict:
    cfg = cfg or load_config()
    row = con.execute(
        "SELECT alert_id, alert_type, service, severity, fired_at FROM alerts WHERE alert_id = ? AND status = 'open'",
        (alert_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"No open alert with id {alert_id}")
    alert = dict(zip(("alert_id", "alert_type", "service", "severity", "fired_at"), row))
    try:
        pattern = compute_pattern(con, alert_id, window_days, cfg)
    except Exception as exc:  # the tool failing must route safely, not crash triage
        pattern = None
        alert["pattern_error"] = f"{type(exc).__name__}: {exc}"
    return {"alert": alert, "pattern": pattern, "routing": route_alert(alert["severity"], pattern, cfg)}


def render(result: dict) -> str:
    a, p, r = result["alert"], result["pattern"] or {}, result["routing"]
    lines = [
        f"=== {a['alert_id']}  {a['alert_type']}  ({a['service']})  severity={a['severity']} ===",
        f"route:  {r['route']}   (rule {r['rule']})",
        f"page human: {r['page_human']}   run diagnostic: {r['run_diagnostic']}",
        f"why:    {r['reason']}",
    ]
    if r["note"]:
        lines.append(f"note:   {r['note']}")
    lines += ["", "--- skill input (paste into Claude Code) ---",
              f"incident_type: {a['alert_type']}", f"severity: {a['severity']}", f"route: {r['route']}",
              f"match_count: {p.get('match_count')}", f"false_positive_rate: {p.get('false_positive_rate')}"]
    if p.get("status") == "ok":
        sig = "; ".join(f"{s['metric']} {s['current_change']:+.0%} (past median {s['typical_past_change']})"
                        for s in p["shared_signals"]) or "none"
        g = p["data_gaps"]
        lines.append(f"pattern_summary: signals: {sig}. gaps: current {g['current_gap_ratio']:.0%} missing, "
                     f"{g['matches_with_gaps']} matched past alert(s) with gaps. window_days={p['window_days']}.")
    else:
        lines.append("pattern_summary: (pattern data missing: "
                     f"{p.get('reason') or result['alert'].get('pattern_error') or 'tool failed'})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("alert_id", nargs="?")
    ap.add_argument("--all", action="store_true", help="triage every open alert")
    ap.add_argument("--list", action="store_true", help="list open alerts")
    ap.add_argument("--window-days", type=int)
    ap.add_argument("--db")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = ap.parse_args(argv)

    con = connect(args.db)
    if args.list:
        for a in list_open_alerts(con):
            print(f"{a['alert_id']}  {a['severity']:<7} {a['alert_type']:<30} {a['scenario']}")
        return 0
    ids = [a["alert_id"] for a in list_open_alerts(con)] if args.all else [args.alert_id]
    if not ids or ids == [None]:
        ap.error("give an alert id, or use --all / --list")
    for alert_id in ids:
        result = triage_alert(con, alert_id, window_days=args.window_days)
        print(json.dumps(result, indent=2) if args.json else render(result))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
