"""Read-only MCP server over the triage SQLite database.

Tools
  list_open_alerts()                          which alerts are waiting for triage
  get_pattern_summary(alert_id, window_days)  how similar past alerts turned out

The matching happens in Python (patterns.py). The model only sees the compact
summary. There is deliberately no routing tool and no write tool: severity and
route are computed upstream by code, and nothing here can change history.

Run (stdio, as Claude Code does):  python triage_mcp/server.py
Env: TRIAGE_DB (database file), TRIAGE_CONFIG (config.json override)
"""

from __future__ import annotations

import sys
from pathlib import Path

# allow `python triage_mcp/server.py` as well as `python -m triage_mcp.server`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from triage_mcp.config import load_config
from triage_mcp.patterns import compute_pattern
from triage_mcp.triage import connect, list_open_alerts as _list_open_alerts

mcp = _Server("triage-sim")


@mcp.tool()
def list_open_alerts() -> dict:
    """List alerts waiting for triage, with the severity assigned upstream by code.

    Read-only. Call this first to find an alert_id. Does not return pattern data.
    """
    try:
        con = connect()
        try:
            return {"status": "ok", "alerts": _list_open_alerts(con)}
        finally:
            con.close()
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}


@mcp.tool()
def get_pattern_summary(alert_id: str, window_days: int | None = None) -> dict:
    """Summarise how similar PAST alerts of the same type turned out.

    Read-only. Matching is done in code over the alert history and the
    telemetry recorded before each alert. Returns a compact summary:
    match_count, false_positive_rate (null when match_count is 0),
    past_outcomes (top matches with confirmed root cause), shared_signals,
    and data_gaps. status is "ok", "no_data" (telemetry missing) or "error".
    A match_count of 0 with status "ok" means no similar history, not a failure.

    Args:
        alert_id: id of an open alert, for example ALERT-1002.
        window_days: how far back to look; defaults to the value in config.json.
    """
    try:
        con = connect()
        try:
            return compute_pattern(con, alert_id, window_days, load_config())
        finally:
            con.close()
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}", "match_count": None,
                "false_positive_rate": None}


if __name__ == "__main__":
    mcp.run()
