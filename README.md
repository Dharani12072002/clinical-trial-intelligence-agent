# Clinical Trial Intelligence Agent

An evidence-grounded, multi-agent RAG system that answers questions about Type-2 Diabetes
cardiovascular-outcome trials and ADA guidelines. Every answer cites the source passage it came
from, and a verification agent checks every number in the answer against that source.

Course project for **RAG and Agentic AI Systems (24DSC009)**.

## What it does

- **Input:** a clinical question, e.g. *"What was the absolute risk reduction and number needed to treat for the primary outcome in LEADER?"*
- **Output:** a cited answer (`[S1]`, `[S2]`, `[Calc]`), the retrieved passages, a step-by-step agent trace and a verification report.
- Refuses to answer off-topic questions or questions the documents cannot support.

## Architecture

```
PDFs (9) ──► M1 Data & indexing: PyMuPDF → recursive chunks (1600/160) → MiniLM embeddings → ChromaDB
                                                                         │
Question ──► Planner agent ──► Retrieval agent (M2) ──► [enough evidence?] ──no──► Abstain
             (LLM + rules:      hybrid BM25 + dense +          │yes
              target docs,      parent-document, fused         ▼
              search queries,   by RRF)                  Analysis agent (extracts HR / CI / P values)
              off-topic check)                                 ▼
                                                  Final Answer agent: LangChain tool-calling agent
                                                  (Gemini + tools: calculate_risk_reduction,
                                                   hazard_ratio_to_risk_reduction, search_trial_evidence)
                                                               ▼
                                                  Verification agent: every number checked against the
                                                  [S#] it cites or a calculator result; problems flagged
                                                               ▼
                                         M4 FastAPI + web UI: answer, trace, tool calls, evidence
```

The agents are nodes of a LangGraph `StateGraph` (M3) sharing a typed state
(`backend/app/agents/state.py`).

## Team and modules

| Module | Owner | Main code |
|---|---|---|
| M1 Data and indexing | Dinesh Babu J (25MDS004) | `backend/app/ingestion/pdf_loader.py`, `chunking.py`, `vector_store.py`, `ingest_pipeline.py` |
| M2 Retrieval and grounding | Mehanthika (25MDS007) | `backend/app/ingestion/advanced_retrievers.py`, `backend/app/core/evidence.py`, answer prompt in `workflow.py` |
| M3 Agents and orchestration | Sivadharani R (25MDS011) | `backend/app/agents/workflow.py`, `tool_agent.py`, `tools.py`, `state.py` |
| M4 Interface and evaluation | Dhanya Shree (25MDS002) | `frontend/static/index.html`, `backend/app/api/`, `tests/` |

## Setup

Requires Python 3.11 and a free Google AI Studio (Gemini) API key from https://aistudio.google.com/apikey.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # then put your key on the GEMINI_API_KEY= line
```

Download the 9 PDFs listed in [data_sources.md](data_sources.md) into `data/raw/`, then build the index:

```powershell
.venv\Scripts\python -m backend.app.ingestion.ingest_pipeline
```

## Run

```powershell
.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/. API: `POST /api/query` with `{"question": "..."}`, `GET /api/health`.

Without a working Gemini key the app still runs in an offline mode that only quotes statistics
and sentences from the retrieved passages.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

Covers PDF loading, the vector store, hybrid retrieval, citation parsing, number verification,
the calculator tools, the LangChain tool loop, abstention, and the API.

## Configuration (`.env`)

| Setting | Default | Meaning |
|---|---|---|
| `LLM_MODEL` / `LLM_FALLBACK_MODEL` | `gemini-3.5-flash-lite` / `gemini-3.5-flash` | Gemini models (Google AI Studio) |
| `MIN_EVIDENCE_SIMILARITY` | `0.40` | Best-passage cosine similarity needed to answer |
| `COMPRESS_CONTEXT` | `true` | Send only relevant sentences of each passage to the LLM |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1600` / `160` | Chunking (re-run ingestion after changing) |

## Project structure

```
backend/app/
  agents/      LangGraph workflow, LangChain tool agent and tools, shared state
  api/         FastAPI routes and schemas
  core/        settings, LLM client, evidence utilities (statistics, citations, number matching)
  ingestion/   PDF loading, chunking, vector store, hybrid / compression / parent retrievers
frontend/static/index.html   web UI
tests/                       pytest suite
academic_deliverables/       unit presentations and demonstration scripts
```

## Tech stack

LangGraph · LangChain (tools, ChatGoogleGenerativeAI, text splitters) · Google Gemini (gemini-3.5-flash-lite) · ChromaDB ·
sentence-transformers (all-MiniLM-L6-v2) · rank-bm25 · PyMuPDF · FastAPI

## Disclaimer

For clinical research and education only. Not for diagnosis or treatment decisions.
