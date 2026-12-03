# Evaluation results (2026-12-02T11:15:51)

Test set: 10 queries (8 answerable, 2 should be refused). Model: openai/gpt-oss-120b (fallback openai/gpt-oss-20b); models that answered: openai/gpt-oss-120b.

## Module metrics

| Module | Metric | Value |
|---|---|---|
| M1 | Documents / pages / chunks indexed | 9 / 152 / 613 |
| M1 | Index build time (load + chunk + embed) | 29.8 s (embedding 27.6 s) |
| M1 | Retrieval hit rate@5 (expected document) | 88% |
| M1 | Page hit rate@5 (expected page) | 75% |
| M2 | Context precision@5 (chunks from expected document) | 75% |
| M2 | MRR | 0.875 |
| M2 | Faithfulness (numbers backed by evidence) | 98% of 50 numbers |
| M2 | Citation accuracy (cited numbers found in cited source or calculator) | 100% of 43 |
| M3 | Routing accuracy (answer vs refuse) | 100% |
| M3 | Tool selection (expected tool called) | 100% |
| M3 | Tool-call success rate | 100% of 2 calls |
| M3 | Mean latency per query | 23.7 s |
| M3 | Answers revised by the evaluator-optimizer loop | n/a of 8 |
| M3 | Final answers still flagged by verification | n/a of 8 |
| M4 | Answer correctness (key-fact recall) | 62% |
| M4 | Median response time | 25.41 s |
| M4 | Numbers not traceable to the source document | 4% |

## Retrieval comparison (question text only, top 5)

| Retriever | Hit rate@5 | Page hit@5 | MRR | Precision@5 |
|---|---|---|---|---|
| dense_only | 100% | 38% | 0.875 | 62% |
| hybrid | 100% | 88% | 0.844 | 62% |
| full system (planner queries + target docs) | 88% | 75% | 0.875 | 75% |

## Baseline vs system

| Metric | Plain LLM | Plain RAG | Our system |
|---|---|---|---|
| Answer correctness (key-fact recall) | 62% | 58% | 62% |
| Numbers not traceable to source | 22% | 8% | 4% |
| Routing accuracy (refuses off-topic) | 90% | 100% | 100% |
| Citations to source passages | none | none | yes, checked |
| Median response time | 3.04 s | 17.69 s | 25.41 s |

## Per query

| ID | Routing | Key facts | Hit@5 | Verification | Revised | Tools | Latency |
|---|---|---|---|---|---|---|---|
| Q1 | ok | 33% | yes | PASSED | - | - | 5.45 s |
| Q2 | ok | 100% | yes | PASSED | - | calculate_risk_reduction | 35.09 s |
| Q3 | ok | 0% | yes | PASSED | - | - | 25.89 s |
| Q4 | ok | 67% | yes | FLAGGED_DISCREPANCIES | - | - | 27.93 s |
| Q5 | ok | 100% | yes | PASSED | - | hazard_ratio_to_risk_reduction | 61.84 s |
| Q6 | ok | 100% | yes | PASSED | - | - | 24.26 s |
| Q7 | ok | 100% | yes | PASSED | - | - | 24.93 s |
| Q8 | ok | 0% | no | PASSED | - | - | 29.77 s |
| Q9 | ok | n/a | - | ABSTAINED | - | - | 0.9 s |
| Q10 | ok | n/a | - | ABSTAINED | - | - | 0.96 s |
