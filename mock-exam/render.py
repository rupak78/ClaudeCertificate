"""Render set JSON files to Markdown. Usage: python render.py [set1]"""
import sys
import mockexam as m


def render_questions(q):
    out = ["# " + q["title"], "",
           "Take this blind: do NOT open answer_key.md / answer_key.json until you have finished.",
           "Suggested time: 60 minutes. One correct answer per question. Answer every question.", ""]
    scenario = None
    for x in q["questions"]:
        if x["scenario"] != scenario:
            scenario = x["scenario"]
            out += ["", "---", "", "## Scenario: " + scenario, ""]
        out += ["**Question %d**" % x["id"], "", x["question"], ""]
        out += ["- **%s)** %s" % (k, v) for k, v in x["options"].items()]
        out.append("")
    return "\n".join(out)


def render_key(q, k):
    by_id = {x["id"]: x for x in q["questions"]}
    out = ["# Answer key (do not open before you finish the mock)", "",
           "| Q | Domain | Task statement | Answer |", "|---|---|---|---|"]
    for e in k["key"]:
        out.append("| %d | D%d | %s | %s |" % (e["id"], e["domain"], e["task_statement"], e["answer"]))
    out += ["", "## Explanations", ""]
    for e in k["key"]:
        out += ["**Q%d** (D%d, task %s) - correct: **%s**" % (e["id"], e["domain"], e["task_statement"], e["answer"]),
                "", e["explanation"], ""]
    return "\n".join(out)


def main(name="set1"):
    q, k = m.load(name)
    d = m.HERE / name
    (d / "questions.md").write_text(render_questions(q), encoding="utf-8")
    (d / "answer_key.md").write_text(render_key(q, k), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
