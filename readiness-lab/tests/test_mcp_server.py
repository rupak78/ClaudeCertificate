"""Start the MCP server as a real subprocess over stdio and call its tools.

This is the same path Claude Code uses, so it proves the registration works
independently of any model. Skipped if the mcp package is not installed.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

LAB = Path(__file__).resolve().parents[1]
SERVER = LAB / "triage_mcp" / "server.py"


def call(db, tool=None, args=None):
    """Return (tool names, parsed result of `tool`) from a fresh server process."""
    params = StdioServerParameters(
        command=sys.executable, args=[str(SERVER)], cwd=str(LAB),
        env={**os.environ, "TRIAGE_DB": str(db)},
    )

    async def go():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = sorted(t.name for t in (await session.list_tools()).tools)
                if tool is None:
                    return names, None
                res = await asyncio.wait_for(session.call_tool(tool, args or {}), 30)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                return names, getattr(res, "structured_content", None) or getattr(res, "structuredContent", None) or json.loads(text)

    return asyncio.run(asyncio.wait_for(go(), 60))


def test_server_connects_and_lists_only_read_only_tools(db_file):
    names, _ = call(db_file)
    assert names == ["get_pattern_summary", "list_open_alerts"]


def test_list_open_alerts_tool(db_file):
    _, result = call(db_file, "list_open_alerts")
    assert result["status"] == "ok" and len(result["alerts"]) == 7


def test_pattern_tool_returns_compact_summary(db_file):
    _, p = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-1002"})
    assert p["status"] == "ok" and p["match_count"] >= 5 and p["false_positive_rate"] >= 0.5


def test_pattern_tool_window_argument(db_file):
    _, narrow = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-1002", "window_days": 60})
    _, wide = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-1002", "window_days": 365})
    assert narrow["match_count"] < wide["match_count"]


def test_pattern_tool_zero_matches_vs_missing(db_file):
    _, zero = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-1004"})
    _, missing = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-1005"})
    assert zero["status"] == "ok" and zero["match_count"] == 0
    assert missing["status"] == "no_data"


def test_pattern_tool_errors_are_data_not_crashes(db_file):
    _, bad = call(db_file, "get_pattern_summary", {"alert_id": "ALERT-9999"})
    assert bad["status"] == "error" and "Unknown alert_id" in bad["error"]


def test_missing_database_reported_not_crashed(tmp_path):
    names, result = call(tmp_path / "absent.db", "list_open_alerts")
    assert "list_open_alerts" in names
    assert result["status"] == "error" and "seed_db.py" in result["error"]
