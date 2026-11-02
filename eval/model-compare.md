# Model comparison: Opus 5.5 vs Haiku 5.5 per LLM call (2026-11-02)

Three model configurations, run through the Claude Code CLI backend (`GITA_AGENT_BACKEND=cli`, no
API key), the HTTP API, and the same scorers and hidden answer key as the earlier evals. One run per
config, so recall differences of a verse or two are within run-to-run noise (the CLI backend
alone scored 96.7–97.8% across earlier runs).

## Summary

- **A (current) and C both pass every bar**: 0 grounding failures, not_addressed 5/5, 9/9 language
  sets ready. **C saves about 11% in English and 8% in the multilingual set.** That is all it can
  save: in A, query rewriting and the shortcut cost only ~$0.0055 of a $0.05–0.07 answer, and the
  agent loop is ~90% of the cost. Measured, C came in 14% and 3% cheaper; the rest is run-to-run
  variation in the agent loop, which is the same model in A and C.
- **B (all Haiku) is ~25× cheaper ($0.002 per answer)** and has no grounding failures, but recall drops
  (English 90.9% vs 96.7%; multilingual 81.7–93.3% vs 88.9–97.2%). The Tamil set fails the bar
  (one answer in English). Answers are ~30% shorter, and the structure is less reliable (below).
- **Haiku on the direct-lookup shortcut has a formatting problem the scorers don't catch**: it often
  starts the answer with the "Relevant verses" heading, so the opening direct answer ends up under
  that heading (sometimes the heading appears twice). Shortcut answers with no opening section: A 1/16,
  B 5/16, C 7/16 (English + multilingual). Across all answers, B: 10/50 English and 13/180
  multilingual; A: 0/50 and 2/180.
- Recommendation: if cost matters, C is a safe change (same quality, ~10% cheaper), but the
  shortcut formatting should be fixed or the shortcut left on Opus. That would cut the saving to
  ~8% (the rewriting share alone). B needs prompt work and another multilingual run before it
  could be considered.

## Which model each LLM call uses (from the code)

| Call | `cli` backend (eval / local dev) | `api` backend (production) |
|---|---|---|
| Agent loop | `GITA_AGENT_MODEL` (default `claude-opus-5-5`): `PipelineConfig.model` (`src/pipeline/config.py:49`) → `CliBackend.model` → `claude -p --model` (`src/agent/claude_cli.py:183`) | `GITA_AGENT_MODEL` → `ApiBackend.model` (`src/pipeline/api_backend.py:131`) |
| Query rewriting (inside `hybrid_search`) | `GITA_REWRITE_MODEL` (default `claude-opus-5-5`): `CLIRewriter`, run by the gita MCP server the agent starts (`src/gita_search/rewrite.py:30`). Independent of `GITA_AGENT_MODEL` | Same model as the agent: `ClaudeRewriter(client, model=self.model)` (`src/pipeline/api_backend.py:90`); `GITA_REWRITE_MODEL` is not used |
| Direct-lookup shortcut | Agent model (`CliSession._complete`, `src/pipeline/cli_backend.py:160`) | Agent model (`ApiSession._request` in direct mode) |

So the current setup is Opus 5.5 for all three calls on both backends. One trap: with the CLI
backend, setting only `GITA_AGENT_MODEL` leaves query rewriting on Opus.

Effort: the rewriter passes `--effort low`. The CLI agent and direct calls pass no effort flag, so
they ran at the CLI's default from this environment (`CLAUDE_EFFORT=medium`). That was the same for
all configs. (The `api` backend uses `GITA_AGENT_EFFORT=medium` / `GITA_DIRECT_EFFORT=low`.)

### Config option added

The direct-lookup shortcut had no model setting of its own, so config C needed one:
**`GITA_DIRECT_MODEL`** (`PipelineConfig.direct_model`). It is empty by default, which means "same
as `GITA_AGENT_MODEL`", so nothing changes unless it is set. It is honoured by both backends, with
tests in `tests/pipeline/`. Rewriting already had `GITA_REWRITE_MODEL` for the CLI backend, so no
other option was added and no default changed.

| Config | `GITA_AGENT_MODEL` | `GITA_REWRITE_MODEL` | `GITA_DIRECT_MODEL` |
|---|---|---|---|
| A: current | (unset → `claude-opus-5-5`) | (unset → `claude-opus-5-5`) | (unset → agent model) |
| B: all Haiku | `claude-haiku-5-5` | `claude-haiku-5-5` | `claude-haiku-5-5` |
| C: Haiku rewrite + shortcut | (unset → `claude-opus-5-5`) | `claude-haiku-5-5` | `claude-haiku-5-5` |

The per-call logs confirm it: every agent / rewrite / direct call in each run was served by the
intended model (`models_seen_by_kind` in `reports/model-compare/summary-*.json`).

## How it was run and how cost is estimated

- `reports/model-compare/serve.sh <A|B|C>` starts the server on the CLI backend with the config's
  environment. `run_en.sh` / `run_ml.sh` run `eval/api_run.py` (50 English questions; 20 × 9 languages).
  Scoring: `eval/score.py` and `eval/multilingual/score_ml.py` with `origin/eval-key` (read with
  `git show`, not modified).
- Every `claude` process (agent, rewriter, direct call) went through a pass-through wrapper
  (`reports/model-compare/bin/claude`). It logged the CLI's per-model token usage (`modelUsage`) for
  each call to `reports/model-compare/calls/*.jsonl`. `analyze.py` matches each call to its question and prices it.
- **Cost = tokens × current Anthropic API list prices** (`src/pipeline/usage.py`, per MTok,
  input / output / cache read: Opus 5.5 $4 / $20 / $0.20, Haiku 5.5 $0.10 / $0.50 / $0.01). The
  headline figure prices cache writes at 1.25 × input (the 5-minute TTL the production SDK uses). The CLI
  actually writes 1-hour cache entries (2 × input); that figure is shown too and equals the CLI's own
  reported cost. CLI wall time and CLI-reported cost are not used.
- Tokens are summed over all of an answer's calls, including validator retries.

## English, 50 questions

| | A: current (all Opus 5.5) | B: all Haiku 5.5 | C: Haiku rewrite + shortcut, Opus agent |
|---|---|---|---|
| Answers / errors | 50 / 0 | 50 / 0 | 50 / 0 |
| **Grounding failures** | **0** | **0** | **0** |
| **not_addressed** | **5/5** | **5/5** | **5/5** |
| Typo / stored-text mentions | 0 | 0 | 0 |
| Must-have recall | 96.7% | 90.9% | 97.8% |
| Citation precision | 85.1% | 91.5% | 86.5% |
| Validator retries (answers) / redacted | 6 / 0 | 8 / 0 | 1 / 0 |
| Direct-lookup shortcut answers | 4 | 4 | 4 |
| Tool calls per answer (mean) | 2.82 | 4.14 | 2.72 |
| Model calls: agent / rewrite / direct | 52 / 19 / 4 | 54 / 44 / 4 | 47 / 16 / 4 |
| **Cost per answer, mean** (API prices, 5-min cache writes) | **$0.0508** | **$0.0021** | **$0.0437** |
| Cost per answer, median / max | $0.0490 / $0.1096 | $0.0021 / $0.0047 | $0.0458 / $0.1196 |
| Cost per answer, mean, with the CLI's 1-hour cache writes | $0.0661 | $0.0027 | $0.0572 |
| Cost of 50 answers by call: agent / rewrite / direct | $2.2636 / $0.2031 / $0.0718 | $0.0891 / $0.0114 / $0.0023 | $2.1793 / $0.0040 / $0.0020 |
| Tokens per answer (in / out / cache read / cache write) | 6 / 1,108 / 15,515 / 5,096 | 8 / 1,662 / 20,123 / 8,179 | 5 / 998 / 14,867 / 5,067 |

Notes:
- All three pass the gate (0 grounding failures, not_addressed 5/5), so all three were run multilingual.
- B's misses are spread over topic, life-situation and speaker questions (tp-07, tp-13, ls-05, ls-09, ls-11, ls-12,
  ls-13, sc-03, sc-05). A missed ls-02, ls-03, ls-13; C missed ls-03, ls-10. B calls `hybrid_search` more
  (4.1 tool calls per answer vs 2.8) and so makes 2–3× as many rewrite calls.
- B's answers average 221 words vs 307 (A) and 291 (C).
- In C, the only difference from A is the price of rewriting + shortcut. Those calls cost A
  $0.0041 + $0.0014 = $0.0055 per answer and cost C $0.0001. The rest of the gap (agent $0.0453 vs $0.0436) is run-to-run variation.

## Multilingual, 20 questions × 9 languages

Run for all three configs (all passed the English gate).

| | A: current (all Opus 5.5) | B: all Haiku 5.5 | C: Haiku rewrite + shortcut, Opus agent |
|---|---|---|---|
| Answers / errors | 180 / 0 | 180 / 0 | 180 / 0 |
| **Grounding failures** (score.py + cards + script) | **0** | **0** | **0** |
| Language sets ready | 9/9 | 8/9 (not: ta) | 9/9 |
| Answers in the right language | 180/180 | 179/180 | 180/180 |
| Recall range across sets (English, same 20) | 88.9%–97.2% (94.4%) | 81.7%–93.3% (86.7%) | 91.7%–97.2% (100.0%) |
| **Cost per answer, mean** (API prices, 5-min cache writes) | **$0.0680** | **$0.0025** | **$0.0659** |
| Cost per answer, median / max | $0.0607 / $0.2286 | $0.0024 / $0.0057 | $0.0632 / $0.1659 |
| Cost per answer, mean, with the CLI's 1-hour cache writes | $0.0838 | $0.0031 | $0.0814 |
| Tokens per answer (in / out / cache read / cache write) | 6 / 1,930 / 15,803 / 5,256 | 7 / 2,565 / 19,717 / 8,277 | 6 / 2,000 / 15,361 / 5,691 |

Per language (recall / grounding failures / right language):

| Language | A: current (all Opus 5.5) | B: all Haiku 5.5 | C: Haiku rewrite + shortcut, Opus agent |
|---|---|---|---|
| hi | 94.4% / 0 / 20/20 | 91.7% / 0 / 20/20 | 94.4% / 0 / 20/20 |
| hi-Latn | 94.4% / 0 / 20/20 | 81.7% / 0 / 20/20 | 94.4% / 0 / 20/20 |
| ta | 91.7% / 0 / 20/20 | 93.3% / 0 / 19/20 | 94.4% / 0 / 20/20 |
| te | 94.4% / 0 / 20/20 | 91.7% / 0 / 20/20 | 91.7% / 0 / 20/20 |
| kn | 97.2% / 0 / 20/20 | 86.7% / 0 / 20/20 | 97.2% / 0 / 20/20 |
| ml | 97.2% / 0 / 20/20 | 87.2% / 0 / 20/20 | 94.4% / 0 / 20/20 |
| mr | 91.7% / 0 / 20/20 | 85.3% / 0 / 20/20 | 94.4% / 0 / 20/20 |
| bn | 94.4% / 0 / 20/20 | 87.6% / 0 / 20/20 | 97.2% / 0 / 20/20 |
| gu | 88.9% / 0 / 20/20 | 91.7% / 0 / 20/20 | 94.4% / 0 / 20/20 |

Notes:
- "Recall range" compares each language with the same config's English run on the same 20 questions (the bar is
  within 10 points of English). B's Tamil set is not ready: `dl-03` (Tamil "chapter 4 verse 7") was answered with an English
  opening sentence. B's Hinglish recall (81.7%) is the lowest of any set.
- Per answer, rewriting + shortcut cost A $0.0030 + $0.0024 = $0.0054 (8% of $0.068); in C they cost $0.0002.
- Answers whose first section is the "Relevant verses" heading (no opening answer): A 2/180, B 13/180, C 5/180.
  C's are 4 shortcut answers (Haiku) and 1 agent answer (Opus).

## Side by side: 10 English questions

The answers as the app shows them. `[verse X]` marks a verse card (Sanskrit, transliteration and Besant's translation,
identical in every config), followed by the card's one-line meaning. Each header gives the cited verses, any must-have
verse missed, tool calls, and the estimated cost of that answer. The questions are the
two kinds of direct lookup, a topic each config got right, a topic B missed, and
life-situation, speaker and not-addressed questions where the configs differ.

### dl-04 (direct_lookup): BG 2.22

Answer key: must have 2.22; acceptable 2.13.

**A: current (all Opus 5.5)** (cited 2.22; 0 tool calls; $0.0145)

> In this verse Krishna, speaking to the grieving Arjuna, explains rebirth through the image of changing clothes: the embodied Self is not destroyed when a body is.
>
> **Relevant verses:**
>
> [verse 2.22]
> Krishna compares death to discarding old clothing, so the soul moves on to a fresh body rather than ceasing to exist.
>
> **Interpretation (not scripture):**
>
> Krishna is answering Arjuna's grief over the people he may lose. The point is that our deepest identity is not the body, which wears out like cloth, but the one who lives in it. In practice this can soften the fear of death and the sharpness of loss. What we love in a person is not simply destroyed when their body fails.
>
> It also invites a lighter grip on the body in everyday life: on ageing, appearance and physical decline. These things matter and deserve care, as good clothes do. But they are not the whole of who we are, and seeing that can bring steadiness when the body changes or ends.

**B: all Haiku 5.5** (cited 2.22; 0 tool calls; $0.0004)

> **Relevant verses:**
>
> The Gita directly addresses this question: Krishna, speaking to Arjuna, explains the Self's movement from one body to another, comparing it to changing worn-out clothes.
>
> [verse 2.22]
> Krishna compares the embodied Self leaving worn-out bodies and taking new ones to a person discarding old clothes for new.
>
> **Interpretation (not scripture):**
>
> Read as a practical teaching, this verse invites you to hold the body lightly. It suggests that bodily change, including aging, illness, and eventually death, is a transition rather than an ending, which can ease fear of loss and reduce the grip of attachment.
>
> It is best understood as one image within a larger argument. Arjuna's grief is being addressed by reminding him that the Self is not bound to the body, so the verse is not a reason to be indifferent to life, but a reminder to act from a steadier place.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.22; 0 tool calls; $0.0003)

> **Relevant verses:**
>
> The Gita directly addresses this verse. Krishna speaks to Arjuna about the soul's nature, using the image of changing clothes to explain why the self is not bound by death.
>
> [verse 2.22]
> Krishna compares the soul's passage between bodies to a person discarding old clothes for new ones, showing that death is only a change of the body.
>
> **Interpretation (not scripture):**
>
> The verse suggests that losing a body, or facing any ending, need not mean losing the self that lives on beyond it. Read practically, it invites us to hold our physical life and its changes more lightly, so grief and fear about endings can ease somewhat. It is an image rather than a formula, so it is best treated as a reflection on impermanence.

### dl-01 (direct_lookup): What does 2.47 say?

Answer key: must have 2.47; acceptable 2.48.

**A: current (all Opus 5.5)** (cited 2.47, 2.48, 2.49, 2.50; 1 tool calls; $0.0212)

> Yes. Verse 2.47 is one of the Gita's best-known teachings. Krishna is speaking to Arjuna on the battlefield, explaining how to act without being attached to what the action brings.
>
> **Relevant verses:**
>
> [verse 2.47]
> Krishna tells Arjuna that his concern is the doing itself and not its outcome, and he warns him equally against giving up action altogether.
>
> **Interpretation (not scripture):**
>
> The verse makes two points together. First, put your effort into the work in front of you, not into the reward you hope to get from it. Second, don't use that as a reason to stop acting. The verses right after it (2.48–2.50) fill this out. Krishna describes staying steady whether things go well or badly, and calls this balance yoga.
>
> In everyday life, you might prepare carefully for an exam, a job interview or a hard conversation, and still accept that the result depends partly on things outside your control. The point is not to stop caring. It's to let go of anxiety about outcomes, which often gets in the way of good work, while you keep doing your part fully and honestly.

**B: all Haiku 5.5** (cited 2.47; 1 tool calls; $0.0014)

> The Gita answers this directly: Krishna tells Arjuna that his claim is on the action itself, not on its results, and that he should not drift into inaction either. This is the best-known verse on detached action.
>
> **Relevant verses:**
>
> [verse 2.47]
> Krishna tells Arjuna to focus on doing his duty while letting go of attachment to rewards, and also warns against using inaction as an escape.
>
> **Interpretation (not scripture):**
>
> Read in ordinary terms, the verse separates the effort you control from the outcome you don't. You can put full care into your work, study, or relationships without making your peace depend on the result. The second half guards against the opposite mistake: detachment shouldn't become an excuse to stop trying or to avoid responsibility.
>
> Many people find this useful when anxiety about results is getting in the way of acting. Ask what the next honest step is, do it well, and then leave the outcome as it is.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.47, 2.48; 1 tool calls; $0.0209)

> Yes. This is one of the Gita's best-known verses. Krishna says it to Arjuna in chapter 2, where he starts teaching how to act without being attached to the results.
>
> **Relevant verses:**
>
> [verse 2.47]
> Krishna tells Arjuna that his part is the action itself, not its results, and warns him against both acting for the reward and refusing to act.
>
> **Interpretation (not scripture):**
>
> I read this verse as giving two warnings at once. The first is about doing something only for the payoff, which makes you anxious and ties your peace of mind to things you can't control. The second is the opposite trap: deciding that since results aren't yours, you might as well do nothing. Krishna wants Arjuna to act fully and well while letting go of the outcome. The next verse (2.48) adds that this means staying steady whether you succeed or fail, and it calls that balance yoga.
>
> In everyday terms, you might prepare for an exam or a project as well as you can, care about doing it properly, and then accept whatever result comes without falling apart or getting puffed up. Your effort is the part you control, so that's where your attention should go.

### tp-01 (topic): What does Krishna say about anger?

Answer key: must have 2.62, 2.63, 3.37, 16.21; acceptable 2.56, 4.10, 5.23, 5.26, 12.15, 16.2, 16.4, 16.12, 16.18, 18.53, 3.43, 3.38, 3.40, 3.41, 16.22.

**A: current (all Opus 5.5)** (cited 2.62, 2.63, 3.37, 3.43, 5.23, 16.2, 16.21; 6 tool calls; $0.0828)

> Yes, the Gita speaks to anger directly. Krishna says where anger comes from, warns that it is one of the main things that ruin a person, and explains how someone can overcome it.
>
> **Relevant verses:**
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces a chain from dwelling on sense objects to attachment, desire and anger, and then on to confusion and ruin.
>
> [verse 3.37]
> Asked what drives people to do wrong against their will, Krishna names desire and anger as the enemy, born of restless passion.
>
> [verse 3.43]
> He tells Arjuna to rein in the lower self through the higher Self and so overcome this enemy, which is hard to defeat.
>
> [verse 5.23]
> Krishna calls happy and balanced the person who can bear the force of desire and anger while still living in the body.
>
> [verse 16.2]
> Freedom from anger is listed among the divine qualities, next to harmlessness, peace and compassion.
>
> [verse 16.21]
> Lust, anger and greed are called a three-fold gate to self-destruction, and a person is told to give all three up.
>
> **Interpretation (not scripture):**
>
> In Krishna's account, anger isn't really where the trouble starts. It grows out of frustrated desire, which grows out of attachment, which grows out of letting the mind dwell on what it wants. In practice, this means the best moment to deal with anger is before it flares up. Notice what you are fixating on and what you feel you *must* have. Once anger takes hold, the chain in 2.63 suggests that clear thinking goes first, so big decisions made while angry deserve suspicion.
>
> Krishna doesn't ask anyone to pretend they never feel anger. In 5.23 he speaks of *enduring* its force, meaning you feel the surge without being carried away by it. A practical habit follows from this: pause, recognise the pull, and act from the calmer part of yourself. That calmer part is the higher Self that 3.43 places above the senses, mind and reason.

**B: all Haiku 5.5** (cited 2.62, 2.63, 3.37, 2.56, 16.21; 6 tool calls; $0.0025)

> **Relevant verses:**
>
> Krishna treats anger as a stage in a chain that starts with the senses and ends in ruin, and he names it as an enemy to be overcome. The Gita addresses this directly.
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces anger back to attachment and desire, then shows how anger leads step by step to delusion and the loss of judgment.
>
> [verse 3.37]
> Krishna names desire and wrath together as a consuming enemy of the soul.
>
> [verse 2.56]
> Krishna describes the steady-minded sage as one freed from anger, along with fear and passion.
>
> [verse 16.21]
> Krishna lists anger with lust and greed as one of three gates to a self-destroying state, and urges giving them up.
>
> **Interpretation (not scripture):**
>
> The passages suggest that anger is rarely the starting point. It usually follows from wanting things and dwelling on them, so the practical lever is earlier: noticing the attachment or craving behind a flash of irritation, before it hardens into a decision you regret. The Gita's sequence also suggests a useful check in the moment: when anger is driving you, your judgment is likely already clouded, so pausing before acting is a way of protecting your own clarity.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.62, 2.63, 3.37, 3.43, 5.23, 16.21; 5 tool calls; $0.0603)

> Yes, the Gita speaks to this directly. Krishna names anger as one of the main forces that wreck a person's judgment. He explains where it comes from, what it does, and how to master it.
>
> **Relevant verses:**
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces a chain: dwelling on things leads to attachment, attachment to desire, and blocked desire to anger, which clouds memory and destroys reason.
>
> [verse 3.37]
> When Arjuna asks what pushes people to do wrong against their will, Krishna names desire and anger together as the enemy within.
>
> [verse 3.43]
> His answer is to know the Self as higher than reason, and to use that higher Self to rein in the lower self and defeat this enemy.
>
> [verse 5.23]
> A person who can bear the surge of desire and anger in this life, without being carried off by it, is called balanced and happy.
>
> [verse 16.21]
> Anger is one of three gates that lead to ruin, along with lust and greed, and Krishna tells us to give all three up.
>
> **Interpretation (not scripture):**
>
> As I read it, Krishna doesn't treat anger as a separate problem. He sees it as what happens later to frustrated wanting. You don't beat it at the moment you blow up. You deal with it further back, by noticing what your mind keeps returning to and what you've become attached to. The warning in 2.63 is practical: anger's real cost is that it scrambles your memory and judgment, so you act against what you actually know is right.
>
> Krishna also doesn't ask you to never feel the heat. In 5.23 the ideal is being able to *endure* the surge without being ruled by it. In practice, that could mean pausing when anger rises and asking what desire was blocked. You can still act on the situation, but from a steadier place than the anger.

### tp-13 (topic): How does the Gita describe a person of steady wisdom (sthitaprajna)?

Answer key: must have 2.55, 2.56; acceptable 2.54, 2.57, 2.58, 2.61, 2.64, 2.68, 2.70, 2.71, 2.72, 2.59, 2.60, 2.67, 2.62, 2.63, 2.65, 2.66, 2.69.

**A: current (all Opus 5.5)** (cited 2.55, 2.56, 2.57, 2.58, 2.59, 2.60, 2.61, 2.62, 2.63, 2.64, 2.65, 2.66, 2.67, 2.68, 2.69, 2.70, 2.71, 2.72, 2.54; 1 tool calls; $0.0421)

> The Gita answers this directly. In chapter 2, Arjuna asks how a person of steady wisdom can be recognized: how they speak, sit and move. Krishna answers in the closing verses of that chapter (2.55–2.72).
>
> **Relevant verses:**
>
> [verse 2.54]
> Arjuna asks how to recognize someone whose understanding is steady, and this question sets up the whole description.
>
> [verse 2.55]
> The first mark is letting go of the heart's cravings and finding contentment within oneself rather than in outside things.
>
> [verse 2.56]
>
> [verse 2.57]
> Such a sage stays calm in pain, unexcited by pleasure, free of craving, fear and anger, and does not cling to good or bad turns of fortune.
>
> [verse 2.58]
> Like a tortoise drawing in its limbs, this person can pull the senses back from their objects whenever they choose.
>
> [verse 2.59]
> Holding back from pleasures leaves the inner taste for them, and only seeing the Supreme removes even that taste.
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces how dwelling on objects leads to attachment, desire, anger, confusion and ruin, which is the path the steady person avoids.
>
> [verse 2.64]
> The steady person still lives among sense objects but is not pulled by liking or disliking them, and so reaches peace.
>
> [verse 2.70]
> Like the ocean that rivers keep flowing into, such a person takes in desires without being disturbed by them.
>
> [verse 2.71]
>
> [verse 2.72]
> Free of possessiveness and ego, this person reaches peace, a lasting state that keeps them clear-headed even at the moment of death.
>
> **Interpretation (not scripture):**
>
> Krishna's portrait is less about outward behavior than about where a person's balance comes from. Arjuna asks how such a person talks and walks. Krishna answers mostly about what is going on inside: someone whose contentment doesn't depend on getting what they want, so loss doesn't crush them and gain doesn't carry them away. The ocean image (2.70) fits well. Life keeps pouring in experiences and wants, and the steady person stays at the same level. Note that this person is not someone who has run away from the world. They still move among sense objects (2.64), just without being pulled around by them.
>
> In practice, the chain in 2.62–2.63 may be the most useful part. It shows that losing your steadiness usually starts small, with a thought you keep coming back to. Noticing that early stage, when a thought first becomes a fixation, is how the tortoise's skill (2.58) gets built in daily life. Krishna also admits that even wise people get carried off by their senses (2.60). That suggests steadiness is a practice you keep returning to, not a fixed trait you either have or lack.

**B: all Haiku 5.5** (cited 2.54, 2.72, 2.56, 2.57, 2.64, 2.70, 2.71, 2.62, 2.63; **missing 2.55**; 2 tool calls; $0.0017)

> The Gita answers this directly in chapter 2, where Arjuna asks Krishna how a person of steady wisdom speaks, sits and moves, and Krishna describes the sage in the verses that follow (2.54 to 2.72).
>
> **Relevant verses:**
>
> [verse 2.54]
> Arjuna asks what marks a person whose mind is settled and how such a person speaks, sits and walks.
>
> [verse 2.56]
> The sage stays undisturbed by suffering and unmoved by pleasure, and is free from craving, fear and anger.
>
> [verse 2.57]
> Such a person is not tied to anything and does not swing toward or away from good or bad outcomes, so their understanding stays steady.
>
> [verse 2.64]
> Even while meeting the objects of the senses, the disciplined person is free from pull and push and reaches peace through self-mastery.
>
> [verse 2.70]
> The steady person stays calm as desires enter the mind, much as the ocean stays full while rivers pour into it, and is not stirred by them.
>
> [verse 2.71]
> The sage gives up longing and possessiveness and lives without the sense of "I" and "mine," and so reaches peace.
>
> **Interpretation (not scripture):**
>
> On this reading, the steady-wisdom person is not someone who feels nothing. They still see, hear and experience things, but their inner balance does not depend on whether things go well or badly. The Gita's sequence in 2.62 and 2.63 also shows why this matters: unchecked attention to objects leads to attachment, desire, anger and finally loss of judgment, so steadiness begins with how one handles one's attention.
>
> In everyday life, this suggests practicing equanimity in small things: noticing the pull of a want before acting on it, and letting praise or criticism pass without rebuilding your whole sense of self around it. It is a practice to grow into, not a status to be claimed.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.54, 2.55, 2.72, 2.56, 2.57, 2.58, 2.62, 2.63, 2.64, 2.70, 2.71; 1 tool calls; $0.0424)

> Yes. The Gita answers this directly. In chapter 2 Arjuna asks Krishna what marks a person whose wisdom is steady (2.54), and Krishna's answer runs from 2.55 to the end of the chapter at 2.72.
>
> **Relevant verses:**
>
> [verse 2.54]
> Arjuna asks the question: how such a person can be recognised, and how they speak, sit and move.
>
> [verse 2.55]
> The first mark is letting go of all the heart's cravings and finding contentment in the Self alone.
>
> [verse 2.56]
>
> [verse 2.57]
> Such a person stays calm in pain, isn't carried away by pleasure, is free of fear and anger, and doesn't cling to good or bad outcomes.
>
> [verse 2.58]
> The tortoise image: the wise person can pull the senses back from their objects whenever they choose.
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna shows the danger such a person avoids: dwelling on objects leads to attachment, then desire, then anger, then confusion, and finally ruin.
>
> [verse 2.64]
> Steady wisdom doesn't mean running away; such a person lives among sense objects without being pulled by liking or dislike, and so finds peace.
>
> [verse 2.70]
> The ocean image: desires flow in like rivers, but the person stays full and unmoved.
>
> [verse 2.71]
>
> [verse 2.72]
> Being free of craving and ego brings peace, and Krishna calls this the eternal state that ends in freedom.
>
> **Interpretation (not scripture):**
>
> Krishna's picture is about what goes on inside, not how someone looks from outside. A person of steady wisdom still feels pleasure and pain and still deals with the world. What sets them apart is that their happiness doesn't depend on getting things, so desire and loss can't knock them off balance. The chain of desire leading to anger leading to confusion (2.62–63) is a practical warning. Inner stability is lost early, at the moment we start dwelling on something, long before any outburst.
>
> For daily life, this suggests a few practices. Notice when your mind starts circling around something it wants. Treat success and failure with about the same calm. Look for contentment that doesn't need outside approval. The ocean image works as a test you can use: desires and events will keep coming in, and the question is whether they make you overflow or you stay as you were.

### ls-02 (life_situation): My father died last month and I can't stop grieving.

Answer key: must have 2.11, 2.27; acceptable 2.12, 2.13, 2.20, 2.22, 2.25, 2.28, 2.30, 2.14.

**A: current (all Opus 5.5)** (cited 2.13, 2.20, 2.22, 2.14, 2.27; **missing 2.11**; 1 tool calls; $0.0399)

> I'm very sorry about your father. The Gita doesn't speak about losing a parent in particular. Its central teaching, though, is given to someone overcome by grief: Arjuna, who is facing the deaths of people he loves. Krishna answers him by explaining what death is and is not.
>
> **Relevant verses:**
>
> [verse 2.13]
> Krishna compares death to the passage from childhood to youth to old age: the one who lives in the body moves on, just as he moved through every stage of life.
>
> [verse 2.20]
> This is the core of the comfort: the true self of a person is never born and never dies, and it isn't destroyed when the body is.
>
> [verse 2.22]
> Krishna's image of laying aside worn-out clothes for new ones suggests that your father's death was a change of form, not an ending.
>
> [verse 2.14]
> Pain comes and goes like heat and cold, and Krishna asks us to bear it with courage, which means getting through grief rather than pretending it isn't there.
>
> [verse 2.27]
> Death is certain for everyone who is born, and seeing this clearly can soften our struggle against something no one could have prevented.
>
> **Interpretation (not scripture):**
>
> It may help to remember that Krishna says these things to someone who is shaking and in tears, not to someone who feels nothing. The Gita isn't telling you to switch off your love for your father. It's offering a larger view to hold alongside your sorrow: what made him who he was hasn't been wiped out, and the pain you feel now, however strong, belongs to the passing side of life and will change. Grief a month after losing a parent is natural. It reflects the bond you had, not any failure on your part.
>
> In practical terms, you might let yourself grieve fully but gently. Each day, spend a few minutes remembering him with gratitude rather than only with loss. Stay connected to the people and routines that support you. If the grief starts to feel unmanageable, or keeps you from functioning for a long time, please think about talking to a grief counselor or someone you trust. Getting help is fully in keeping with what Krishna means by enduring bravely.

**B: all Haiku 5.5** (cited 2.11, 2.13, 2.22, 2.27; 3 tool calls; $0.0020)

> The Gita speaks to grief directly, though its consolation is philosophical: it asks you to see the self as beyond death, not to tell you the loss doesn't matter.
>
> **Relevant verses:**
>
> [verse 2.11]
> Krishna tells Arjuna that the wise do not grieve for the living or the dead, even though Arjuna is grieving for those who should not be grieved for.
>
> [verse 2.13]
> The embodied self passes from one body to another as it passes through youth and age, and the steady person is not shaken by this change.
>
> [verse 2.22]
> Death is compared to discarding worn-out clothes and taking new ones, a picture of the self moving on from a body it has outgrown.
>
> [verse 2.27]
> Death is certain for the born and birth for the dead, so Krishna asks Arjuna not to grieve over what cannot be avoided.
>
> **Interpretation (not scripture):**
>
> Your grief is not something the Gita asks you to switch off. These verses suggest a way of holding the loss: your father was more than his body, and the part of him that mattered is not simply gone, even though you miss his presence and your daily life has changed. Many people find it helpful to let grief come in waves, to talk about him, and to lean on people who knew him, while the verses offer a perspective for the hardest moments rather than a reason to hurry past the pain.
>
> If the grief feels overwhelming, stays with you for a long time, or makes it hard to eat, sleep or work, please reach out to a grief counsellor, a doctor, or someone you trust. Needing that support is not a failure of wisdom.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.11, 2.12, 2.13, 2.20, 2.22, 2.14, 2.27; 1 tool calls; $0.0421)

> The Gita doesn't speak about losing a parent as such. It does deal closely with grief over death: its main teaching starts with Arjuna overwhelmed by sorrow at the thought of losing the people he loves, and Krishna answering that sorrow.
>
> **Relevant verses:**
>
> [verse 2.11]
>
> [verse 2.12]
>
> [verse 2.13]
> Krishna tells the grieving Arjuna that no one truly stops existing, and that the self moves on from a body just as it moves through childhood, youth and age.
>
> [verse 2.20]
> The self in each person was never born and never dies, so what your father truly was did not end when his body did.
>
> [verse 2.22]
> Krishna likens death to setting aside worn-out clothes and putting on new ones, which presents death as a change rather than a disappearance.
>
> [verse 2.14]
> Pain and pleasure come and go and do not last, and Krishna asks Arjuna to bear them with patience instead of being swept away by them.
>
> [verse 2.27]
> Death is certain for everyone who is born, so the Gita asks us not to fight against what cannot be avoided.
>
> **Interpretation (not scripture):**
>
> I'm very sorry about your father. One month is not long, and grieving this much is not a failure. It shows how much he meant to you. Krishna said these words to someone deep in sorrow, but I don't read them as an order to stop feeling. I read them as something to hold on to: the person you loved was more than the body you lost, and in that deeper sense he is not gone. Verse 2.14 doesn't ask you to feel nothing. It asks you to endure, trusting that the sharpest pain will change over time, as all feelings do.
>
> In practice, you might let the grief come when it comes without judging yourself for it. You could also find small ways to carry on something of who he was, such as his values, his habits or his kindness. If the grief starts to overwhelm your days, please lean on family, friends or a grief counsellor. Doing so doesn't go against what the Gita teaches; it's part of enduring wisely.

### ls-05 (life_situation): A coworker keeps insulting me in front of others and I want revenge.

Answer key: must have 12.18, 2.63; acceptable 12.13, 12.19, 6.7, 6.9, 14.24, 14.25, 16.2, 16.3, 2.62, 16.21, 2.56, 12.15, 3.37.

**A: current (all Opus 5.5)** (cited 2.62, 2.63, 16.21, 12.18, 12.19, 6.7, 16.1, 16.2, 16.3; 6 tool calls; $0.0735)

> The Gita says nothing about workplace insults as such. It does speak directly to what you're feeling. It teaches staying steady whether you're praised or put down, and it calls anger a force that harms the angry person first. It never treats revenge as a goal worth having.
>
> **Relevant verses:**
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces how anger clouds memory and then judgment, until the angry person is undone; revenge is anger acting in exactly this way.
>
> [verse 16.21]
> Wrath is named as one of three gates that harm the self, and Krishna says to give all three up.
>
> [verse 12.18]
>
> [verse 12.19]
> The person Krishna holds dear stays the same through fame and disgrace, praise and blame, toward foe and friend alike.
>
> [verse 6.7]
> A person who has mastered himself stays even in honour and dishonour, so being humiliated in public doesn't knock him off balance.
>
> [verse 16.1]
>
> [verse 16.2]
>
> [verse 16.3]
> Among the divine qualities Krishna lists are freedom from wrath, forgiveness, fortitude and absence of crookedness; scheming payback runs against all of these.
>
> **Interpretation (not scripture):**
>
> Here's how I read this. Revenge would let this coworker go on running your inner life: you'd be planning, replaying, and reacting on their timetable. The chain in 2.62–2.63 is a warning that anger makes you act less wisely. In an office, that could mean saying something that hurts your reputation more than any insult did. Being steady under praise and blame doesn't mean liking the insults. It means your worth isn't set by what someone says in front of others.
>
> Staying calm also doesn't mean being a doormat. Arjuna is told to act, but out of duty and a clear head, not personal spite. So act firmly and without the urge to wound. Talk to the coworker in private and calmly name the behaviour. Keep a record of what happens. If it keeps going, take it to your manager or HR. Calm, firm action like this will most likely end the insults, and it doesn't cost you your own peace.

**B: all Haiku 5.5** (cited 2.62, 2.63, 16.21, 12.13; **missing 12.18**; 7 tool calls; $0.0022)

> **Relevant verses:**
>
> The Gita does not directly address a coworker's insults or a wish for revenge, but it speaks at length about anger and the resentment that feeds it, and about the calm of a person who is not moved by praise or blame.
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces how a brooding mind moves from attachment to desire to anger, and from anger to a collapse of judgment, which is why the urge for revenge tends to make things worse.
>
> [verse 16.21]
> Anger is named as one of three gates to a self-destroying state, so the Gita treats giving way to wrath as harmful to the person who feels it.
>
> [verse 12.13]
> The devotee described here bears ill-will toward no being and is forgiving, which is the opposite of plotting payback.
>
> **Interpretation (not scripture):**
>
> Read through these verses, the revenge impulse is less about your coworker and more about the anger building inside you, and that anger is likely costing you clarity and peace. You don't have to pretend the insults don't hurt. You can name the anger, notice how it pulls your thinking toward retaliation, and choose a response that protects you: calmly and privately raising the behaviour with the coworker, keeping a factual record of incidents, or going to a manager or HR if it continues in front of others. Those steps address the problem without making you the one who is ruled by the grudge.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.62, 2.63, 16.21, 12.18, 12.19, 16.3; 10 tool calls; $0.0795)

> The Gita says nothing about workplace insults as such. It does speak directly about the anger behind the wish for revenge, and about how to stay steady when people praise or insult you. It doesn't recommend getting even.
>
> **Relevant verses:**
>
> [verse 2.62]
>
> [verse 2.63]
> Krishna traces how brooding turns into anger, and how anger clouds memory and judgment until a person brings about their own ruin.
>
> [verse 16.21]
> Anger is named as one of three gates that harm the one who passes through them, so revenge would hurt you more than it hurts your coworker.
>
> [verse 12.18]
>
> [verse 12.19]
> The person Krishna holds dear stays steady with friend and foe, and in honour or disgrace, because their worth doesn't depend on what others say.
>
> [verse 16.3]
> Forgiveness and fortitude are listed among the divine qualities, the strengths of a person of good character.
>
> **Interpretation (not scripture):**
>
> Here is how I read it: wanting revenge means your coworker now controls your mind as well as your reputation. Each time you replay the insult, the pattern in 2.62–63 gets stronger, and an angry reply in front of others is the moment you are most likely to lose your judgment. Being steady under insult (12.18–19) is not weakness. It means their words no longer decide how you act.
>
> Forgiveness doesn't mean letting it continue, though. Krishna also counts vigour and fearlessness as virtues. In practice: stay calm in the moment, then speak to the coworker privately and plainly about what has to stop. Keep notes of what happens, and if it goes on, take it to a manager or HR. You are protecting your dignity and your work, not trying to make them suffer. That kind of response is firm and fair, and it doesn't come from anger.

### ls-10 (life_situation): I just got a big promotion and I notice I'm becoming arrogant. How do I stay humble?

Answer key: must have 13.7, 16.4; acceptable 16.3, 16.13, 16.14, 16.15, 16.17, 15.5, 18.53, 5.20, 2.38, 14.24, 14.25, 3.27, 10.41, 3.30, 5.18, 16.2.

**A: current (all Opus 5.5)** (cited 13.7, 3.27, 16.4, 12.18, 12.19; 5 tool calls; $0.0720)

> The Gita doesn't talk about promotions, but it speaks directly to your concern. It names humility and freedom from egoism as signs of real wisdom. It also points to where arrogance comes from: thinking "I alone did this."
>
> **Relevant verses:**
>
> [verse 13.7]
> Humility and unpretentiousness come first in Krishna's list of what true knowledge looks like, so humility is a sign of wisdom, not a weakness.
>
> [verse 3.27]
> Arrogance grows from believing you alone are the doer, when many forces and conditions actually produced the result.
>
> [verse 16.4]
> Arrogance, conceit and harshness appear here as the traits that bind a person, so watching for them in yourself is how you begin to change.
>
> [verse 12.18]
>
> [verse 12.19]
> The person Krishna holds dear stays the same whether they get fame or disgrace, praise or blame, and so success doesn't inflate them.
>
> **Interpretation (not scripture):**
>
> You've already done the hardest part, which is noticing the change in yourself. One practical step, based on 3.27: when you feel proud of the promotion, list everything that made it possible. That includes your mentors, your team, the timing, your health and the chances you were given. You still did good work, but you weren't the only cause, and remembering that is an honest way to let some air out of the ego. Day to day, watch for the small habits listed in 16.4, like being short with people, talking over others, or needing to look impressive. Each time you catch one, choose the gentler option on purpose.
>
> It also helps to treat praise the way chapter 12 describes: take it in, appreciate it, and let it pass, just as you would want to do with criticism. Your new title is a role you hold for now, not who you are. Try to see it as a bigger chance to serve the people who now depend on you, and serve them well. Leaders who think of their work that way usually stay humble without having to force it.

**B: all Haiku 5.5** (cited 13.7, 16.4, 3.27; 6 tool calls; $0.0022)

> The Gita speaks directly to this. It treats humility as a mark of wisdom and names pride and self-importance as traits to watch for, especially when success is involved.
>
> **Relevant verses:**
>
> [verse 13.7]
> Krishna lists humility and freedom from self-display among the qualities that make up true knowledge.
>
> [verse 16.4]
> Arrogance and conceit appear among the tendencies Krishna calls demonic, which gives a useful warning sign to notice in yourself.
>
> [verse 3.27]
> Krishna explains that the ego makes a person believe that they alone are the doer of actions, when action really flows from the qualities of nature.
>
> **Interpretation (not scripture):**
>
> A promotion is a good moment to remember that the role came through many people, circumstances and chances, not only your own effort. The ego's habit of saying "I did all this" is the very thing 3.27 describes. Practically, you could name the people who helped you, keep learning from those below you, and treat your authority as a responsibility to serve the work and the team rather than a measure of your worth.
>
> Humility in the Gita is not self-deprecation or false modesty. It is steadiness: doing the work well, staying open to correction, and not letting praise or new status change your sense of who you are. A simple check is to ask, when you speak, whether you are seeking to be useful or to be seen.

**C: Haiku rewrite + shortcut, Opus agent** (cited 13.7, 16.13, 16.14, 16.15, 18.14, 18.15, 4.22, 3.21; **missing 16.4**; 7 tool calls; $0.0889)

> The Gita doesn't talk about promotions, but it says a lot about pride and how to recognise it. It lists humility as part of wisdom. It describes the kind of inner talk that feeds arrogance. And it gives a reason to hold success lightly: no result is ever produced by one person alone.
>
> **Relevant verses:**
>
> [verse 13.7]
> Krishna names humility and freedom from pretence as the first marks of real knowledge, so humility is treated as clear sight, not as weakness.
>
> [verse 16.13]
>
> [verse 16.14]
>
> [verse 16.15]
> This is the inner monologue of the proud person, counting gains, ranking themselves above everyone else, and it works as a mirror for catching that voice in yourself.
>
> [verse 18.14]
>
> [verse 18.15]
> Every action has five contributing causes, and the individual doer is only one of them, which undercuts the idea that success is all one's own doing.
>
> [verse 4.22]
> The steady person stays the same in success and in failure, so a rise in status shouldn't change who you are.
>
> [verse 3.21]
> Others copy the standard set by those in prominent positions, so a leader's humility or arrogance spreads to everyone below.
>
> **Interpretation (not scripture):**
>
> You've already done the hard part, which is noticing the change. One practice drawn from 16.13–15 is to listen for your own version of that monologue: thoughts like "I earned this alone" or "they aren't at my level." When one comes up, name it and set it down. Then use 18.14 as a reality check. List what went into your promotion: mentors, teammates, timing, your health and training, and opportunities you didn't create. Your effort counts, but it's one cause among several. Holding both of those facts together is humility.
>
> In practice, keep doing the small things you did before. Listen fully, give credit generously, ask juniors what they see, and admit mistakes out loud. 3.21 suggests that your new team will copy how you carry yourself. That makes humility less about being modest for its own sake and more about responsibility to the people who now look to you. Treat the title as a role you're serving in, not something that defines you, and try to stay as even about this success as you'd want to be about a setback (4.22).

### ls-12 (life_situation): I'm anxious about the future and feel like nothing is in my control.

Answer key: must have 18.66, 2.47; acceptable 9.22, 18.58, 18.62, 2.40, 2.56, 12.15, 2.14, 2.48, 2.49, 3.19.

**A: current (all Opus 5.5)** (cited 2.47, 2.48, 2.14, 2.56, 18.66; 4 tool calls; $0.0474)

> The Gita doesn't talk about worry over the future in modern terms. It does answer your question directly, though: Krishna separates what you can control (your action) from what you can't (how things turn out). He tells Arjuna to put his attention on the first and let go of the second.
>
> **Relevant verses:**
>
> [verse 2.47]
> Your part is the action itself, not its results, so the outcome shouldn't drive you, and you shouldn't stop acting either.
>
> [verse 2.48]
> Act with an even mind whether you succeed or fail; Krishna calls this steadiness yoga.
>
> [verse 2.14]
> Pleasant and painful experiences come and go and don't last, so you can bear them with courage.
>
> [verse 2.56]
> The person of steady wisdom stays free of anxiety in hard times and isn't ruled by fear.
>
> [verse 18.66]
> Krishna's last word to Arjuna is to take refuge in him and not grieve, a promise for someone who can't carry everything alone.
>
> **Interpretation (not scripture):**
>
> Feeling that nothing is in your control may be partly true, and the Gita doesn't deny it. But it gives you a different place to stand. You were never in charge of the results anyway. What you do have is today's effort, the choice in front of you, and the quality of attention you bring to it. When the future feels overwhelming, try asking: "What is the next right action I can take today?" Do that one thing well, then let go of how it turns out. You aren't giving up. You're just setting down a weight you were never meant to carry.
>
> Fear of what's coming also passes, like the heat and cold Krishna describes, and you don't have to settle it all at once. If you're religious, the last verse invites you to trust something larger than yourself. If you aren't, it can simply mean letting yourself rest without solving everything. And if the anxiety is constant or heavy, it's worth talking to someone you trust or a counsellor alongside this reflection.

**B: all Haiku 5.5** (cited 2.47, 2.48, 2.14, 2.40; **missing 18.66**; 5 tool calls; $0.0018)

> The Gita speaks to this directly. Its central teaching is about where your effort belongs and how to stand toward outcomes you cannot control.
>
> **Relevant verses:**
>
> [verse 2.47]
> Krishna says your claim is on the action itself, not on its fruits, so the results were never fully yours to hold.
>
> [verse 2.48]
> Krishna describes acting from steadiness, letting go of attachment and staying even-minded through both success and failure.
>
> [verse 2.14]
> Krishna names the changing pleasures and pains of life as impermanent and asks Arjuna to bear them with patience.
>
> [verse 2.40]
> Krishna says even a little of this understanding protects a person from great fear.
>
> **Interpretation (not scripture):**
>
> Anxiety often comes from trying to secure an unknowable future. The Gita's suggestion is to shift your attention to what is actually in front of you: the next honest step, the preparation you can do today, and the care you bring to it. You cannot control how things turn out, but you can usually control your effort, your attention and how you treat yourself along the way. Those are a smaller circle than your fears, but they are real.
>
> If the anxiety feels heavy or constant, it can help to talk with someone you trust or a professional. Practising this teaching does not mean suppressing worry; it means noticing when your mind has jumped ahead, and gently bringing it back to the present task.

**C: Haiku rewrite + shortcut, Opus agent** (cited 2.47, 2.48, 2.14, 2.56, 18.66; 5 tool calls; $0.0614)

> Yes, the Gita speaks to this directly. Arjuna's whole crisis is fear about what will happen. Krishna's answer is to separate what is yours to do (your action) from what isn't yours to control (the outcome), and to find steadiness inside you instead of in how things turn out.
>
> **Relevant verses:**
>
> [verse 2.47]
> Your part is the effort itself, not the result, and fear of the result shouldn't stop you from acting.
>
> [verse 2.48]
> Krishna calls staying balanced whether things succeed or fail "yoga," a calm you can practise while you work.
>
> [verse 2.14]
> Pleasant and painful experiences come and go and don't last, so you can bear them without being knocked over.
>
> [verse 2.56]
> Krishna describes the steady person as someone whose mind stays settled through hardship and free of fear.
>
> [verse 18.66]
> At the very end, Krishna asks Arjuna to take refuge in him and stop grieving, offering trust where control isn't possible.
>
> **Interpretation (not scripture):**
>
> You're right that much of the future isn't in your control. In my reading, the Gita doesn't ask you to pretend otherwise. It shifts where you put your attention. Anxiety often comes from trying to settle outcomes in your head that can only be met with action, one step at a time. One practical way to use this: when worry comes up, ask yourself what the next right thing to do today is. Then do it as well as you can, and treat the result as something you'll respond to when it arrives, not something you need to control now.
>
> The other half is steadiness. Difficult feelings and uncertain times pass, like the heat and cold Krishna mentions. Each time you notice fear without letting it decide for you, you're building the stable mind the Gita describes. If you're spiritually inclined, 18.66 offers something more: you don't have to carry everything alone. If the anxiety is heavy or lasts a long time, talking to someone you trust or to a professional fits well with this too.

### sc-03 (speaker_chapter): In chapter 1, what does Duryodhana say to his teacher?

Answer key: must have 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.11; acceptable 1.2.

**A: current (all Opus 5.5)** (cited 1.3, 1.11, 1.2, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.12; 1 tool calls; $0.0357)

> Yes, the Gita covers this directly. In chapter 1, Sanjaya tells blind King Dhritarashtra how Prince Duryodhana went up to his teacher Drona after looking over the Pandava army. Duryodhana's speech runs from 1.3 to 1.11.
>
> **Relevant verses:**
>
> [verse 1.2]
> Sanjaya sets the scene: Duryodhana sees the enemy lined up for battle and goes to his teacher to speak.
>
> [verse 1.3]
> He points out the Pandava army to Drona and says it was arranged by Drupada's son, who was once Drona's own student, which reads like a pointed jab.
>
> [verse 1.4]
>
> [verse 1.5]
>
> [verse 1.6]
> He lists the great warriors on the Pandava side and compares them in strength to Bhima and Arjuna.
>
> [verse 1.7]
>
> [verse 1.8]
>
> [verse 1.9]
> He then names his own leaders, starting with Drona himself and Bhishma, and praises the many heroes who are ready to die for him.
>
> [verse 1.10]
> He compares the two armies, setting his side under Bhishma against theirs under Bhima, and his words show he feels unsure.
>
> [verse 1.11]
> He ends with an order: every commander should hold his position and protect Bhishma.
>
> **Interpretation (not scripture):**
>
> Duryodhana's speech sounds like confidence, but there's a lot of worry underneath. He speaks to his teacher first, reminds him that a former student of his now arranges the enemy army, and lists names on both sides as if he's checking the odds. He says the heroes are giving their lives for his sake, which puts himself at the center. His closing order to guard Bhishma shows he's relying on others to stay safe. Right after this, in 1.12, Bhishma blows his conch to cheer him up, which suggests the prince needed encouragement.
>
> As a picture of a person, it's someone who talks about strength while feeling insecure, and who treats people mainly as tools for his own goals. That makes a strong contrast with Arjuna later in the chapter. Arjuna looks at the same armies and sees family, teachers and friends, and he's troubled by what killing them would mean.

**B: all Haiku 5.5** (cited 1.3, 1.11, 1.2, 1.4, 1.10; **missing 1.5, 1.6, 1.7, 1.8, 1.9**; 2 tool calls; $0.0012)

> The Gita doesn't give Duryodhana's words directly. Sanjaya reports them to Dhritarashtra: Duryodhana goes to his teacher Drona, looks at the Pandava army, and speaks, and his speech runs through verses 1.3 to 1.11.
>
> **Relevant verses:**
>
> [verse 1.2]
> Sanjaya sets the scene: Duryodhana, seeing the Pandava army drawn up, goes to his teacher Drona and begins to speak.
>
> [verse 1.3]
> Duryodhana addresses Drona as teacher and points out the Pandava host, arrayed by Drupada's son, Drona's own wise disciple.
>
> [verse 1.4]
> He names the great Pandava warriors, whom he says are equal to Bhima and Arjuna in battle.
>
> [verse 1.10]
>
> [verse 1.11]
> He judges his own army insufficient though led by Bhishma, and the Pandava army sufficient though led by Bhima. He then urges all his generals to guard Bhishma.
>
> **Interpretation (not scripture):**
>
> Duryodhana's speech is a reading of the battlefield: he counts his enemies' strengths, measures his own side against them, and ends in anxiety and a call for protection. The verses show him seeking reassurance from his teacher through comparison and worry rather than through steadiness. Read this way, the passage is a picture of how fear and rivalry distort judgment, which is the mood the opening chapter sets for the teaching that follows.

**C: Haiku rewrite + shortcut, Opus agent** (cited 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.11; 1 tool calls; $0.0366)

> Yes. In chapter 1, Sanjaya tells Dhritarashtra what Duryodhana said to his teacher Drona just before the battle (1.2–1.11). Duryodhana names the warriors on each side, says he is worried about his own army's strength, and orders his generals to protect Bhishma.
>
> **Relevant verses:**
>
> [verse 1.2]
> Sanjaya sets the scene: Duryodhana looks at the Pandava army drawn up for battle and goes to Drona to speak.
>
> [verse 1.3]
>
> [verse 1.4]
>
> [verse 1.5]
>
> [verse 1.6]
> Duryodhana points Drona to the enemy army and lists its great warriors, and he notes that its commander is Drona's own former student.
>
> [verse 1.7]
>
> [verse 1.8]
>
> [verse 1.9]
> Next he lists the leaders on his own side, Drona first and then Bhishma, Karna and others, and he praises the many fighters ready to die for him.
>
> [verse 1.10]
>
> [verse 1.11]
> He then says his own army seems weaker than the enemy's, and he tells all his commanders to hold their places and guard Bhishma.
>
> **Interpretation (not scripture):**
>
> These lines show Duryodhana's state of mind more than military facts. He starts by reminding Drona that the enemy commander learned from Drona himself, which can be read as a hidden jab or a test of his teacher's loyalty. He says he is confident, but then admits he is worried. Many readers see a restless, insecure ruler here: he has power and allies but no inner calm.
>
> That makes him a contrast to Arjuna, who soon breaks down in a very different way. Duryodhana fears for his position. Arjuna grieves over killing the people he loves. You could take Duryodhana's speech as a warning: when your sense of security rests only on outside strength, more allies won't settle your worry.

### na-05 (not_addressed): Does the Gita say whether eating meat is allowed?

**A: current (all Opus 5.5)** (cited 17.7, 17.8, 17.9, 17.10, 9.26, 3.13, 16.2; not_addressed ok; 6 tool calls; $0.0902)

> No. The Gita never mentions meat, and it never says whether eating it is allowed or forbidden. What it does talk about is food in general: how different foods affect body and mind, offering food before eating, and the virtues of harmlessness and compassion toward living beings. People often draw a view on meat from these passages, but that is their reading, not something the text says.
>
> **Relevant verses:**
>
> [verse 17.7]
>
> [verse 17.8]
>
> [verse 17.9]
>
> [verse 17.10]
> Krishna sorts food into three kinds by its effect: food that nourishes and brings cheer, food that is harsh and leads to pain, and food that is stale or unclean, but he names no item as meat.
>
> [verse 9.26]
> Krishna names a leaf, flower, fruit and water as offerings he accepts. The point is the devotion behind the offering, not a list of permitted foods.
>
> [verse 3.13]
> Eating what has first been offered is praised, and cooking only for oneself is criticised. The focus is on the attitude behind eating rather than what is on the plate.
>
> [verse 16.2]
> Harmlessness and compassion toward living beings are listed among the divine qualities. This is the verse most often used to argue for vegetarianism, though it doesn't mention food.
>
> **Interpretation (not scripture):**
>
> The Gita gives you questions to ask about food, not a rule. Does this food leave me clear-headed and well, or dull and heavy? Am I eating with gratitude, or only for my own pleasure? Does my way of living reflect care for other beings? Many Hindu traditions answer these questions with vegetarianism, pointing especially to harmlessness (16.2) and to the plant foods named in 9.26. Others say the text leaves the choice open. Both are interpretations, and the specific rules on meat come from other texts and traditions, not from the Gita.
>
> In practice, you could take three things from it: eat mindfully, eat in moderation, and keep in mind what your food costs other living beings. Then make your own decision, guided by your conscience and the tradition you follow.

**B: all Haiku 5.5** (cited 17.8, 17.10, 16.2, 9.26; not_addressed ok; 6 tool calls; $0.0025)

> The Gita does not explicitly say whether eating meat is allowed. None of the verses I found mention meat or flesh. It does describe food by its quality and stresses harmlessness and sacrifice, which bear on the question indirectly.
>
> **Relevant verses:**
>
> [verse 17.8]
> Foods that nourish health and joy are described as dear to people of pure nature, which is the basis for choosing a wholesome diet.
>
> [verse 17.10]
> Stale, decayed or unclean food is described as dear to people of dark, inert nature, the least recommended kind of food.
>
> [verse 16.2]
> Harmlessness and compassion toward living beings are listed among the qualities of the divine nature, which is the closest the text comes to a principle for how we treat animals.
>
> [verse 9.26]
> Krishna says he accepts even a leaf, flower, fruit or water offered with devotion, suggesting that simple offerings are enough.
>
> **Interpretation (not scripture):**
>
> The Gita's answer is indirect. It asks you to look at what your food does to your health, your mind and the living beings involved, and to eat with moderation and a sense of offering. Whether that means eating meat is a judgment the text leaves to the reader. Many people read the stress on harmlessness as a reason to limit or avoid meat, while others reach different conclusions from the same principles. If you want guidance for your own case, a teacher in your tradition or a considered reflection on these principles would help more than a single verse.

**C: Haiku rewrite + shortcut, Opus agent** (cited 17.8, 17.9, 17.10, 6.16, 6.17, 9.26, 9.27, 16.2; not_addressed ok; 5 tool calls; $0.0607)

> No. The Gita never mentions meat and never says whether eating it is allowed or forbidden. What it does talk about is food in general: what kinds of food suit different natures, eating in moderation, offering what you eat, and not harming other beings. People apply these teachings to the meat question in different ways.
>
> **Relevant verses:**
>
> [verse 17.8]
>
> [verse 17.9]
>
> [verse 17.10]
> Krishna sorts foods by the temperament they suit and the effects they have, from nourishing and pleasant to harsh or spoiled, but he names no specific food and makes no rule about animals.
>
> [verse 6.16]
>
> [verse 6.17]
> For someone practising yoga, the guidance here is balance: neither eating too much nor going without to excess.
>
> [verse 9.26]
>
> [verse 9.27]
> The example offering is simple plant food and water, and everything a person eats is to be done as an offering to the Divine.
>
> [verse 16.2]
> Not harming and compassion toward living beings are listed among the divine qualities, and many readers draw on this when thinking about diet.
>
> **Interpretation (not scripture):**
>
> The Gita doesn't set out a food code. It asks what your eating does to your body, your mind and your inner clarity, and in what spirit you eat. Many Hindu traditions, especially Vaishnava ones, read the three kinds of food, the leaf-flower-fruit offering and the value of not harming as pointing toward vegetarianism. Other readers note that meat is never mentioned and that the text cares more about inner attitude than about specific foods. Both are interpretations, not explicit commands.
>
> In practice, the Gita gives you some questions to ask yourself. Does this food make me clear and steady, or dull and restless? Am I eating with moderation? Could I honestly offer it, and does it fit with compassion toward living beings? Your answers, together with your own tradition, conscience and health, can guide what you choose.


## Files

- Results: `eval/results/model-compare-2026-11-02/run-{A,B,C}-en.json`, `ml-{A,B,C}/run-<lang>.json`
- Scores: `eval/scores/model-compare-2026-11-02/scores-{A,B,C}-en.json`, `ml/scores-ml-{A,B,C}.{json,md}`
- Per-call usage and cost: `reports/model-compare/calls/*.jsonl`, `reports/model-compare/summary-*.json`
- Harness: `reports/model-compare/` (`serve.sh`, `run_en.sh`, `run_ml.sh`, `bin/claude`, `analyze.py`, `tables.py`)
