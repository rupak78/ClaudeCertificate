# Foundations mock exam

Practice mock for *Claude Certified Architect - Foundations*, built from the public exam guide. All questions are original; they are not real exam items.

## Set 1 (30 questions, half-length)

- 30 questions, single correct answer, 6 scenarios (the real exam shows 4 of 6). Allow about 60 minutes.
- Domain mix follows the guide's weights: D1 8, D2 5, D3 6, D4 6, D5 5.
- Covers 29 of the 30 task statements. Task statement 5.6 (provenance in multi-source synthesis) is held for set 2 because 30 questions cannot hold six D5 items without breaking the weights.

## How to take it blind

1. Open only `set1/questions.md`. Do not open `set1/answer_key.md` or `set1/answer_key.json`.
2. Copy `my_answers_template.txt` to `my_answers.txt`; write one line per question, e.g. `7 D`.
3. Score it: `python score.py my_answers.txt` (add `--review` afterwards to print explanations for questions you missed).

## Readiness bar (a practice heuristic, not the official pass mark)

Ready = overall >= 80% **and** every domain >= 70%. With only 5 questions in D2 and D5, 70% in practice means 4 of 5. The real exam reports a scaled score (pass 720/1000); this mock cannot predict that number.

## Verify on your local install

From this folder (`mock-exam/`), Python 3.10+ and pytest:

```
pip install pytest
python -m pytest -q
```

Expect: `13 passed`.

Then a sanity run of the scorer with a throwaway file:

```
python -c "import json;k=json.load(open('set1/answer_key.json'))['key'];open('/tmp/a.txt','w').write('\n'.join(f\"{e['id']} {e['answer']}\" for e in k))"
python score.py /tmp/a.txt
```

Expect a table with 100% in every domain and a `READY` verdict (on Windows use a different temp path).

To regenerate the Markdown after editing the JSON: `python render.py`.

## Files

`set1/questions.json|md`, `set1/answer_key.json|md`, `mockexam.py` (loading and scoring), `score.py`, `render.py`, `test_mock_exam.py`.
