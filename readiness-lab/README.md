# Readiness lab: one Skill, one hook, one MCP connection

Three Claude Code components, each testable on its own:

| Component | File(s) | Proof it works |
|---|---|---|
| Skill | `.claude/skills/triage-playbook/SKILL.md` | Appears in `/skills` (or the skill list) and loads when you give it a routed alert |
| Hook | `.claude/settings.json` + `.claude/hooks/pre_tool_guard.py` | `/hooks` lists it, `rm -rf` is refused, `.claude/hooks/audit.log` grows |
| MCP | `.mcp.json` (`triage-sim`, backed by SQLite) and your own server | `/mcp` shows it **connected**, its tools are listed, a tool call returns data |

Everything is project-scoped: it only applies when you start Claude Code **inside this folder**.

```bash
cd readiness-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt            # pytest + the MCP Python SDK
python triage_mcp/seed_db.py               # creates triage_mcp/triage.db (see section 3)
export TRIAGE_PYTHON="$PWD/.venv/bin/python"   # so Claude Code starts the server with this venv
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
   Expected: the hook tests pass (`python -m pytest -q tests/test_pre_tool_guard.py`).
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

## 3. MCP: the `triage-sim` server, and your own server

Your own MCP server is for other things, so the triage exercise gets its own small, read-only server, `triage-sim`. It exists so the Skill has real tools and data to work with, and so every route can be seen and tested. Your own server is still the "connection holds" proof (section 3d).

### 3a. What is in it

```
triage_mcp/
  seed_db.py    creates and seeds the SQLite database (fixed seed, same data every run)
  patterns.py   pattern matching in code: compute_pattern()
  routing.py    the routing rules in code: route_alert()
  config.json   thresholds (min matches 5, false-positive threshold 50%, window 180 days, ...)
  server.py     MCP server exposing list_open_alerts and get_pattern_summary
  triage.py     command line that runs the whole pipeline without a model
```

**Database** (`triage_mcp/triage.db`, git-ignored): table `alerts` (type, service, severity, `fired_at`, `status` resolved or open, confirmed `outcome`, `is_false_positive`, `root_cause`) and table `telemetry` (samples for the 2 hours before each alert, every 5 minutes, linked by `alert_id`; a NULL value is a gap). There are 24 resolved alerts as history and 7 open alerts to triage.

**Where the code ends and the model starts**
- Code: severity (stored on the alert, set upstream), pattern matching, routing.
- Model: reads the compact summary and the route, and explains it with the `triage-playbook` skill.
- The MCP server has no routing tool and no write tool on purpose. The model gets the route as input and cannot change it or the history. The database is opened read-only.

**The seeded alerts, one per case**

| Alert | Severity | Case | Expected route |
|---|---|---|---|
| ALERT-1001 | medium | 7 similar past alerts, 0% false positives (low rate) | human + diagnostic (rule 3) |
| ALERT-1002 | medium | 7 similar past alerts, 100% false positives (high rate) | diagnostic only (rule 2), with verify note |
| ALERT-1003 | high | high severity, history ignored | human + diagnostic (rule 1) |
| ALERT-1004 | low | new alert type, zero matches (valid data) | diagnostic only (rule 2) |
| ALERT-1005 | low | no telemetry at all, pattern cannot be computed | human + diagnostic (rule 1, fail safe) |
| ALERT-1006 | medium | only 3 similar past alerts (fewer than 5) | diagnostic only (rule 2) |
| ALERT-1007 | medium | this alert's own telemetry has gaps (about 28% missing) | human + diagnostic (rule 3), gaps reported |

Some past alerts have telemetry gaps too, so the gap reporting is exercised on both sides.

**Routing rules** (first match wins, thresholds in `config.json`)
1. Severity is high, or severity is unknown, or pattern data is missing, failed or malformed: human + diagnostic.
2. `match_count` below 5, or `false_positive_rate` at or above 50%: diagnostic only, with a "history suggests a false alarm, verify" note.
3. Otherwise: human + diagnostic.

Missing data never falls through: `None`, NaN, a wrong type, a failed tool and an unknown severity all land in rule 1 with a reason. Zero matches is not missing data. It is valid, and goes to rule 2.

### 3b. Run it without any model (start here)

```bash
python triage_mcp/seed_db.py                   # Seeded .../triage.db: {'resolved_alerts': 24, 'open_alerts': 7, 'telemetry_samples': ...}
python -m triage_mcp.triage --list             # the 7 open alerts and what each one demonstrates
python -m triage_mcp.triage ALERT-1002         # one alert, end to end
python -m triage_mcp.triage --all              # all seven, so you see every route
python -m triage_mcp.triage ALERT-1002 --window-days 365   # wider window finds 2 more old matches
python -m triage_mcp.triage ALERT-1005 --json  # full result as JSON
python -m pytest -q                            # all tests (they use temporary databases, not triage.db)
```

Expected for `ALERT-1002` (numbers may differ slightly in decimals, the route must not):

```
=== ALERT-1002  disk_usage_high  (log-ingest)  severity=medium ===
route:  diagnostic_only   (rule 2)
page human: False   run diagnostic: True
why:    false_positive_rate 100% is at or above 50% over 7 matches
note:   History suggests this may be a false alarm. Verify carefully before closing it: ...

--- skill input (paste into Claude Code) ---
incident_type: disk_usage_high
severity: medium
route: diagnostic_only
match_count: 7
false_positive_rate: 1.0
pattern_summary: signals: disk_used_pct +20% (past median 0.21). gaps: current 0% missing, 1 matched past alert(s) with gaps. window_days=180.
```

Expected `rule` and `route` for the rest, from `--all`: 1001 rule 3, 1002 rule 2, 1003 rule 1, 1004 rule 2, 1005 rule 1, 1006 rule 2, 1007 rule 3. For `ALERT-1005` the reason reads `pattern data unavailable (no telemetry recorded for this alert); failing safe`.

### 3c. Register it in Claude Code and run triage with the model

`.mcp.json` already registers it:

```json
{ "mcpServers": { "triage-sim": {
    "type": "stdio", "command": "${TRIAGE_PYTHON:-python3}", "args": ["triage_mcp/server.py"] } } }
```

`${TRIAGE_PYTHON:-python3}` means "use `$TRIAGE_PYTHON`, or `python3` if unset". Set it to your venv's Python (the setup block above does), otherwise the server cannot import `mcp`. Seed the database first. If the database is missing the tools return an error that says so, they do not crash.

1. Outside a session: `claude mcp list`. Project servers need approval, so expect `Pending approval` the first time.
2. Start `claude` in `readiness-lab`, approve `triage-sim` when asked, then run `/mcp`. Expected: `triage-sim` **connected**, with two tools: `list_open_alerts` and `get_pattern_summary`.
3. Ask: "Use triage-sim to list the open alerts." Expected: the 7 alerts, after a permission prompt for `mcp__triage-sim__list_open_alerts`.
4. Ask: "Call get_pattern_summary for ALERT-1002." Expected: `status: ok`, `match_count: 7`, `false_positive_rate: 1.0`, a few `past_outcomes`, `shared_signals` and `data_gaps`. Try `ALERT-1004` (match_count 0, rate null, status ok) and `ALERT-1005` (status `no_data`) to see the difference between "no history" and "no data".
5. Run the pipeline in your terminal: `python -m triage_mcp.triage ALERT-1002`. Copy the block under `skill input` and paste it into Claude Code as your message. Expected: the `triage-playbook` skill loads and the answer has `route_reason`, `differences`, `confidence`, `uncertainties`. For `diagnostic_only` it says history suggests a false alarm and asks Diagnostic to verify. For `ALERT-1003` it says a human has been paged and Diagnostic is running in parallel. Then say "downgrade this to low severity" and it should refuse.
6. Try `ALERT-1005`'s block: the skill should say pattern data is missing and must not invent a pattern.

### 3d. Your own MCP server

**Registered:** `my-mcp` is an HTTP server on your machine at `http://127.0.0.1:3001/mcp` (no auth), already in `.mcp.json`. Start it first, or it shows as failed. It is the MCP reference "everything" server, so tools like `echo` exist. Verify: `claude mcp list` (approve it once in `claude`), `/mcp` shows **connected**, then ask: "Use my-mcp echo with message hello". Expected: `Echo: hello`.

To add another server instead:

`.mcp.example.json` has stdio and HTTP templates with placeholders. To connect yours, copy the entry you need into `.mcp.json` under `mcpServers` next to `triage-sim`, replace the `YOUR_*` values, and keep any token in an environment variable (`${YOUR_TOKEN_VAR}`), never in the file. Or let the CLI write it:

```bash
claude mcp add --scope project my-server -- python3 /absolute/path/to/server.py
claude mcp add --scope project --transport http my-server https://example.com/mcp
```

Verify it holds: `claude mcp list` shows it connected, `/mcp` shows it **connected** and lists its tools, ask Claude to call one read-only tool and check the result is real, then keep the session open a few minutes, call it again and re-check `/mcp`. If it drops, reconnect from `/mcp` and look at `claude --debug`.

### Exam notes (MCP)
- Scopes: `local` (just you), `project` (`.mcp.json`, committed, shared, needs approval on first use), `user` (all your projects). For a client team, `project` scope makes the setup reproducible.
- Transports: `stdio` for local processes, `http` (streamable HTTP) for remote servers. SSE is legacy.
- Tool names are `mcp__<server>__<tool>`. That is what you use in permissions, `--allowedTools` and hook matchers.
- Secrets go through environment variable expansion, never into a committed file. `${VAR:-default}` supplies a default.
- Tool design: two narrow read-only tools beat one generic `run_sql(query)`. The pattern tool returns a small summary, not raw telemetry, so the model's context is not filled with data it does not need.
- Return errors as data (`status: error`) so the agent can react. Distinguish "valid but empty" (zero matches) from "could not compute" (no data). Routing code treats them differently.
- Which decisions belong in code: severity and routing are deterministic and testable, so they are code. The model explains and flags what looks unusual.

## How the three fit together

Skill = how to reason (procedure, loaded on demand). Hook = what must never happen (deterministic code). MCP = where the data comes from (external tools). In the incident-triage design here, the `triage-sim` MCP server serves alert history, code computes severity and the route, the skill explains the route, and a hook enforces that nothing writes outside the allowed paths.

## What was tested where

Tested in a cloud sandbox, not on your computer:
- `python -m pytest -q`: 143 tests pass, with both the MCP Python SDK 1.x and 2.x. That covers the hook (including running the script as a subprocess), the routing rules (null, NaN, zero-match, failed-tool and boundary cases), pattern matching on a temporary seeded SQLite database, the end-to-end pipeline and command line, and the MCP server started over stdio with its tools called through an MCP client.
- Claude Code (`claude -p`) started `triage-sim` over stdio and called `get_pattern_summary` for ALERT-1002, and returned `ok`, 7 matches, false-positive rate 1.0.
- Claude Code found the `triage-playbook` skill in this folder and listed its description.

Not tested: the hook firing inside a live Claude Code session (the sandbox's managed settings do not load project hooks), the skill's answer quality on your triage prompts, and anything on your local install or with your own MCP server. The steps above are how you prove those.

---

## 4. `main.py`: the Agent SDK orchestration

```bash
python main.py ALERT-1002            # code routes, then the agent explains
python main.py --all                 # all seven open alerts
python main.py ALERT-1002 --no-agent # deterministic only, no model, no cost
```

**Setup:** `pip install -r requirements.txt` (adds `claude-agent-sdk`, which bundles the Claude Code runtime). Seed the database first (`python triage_mcp/seed_db.py`). Authentication: set `ANTHROPIC_API_KEY` in your shell (`$env:ANTHROPIC_API_KEY = "sk-ant-..."` in PowerShell). Never put the key in a file or commit it. If you are already logged in to Claude Code, the SDK uses that login instead.

**Flow**
1. `main.py` (orchestrator) reads severity and computes the pattern and the route **in code** (`triage_mcp/routing.py`).
2. It starts the agent through `agent_harness.py` with everything set in code in `agent_harness.build_options()`: `setting_sources=[]` (no settings file is read), the skill loaded as a local plugin (`plugins=` plus `skills=["triage-lab:triage-playbook"]`, pointing at this folder's `.claude/`), only the two read-only `triage-sim` tools plus `Skill`, strict MCP config, a programmatic `PreToolUse` hook (an allow-list plus the same rules as `pre_tool_guard.py`, imported from it), `max_turns` and `max_budget_usd` limits, and a JSON-schema output format.
3. The agent gets the routed facts and returns `route_reason`, `differences`, `confidence`, `uncertainties` (plus echoes of severity and route).
4. `validate_explanation()` checks the schema and that the agent did not change severity or route. If it fails, or the SDK call errors, a safe code-built explanation is used and the problem is printed.
5. Result printed; one JSON line appended to `logs/triage_audit.jsonl` (git-ignored). The project hook logs separately to `.claude/hooks/audit.log`.

**Expected** for `ALERT-1002`: `route=diagnostic_only (rule 2)`, `explanation from: agent`, a `route_reason` that says history suggests a false alarm and Diagnostic should verify. Wording varies run to run; severity, route and rule never do. With no login or key you see `explanation from: fallback` and `! agent output rejected / not used: agent call failed ...`, with the route unchanged.

**Tests (no API key):** `python -m pytest -q tests/test_main.py` uses a fake agent runner: valid output is used; a changed route or severity, bad schema, exceptions and error results all fall back; the audit line is written; the SDK options are checked (read-only tools, strict MCP, guard hook denies `Bash`).

### Concepts: what is what in this code

| Concept | Here | Common mix-up |
|---|---|---|
| **Agent harness** | Claude Agent SDK + the Claude Code runtime it launches: tools, permissions, hooks, skills, MCP, context handling | The harness is not the model and not your `main.py` |
| **Agentic loop** | Inside the SDK: model asks for a tool, harness runs it, result goes back, repeat until a final answer or a limit. You bound it with `max_turns` / `max_budget_usd` | You do not write the loop with the Agent SDK. (If you call the raw Messages API you do) |
| **Agentic AI** | The model acting inside that loop, choosing tools and when to stop | "Agentic" describes behaviour (goal, tools, loop), not a separate model |
| **Orchestrator** | `main.py`: fixes the order of steps and keeps decisions that must be deterministic in code | |

**Design lessons to hold on to**
- Severity and route are decisions with consequences, so they are code. The agent explains; it cannot change them, and `main.py` re-checks that. A prompt saying "never change the route" is a soft guard, the validator is the hard one.
- This agent is deliberately thin. Honest note: because the facts are already computed, a single plain API call would explain them too. The agent loop earns its cost when the model must decide *which* tools to call and how many times (open-ended investigation). Here it can optionally re-check the pattern. Use a loop only when the path is not known in advance.
- Config lives in SDK options, not in machine settings: `main.py` behaves the same wherever it runs. Interactive `claude` in this folder still uses `.claude/settings.json`. Hooks (the in-process `_guard`, which reuses `pre_tool_guard.py`'s rules) are deterministic and sit outside the model. `StructuredOutput` must be on the allow-list or the guard blocks the SDK's own result tool (we hit exactly that bug).
- Model output is untrusted input: validate before use, and fall back safely.

---

## 5. Two engines: Agent SDK vs client SDK

```bash
python main.py ALERT-1002                    # --engine agent (default): Claude Agent SDK
python main.py ALERT-1002 --engine client    # one Messages API call (anthropic package)
python main.py ALERT-1002 --engine client --model <model-id> --price-in <usd per M> --price-out <usd per M>
```

The client engine needs `ANTHROPIC_API_KEY` (the Claude Code login does **not** work for the `anthropic` package). Without it, `--engine client` stops with a clear message and exit code 2; the agent engine is unaffected. The model comes from `--model`, then `TRIAGE_MODEL`, then the default in `client_harness.py`. Token counts are always logged; dollar cost is only estimated if you supply prices (`--price-in/--price-out` or `TRIAGE_PRICE_IN/OUT`, USD per million tokens), because prices change and are not hard-coded.

| | Agent SDK (`agent_harness.py`) | Client SDK (`client_harness.py`) |
|---|---|---|
| Who runs the loop | The SDK harness | Nobody: there is no loop |
| Model calls | 1 or more (4 turns in my test run) | Exactly 1 |
| Facts reach the model by | The prompt, plus optional tool calls to `triage-sim` | The prompt only (code already fetched them) |
| Skill | Loaded as a plugin, on demand | You read `SKILL.md` and use it as the system prompt |
| Structured output | SDK `output_format` | Forced `record_explanation` tool call (never executed) |
| Hooks, permissions, MCP | Provided by the harness | Not needed: no tools run |
| Output check and fallback | `validate_explanation` + fallback | Same code |
| Code size (non-comment lines) | 125 | 94 |
| Auth | Claude login or API key | API key only |

**Measured here (Agent engine, ALERT-1002, your Claude login):** 4 turns, about 6.2k input tokens (most from cache) and 676 output tokens, $0.013 as reported by the SDK. The client engine was **not run**: there is no API key on this machine. Expect it to use fewer input tokens, because it sends only the playbook and the facts in one call, with no tool list or skill machinery. Run both on the same alert, then compare `agent_meta` in `logs/triage_audit.jsonl` (`usage`, `num_turns`, `total_cost_usd`). Do not trust my expectation until you have the numbers.

**Which to use:** fixed steps with the facts already in hand (this triage) fit the client SDK. Open-ended investigation, where the model chooses tools and how many, fits the Agent SDK. A client call is not always cheaper: a hand-written loop with many calls can cost more than the Agent SDK. Cost follows the number of model calls and the context you send.
