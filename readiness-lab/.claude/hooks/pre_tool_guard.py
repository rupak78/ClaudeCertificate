#!/usr/bin/env python3
"""PreToolUse guard hook for Claude Code.

Claude Code runs this script before every Bash, Write, Edit or MultiEdit call
(see the matcher in .claude/settings.json). It receives the pending tool call
as JSON on stdin and answers with its exit code:

    exit 0  -> allow the call (Claude Code continues as normal)
    exit 2  -> block the call; stderr is fed back to Claude as the reason

The rules live here in code, not in a prompt, so the model cannot talk its way
past them. Every decision is appended to .claude/hooks/audit.log, which is how
you can prove the hook fired even when it allowed the call.

Rules:
  Bash
    - block `rm` with both a recursive and a force flag (rm -rf, rm -fr, rm -r -f, ...),
      also inside if/then, loops, subshells, `&`, xargs, find -exec and `bash -c`
    - block `git push --force` / `git push -f` (--force-with-lease is allowed)
    - block piping a download straight into a shell (curl ... | sh)
  Write / Edit / MultiEdit
    - block any path outside the project directory
    - block secrets (.env*, *.pem, *.key, id_rsa*) and anything under .git/
    - block edits to .claude/settings*.json and .claude/hooks/, so the agent cannot
      switch off or rewrite its own guard
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

BLOCK = 2
ALLOW = 0

PROTECTED_NAME_PATTERNS = [
    re.compile(r"^\.env(\..*)?$"),
    re.compile(r".*\.pem$"),
    re.compile(r".*\.key$"),
    re.compile(r"^id_(rsa|ed25519|ecdsa)(\.pub)?$"),
]
PROTECTED_RELATIVE = [
    re.compile(r"^\.git(/|$)"),
    re.compile(r"^\.claude/settings(\.local)?\.json$"),
    re.compile(r"^\.claude/hooks/"),
]
DOWNLOAD_TO_SHELL = re.compile(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b")
# split on ; && || | & newlines, subshell parens and command substitution
SEGMENT_SPLIT = re.compile(r"\|\||&&|;|\||&|\n|\$\(|`|\(|\)")
SHELLS = {"sh", "bash", "zsh", "dash"}


# --------------------------------------------------------------------------- Bash rules


def _segments(command: str) -> list[list[str]]:
    """Split a shell command into simple commands and tokenize each one."""
    out = []
    for part in SEGMENT_SPLIT.split(command):
        part = part.strip()
        if not part:
            continue
        try:
            tokens = shlex.split(part)
        except ValueError:  # unbalanced quotes: fall back to whitespace split
            tokens = part.split()
        # strip leading wrappers such as `sudo` or `env X=1`
        while tokens and (tokens[0] in {"sudo", "env", "command", "nohup"} or "=" in tokens[0]):
            tokens = tokens[1:]
        if tokens:
            out.append(tokens)
    return out


def _is_recursive_force_rm(tokens: list[str]) -> bool:
    """True if any bare `rm` token in this simple command has both -r and -f.

    Scanning every token (not only the first) also catches rm behind shell
    keywords and wrappers: `then rm -rf x`, `xargs rm -rf`, `find -exec rm -rf {} ;`,
    `time rm -rf x`. A false positive such as `echo rm -rf` is blocked, which is
    the safe direction for a guard.
    """
    for i, tok in enumerate(tokens):
        if Path(tok).name != "rm":
            continue
        recursive = force = False
        for arg in tokens[i + 1 :]:
            if arg == "--":
                break
            if arg == "--recursive":
                recursive = True
            elif arg == "--force":
                force = True
            elif arg.startswith("-") and not arg.startswith("--"):
                recursive |= "r" in arg[1:] or "R" in arg[1:]
                force |= "f" in arg[1:]
        if recursive and force:
            return True
    return False


def _is_force_push(tokens: list[str]) -> bool:
    if len(tokens) < 2 or Path(tokens[0]).name != "git" or "push" not in tokens[1:]:
        return False
    for tok in tokens:
        if tok == "--force" or tok.startswith("--force="):
            return True
        if tok.startswith("-") and not tok.startswith("--") and "f" in tok[1:]:
            return True
        if tok.startswith("+") and ":" in tok:  # git push origin +main:main
            return True
    return False


def check_bash(command: str) -> str | None:
    """Return a block reason, or None to allow."""
    if DOWNLOAD_TO_SHELL.search(command):
        return "Piping a download into a shell (curl | sh) is blocked. Download the script, review it, then run it."
    for tokens in _segments(command):
        # `bash -c "rm -rf x"`: check the inner script too
        if Path(tokens[0]).name in SHELLS and "-c" in tokens:
            idx = tokens.index("-c") + 1
            if idx < len(tokens):
                inner = check_bash(tokens[idx])
                if inner:
                    return inner
        if _is_recursive_force_rm(tokens):
            return (
                "Recursive force delete (rm -rf) is blocked by the project guard hook. "
                "Delete specific files without -rf, or ask the user to run it themselves."
            )
        if _is_force_push(tokens):
            return "git push --force is blocked. Use --force-with-lease or ask the user."
    return None


# --------------------------------------------------------------------------- Write/Edit rules


def check_path(file_path: str, project_dir: Path) -> str | None:
    if not file_path:
        return "No file_path given; refusing to write."
    root = project_dir.resolve()
    target = Path(file_path)
    if not target.is_absolute():
        target = root / target
    target = target.resolve()  # collapses ../ and follows symlinks
    try:
        rel = target.relative_to(root)
    except ValueError:
        return f"Writing outside the project directory is blocked: {target} is not under {root}."
    rel_posix = rel.as_posix()
    if any(p.match(rel_posix) for p in PROTECTED_RELATIVE):
        return f"{rel_posix} is protected (git internals or the guard's own settings)."
    if any(p.match(target.name) for p in PROTECTED_NAME_PATTERNS):
        return f"{rel_posix} looks like a secret or key file; writing it is blocked."
    return None


# --------------------------------------------------------------------------- entry points


def evaluate(payload: dict, project_dir: Path) -> str | None:
    """Pure decision function: return a block reason, or None to allow."""
    tool = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    if tool == "Bash":
        return check_bash(tool_input.get("command", ""))
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return check_path(tool_input.get("file_path") or tool_input.get("notebook_path", ""), project_dir)
    return None


def _audit(project_dir: Path, payload: dict, reason: str | None) -> None:
    try:
        log = project_dir / ".claude" / "hooks" / "audit.log"
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": payload.get("hook_event_name", "PreToolUse"),
            "tool": payload.get("tool_name"),
            "decision": "block" if reason else "allow",
            "reason": reason,
        }
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # logging must never break the hook


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"Guard hook could not parse its input ({exc}); blocking to fail safe.", file=sys.stderr)
        return BLOCK
    project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())
    reason = evaluate(payload, project_dir)
    _audit(project_dir, payload, reason)
    if reason:
        print(f"[pre_tool_guard] BLOCKED: {reason}", file=sys.stderr)
        return BLOCK
    return ALLOW


if __name__ == "__main__":
    sys.exit(main())
