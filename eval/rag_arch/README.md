# RAG architecture comparison (2026-11-09)

Does agentic RAG beat other RAG architectures on the 50-question benchmark? Code here; raw results in
`eval/results/rag-arch-2026-11-09/` (run 1) and `eval/results/rag-arch-2026-11-09-rep2/` (repeat of the
four closest architectures); scores in `eval/scores/rag-arch-2026-11-09*.json`; dashboard data and page
in `reports/rag-arch/`.

Same questions (`eval/questions.json`), same hidden key (`origin/eval-key:eval/answer_key.json @ d100d17`,
read with `git show`), same scorer (`eval/score.py`). Every end-to-end architecture writes with the agent's
own answer rules and goes through the same validator (one retry) and renderer, all on Opus 5.5 through the
Claude Code CLI. Only how verses reach the model changes. Details of each architecture: `arch.py`'s docstring.

```
git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json
PYTHONPATH=src:eval/rag_arch python3 eval/rag_arch/run.py eval/results/rag-arch-2026-11-09 --workers 6
PYTHONPATH=src:eval/rag_arch python3 eval/rag_arch/build_scores.py eval/results/rag-arch-2026-11-09 /tmp/answer_key.json eval/scores/rag-arch-2026-11-09.json
python3 eval/rag_arch/export_csv.py eval/scores/rag-arch-2026-11-09.json reports/rag-arch eval/scores/rag-arch-2026-11-09-rep2.json
```

## Results

Retrieval stage (top 10 per question; 45 answerable questions):

| Retriever | hit@5 | hit@10 | recall@10 | $ / query |
|---|---|---|---|---|
| BM25 only | 31.1% | 35.6% | 25.1% | 0 |
| Dense only | 46.7% | 48.9% | 37.9% | 0 |
| Hybrid (RRF) | 33.3% | 51.1% | 37.8% | 0 |
| Hybrid + routing/filters | 57.8% | 73.3% | 62.6% | 0 |
| Hybrid + LLM rewriting (production) | 86.7% | 93.3% | 87.0% | 0.011 |
| HyDE + hybrid | 95.6% | 97.8% | 90.4% | 0.013 |
| Rewriting + LLM rerank | 93.3% | 95.6% | 90.0% | 0.040 |
| LLM reads all 700 verses | 100% | 100% | 100% | 0.025 |

End to end. "Card" recall/precision count only verses rendered as verse cards; score.py's numbers also
count verse numbers written in prose. Mean of two runs where two are given.

| Architecture | Card recall | Card precision | score.py recall (run 1) | $ / answer (CLI) | s / answer |
|---|---|---|---|---|---|
| Naive RAG (hybrid top 5) | 21.8% | 45.1% | 44.0% | 0.029 | 11.7 |
| Advanced RAG (rewrite + rerank + neighbours) | 87.3% | 85.6% | 87.3% | 0.078 | 11.3 |
| Corrective RAG | 94.3% (91.8 / 96.7) | 89.8% | 93.0% | 0.061 | 17.7 |
| Long context, one call | 95.0% (94.4 / 95.6) | 80.2% | 94.4% | 0.035 | 13.6 |
| Long-context select → RAG | 95.6% (94.0 / 97.3) | 87.8% | 94.0% | 0.060 | 11.8 |
| **Agentic RAG (production agent)** | **96.7% (95.6 / 97.8)** | **91.1%** | 95.6% | 0.133 | 18.5 |

All architectures: not_addressed 5/5. Real grounding failures: 0. score.py flagged 10 answers across both
runs; every flag was the model's own phrase in quote marks ("what if", "What is mine to do here?"), the
known false-positive pattern described in `eval/results/run-2026-11-01-r3/README.md`.

Cost is the CLI's reported cost. Each `claude -p` call is a cold session that writes its prompt to the
1-hour cache; that costs the multi-call agent most (about 13k cache-write tokens per answer, against about
5k on 2026-11-02). Through the production SDK the same agent cost $0.037–0.048 per answer (2026-11-02).

## Reading

- Agentic RAG has the highest recall and precision, but long-context select → RAG, long context and
  corrective RAG are within the run-to-run swing (agentic itself: 95.6% then 97.8%).
- Query understanding (routing + rewriting) is what separates working pipelines from naive RAG.
- HyDE retrieves better than the current rewriter at the same cost: worth trying inside `hybrid_search`.
- The corpus fits in one prompt (~30k tokens) and an LLM reading it all retrieves perfectly here. A
  "read the whole Gita" selection tool for the agent is the other follow-up worth an A/B run.

Not tested: GraphRAG (a 700-verse linear text whose structure, chapter order and speaker, routing, filters
and neighbour expansion already use) and fine-tuned retrievers (no training data beyond the test set).
