"""The HARNESS side: configure and run one agent with the Claude Agent SDK.

Concept map (see README "Concepts"):
  * The Agent SDK + the Claude Code runtime it launches  = the agent HARNESS.
    It owns the tools, permissions, hooks, skills, context and the loop.
  * The AGENTIC LOOP (model -> tool call -> result -> model ... -> answer) runs
    inside the SDK. Our code never writes `while True:`. We only bound it
    (max_turns, max_budget_usd) and observe it.
  * The AGENTIC AI is the model behaving inside that loop.
  * main.py is the ORCHESTRATOR: it decides what must be deterministic (routing)
    and calls this module only for the part that needs language (the explanation).

This file imports the SDK, so main.py imports it lazily. Tests never call it.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

LAB = Path(__file__).resolve().parent

# The skill lives in .claude/skills/, so interactive Claude Code finds it too. For the SDK we load that
# same folder as a local PLUGIN (see .claude/.claude-plugin/plugin.json), which needs no settings file.
PLUGIN_DIR = LAB / ".claude"

# Reuse the exact rules of the project hook script (rm -rf, writes outside the project, secrets ...)
# by importing its evaluate() function, so the script hook and the in-code hook cannot drift apart.
_spec = importlib.util.spec_from_file_location("pre_tool_guard", LAB / ".claude" / "hooks" / "pre_tool_guard.py")
project_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(project_guard)

# Read-only tools the agent may use. Everything else is denied (see _guard).
ALLOWED_TOOLS = [
    "mcp__triage-sim__list_open_alerts",
    "mcp__triage-sim__get_pattern_summary",
    "Skill",  # lets the model load the triage-playbook skill
    "StructuredOutput",  # the SDK's own tool for returning the schema-shaped answer
]

SYSTEM_PROMPT = (
    "You are the Triage explainer in an incident pipeline. Code has already computed "
    "severity and route; they are facts, not suggestions. Use the triage-playbook skill "
    "to explain the route. You may call get_pattern_summary to double-check the pattern "
    "data, but you can never change severity or route, and you must never suppress an "
    "alert. If pattern data is missing, say so; do not invent a pattern. "
    "Echo the severity and route exactly as given."
)

# JSON schema the SDK asks the model to satisfy (main.py validates again in code).
OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "severity": {"type": "string"},
        "route": {"type": "string", "enum": ["human_and_diagnostic", "diagnostic_only"]},
        "route_reason": {"type": "string"},
        "differences": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "confidence_why": {"type": "string"},
        "uncertainties": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["severity", "route", "route_reason", "differences", "confidence",
                 "confidence_why", "uncertainties"],
    "additionalProperties": False,
}


def build_options(max_turns: int = 6, max_budget_usd: float = 0.50, model: str | None = None):
    """Build ClaudeAgentOptions. Separate from run_agent so it can be inspected in tests."""
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

    async def _guard(input_data: dict, tool_use_id: str | None, context: Any) -> dict:
        """PROGRAMMATIC hook (runs in this Python process, before every tool call).

        This is a second guard on top of the project hook in .claude/settings.json
        (pre_tool_guard.py, which runs as a separate script). Here: deny any tool
        that is not on the read-only allow-list. Deterministic, outside the model.
        """
        tool = input_data.get("tool_name", "")
        reason = None
        if tool not in ALLOWED_TOOLS:
            reason = f"{tool} is not on the read-only allow-list for triage"
        else:  # same rules as .claude/hooks/pre_tool_guard.py
            reason = project_guard.evaluate(input_data, LAB)
        if reason is None:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }

    return ClaudeAgentOptions(
        cwd=str(LAB),
        system_prompt=SYSTEM_PROMPT,
        # Everything below is configured HERE, in code. [] = SDK isolation mode: no
        # settings.json is read (project, local or user), so the run does not depend on
        # whatever .claude/ settings are on the machine.
        setting_sources=[],
        # Skill: shipped as a local plugin (the .claude folder of this project) and enabled
        # by name here. Plugin skills are named "<plugin>:<skill>".
        plugins=[{"type": "local", "path": str(PLUGIN_DIR)}],
        skills=["triage-lab:triage-playbook"],
        # Built-in tools: only Skill. No Bash, Write, Edit... (least privilege).
        tools=["Skill"],
        # MCP: define triage-sim explicitly and ignore .mcp.json (strict), so the
        # agent cannot reach my-mcp or anything else. Server runs read-only on SQLite.
        mcp_servers={
            "triage-sim": {"type": "stdio", "command": sys.executable,
                           "args": [str(LAB / "triage_mcp" / "server.py")]}
        },
        strict_mcp_config=True,
        allowed_tools=ALLOWED_TOOLS,  # pre-approved, no prompt (headless run)
        permission_mode="default",
        hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[_guard])]},
        # Bound the loop: it cannot run forever or spend without limit.
        max_turns=max_turns,
        max_budget_usd=max_budget_usd,
        output_format={"type": "json_schema", "schema": OUTPUT_SCHEMA},
        model=model,
    )


async def run_agent(prompt: str, **option_kwargs) -> dict:
    """Run the agentic loop once. Returns {'output': dict|None, 'meta': {...}}.

    The loop itself is inside query(): we just iterate its messages.
    """
    from claude_agent_sdk import ResultMessage, query

    options = build_options(**option_kwargs)
    result: ResultMessage | None = None
    tools_used: list[str] = []
    async for message in query(prompt=prompt, options=options):
        # Each AssistantMessage can hold tool_use blocks: that is the loop turning.
        for block in getattr(message, "content", None) or []:
            name = getattr(block, "name", None)
            if name and getattr(block, "input", None) is not None:
                tools_used.append(name)
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        return {"output": None, "meta": {"error": "agent returned no result message"}}
    return {
        "output": result.structured_output,
        "meta": {
            "is_error": result.is_error,
            "subtype": result.subtype,
            "num_turns": result.num_turns,
            "usage": result.usage,  # tokens, summed over every model call in the loop
            "total_cost_usd": result.total_cost_usd,
            "terminal_reason": result.terminal_reason,
            "tools_used": tools_used,
            "errors": result.errors,
        },
    }
