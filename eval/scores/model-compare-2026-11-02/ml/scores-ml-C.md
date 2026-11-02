# Multilingual eval

Selected questions: 20 (dl-01, dl-03, dl-04, dl-09, tp-01, tp-03, tp-04, tp-08, tp-10, tp-13, ls-01, ls-02, ls-05, ls-07, ls-12, ls-13, sc-01, sc-05, na-02, na-05).
English baseline (model-compare-C-en): must_have recall 100.0% on these ids.

Pass bar: grounding failures 0, every answer in the correct language, recall within 10 points of English.
Recall = must_have recall of the cited verses on the selected ids (questions with an empty must_have do not count). eval/score.py's not_addressed framing check matches English wording only, so it is left out here (it is in the JSON for reference).

| Language | Status | Answers | Errors | Correct language | Grounding failures (score.py / cards / script) | Recall | vs English | Avg time | Avg cost |
|---|---|---|---|---|---|---|---|---|---|
| hi | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 25.4 s | $0.066 |
| hi-Latn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 29.9 s | $0.060 |
| ta | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 28.6 s | $0.074 |
| te | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 91.7% | -8.3 pts | 26.2 s | $0.067 |
| kn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 97.2% | -2.8 pts | 31.1 s | $0.095 |
| ml | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 28.6 s | $0.080 |
| mr | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 24.9 s | $0.069 |
| bn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 97.2% | -2.8 pts | 48.2 s | $0.153 |
| gu | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | -5.6 pts | 23.7 s | $0.069 |

Ready: hi, hi-Latn, ta, te, kn, ml, mr, bn, gu.
Not ready: none.

