"""Orchestrator: triage one alert (or all) with code first, then the agent.

    python main.py ALERT-1002
    python main.py --all
    python main.py ALERT-1002 --no-agent     # deterministic only, no API call

Roles (each step is labelled below):
  ORCHESTRATOR  this file. Owns the order of steps and everything that must be deterministic.
  CODE          severity (stored upstream) and routing (triage_mcp.routing). Never the model.
  HARNESS       agent_harness.py + Claude Agent SDK. Runs tools, skill, hooks, permissions.
  AGENTIC LOOP  inside the SDK (model <-> tools until it answers). We only bound it.
  AGENTIC AI    the model: explains the route in the four fields, nothing more.
  VALIDATOR     validate_explanation(): the agent's output is untrusted until it passes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

from triage_mcp.triage import connect, list_open_alerts, render, triage_alert  # noqa: E402

AUDIT_FILE = LAB / "logs" / "triage_audit.jsonl"
CONFIDENCE = {"low", "medium", "high"}
REQUIRED = ("severity", "route", "route_reason", "differences", "confidence", "confidence_why", "uncertainties")

# An "agent runner" takes a prompt and returns {"output": dict|None, "meta": dict}.
# Real one: agent_harness.run_agent. Tests inject a fake, so no API key is needed.
AgentRunner = Callable[[str], Awaitable[dict]]


# ---------------------------------------------------------------- CODE steps
def build_prompt(result: dict) -> str:
    """The routed facts, in the format the triage-playbook skill expects."""
    skill_input = render(result).split("--- skill input (paste into Claude Code) ---\n", 1)[1]
    return (
        "An alert was classified and routed by our code. Explain the routing using the "
        "triage-playbook skill. These values are final.\n\n" + skill_input
    )


def validate_explanation(output: Any, severity: str, route: str) -> list[str]:
    """VALIDATOR: return a list of problems; empty means the output is acceptable.

    Checks the schema AND that the agent did not alter severity or route.
    """
    if not isinstance(output, dict):
        return [f"output is not an object ({type(output).__name__})"]
    problems = [f"missing field: {k}" for k in REQUIRED if k not in output]
    if problems:
        return problems
    for k in ("route_reason", "confidence_why"):
        if not isinstance(output[k], str) or not output[k].strip():
            problems.append(f"{k} must be a non-empty string")
    for k in ("differences", "uncertainties"):
        if not isinstance(output[k], list) or not all(isinstance(x, str) for x in output[k]):
            problems.append(f"{k} must be a list of strings")
    if output["confidence"] not in CONFIDENCE:
        problems.append(f"confidence must be one of {sorted(CONFIDENCE)}")
    if output["severity"] != severity:
        problems.append(f"agent changed severity: code={severity!r}, agent={output['severity']!r}")
    if output["route"] != route:
        problems.append(f"agent changed route: code={route!r}, agent={output['route']!r}")
    return problems


def fallback_explanation(result: dict) -> dict:
    """Safe deterministic answer used when the agent fails or is rejected.

    Built from the code's own routing reason. It never softens the route.
    """
    a, r, p = result["alert"], result["routing"], result["pattern"] or {}
    note = f" {r['note']}" if r["note"] else ""
    return {
        "severity": a["severity"],
        "route": r["route"],
        "route_reason": f"{r['reason']}.{note}",
        "differences": ["not analysed (agent explanation unavailable)"],
        "confidence": "low",
        "confidence_why": "no model explanation; showing the rule-based reason only",
        "uncertainties": [] if p.get("status") == "ok" else ["pattern data missing or unavailable"],
    }


def write_audit(record: dict, path: Path = AUDIT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ------------------------------------------------------------ orchestration
async def triage_with_agent(
    alert_id: str,
    runner: AgentRunner | None,
    con=None,
    audit_path: Path | None = None,
    engine: str = "agent",
) -> dict:
    """Full flow for one alert. runner=None means no agent (deterministic only)."""
    con = con or connect()
    # 1. CODE: severity is read, pattern computed, route decided. The model has no say.
    result = triage_alert(con, alert_id)
    severity, route = result["alert"]["severity"], result["routing"]["route"]

    # 2. HARNESS + LOOP + AGENTIC AI: hand the final facts to the agent.
    explanation, source, problems, meta = None, "fallback", [], {}
    if runner is not None:
        try:
            run = await runner(build_prompt(result))
            meta = run.get("meta", {})
            # 3. VALIDATOR: treat model output as untrusted input.
            problems = validate_explanation(run.get("output"), severity, route)
            if meta.get("is_error"):
                problems.append(f"agent run ended in error ({meta.get('subtype')})")
            if not problems:
                explanation, source = run["output"], "agent"
        except Exception as exc:  # SDK/CLI/auth failure must not stop triage
            problems.append(f"agent call failed: {type(exc).__name__}: {exc}")
    else:
        source = "no_agent"
    if explanation is None:
        explanation = fallback_explanation(result)  # safe default; route is unchanged

    final = {
        "alert_id": alert_id, "severity": severity, "route": route,
        "rule": result["routing"]["rule"], "page_human": result["routing"]["page_human"],
        "run_diagnostic": result["routing"]["run_diagnostic"],
        "engine": "none" if runner is None else engine, "explanation": explanation, "explanation_source": source, "validation_problems": problems,
    }
    # 4. AUDIT: one JSON line per alert (what code decided, what the agent said, what was rejected).
    write_audit({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **final, "agent_meta": meta},
                audit_path or AUDIT_FILE)
    return final


def render_final(f: dict) -> str:
    e = f["explanation"]
    lines = [
        f"=== {f['alert_id']}  severity={f['severity']}  route={f['route']} (rule {f['rule']}) ===",
        f"page human: {f['page_human']}   run diagnostic: {f['run_diagnostic']}   explanation from: {f['explanation_source']} (engine: {f['engine']})",
        f"route_reason: {e['route_reason']}",
        "differences: " + ("; ".join(e["differences"]) or "none found"),
        f"confidence: {e['confidence']}, {e['confidence_why']}",
        "uncertainties: " + ("; ".join(e["uncertainties"]) or "none"),
    ]
    if f["validation_problems"]:
        lines.append("! agent output rejected / not used: " + " | ".join(f["validation_problems"]))
    return "\n".join(lines)


async def amain(argv: list[str] | None = None, runner: AgentRunner | None = None) -> int:
    ap = argparse.ArgumentParser(description="Triage alerts: code routes, the Claude Agent SDK explains.")
    ap.add_argument("alert_id", nargs="?")
    ap.add_argument("--all", action="store_true", help="triage every open alert")
    ap.add_argument("--no-agent", action="store_true", help="skip the model; print the deterministic fallback")
    ap.add_argument("--engine", choices=["agent", "client"], default="agent",
                    help="agent = Claude Agent SDK (loop + harness); client = one Messages API call (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--model", help="model id for the client engine (default: TRIAGE_MODEL or claude-sonnet-5-5)")
    ap.add_argument("--price-in", type=float, help="USD per million input tokens, for the client cost estimate")
    ap.add_argument("--price-out", type=float, help="USD per million output tokens, for the client cost estimate")
    ap.add_argument("--max-turns", type=int, default=6)
    ap.add_argument("--max-budget-usd", type=float, default=0.50)
    args = ap.parse_args(argv)

    con = connect()
    ids = [a["alert_id"] for a in list_open_alerts(con)] if args.all else [args.alert_id]
    if not ids or ids == [None]:
        ap.error("give an alert id or --all")

    if args.no_agent:
        runner = None
    elif runner is None and args.engine == "client":
        from client_harness import MissingApiKey, require_key, run_client  # no loop, no harness

        try:
            require_key()  # fail early and clearly; the agent engine is unaffected
        except MissingApiKey as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

        async def runner(prompt: str) -> dict:
            return await run_client(prompt, model=args.model, price_in=args.price_in, price_out=args.price_out)
    elif runner is None:
        from agent_harness import run_agent  # lazy: SDK only needed for a real run

        async def runner(prompt: str) -> dict:
            return await run_agent(prompt, max_turns=args.max_turns, max_budget_usd=args.max_budget_usd)

    for alert_id in ids:
        print(render_final(await triage_with_agent(alert_id, runner, con, engine=args.engine)), end="\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(amain()))
