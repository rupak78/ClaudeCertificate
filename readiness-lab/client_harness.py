"""The CLIENT SDK engine: one Messages API call, no loop, no tools run.

Compare with agent_harness.py (Claude Agent SDK):
  * Here YOU call the API. There is no harness: no skills loader, hooks, permissions or MCP.
  * There is no agentic loop either. One request, one response. The facts were already
    fetched by code (pattern summary + route) and are put straight into the prompt.
  * The skill text is used as the system prompt (we read SKILL.md ourselves).
  * Structured output: output_config={"format": {"type": "json_schema", ...}} makes the reply text
    valid JSON matching our schema. (Forcing tool_choice is NOT supported on every model: it
    returned a 400 on yours, so we do not use it.)

Needs ANTHROPIC_API_KEY. The Claude Code login does not work for this SDK.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from agent_harness import OUTPUT_SCHEMA  # same output contract for both engines

LAB = Path(__file__).resolve().parent
SKILL_FILE = LAB / ".claude" / "skills" / "triage-playbook" / "SKILL.md"
DEFAULT_MODEL = "claude-sonnet-5-5"  # override with --model or TRIAGE_MODEL
MAX_TOKENS = 1500


class MissingApiKey(RuntimeError):
    pass


def skill_text(path: Path = SKILL_FILE) -> str:
    """SKILL.md without its front matter: the playbook body becomes the system prompt."""
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def system_prompt() -> str:
    return (
        "You are the Triage explainer in an incident pipeline. Code has already computed severity "
        "and route; they are final facts. Never change them and never suppress an alert. "
        "Reply with JSON only, and echo severity and route exactly as given.\n\n"
        "## Playbook\n" + skill_text()
    )


def estimate_cost(usage: dict, price_in: float | None, price_out: float | None) -> float | None:
    """USD from token counts, using prices per million tokens that YOU supply.

    Prices change, so none are hard-coded. Set TRIAGE_PRICE_IN / TRIAGE_PRICE_OUT
    (USD per million tokens) or pass --price-in / --price-out. Otherwise: None.
    """
    if price_in is None or price_out is None:
        return None
    return round((usage["input_tokens"] * price_in + usage["output_tokens"] * price_out) / 1_000_000, 6)


def _price(name: str) -> float | None:
    v = os.environ.get(name)
    return float(v) if v else None


def require_key() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise MissingApiKey(
            "ANTHROPIC_API_KEY is not set. The client engine needs an API key (the Claude Code login "
            "does not work for the anthropic package). PowerShell: $env:ANTHROPIC_API_KEY = 'sk-ant-...'. "
            "Or use --engine agent."
        )


async def run_client(prompt: str, model: str | None = None, price_in: float | None = None,
                     price_out: float | None = None, client: Any = None) -> dict:
    """One Messages API call. Returns {'output': dict|None, 'meta': {...}} like run_agent.

    `client` can be injected (tests pass a fake), so no key or network is needed there.
    """
    model = model or os.environ.get("TRIAGE_MODEL") or DEFAULT_MODEL
    if client is None:
        require_key()
        import anthropic

        client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY from the environment

    resp = await client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system_prompt(),
        messages=[{"role": "user", "content": prompt}],
        output_config={"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
    )
    text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", None) == "text")
    try:
        output = json.loads(text)
    except ValueError:  # includes empty text; validate_explanation then rejects None
        output = None
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
    return {
        "output": output,
        "meta": {
            "is_error": output is None,
            "subtype": "success" if output is not None else "invalid_json",
            "num_turns": 1,
            "model_calls": 1,
            "model": model,
            "stop_reason": getattr(resp, "stop_reason", None),
            "usage": usage,
            "total_cost_usd": estimate_cost(
                usage, price_in if price_in is not None else _price("TRIAGE_PRICE_IN"),
                price_out if price_out is not None else _price("TRIAGE_PRICE_OUT")),
            "cost_is_estimate": True,
            "tools_used": [],
        },
    }
