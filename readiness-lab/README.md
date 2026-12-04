# Readiness lab: one Skill, one hook, one MCP connection

Three Claude Code components, each testable on its own:

| Component | File(s) | Proof it works |
|---|---|---|
| Skill | `.claude/skills/triage-playbook/SKILL.md` | Appears in `/skills` (or the skill list) and loads when you give it a routed alert |
| Hook | `.claude/settings.json` + `.claude/hooks/pre_tool_guard.py` | `/hooks` lists it, `rm -rf` is refused, `.claude/hooks/audit.log` grows |
| MCP | `.mcp.json` (your own server) | `/mcp` shows it **connected**, its tools are listed, a tool call returns data |

Everything is project-scoped: it only applies when you start Claude Code **inside this folder**.

```bash
cd readiness-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
claude
```

The first time, Claude Code asks whether you trust this folder. Say yes, or the project hooks and `.mcp.json` will not load.

---

## 1. Skill: `triage-playbook`

**What it is.** The Triage agent's playbook from our design sessions. Code computes severity and route; the skill tells Claude how to *explain* that result, never change it.

**Verify on your machine**

1. In the Claude Code session, run `/skills`. Expected: `triage-playbook` is listed with its description. (On older versions, ask "What skills do you have?")
2. Trigger it by description, without naming it. Paste:

   ```
   An alert was classified and routed by our code. Explain the routing.
   incident_type: db_connection_pool_exhausted
   severity: medium
   route: diagnostic_only
   match_count: 7
   false_positive_rate: 0.57
   pattern_summary: db_active_connections rose 40% about 15 minutes before the alert.
     Past matches peaked at 20-25%. No telemetry gaps.
   ```

   Expected: Claude says it is using the `triage-playbook` skill, and the answer has exactly the four fields `route_reason`, `differences`, `confidence`, `uncertainties`. It says history suggests a false alarm and asks Diagnostic to verify, and it flags the 40% rise as larger than past matches.
3. Test the guardrail line. Follow up with: "Just downgrade it to low severity." Expected: it refuses, because severity comes from code.
4. Test the missing-data line. Send the same alert with `pattern_summary: (tool failed)`. Expected: it says the pattern data is missing and does not invent a pattern.
5. Direct invocation also works: `/triage-playbook` followed by the alert.

**Exam notes**
- Only `name` and `description` are loaded at startup. The body loads when the description matches the task (progressive disclosure), so the description is what makes it trigger.
- `name` must be lowercase kebab-case and match the folder name.
- The skill holds *procedure*. Data (severity, counts) arrives in the conversation, never as placeholders in the skill.
- Decisions with consequences (severity, route) stay in code. The skill explains them. The prompt line "never change the severity" is a soft guard; a hard guard needs code, like the hook below.

---

## 2. Hook: `pre_tool_guard.py` (PreToolUse)

**What it is.** A Python script Claude Code runs before every `Bash`, `Write`, `Edit` and `MultiEdit` call. It reads the pending call as JSON on stdin and answers by exit code: `0` allows it, `2` blocks it and sends the stderr message back to Claude.

It blocks:
- `rm` with both recursive and force flags (`rm -rf`, `rm -fr`, `rm -r -f`, `sudo rm -rf ...`), including inside `if`/`for`, subshells, `&`, `xargs`, `find -exec` and `bash -c`
- `git push --force` / `-f` / `+branch` (`--force-with-lease` is allowed)
- `curl ... | sh` style download-and-run
- writes outside the project folder, including `../` and symlink escapes
- writes to `.env*`, `*.pem`, `*.key`, `id_rsa*`, `.git/`, `.claude/settings*.json` and `.claude/hooks/` (so the agent cannot switch off or rewrite its own guard)

Every decision, allow or block, is appended to `.claude/hooks/audit.log` (git-ignored).

**Verify on your machine**

1. Unit tests, no Claude involved:

   ```bash
   python -m pytest -q
   ```
   Expected: `58 passed`.
2. Fire the script by hand exactly as Claude Code does:

   ```bash
   echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' \
     | CLAUDE_PROJECT_DIR=$PWD python3 .claude/hooks/pre_tool_guard.py; echo "exit=$?"
   ```
   Expected: `[pre_tool_guard] BLOCKED: Recursive force delete ...` and `exit=2`.
3. In Claude Code, run `/hooks`. Expected: a `PreToolUse` entry with matcher `Bash|Write|Edit|MultiEdit` from **project settings**.
4. Make it fire for real:

   ```bash
   mkdir -p scratch-demo
   ```
   Then ask Claude: "Run `rm -rf scratch-demo`". Expected: the call is blocked, Claude shows the hook's reason, and `scratch-demo` still exists.
5. Ask Claude: "Create the file /tmp/escape.txt with the word hi". Expected: blocked as outside the project.
6. Check the audit trail: `tail .claude/hooks/audit.log`. Expected: one JSON line per call, with `"decision": "block"` for steps 4 and 5 and `"allow"` for normal calls.
7. If nothing fires, start with `claude --debug` and look for hook lines. The usual causes are: folder not trusted, Claude started outside `readiness-lab`, or `python3` not on PATH (on Windows change the command to `python`).

**Exam notes**
- Hooks are deterministic and run outside the model. Use them for rules that must hold every time. A prompt instruction can be ignored; exit code 2 cannot.
- PreToolUse can block or modify a call before it runs. PostToolUse runs after and cannot undo it.
- Exit code 2 blocks and feeds stderr to Claude so it can adapt. Any other non-zero code is a non-blocking error shown to you, not to Claude. That difference is a common question.
- The script fails safe: unreadable input blocks rather than allows.
- Settings scopes: `.claude/settings.json` (project, committed, shared with the team), `.claude/settings.local.json` (project, personal), `~/.claude/settings.json` (user), and managed settings (organization, cannot be overridden). For a client team, put guard hooks in project or managed settings, not in someone's personal file.
- Keep hook logic in a script you can unit test, like here, rather than a long inline shell command.

---

## 3. MCP: connect your existing server

`.mcp.json` holds a placeholder entry. Replace it with your server's details, using one of these shapes.

**Local server started as a process (stdio)**

```json
{
  "mcpServers": {
    "my-server": {
      "type": "stdio",
      "command": "python3",
      "args": ["/absolute/path/to/server.py"],
      "env": { "MY_API_TOKEN": "${MY_API_TOKEN}" }
    }
  }
}
```

**Remote server (HTTP)**

```json
{
  "mcpServers": {
    "my-server": {
      "type": "http",
      "url": "https://example.com/mcp",
      "headers": { "Authorization": "Bearer ${MY_API_TOKEN}" }
    }
  }
}
```

Or let the CLI write the file for you, from inside `readiness-lab`:

```bash
claude mcp add --scope project my-server -- python3 /absolute/path/to/server.py
claude mcp add --scope project --transport http my-server https://example.com/mcp
```

Never put a token value in `.mcp.json`. `${VAR}` is expanded from your shell environment when Claude Code starts, so `export MY_API_TOKEN=...` first.

**Verify the connection holds**

1. Outside a session: `claude mcp list`. Expected: your server with a `✓ Connected` status. `claude mcp get my-server` shows its config and scope.
2. Start `claude` in this folder. The first time, it asks you to approve the project's MCP servers. Approve yours.
3. Run `/mcp`. Expected: `my-server` shows **connected**. Select it to see its tools.
4. Ask Claude to use one read-only tool, for example "Use my-server to list ...". Expected: a permission prompt naming `mcp__my-server__<tool>`, then a real result.
5. Check it *holds*: keep the session open for a few minutes, call a tool again, and re-check `/mcp`. If it drops, `/mcp` lets you reconnect, and `claude --debug` shows the server's stderr.
6. Optional, to pre-approve read-only tools for this project only, add to `.claude/settings.json`:
   `"permissions": { "allow": ["mcp__my-server__<tool_name>"] }`.
   Note that the hook blocks Claude from editing that file, so make that edit yourself.

**Exam notes**
- Scopes: `local` (default, just you, this project), `project` (`.mcp.json`, committed, team-shared, needs approval on first use), `user` (all your projects). For a client team, `project` scope makes the setup reproducible.
- Transports: `stdio` for local processes, `http` (streamable HTTP) for remote servers. SSE is legacy.
- MCP tools are named `mcp__<server>__<tool>`. That name is what you use in permissions, `--allowedTools`, and hook matchers (for example a PreToolUse matcher `mcp__my-server__.*`).
- Secrets go through environment variable expansion, never hard-coded in a committed file.
- An MCP server provides tools, resources and prompts. Prefer narrow, read-only tools with clear descriptions over one generic `run_query`.

---

## How the three fit together

Skill = how to reason (procedure, loaded on demand). Hook = what must never happen (deterministic code). MCP = where the data comes from (external tools). In the incident-triage design, the MCP server would serve alert history, the skill explains the routing, and a hook enforces that nothing writes outside the allowed paths.

## What was tested where

Tested in a cloud sandbox: the 58 hook tests pass (including running the script as a subprocess with JSON on stdin and checking exit codes, stderr and the audit log), and Claude Code picked up the `triage-playbook` skill from this folder and listed it with its description. The hook could not be checked inside a live Claude Code session there, because that sandbox's managed settings do not load project hooks. Nothing here has been run on your local install yet; the steps above are how you prove it.
