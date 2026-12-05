"""Shared helpers for the mock exam: loading data and scoring."""
import json
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).parent
DOMAINS = OrderedDict([
    (1, "Agentic Architecture & Orchestration"),
    (2, "Tool Design & MCP Integration"),
    (3, "Claude Code Configuration & Workflows"),
    (4, "Prompt Engineering & Structured Output"),
    (5, "Context Management & Reliability"),
])
OVERALL_THRESHOLD = 80.0   # percent, overall
DOMAIN_FLOOR = 70.0        # percent, every domain


def load(set_name="set1", base=HERE):
    d = Path(base) / set_name
    questions = json.loads((d / "questions.json").read_text(encoding="utf-8"))
    key = json.loads((d / "answer_key.json").read_text(encoding="utf-8"))
    return questions, key


def parse_answers(text):
    """Parse lines like '1 B', '1: b', '1,B'. Blank lines and # comments are ignored."""
    answers = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.replace(":", " ").replace(",", " ").replace(".", " ").replace(")", " ").split()
        if len(parts) != 2 or not parts[0].isdigit() or parts[1].upper() not in "ABCD" or len(parts[1]) != 1:
            raise ValueError(f"Cannot read answer line: {raw!r}")
        answers[int(parts[0])] = parts[1].upper()
    return answers


def score(answers, key_entries):
    """Return per-domain and overall results. Unanswered questions count as wrong."""
    per = {d: {"correct": 0, "total": 0} for d in DOMAINS}
    missed, unanswered = [], []
    for e in key_entries:
        per[e["domain"]]["total"] += 1
        given = answers.get(e["id"])
        if given is None:
            unanswered.append(e["id"])
        elif given == e["answer"]:
            per[e["domain"]]["correct"] += 1
        else:
            missed.append(e["id"])
    total = sum(v["total"] for v in per.values())
    correct = sum(v["correct"] for v in per.values())
    for v in per.values():
        v["pct"] = 100.0 * v["correct"] / v["total"] if v["total"] else 0.0
    overall = 100.0 * correct / total if total else 0.0
    weak = [d for d, v in per.items() if v["total"] and v["pct"] < DOMAIN_FLOOR]
    ready = overall >= OVERALL_THRESHOLD and not weak
    return {"per_domain": per, "overall": overall, "correct": correct, "total": total,
            "missed": missed, "unanswered": unanswered, "weak_domains": weak, "ready": ready}


def verdict(result):
    if result["ready"]:
        return ("READY (by this mock's bar): overall >= %d%% and every domain >= %d%%. "
                "This is a practice heuristic, not a prediction of the real scaled score." % (OVERALL_THRESHOLD, DOMAIN_FLOOR))
    reasons = []
    if result["overall"] < OVERALL_THRESHOLD:
        reasons.append("overall %.0f%% is below %d%%" % (result["overall"], OVERALL_THRESHOLD))
    for d in result["weak_domains"]:
        reasons.append("Domain %d (%s) is %.0f%%, below %d%%" % (d, DOMAINS[d], result["per_domain"][d]["pct"], DOMAIN_FLOOR))
    return "NOT YET READY: " + "; ".join(reasons) + "."
