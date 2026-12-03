# Clinical Trial Intelligence Agent: report verification notes

Checked on 3 Dec 2026 against the local repository at commit `1195644` (the latest commit on GitHub,
`main`), the ESE deck (`academic_deliverables/presentation/ESE_Review_Clinical_Trial_Intelligence_Agent.pptx`),
the official template (`Project_Report_Template_24DSC009.docx`) and the evaluation logs. Nothing in
the project was changed while preparing these notes.

**Update (3 Dec 2026):** fixed in the report and deck since these notes were written:
- "three sub-analyses" is now "two sub-analyses and one review" (report and deck slide 20).
- Commit hashes now read `1195644`.
- The test count now reads 37.
- Table 3.2 (corpus statistics), Table 6.3 (per-query results) and a "Repeat runs" paragraph were
  added. The body is now 40 pages. The error-analysis table is now Table 6.4.

Still open: the personal and administrative details in Section 8.

**A report already exists** that follows the template and uses the final Gemini results:
`academic_deliverables/report/Project_Report_Clinical_Trial_Intelligence_Agent.docx` (and `.pdf`), 56 pages,
built by `academic_deliverables/report/build/build_report.py`. The open items for it are listed in
Sections 7 and 8 below.

---

## 1. Academic and team information

| Item | Found in the files? | Value / source |
|---|---|---|
| Institution | Yes | Kumaraguru College of Technology, Coimbatore (template title page) |
| Degree / programme | Yes | Master of Technology in Data Science (template title page) |
| Course | Yes | 24DSC009 RAG and Agentic AI Systems |
| Academic year | Example only | Template bonafide text says "[2025–2026]" in brackets (a placeholder, needs confirming) |
| Team number | No | Left blank in the deck at your request |
| Department name | No | Template placeholder "[Department name]" |
| Course faculty name and designation | No | Template placeholders |
| Head of Department name | No | Template placeholder (bonafide certificate) |
| Institution status / affiliation line | No | Template placeholder "as per institute format" |
| Semester | No | Not stated anywhere |
| Submission month/year, ESE date | No | Template placeholders |

Team members: the deck and README list **Dinesh Babu J (25MDS004)**, **Mehanthika (25MDS007)**,
**Sivadharani R (25MDS011)**, **Dhanya Shree (25MDS002)**. Your message writes "Mehanthika S" and
"Dhanya Shree M": those initials appear in **no** project file. Roll numbers and module assignments
(M1 Data and indexing, M2 Retrieval and grounding, M3 Agents and orchestration, M4 Interface and
evaluation) match the deck and README.

---

## 2. Repository and implementation (verified in code)

| # | Question | Answer | Evidence |
|---|---|---|---|
| 1 | Folder structure | `backend/app/{agents,api,core,ingestion}`, `frontend/static/index.html`, `tests/`, `evaluation/` (`run_evaluation.py`, `test_set.json`, `results/`), `academic_deliverables/` (deck, report, unit scripts), `data_sources.md`, `requirements.txt`, `README.md`. `data/` (PDFs + ChromaDB) is git-ignored | `git ls-files`, `.gitignore` |
| 2 | Modules | M1 ingestion; M2 retrievers + evidence utilities; M3 agents/workflow/tools; M4 API, UI, tests, evaluation | README team table |
| 3 | Languages / stack | Python 3.11; HTML/CSS/JavaScript; LangGraph 1.2.19, langchain-core 1.8.5, langchain-google-genai 4.5.4, langchain-text-splitters 1.1.3, ChromaDB 1.5.9, sentence-transformers 6.2.0, rank-bm25 0.2.2, PyMuPDF 2.0, FastAPI 0.162.0, uvicorn, pytest 9.2.0 | `requirements.txt` |
| 4 | LLM | **Google Gemini via Google AI Studio**: main `gemini-3.5-flash-lite`, fallback `gemini-3.5-flash`, 60 s timeout, 2 retries, through `ChatGoogleGenerativeAI` | `backend/app/core/config.py`, `core/llm_client.py` |
| 5 | Embeddings | `sentence-transformers/all-MiniLM-L6-v2`, 384-d, normalised, local CPU | `config.py`, `ingestion/vector_store.py` |
| 6 | Vector DB | ChromaDB persistent collection `clinical_trials_t2d`, cosine distance | `vector_store.py` |
| 7 | Extraction / chunking | PyMuPDF page-by-page text; LangChain `RecursiveCharacterTextSplitter` per page, separators `\n\n, \n, ". ", "; ", ", ", " "` | `ingestion/pdf_loader.py`, `ingestion/chunking.py` |
| 8 | Chunk size / overlap | 1,600 / 160 characters | `config.py` (`CHUNK_SIZE`, `CHUNK_OVERLAP`) |
| 9 | Corpus size | 9 PDFs, 152 pages, **613 chunks** (checked in the live index) | ChromaDB count; `academic_deliverables/corpus_validation_report.json` |
| 10 | Metadata | `chunk_id` (`{doc}_p{page}_c{index}`), `doc_id`, `doc_name`, `category`, `page_number`, `chunk_index`, `strategy`, `char_count`, `word_count` | ChromaDB metadata, `chunking.py` |
| 11–13 | Hybrid retrieval and RRF | For each query: BM25 top 2k (zero-score chunks skipped), dense top 2k, parent-document top 2k; each contributes `0.5 / (60 + rank)`; sum, sort, keep top k=5. Optional restriction to target documents | `ingestion/advanced_retrievers.py` `HybridRetriever.retrieve` |
| 14 | Parent-document retrieval | BM25 over 50-word windows (35-word stride) of each chunk; the matching window returns its whole parent chunk | `advanced_retrievers.py` `ParentDocumentRetriever` |
| 15 | Compression | `ContextualCompressionRetriever` keeps the 6 sentences per passage most relevant to the question; passages sent as numbered `[S1]…[S5]`; on by default (`COMPRESS_CONTEXT=True`) | `advanced_retrievers.py`, `agents/workflow.py` `final_answer_agent` |
| 16 | Citations | Prompt requires `[S#]` per sentence and a Source column in tables; `normalize_citations` rewrites `【S3】`, `[S1, S3]`, `[S1; 3]`, `[S1, Calc]`; `citation_segments` pairs each sentence with its citations; invalid `[S#]` numbers are flagged | `core/evidence.py`, `workflow.py` |
| 17, 24 | Numerical verification | Every number in the answer (except question numbers, years, page numbers) is matched by value against the passage it cites (equivalent spellings accepted). Outcomes: verified / computed (calculator) / uncited-but-in-retrieved / wrong_source / not_found. Plus estimate–CI pairing check (tolerates manuscript line numbers) and an LLM outcome reviewer for wrong-outcome attribution | `workflow.py` `verification_agent`, `_check_outcomes`; `evidence.py` |
| 18 | Tools | **3 LangChain tools**: `calculate_risk_reduction` (ARR, RRR, NNT from event counts), `hazard_ratio_to_risk_reduction` (HR/CI → % reduction), `search_trial_evidence` (extra retrieval; adds `[S6]`, `[S7]`…) | `agents/tools.py` |
| 19 | Agents | **5 agents + 1 handler** (6 LangGraph nodes): Planner, Retrieval (with evidence gate), Analysis (regex statistics), Final Answer (tool-calling), Verification; plus Insufficient-Evidence (abstention) handler | `workflow.py` `build_clinical_trial_workflow` |
| 20–22 | LangGraph, routing, revision | `StateGraph(ClinicalTrialState)`; planner → retrieval → conditional `evidence_routing` (analysis or abstention) → analysis → final answer → verification → conditional `verification_routing`: back to final answer **once** (`MAX_REVISIONS = 1`) with the problems as feedback, else END | `workflow.py`, `agents/state.py` |
| 23 | Off-topic / insufficient | Planner flags off-topic (rule list + LLM); gate requires best cosine ≥ 0.40 (`MIN_EVIDENCE_SIMILARITY`) and on-topic; otherwise the handler returns ABSTAINED with no generated answer | `workflow.py`, `config.py` |
| 25 | Traces / audit | Returned in every `/api/query` response (`workflow_steps`, `tool_calls`, `verification_report` with `audit_log`); **not saved by the server**. The evaluation script saves every run as JSON + Markdown | `api/routes.py`, `evaluation/run_evaluation.py` |
| 26 | Backend / frontend | FastAPI + uvicorn; single HTML/JS page served at `/` | `backend/app/main.py`, `frontend/static/index.html` |
| 27 | Endpoints | `POST /api/query`, `GET /api/health`, `GET /` (UI), `/static` | `api/routes.py`, `main.py` |
| 28 | Tests | pytest, **37 tests** (24 grounding, 8 PDF loader, 5 full system); all pass | `tests/` |
| 29 | Install | Python 3.11 venv, `pip install -r requirements.txt`, `GEMINI_API_KEY` in `.env`, 9 PDFs in `data/raw/`, run ingestion | `README.md` |
| 30 | Commit | **`1195644`** (latest on GitHub `main`, contains the Gemini code). The earlier `2c909fc` is the Groq version | `git log` |

---

## 3. Dataset

| # | Document (file in `data/raw/`) | Source / year | DOI | Category in code | Pages |
|---|---|---|---|---|---|
| 1 | SUSTAIN-6 | Marso et al., N Engl J Med 2016;375:1834-44 | 10.1056/NEJMoa1607141 | Clinical Trial | 11 |
| 2 | LEADER | Marso et al., N Engl J Med 2016;375:311-22 | 10.1056/NEJMoa1603827 | Clinical Trial | 12 |
| 3 | DECLARE-TIMI 58 | Wiviott et al., N Engl J Med 2019;380:347-57 | 10.1056/NEJMoa1812389 | Clinical Trial | 11 |
| 4 | GRADE glycemic outcomes | GRADE Study Research Group, N Engl J Med 2022;387:1063-74 | 10.1056/NEJMoa2200433 | Clinical Trial | 12 |
| 5 | ADA Standards of Care 2026, Section 9 | Diabetes Care 2026;49(Suppl 1) | 10.2337/dc26-S009 | Guideline | 33 |
| 6 | ADA Standards of Care 2026, Section 10 | Diabetes Care 2026;49(Suppl 1) | 10.2337/dc26-S010 | Guideline | 30 |
| 7 | Nauck & Quast, semaglutide CV safety | Front Endocrinol 2021 (review, CC BY) | 10.3389/fendo.2021.645566 | Supporting Paper | 10 |
| 8 | Obesity and dapagliflozin (DECLARE by BMI) | Eur Heart J 2021 | 10.1093/eurheartj/ehab530 | Supporting Paper | 10 |
| 9 | Cahn et al., primary-prevention cohort (DECLARE) | Author manuscript; year and DOI not printed | none | Supporting Paper | 23 |

Totals: 152 pages, 613 chunks (Guideline 327, Clinical Trial 162, Supporting Paper 124).

- **Trials:** 1–4. **Sub-analyses:** 8 and 9 (both of DECLARE-TIMI 58). **Review article:** 7.
- **ADA 2026 included:** yes, Sections 9 and 10 only.
- **PDFs in the GitHub ZIP:** **no**. `data/` is git-ignored (journal copyright); `data_sources.md`
  tells users to download them. All nine are present locally in `data/raw/`.
- **Limitations:** 9 documents; text only (figures, Kaplan–Meier curves and forest plots not read);
  one line-numbered author manuscript; English only; corpus favours four famous trials.

---

## 4. Module checks (deck vs code)

All items listed for M1–M4 are implemented as described, with these exceptions:

- **M1 reproducibility:** ingestion paths resolve from the project root, but
  `ingestion/validate_corpus.py` still writes `corpus_validation_report.json` to a path relative to
  the working folder.
- **M3 planner "PICO":** the state has `pico_elements`, but the values are fixed placeholders
  (population always "Type 2 Diabetes Mellitus", outcome "As asked in the question"). There is no
  PICO extraction; the report should not claim one.
- **M3 outcome reviewer** is an LLM call inside the Verification agent, not a separate agent.
- **M4 logging:** the API does not save traces; only evaluation runs are saved.

---

## 5. Evaluation (verified against `evaluation/results/final_gemini.json`)

| Metric | Deck | Log value | Match |
|---|---|---|---|
| Document hit rate@5 | 100% | 1.0 (8/8) | yes |
| Page hit rate@5 | 88% | 0.875 (7/8) | yes |
| Context precision@5 | 82% | 0.818 | yes |
| Faithfulness | 100% (35/35) | 1.0, 35 numbers | yes |
| Citation accuracy | 100% (30/30) | 1.0, 30 cited (5 uncited) | yes |
| Routing accuracy | 100% (10/10) | 1.0 | yes |
| Tool-call success | 100% (6/6) | 1.0, 6 calls | yes |
| Key-fact recall | 71% | 0.708 | yes |
| Median response time | 4.4 s | 4.36 s | yes |
| Untraceable numbers | 0% | 0.0 | yes |

- **Test set:** 10 queries (`evaluation/test_set.json`): 8 answerable, 2 off-topic (Q9 share price,
  Q10 World Cup). Written by the team; expected answers quoted from the PDFs with pages.
- **Model:** gemini-3.5-flash-lite for every answer (no fallback or offline answers). Run
  2026-12-02T20:55:46; system answers reused from `gemini_system_run.json`, baselines re-run.
- **Baselines (same model):** plain LLM key-fact recall 79.2%, untraceable 4.7%, routing 9/10
  (answered Q10), median 1.17 s. Plain RAG (dense top 5, one prompt) recall 58.3%, untraceable 0%,
  routing 9/10 (refused answerable Q2), median 1.26 s, hit rate 100%.
- **Definitions** (`run_evaluation.py`): key-fact recall = share of key facts in the answer (numbers by
  value, terms case-insensitive); faithfulness = share of answer numbers the verifier found in a
  retrieved passage or calculator result; citation accuracy = share of cited numbers found in the
  cited passage; untraceable = numbers found nowhere in the expected document(s) or calculator outputs.
- **How to describe the comparison honestly:** the plain LLM recalls **more** key facts (79% vs 71%)
  because Gemini already knows these famous trials. The system's advantages are traceability (0% vs
  4.7% untraceable numbers), a checked citation for every number, and correct routing (10/10 vs 9/10
  for both baselines). It does not beat every baseline.
- **Valid vs invalid runs:** valid: `final_gemini.json` (= `latest.json`). `before_fixes.json` is a
  valid **older Groq (gpt-oss-120b)** run, re-scored and kept for history. Invalid: `rate_limited_run.json`,
  `rate_limited_run_2.json` (Groq quota), `gemini_system_run.json` (1 baseline answer offline).
- **Code evaluated vs final code:** the `[S1, Calc]` citation fix and the reviewer's access to
  calculator inputs (Q5) were added **after** the final run. The evaluation was not re-run on them;
  they were checked with unit tests and two live Q5 runs.
- **Failure cases (from the logs):** Q1 wrong-outcome CI caught and corrected by the revision loop;
  Q5 wrong CI passed (fixed after the run); Q3 correct conclusion but no hazard ratio (abstract chunk
  not retrieved, key facts 0%); Q8 gave the cohort's CV death/HHF HR 0.84 instead of HHF HR 0.64 (page-2
  abstract not retrieved); Q4 model arithmetic "17% lower" (earlier Groq run).

---

## 6. Inconsistencies

| Issue | PPT says | Actual | Recommended report wording |
|---|---|---|---|
| Number of tools | M3 slide: "2 calculators + search" / "risk calculator, HR-to-% calculator, search" | Same: 3 tools (2 calculators + 1 search) | "Three LangChain tools: two calculators (calculate_risk_reduction, hazard_ratio_to_risk_reduction) and a search tool (search_trial_evidence)." **No conflict.** |
| Sub-analyses | Slide 20: "3 sub-analyses" | 2 sub-analyses (Oyama, Cahn) + 1 review (Nauck & Quast) | "two DECLARE-TIMI 58 sub-analyses and one review article". **The existing report also says "three sub-analyses" (abstract, 1.4 and 7.3).** |
| LLM provider | Gemini gemini-3.5-flash-lite | Gemini in commit `1195644`; **Groq gpt-oss-120b in the older commit `2c909fc`** | State Gemini; mention Groq only as the model used during development |
| Commit hash | not in PPT | `1195644` on GitHub | Report Appendix A, Table 5.1 and 6.1 still say `2c909fc`: replace with the final hash |
| PDFs in ZIP | 9 documents | Not in the repository (git-ignored, copyright); listed with DOIs in `data_sources.md` | "The PDFs are not redistributed; data_sources.md lists each with its DOI." |
| Evaluated code vs final code | Q5 "Fixed after the run" | Fix is in `1195644`; evaluation not re-run | Keep the deck's wording: fixed after the run, not re-evaluated |
| PICO | not claimed | Placeholder fields only | Do not claim PICO decomposition |
| Test count | not in PPT | 37 tests | **Existing report says 36** (5.5.2): update to 37 |
| UI label "5-Agent" | 5 agents | 5 agents + abstention handler | Consistent if the handler is described as a handler, not an agent |
| Example screenshots | Live app | Taken from the running app (`live_example_shots.py`); report Figures 6.1–6.4 are re-renders of the logged run in the real page | Say so in the figure captions if asked |
| Names | "Mehanthika", "Dhanya Shree" | No initials in any file | Confirm the official names with initials |

Features in the PPT but not implemented: none found. Implemented but not in the PPT: offline
extractive fallback mode, model fallback, the API health endpoint, corpus validation script.

---

## 7. Template requirements (from `Project_Report_Template_24DSC009.docx`)

- **Front matter:** title page (institution logo, title in capitals, members, course, M.Tech Data
  Science, department, KCT Coimbatore, affiliation line, month/year); bonafide certificate (faculty
  and HoD signatures, internal/external examiner); declaration with **AI-tool use table** and member
  signatures; acknowledgement (≤ half page); abstract (250–300 words + 4–6 keywords); CO mapping table
  (CO1–CO5); table of contents; list of figures; list of tables; list of abbreviations.
- **Chapters:** 1 Introduction (1.1–1.5), 2 Literature Review (2.1–2.3, Table 2.1), 3 Requirements and
  Data (3.1–3.5, Tables 3.1, 3.2), 4 System Design (4.1–4.5, Figure 4.1, Table 4.1, Figure 4.2),
  5 Implementation and Individual Contributions (5.1 Table 5.1 + one section per member with
  Design Decisions table, Implementation with 10–20 lines of code, Challenges, Results), 6 Evaluation
  (6.1–6.5, Table 6.1, ≥ 5 failure cases, 2–3 screenshots), 7 Responsible AI (7.1–7.4), 8 Conclusion
  (8.1–8.2), References.
- **Appendices:** A Repository and reproducibility (URL, commit hash), B Test query set, C Prompts,
  D Project log and reviews (faculty signatures), E Audit checklist.
- **Format:** A4; margins left 1.5 in, others 1 in; Times New Roman 12 pt; code Courier New 10 pt;
  line spacing 1.5 (1.0 for tables, code, references, captions); roman page numbers for front
  matter, arabic from Chapter 1, bottom centre; figure captions below, table captions above, numbered
  by chapter and cited in the text.
- **References:** IEEE, numbered in citation order; **≥ 15**, of which **≥ 8 journal/conference
  papers from the last 5 years**. Existing report: 23 references, at least 11 from 2021 or later.
- **Length:** **40–60 pages from Chapter 1 to References**. Existing report: **39 pages**, one short.
- **Submission:** PDF named `24DSC009_TeamNo_ProjectTitle.pdf` plus the Word file; GitHub link and commit hash.
- **Individual contributions:** Chapter 5 sections written by each member; Table 5.1 with commits,
  share (%) and signatures, countersigned by the faculty.

---

## 8. Information still needed from you

1. Team number (also needed for the PDF file name).
2. Department name exactly as it should appear (e.g. "Department of …").
3. Course faculty name and designation.
4. Head of Department name.
5. Institution status/affiliation line (as on other KCT reports).
6. Academic year (template example: 2025–2026) and semester.
7. Submission month/year and ESE date.
8. Official member names with initials (Mehanthika S? Dhanya Shree M?).
9. Contribution share (%) for each member in Table 5.1.
10. AI tools used for the report/code, with versions and purposes (declaration table).
11. Review meetings for Appendix D: dates, what was shown, actions agreed.
12. Whether the final submitted commit will be `1195644` or a later one.

Not needed from you (already in the files): repository URL, team members' roll numbers and modules,
all metrics, dataset DOIs, screenshots, test set, prompts.

---

## 9. Chapter-wise plan (what to change in the existing report)

| Part | Status | To do |
|---|---|---|
| Front matter | Filled except placeholders | Add items 1–7 and 10 above; institution logo |
| Abstract, 1.4, 7.3 | Written | "three sub-analyses" → "two sub-analyses and one review" |
| Ch 1–4 | Written, Gemini numbers | No change needed beyond the above |
| Table 5.1 and note | "In commit 2c909fc" | Final commit hash; share (%) per member |
| 5.2–5.5 | Written per member | 5.5.2: 36 → 37 tests; each member should read and own their section |
| Ch 6 | Final Gemini run, 7 failure cases, 4 figures | Configuration line: final commit hash |
| Ch 7–8 | Written | — |
| Length | 39 pages Ch 1 to References | Add about 1–2 pages (e.g. a fuller 2.1 literature discussion or 6.3 step/latency breakdown) |
| Appendix A | Commit placeholder | Final commit hash |
| Appendix D | "[Meeting]" placeholders | Review dates and actions |
