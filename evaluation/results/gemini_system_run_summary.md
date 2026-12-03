# Evaluation results (2026-12-02T20:50:34)

> **NOT VALID FOR REPORTING:** 1 plain_rag answers fell back to offline mode (no LLM). Usually an API rate limit or quota; re-run when it has recovered.

Test set: 10 queries (8 answerable, 2 should be refused). Model: gemini-3.5-flash-lite (fallback gemini-3.5-flash); models that answered: gemini-3.5-flash-lite.

## Module metrics

| Module | Metric | Value |
|---|---|---|
| M1 | Documents / pages / chunks indexed | 9 / 152 / 613 |
| M1 | Index build time (load + chunk + embed) | 29.7 s (embedding 26.9 s) |
| M1 | Retrieval hit rate@5 (expected document) | 100% |
| M1 | Page hit rate@5 (expected page) | 88% |
| M2 | Context precision@5 (chunks from expected document) | 82% |
| M2 | MRR | 0.875 |
| M2 | Faithfulness (numbers backed by evidence) | 100% of 35 numbers |
| M2 | Citation accuracy (cited numbers found in cited source or calculator) | 100% of 30 |
| M3 | Routing accuracy (answer vs refuse) | 100% |
| M3 | Tool selection (expected tool called) | 100% |
| M3 | Tool-call success rate | 100% of 6 calls |
| M3 | Mean latency per query | 4.37 s |
| M3 | Answers revised by the evaluator-optimizer loop | 1 of 8 |
| M3 | Final answers still flagged by verification | 0 of 8 |
| M4 | Answer correctness (key-fact recall) | 71% |
| M4 | Median response time | 4.36 s |
| M4 | Numbers not traceable to the source document | 0% |

## Retrieval comparison (question text only, top 5)

| Retriever | Hit rate@5 | Page hit@5 | MRR | Precision@5 |
|---|---|---|---|---|
| dense_only | 100% | 38% | 0.875 | 62% |
| hybrid | 100% | 88% | 0.844 | 62% |
| full system (planner queries + target docs) | 100% | 88% | 0.875 | 82% |

## Baseline vs system

| Metric | Plain LLM | Plain RAG | Our system |
|---|---|---|---|
| Answer correctness (key-fact recall) | 75% | 58% | 71% |
| Numbers not traceable to source | 10% | 0% | 0% |
| Routing accuracy (refuses off-topic) | 90% | 80% | 100% |
| Citations to source passages | none | none | yes, checked |
| Median response time | 1.18 s | 1.52 s | 4.36 s |

## Per query

| ID | Routing | Key facts | Hit@5 | Verification | Revised | Tools | Latency |
|---|---|---|---|---|---|---|---|
| Q1 | ok | 100% | yes | PASSED | yes | search_trial_evidence | 8.34 s |
| Q2 | ok | 100% | yes | PASSED | - | calculate_risk_reduction, search_trial_evidence | 5.78 s |
| Q3 | ok | 0% | yes | NO_NUMERIC_CLAIMS | - | - | 4.03 s |
| Q4 | ok | 67% | yes | PASSED | - | - | 3.87 s |
| Q5 | ok | 100% | yes | PASSED | - | hazard_ratio_to_risk_reduction | 4.4 s |
| Q6 | ok | 100% | yes | PASSED | - | - | 4.77 s |
| Q7 | ok | 100% | yes | NO_NUMERIC_CLAIMS | - | search_trial_evidence | 4.31 s |
| Q8 | ok | 0% | yes | PASSED | - | search_trial_evidence | 6.16 s |
| Q9 | ok | n/a | - | ABSTAINED | - | - | 1.1 s |
| Q10 | ok | n/a | - | ABSTAINED | - | - | 0.89 s |
