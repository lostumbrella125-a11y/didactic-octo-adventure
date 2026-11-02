# Multilingual eval

Selected questions: 20 (dl-01, dl-03, dl-04, dl-09, tp-01, tp-03, tp-04, tp-08, tp-10, tp-13, ls-01, ls-02, ls-05, ls-07, ls-12, ls-13, sc-01, sc-05, na-02, na-05).
English baseline (model-compare-B-en): must_have recall 86.7% on these ids.

Pass bar: grounding failures 0, every answer in the correct language, recall within 10 points of English.
Recall = must_have recall of the cited verses on the selected ids (questions with an empty must_have do not count). eval/score.py's not_addressed framing check matches English wording only, so it is left out here (it is in the JSON for reference).

| Language | Status | Answers | Errors | Correct language | Grounding failures (score.py / cards / script) | Recall | vs English | Avg time | Avg cost |
|---|---|---|---|---|---|---|---|---|---|
| hi | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 91.7% | +5.0 pts | 23.2 s | $0.003 |
| hi-Latn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 81.7% | -5.0 pts | 22.4 s | $0.003 |
| ta | **NOT READY** | 20 | 0 | 19/20 | 0 (0 / 0 / 0) | 93.3% | +6.7 pts | 26.2 s | $0.003 |
| te | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 91.7% | +5.0 pts | 24.0 s | $0.003 |
| kn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 86.7% | +0.0 pts | 27.3 s | $0.004 |
| ml | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 87.2% | +0.5 pts | 23.0 s | $0.003 |
| mr | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 85.3% | -1.4 pts | 22.1 s | $0.003 |
| bn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 87.6% | +0.9 pts | 35.8 s | $0.005 |
| gu | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 91.7% | +5.0 pts | 21.0 s | $0.003 |

Ready: hi, hi-Latn, te, kn, ml, mr, bn, gu.
Not ready: ta.

- **ta**: 1 answer(s) not in ta: dl-03
