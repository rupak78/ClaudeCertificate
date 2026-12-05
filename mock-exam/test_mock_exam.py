from collections import Counter

import mockexam as m
import render
import score as score_cli

Q, K = m.load("set1")
KEY = K["key"]


def test_thirty_questions_with_four_options():
    assert len(Q["questions"]) == 30
    for x in Q["questions"]:
        assert list(x["options"]) == ["A", "B", "C", "D"]
        assert all(len(v) > 20 for v in x["options"].values())


def test_questions_file_contains_no_answers():
    for x in Q["questions"]:
        assert set(x) == {"id", "scenario", "domain", "question", "options"}


def test_key_matches_questions():
    assert [e["id"] for e in KEY] == [x["id"] for x in Q["questions"]]
    assert [e["domain"] for e in KEY] == [x["domain"] for x in Q["questions"]]
    for e in KEY:
        assert e["answer"] in "ABCD" and len(e["explanation"]) > 40
        assert e["task_statement"].startswith(str(e["domain"]) + ".")


def test_domain_weights_for_30_questions():
    c = Counter(e["domain"] for e in KEY)
    assert c == {1: 8, 2: 5, 3: 6, 4: 6, 5: 5}


def test_task_statement_coverage():
    ts = {e["task_statement"] for e in KEY}
    expected = {f"1.{i}" for i in range(1, 8)} | {f"2.{i}" for i in range(1, 6)} | \
        {f"3.{i}" for i in range(1, 7)} | {f"4.{i}" for i in range(1, 7)} | {f"5.{i}" for i in range(1, 7)}
    assert expected - ts == {"5.6"}  # deferred to set 2
    assert len(ts) == 29


def test_answer_letters_balanced_and_not_longest_giveaway():
    c = Counter(e["answer"] for e in KEY)
    assert max(c.values()) <= 9 and min(c.values()) >= 6
    longest = 0
    for x, e in zip(Q["questions"], KEY):
        lens = {k: len(v) for k, v in x["options"].items()}
        longest += max(lens, key=lens.get) == e["answer"]
    assert longest <= 12  # no strong "pick the longest" shortcut


def test_scenarios_are_known():
    assert len({x["scenario"] for x in Q["questions"]}) == 6


def test_parse_answers():
    assert m.parse_answers("1 b\n# c\n2: C\n3,D\n") == {1: "B", 2: "C", 3: "D"}


def test_perfect_score_is_ready():
    r = m.score({e["id"]: e["answer"] for e in KEY}, KEY)
    assert r["overall"] == 100 and r["ready"] and not r["weak_domains"]


def test_domain_floor_blocks_ready():
    ans = {e["id"]: e["answer"] for e in KEY}
    d5 = [e["id"] for e in KEY if e["domain"] == 5][:3]  # D5: 2/5 = 40%
    for i in d5:
        ans[i] = "A" if ans[i] != "A" else "B"
    r = m.score(ans, KEY)
    assert r["overall"] >= 80 and r["weak_domains"] == [5] and not r["ready"]
    assert "Domain 5" in m.verdict(r)


def test_low_overall_not_ready_and_unanswered_wrong():
    r = m.score({}, KEY)
    assert r["overall"] == 0 and not r["ready"] and len(r["unanswered"]) == 30


def test_rendered_questions_hide_answers():
    md = render.render_questions(Q)
    assert "Correct" not in md and "Question 30" in md


def test_cli_runs(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("\n".join(f"{e['id']} {e['answer']}" for e in KEY))
    assert score_cli.main([str(f)]) == 0
    assert "READY" in capsys.readouterr().out
