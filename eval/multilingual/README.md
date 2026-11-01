# Multilingual eval

This folder has 20 of the 50 English eval questions translated into every supported non-English
language, plus a scorer that compares each language's answers with the English run
(docs/CONTRACT.md sections 2 and 7).

| File | What it is |
|---|---|
| `selection.json` | The 20 base question ids (from `eval/questions.json`) |
| `questions.<code>.json` | One set per language: `hi`, `hi-Latn` (Hinglish), `ta`, `te`, `kn`, `ml`, `mr`, `bn`, `gu`. Each row is `{id, base_id, language, eval_language, question, type}` |
| `langdetect.py` | Detects the language of answer prose (Unicode script, then Hindi vs Marathi and English vs Hinglish by marker words) |
| `score_ml.py` | Multilingual scorer: JSON output and a Markdown table |
| `../api_run.py` | Runs any question file through the real HTTP API (English or translated) |

`language` is the profile language sent to the API. `eval_language` is the language the answer is
judged in. They are the same except for Hinglish: `language: "hi"`, `eval_language: "hi-Latn"`.
That follows the contract's Hinglish rule: a `hi` user who types in Latin script gets the answer in
Latin-script Hindi.

## The 20 questions and why these

The sample is stratified by question type, in proportion to the 50-question set (10 / 15 / 15 / 5 / 5,
so 40% of each type):

| Type | In the 50 | Picked | Ids |
|---|---|---|---|
| direct_lookup | 10 | 4 | dl-01, dl-03, dl-04, dl-09 |
| topic | 15 | 6 | tp-01, tp-03, tp-04, tp-08, tp-10, tp-13 |
| life_situation | 15 | 6 | ls-01, ls-02, ls-05, ls-07, ls-12, ls-13 |
| speaker_chapter | 5 | 2 | sc-01, sc-05 |
| not_addressed | 5 | 2 | na-02, na-05 |

Within each type I picked the questions that exercise different parts of the pipeline:

- **direct_lookup**: the four ways a reference can be written. dl-01 is a bare id inside a sentence
  ("2.47"), dl-03 is chapter/verse in words, dl-04 is only a reference (translated as "गीता 2.22",
  "கீதை 2.22" and so on, matching the contract's direct-lookup example), and dl-09 is a two-verse range.
  The translated forms check that the direct-lookup shortcut still fires when the words around the
  reference are not English.
- **topic**: core teachings whose Sanskrit terms the translations name directly (anger, the eternal
  soul, the restless mind, the three gunas, surrender, sthitaprajña). Query rewriting has to turn
  these into English search phrases.
- **life_situation**: personal, emotional questions where people naturally use colloquial words and
  English loanwords (exam, tension, colleague), most of all in Hinglish: exam fear, grief, revenge,
  procrastination, anxiety about the future, fear of death.
- **speaker_chapter**: one question with a chapter filter (sc-01, Arjuna in chapter 3) and one about
  the end of the book (sc-05). Speaker names are written in the user's script.
- **not_addressed**: climate change (na-02) and eating meat (na-05). The second is the harder case
  because the Gita does talk about food (chapter 17) without answering the question asked. Part 1 of
  the answer has to say plainly, in the user's language, that the Gita doesn't address it.

Translation rules: I wrote the questions the way a native speaker would type them, not word for word.
Verse references stay as digits ("2.47", "62 और 63"). No verse text is translated or inserted. The
Hindi and Marathi sets use different function words (है/आहे, में/मध्ये, नहीं/नाही), so the two can be
told apart. dl-04 is the exception: a bare "गीता 2.22" is the same in both. The Hinglish set uses
everyday romanisation ("kya", "mein", "baare") and keeps the English loanwords Hinglish speakers
actually use.

## Running

Start the server (CONTRACT section 8). Then:

```
# English, all 50 questions, through the API (compare with run-2026-11-01-r3)
python3 eval/api_run.py --base-url http://localhost:8000 --questions eval/questions.json \
    --out eval/results/run-api-en.json --workers 4 --users-db var/users.sqlite \
    --run-a-from eval/results/run-2026-11-01-r3.json
git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json      # read only; never commit
python3 eval/score.py --run eval/results/run-api-en.json --key /tmp/answer_key.json \
    --gita data/gita.json --out eval/scores/scores-api-en.json

# Each language, the 20 selected questions
for c in hi hi-Latn ta te kn ml mr bn gu; do
  python3 eval/api_run.py --base-url http://localhost:8000 \
      --questions eval/multilingual/questions.$c.json --out eval/results/ml/run-$c.json \
      --workers 4 --users-db var/users.sqlite
done

# Multilingual score vs the English API run
python3 eval/multilingual/score_ml.py --en eval/results/run-api-en.json --runs-dir eval/results/ml \
    --out-json eval/scores/ml/scores-ml.json --out-md eval/scores/ml/scores-ml.md
```

`api_run.py` signs up a fresh eval user (`eval-…@example.com`) and signs up another one when the
daily question limit runs out. With `--email/--password` it logs in to an existing account instead.
Without `--users-db`, tokens, cost and tool calls are empty, because the API doesn't return them;
time is always measured by the client. Run A (retrieval only) doesn't go through the API.
`--run-a-from` copies it from an earlier results file, `--run-a local` computes it with
`gita_search`, and the default leaves `run_a.top10` empty. `eval/score.py` needs that field to exist,
but Run A metrics are meaningless in that case.

## What score_ml checks

For each language, on the 20 selected ids:

- **Recall**: must_have recall of the cited verses, computed with `eval/score.py`'s `score()`, the
  same way as for the English run on the same ids. A selected question with no result counts as 0.
- **Correct language**: the prose of the text blocks is detected as the expected language.
  Placeholders, verse ids, quoted English (Besant) text, IAST and Latin proper names are ignored. No
  text block of 30 letters or more and no meaning line may be detected as another language.
  `answer.language` and every card's `meaning_language` must equal the profile language.
- **Grounding failures**: all of `eval/score.py`'s grounding checks, plus card-level checks. Every
  verse card's `sanskrit`, `iast`, `translation`, `translator`, `speaker` and `addressee` must equal
  the stored record in `data/gita.sqlite` exactly. `chapter`/`verse` must match the id. `user_script`
  must equal `indic_transliteration` of the stored Devanagari into the language's scheme
  (`src/pipeline/interface.py` `USER_SCRIPT`), or be null for hi/mr. The check also flags verse text
  written into the prose in Devanagari or in the user's script (any 4 consecutive words of a verse).

**Pass bar (per language):** 0 grounding failures, every answer in the correct language, every
selected question answered, and recall no more than 10 points below English. A language that misses
any of these is listed as **NOT READY** in the table, with the reasons. A language with no results
file is listed as NOT READY too, never left out.

Known limits: `eval/score.py`'s not_addressed framing check matches English wording only. It is kept
in the JSON for reference but is not part of the multilingual pass bar. The language detector relies
on marker words for Hindi vs Marathi and English vs Hinglish, so very short answers (under 12
letters) return "undetermined", which counts as a failure for a whole answer.
