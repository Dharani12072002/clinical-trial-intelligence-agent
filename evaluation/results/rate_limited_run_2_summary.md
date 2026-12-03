# Evaluation results (2026-12-02T13:13:15)

> **NOT VALID FOR REPORTING:** system answers came from ['extractive-offline', 'openai/gpt-oss-120b'] instead of openai/gpt-oss-120b. Usually a Groq rate limit; re-run when the daily quota has recovered.

Test set: 10 queries (8 answerable, 2 should be refused). Model: openai/gpt-oss-120b (fallback openai/gpt-oss-20b); models that answered: extractive-offline, openai/gpt-oss-120b.

## Module metrics

| Module | Metric | Value |
|---|---|---|
| M1 | Documents / pages / chunks indexed | 9 / 152 / 613 |
| M1 | Index build time (load + chunk + embed) | 29.7 s (embedding 27.3 s) |
| M1 | Retrieval hit rate@5 (expected document) | 100% |
| M1 | Page hit rate@5 (expected page) | 75% |
| M2 | Context precision@5 (chunks from expected document) | 88% |
| M2 | MRR | 0.938 |
| M2 | Faithfulness (numbers backed by evidence) | 99% of 147 numbers |
| M2 | Citation accuracy (cited numbers found in cited source or calculator) | 99% of 136 |
| M3 | Routing accuracy (answer vs refuse) | 100% |
| M3 | Tool selection (expected tool called) | 0% |
| M3 | Tool-call success rate | 100% of 1 calls |
| M3 | Mean latency per query | 10.4 s |
| M3 | Answers revised by the evaluator-optimizer loop | 3 of 8 |
| M3 | Final answers still flagged by verification | 2 of 8 |
| M4 | Answer correctness (key-fact recall) | 25% |
| M4 | Median response time | 1.48 s |
| M4 | Numbers not traceable to the source document | 1% |

## Retrieval comparison (question text only, top 5)

| Retriever | Hit rate@5 | Page hit@5 | MRR | Precision@5 |
|---|---|---|---|---|
| dense_only | 100% | 38% | 0.875 | 62% |
| hybrid | 100% | 88% | 0.844 | 62% |
| full system (planner queries + target docs) | 100% | 75% | 0.938 | 88% |

## Per query

| ID | Routing | Key facts | Hit@5 | Verification | Revised | Tools | Latency |
|---|---|---|---|---|---|---|---|
| Q1 | ok | 100% | yes | PASSED | yes | search_trial_evidence | 13.97 s |
| Q2 | ok | 0% | yes | PASSED | - | - | 0.97 s |
| Q3 | ok | 0% | yes | FLAGGED_DISCREPANCIES | yes | - | 1.43 s |
| Q4 | ok | 0% | yes | FLAGGED_DISCREPANCIES | yes | - | 1.52 s |
| Q5 | ok | 0% | yes | PASSED | - | - | 0.95 s |
| Q6 | ok | 100% | yes | PASSED | - | - | 1.03 s |
| Q7 | ok | 0% | yes | PASSED | - | - | 47.28 s |
| Q8 | ok | 0% | yes | PASSED | - | - | 2.11 s |
| Q9 | ok | n/a | - | ABSTAINED | - | - | 34.46 s |
| Q10 | ok | n/a | - | ABSTAINED | - | - | 0.28 s |
