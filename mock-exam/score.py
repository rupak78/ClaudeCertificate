"""Scoring sheet. Usage: python score.py my_answers.txt [--set set1] [--review]"""
import argparse
from pathlib import Path

import mockexam as m


def render_sheet(result):
    lines = ["%-4s %-42s %7s %6s" % ("Dom", "Name", "Score", "Pct")]
    for d, name in m.DOMAINS.items():
        v = result["per_domain"][d]
        flag = "  <-- below %d%%" % m.DOMAIN_FLOOR if v["total"] and v["pct"] < m.DOMAIN_FLOOR else ""
        lines.append("D%-3d %-42s %3d/%-3d %5.0f%%%s" % (d, name, v["correct"], v["total"], v["pct"], flag))
    lines.append("-" * 60)
    lines.append("     %-42s %3d/%-3d %5.0f%%" % ("OVERALL", result["correct"], result["total"], result["overall"]))
    lines.append("")
    lines.append(m.verdict(result))
    if result["unanswered"]:
        lines.append("Unanswered (counted wrong): " + ", ".join(map(str, result["unanswered"])))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", help="text file with lines like '1 B'")
    ap.add_argument("--set", default="set1")
    ap.add_argument("--review", action="store_true", help="print explanations for missed questions")
    a = ap.parse_args(argv)
    _, key = m.load(a.set)
    answers = m.parse_answers(Path(a.answers).read_text(encoding="utf-8"))
    result = m.score(answers, key["key"])
    print(render_sheet(result))
    if a.review:
        by_id = {e["id"]: e for e in key["key"]}
        print("\nMissed questions:")
        for i in result["missed"]:
            e = by_id[i]
            print("\nQ%d (task %s) - you: %s, correct: %s\n  %s" % (i, e["task_statement"], answers[i], e["answer"], e["explanation"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
