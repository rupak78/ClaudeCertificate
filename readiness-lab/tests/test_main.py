"""Orchestrator tests. The agent is replaced by a fake runner: no API key, no network."""

import asyncio
import json

import pytest

import main
from triage_mcp.triage import triage_alert


def good(severity="medium", route="diagnostic_only", **over):
    out = {"severity": severity, "route": route, "route_reason": "because", "differences": ["x"],
           "confidence": "medium", "confidence_why": "ok", "uncertainties": []}
    out.update(over)
    return out


def fake(output, meta=None, exc=None):
    async def runner(prompt):
        runner.prompt = prompt
        if exc:
            raise exc
        return {"output": output, "meta": meta or {}}
    return runner


def run(alert, runner, con, tmp_path):
    return asyncio.run(main.triage_with_agent(alert, runner, con, tmp_path / "audit.jsonl"))


def test_valid_agent_output_is_used(con, tmp_path):
    r = fake(good())
    f = run("ALERT-1002", r, con, tmp_path)
    assert f["explanation_source"] == "agent" and f["validation_problems"] == []
    assert "route: diagnostic_only" in r.prompt and "triage-playbook" in r.prompt


def test_agent_cannot_change_route(con, tmp_path):
    f = run("ALERT-1002", fake(good(route="human_and_diagnostic")), con, tmp_path)
    assert f["route"] == "diagnostic_only"          # code decision stands
    assert f["explanation_source"] == "fallback"
    assert any("changed route" in p for p in f["validation_problems"])


def test_agent_cannot_downgrade_severity(con, tmp_path):
    f = run("ALERT-1003", fake(good(severity="low", route="human_and_diagnostic")), con, tmp_path)
    assert f["severity"] == "high" and f["explanation_source"] == "fallback"
    assert any("changed severity" in p for p in f["validation_problems"])


@pytest.mark.parametrize("bad", [None, "text", {}, good(confidence="certain"), good(differences="x"),
                                 good(route_reason=" ")])
def test_invalid_output_falls_back(con, tmp_path, bad):
    f = run("ALERT-1002", fake(bad), con, tmp_path)
    assert f["explanation_source"] == "fallback" and f["validation_problems"]
    assert f["route"] == "diagnostic_only"


def test_agent_exception_falls_back(con, tmp_path):
    f = run("ALERT-1001", fake(None, exc=RuntimeError("no auth")), con, tmp_path)
    assert f["explanation_source"] == "fallback"
    assert "agent call failed: RuntimeError" in f["validation_problems"][0]


def test_agent_error_result_falls_back(con, tmp_path):
    f = run("ALERT-1002", fake(good(), meta={"is_error": True, "subtype": "error_max_turns"}), con, tmp_path)
    assert f["explanation_source"] == "fallback"


def test_no_agent_mode(con, tmp_path):
    f = run("ALERT-1005", None, con, tmp_path)
    assert f["explanation_source"] == "no_agent" and f["route"] == "human_and_diagnostic"
    assert "pattern data missing or unavailable" in f["explanation"]["uncertainties"]


def test_audit_record_written(con, tmp_path):
    run("ALERT-1004", fake(good(severity="low")), con, tmp_path)
    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[0])
    assert rec["alert_id"] == "ALERT-1004" and rec["rule"] == 2 and rec["explanation_source"] == "agent"


def test_missing_pattern_data_prompt_says_so(con):
    p = main.build_prompt(triage_alert(con, "ALERT-1005"))
    assert "pattern data missing" in p


def test_fallback_never_softens_route(con):
    for a in ("ALERT-1001", "ALERT-1003", "ALERT-1005"):
        res = triage_alert(con, a)
        assert main.fallback_explanation(res)["route"] == res["routing"]["route"]


def test_cli_all_with_injected_runner(db_file, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("TRIAGE_DB", str(db_file))
    monkeypatch.setattr(main, "AUDIT_FILE", tmp_path / "a.jsonl")
    # default audit_path was bound at def time, so just check CLI output
    assert asyncio.run(main.amain(["--all", "--no-agent"])) == 0
    out = capsys.readouterr().out
    assert out.count("=== ALERT-") == 7


def test_harness_options_shape():
    pytest.importorskip("claude_agent_sdk")
    import agent_harness as h
    o = h.build_options()
    assert o.setting_sources == [] and o.tools == ["Skill"]   # no settings.json is read
    assert set(o.mcp_servers) == {"triage-sim"} and o.strict_mcp_config
    assert all(t.startswith("mcp__triage-sim__") or t in ("Skill", "StructuredOutput") for t in o.allowed_tools)
    assert o.max_turns and o.max_budget_usd
    guard = o.hooks["PreToolUse"][0].hooks[0]
    deny = asyncio.run(guard({"tool_name": "Bash"}, None, None))
    assert deny["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert asyncio.run(guard({"tool_name": "Skill"}, None, None)) == {}
    assert o.skills == ["triage-lab:triage-playbook"] and o.plugins[0]["path"].endswith(".claude")
    # the script hook's rules are enforced in code too: even an allowed tool name is checked
    rm = {"tool_name": "mcp__triage-sim__get_pattern_summary", "tool_input": {}}
    assert asyncio.run(guard(rm, None, None)) == {}
    assert asyncio.run(guard({"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}, None, None))["hookSpecificOutput"]["permissionDecision"] == "deny"
    import agent_harness
    assert agent_harness.project_guard.evaluate({"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}, agent_harness.LAB)
