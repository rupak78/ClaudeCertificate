"""Client-SDK engine tests. The Anthropic client is faked: no key, no network."""

import asyncio
import json
from types import SimpleNamespace as NS

import pytest

import client_harness as ch
import main


def fake_client(output, calls):
    class Messages:
        async def create(self, **kw):
            calls.append(kw)
            block = NS(type="text", text=json.dumps(output) if output is not None else "not json")
            return NS(content=[block], usage=NS(input_tokens=1000, output_tokens=200), stop_reason="end_turn")
    return NS(messages=Messages())


GOOD = {"severity": "medium", "route": "diagnostic_only", "route_reason": "r", "differences": [],
        "confidence": "high", "confidence_why": "w", "uncertainties": []}


def test_single_call_json_schema_and_skill_as_system_prompt():
    calls = []
    r = asyncio.run(ch.run_client("facts", model="m-x", client=fake_client(GOOD, calls)))
    assert len(calls) == 1                                   # one call, no loop
    kw = calls[0]
    assert kw["model"] == "m-x" and "tool_choice" not in kw and "tools" not in kw   # forced tool_choice is rejected by some models\n    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert "route_reason" in kw["system"] and not kw["system"].startswith("---") and "name: triage-playbook" not in kw["system"]
    assert r["output"] == GOOD and r["meta"]["usage"] == {"input_tokens": 1000, "output_tokens": 200}
    assert r["meta"]["num_turns"] == 1 and r["meta"]["is_error"] is False


def test_model_default_and_env(monkeypatch):
    monkeypatch.setenv("TRIAGE_MODEL", "env-model")
    calls = []
    asyncio.run(ch.run_client("p", client=fake_client(GOOD, calls)))
    assert calls[0]["model"] == "env-model"


def test_cost_estimate_needs_prices(monkeypatch):
    monkeypatch.delenv("TRIAGE_PRICE_IN", raising=False)
    monkeypatch.delenv("TRIAGE_PRICE_OUT", raising=False)
    usage = {"input_tokens": 1000, "output_tokens": 200}
    assert ch.estimate_cost(usage, None, None) is None
    assert ch.estimate_cost(usage, 3.0, 15.0) == pytest.approx(0.006)
    r = asyncio.run(ch.run_client("p", price_in=3.0, price_out=15.0, client=fake_client(GOOD, [])))
    assert r["meta"]["total_cost_usd"] == pytest.approx(0.006)


def test_invalid_json_is_an_error_result():
    r = asyncio.run(ch.run_client("p", client=fake_client(None, [])))
    assert r["output"] is None and r["meta"]["is_error"]


def test_missing_key_message(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ch.MissingApiKey, match="ANTHROPIC_API_KEY"):
        ch.require_key()


def test_cli_client_engine_without_key_fails_clearly(db_file, monkeypatch, capsys):
    monkeypatch.setenv("TRIAGE_DB", str(db_file))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert asyncio.run(main.amain(["ALERT-1002", "--engine", "client"])) == 2
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err


def test_client_output_goes_through_same_validation(con, tmp_path):
    async def runner(prompt):
        return await ch.run_client(prompt, client=fake_client(dict(GOOD, route="human_and_diagnostic"), []))
    f = asyncio.run(main.triage_with_agent("ALERT-1002", runner, con, tmp_path / "a.jsonl", engine="client"))
    assert f["explanation_source"] == "fallback" and f["route"] == "diagnostic_only" and f["engine"] == "client"
    ok = asyncio.run(main.triage_with_agent(
        "ALERT-1002", lambda p: ch.run_client(p, client=fake_client(GOOD, [])), con, tmp_path / "a.jsonl", engine="client"))
    assert ok["explanation_source"] == "agent"
    rec = (tmp_path / "a.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    assert '"engine": "client"' in rec and '"usage"' in rec
