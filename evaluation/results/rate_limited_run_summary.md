# Evaluation results (2026-12-02T12:05:58)

> **NOT VALID FOR REPORTING:** system answers came from ['openai/gpt-oss-20b'] instead of openai/gpt-oss-120b; 4 plain_llm answers fell back to offline mode (no LLM); 6 plain_rag answers fell back to offline mode (no LLM). Usually a Groq rate limit; re-run when the daily quota has recovered.

Test set: 10 queries (8 answerable, 2 should be refused). Model: openai/gpt-oss-120b (fallback openai/gpt-oss-20b); models that answered: openai/gpt-oss-20b.

## Module metrics

| Module | Metric | Value |
|---|---|---|
| M1 | Documents / pages / chunks indexed | 9 / 152 / 613 |
| M1 | Index build time (load + chunk + embed) | 31.1 s (embedding 28.8 s) |
| M1 | Retrieval hit rate@5 (expected document) | 100% |
| M1 | Page hit rate@5 (expected page) | 75% |
| M2 | Context precision@5 (chunks from expected document) | 88% |
| M2 | MRR | 0.875 |
| M2 | Faithfulness (numbers backed by evidence) | 100% of 44 numbers |
| M2 | Citation accuracy (cited numbers found in cited source or calculator) | 100% of 37 |
| M3 | Routing accuracy (answer vs refuse) | 100% |
| M3 | Tool selection (expected tool called) | 100% |
| M3 | Tool-call success rate | 100% of 3 calls |
| M3 | Mean latency per query | 40.18 s |
| M3 | Answers revised by the evaluator-optimizer loop | 4 of 8 |
| M3 | Final answers still flagged by verification | 0 of 8 |
| M4 | Answer correctness (key-fact recall) | 71% |
| M4 | Median response time | 44.19 s |
| M4 | Numbers not traceable to the source document | 0% |

## Retrieval comparison (question text only, top 5)

| Retriever | Hit rate@5 | Page hit@5 | MRR | Precision@5 |
|---|---|---|---|---|
| dense_only | 100% | 38% | 0.875 | 62% |
| hybrid | 100% | 88% | 0.844 | 62% |
| full system (planner queries + target docs) | 100% | 75% | 0.875 | 88% |

## Baseline vs system

| Metric | Plain LLM | Plain RAG | Our system |
|---|---|---|---|
| Answer correctness (key-fact recall) | 29% | 29% | 71% |
| Numbers not traceable to source | 18% | 0% | 0% |
| Routing accuracy (refuses off-topic) | 80% | 80% | 100% |
| Citations to source passages | none | none | yes, checked |
| Median response time | 0.97 s | 0.23 s | 44.19 s |

## Per query

| ID | Routing | Key facts | Hit@5 | Verification | Revised | Tools | Latency |
|---|---|---|---|---|---|---|---|
| Q1 | ok | 100% | yes | PASSED | yes | search_trial_evidence | 118.21 s |
| Q2 | ok | 100% | yes | PASSED | - | calculate_risk_reduction | 44.9 s |
| Q3 | ok | 0% | yes | PASSED | - | - | 24.84 s |
| Q4 | ok | 67% | yes | PASSED | yes | - | 43.47 s |
| Q5 | ok | 100% | yes | PASSED | - | hazard_ratio_to_risk_reduction | 59.02 s |
| Q6 | ok | 100% | yes | PASSED | yes | - | 48.41 s |
| Q7 | ok | 100% | yes | PASSED | - | - | 11.02 s |
| Q8 | ok | 0% | yes | NO_NUMERIC_CLAIMS | yes | - | 49.8 s |
| Q9 | ok | n/a | - | ABSTAINED | - | - | 0.91 s |
| Q10 | ok | n/a | - | ABSTAINED | - | - | 1.2 s |
