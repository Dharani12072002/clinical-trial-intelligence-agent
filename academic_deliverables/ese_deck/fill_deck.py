"""Fill the Lab ESE template with the Clinical Trial Intelligence Agent content.

Every value here comes from the repository or from evaluation/results/final_gemini.json
(the final valid evaluation run, Google Gemini). Example screenshots come from the live app
(live_example_shots.py). Usage: python fill_deck.py template.pptx architecture.png out.pptx
"""
import copy
import sys

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

TEMPLATE, DIAGRAM, OUT = sys.argv[1:4]
RUN_NOTE = ("Measured on the 10-query test set (evaluation/test_set.json), 2 Dec 2026, Google Gemini "
            "gemini-3.5-flash-lite. Log: evaluation/results/final_gemini.json")

# ---------------------------------------------------------------------------- content

TEAM = [  # module, name, roll
    ("M1", "Dinesh Babu J", "25MDS004"),
    ("M2", "Mehanthika", "25MDS007"),
    ("M3", "Sivadharani R", "25MDS011"),
    ("M4", "Dhanya Shree", "25MDS002"),
]

MEMBERS = [
    {   # ---------------- M1
        "design": [
            ("Recursive 1000/200 (1,035 chunks), 1200/150 (813), 1600/160 (613); fixed-size 1000/200 (1,027)",
             "Recursive 1600/160: splits at paragraph and sentence breaks, so a result sentence (counts, HR, CI) "
             "stays in one chunk. 613 chunks, mean 1,391 chars (corpus_validation_report.json)"),
            ("all-MiniLM-L6-v2 (384-d, local); a larger local model (768-d); a paid embedding API",
             "MiniLM: free, runs on CPU, whole corpus embedded in 25.8 s. Dense search alone put the expected "
             "paper in the top 5 for 8 of 8 test questions"),
            ("ChromaDB (persistent); FAISS (in-memory); hosted Pinecone",
             "ChromaDB, cosine distance: saved on disk, supports metadata filters. Keeps document, page, category "
             "and chunk ID, so every answer can cite document and page"),
        ],
        "code_image": "screenshots/M1_chunking.png",       # VS Code, chunking.py lines 53-92
        "code_title": "# chunking.py + vector_store.py (trimmed)",
        "code": [
            "splitter = RecursiveCharacterTextSplitter(",
            "    chunk_size=1600, chunk_overlap=160,",
            '    separators=["\\n\\n", "\\n", ". ", "; ", ", ", " "])',
            "for page in doc.pages:",
            "    for i, text in enumerate(",
            "            splitter.split_text(page.text)):",
            '        cid = f"{doc.doc_id}_p{page.page_number:02d}_c{i:02d}"',
            "        chunks.append(ChunkData(chunk_id=cid,",
            "            doc_name=doc.doc_name,",
            "            page_number=page.page_number, text=text))",
            "",
            "# embed and store with metadata for citations",
            "emb = model.encode(texts, normalize_embeddings=True)",
            "collection.upsert(ids=ids, embeddings=emb.tolist(),",
            "                  metadatas=metas, documents=texts)",
        ],
        "steps": [
            "PyMuPDF extracts text page by page from the 9 PDFs (152 pages)",
            "Recursive splitter cuts each page into chunks of up to 1,600 chars, 160 overlap",
            "MiniLM turns each chunk into a 384-number vector",
            "ChromaDB stores vectors with document, page and chunk ID for citations",
        ],
        "hardest": ("Paths were relative to the folder the script ran from, so ingestion run elsewhere would build an "
                    "empty index there, and the test only checked a hard-coded 613. Found while running the pipeline "
                    "from another folder. Fixed: all paths resolve from the project root, and a test checks that the "
                    "stored chunk IDs equal a fresh chunking of the PDFs."),
        "metrics": [("9 / 613", "Documents / chunks (152 pages)"),
                    ("28.0 s", "Index build time (CPU)"),
                    ("100%", "Retrieval hit rate@5 (8 of 8)")],
        "query": "What was the primary outcome result for semaglutide in the SUSTAIN-6 trial?",
        "example_image": "ex_m1_live_chunks.png",   # live app, live_example_shots.py
        "output": ("Top 5 chunks after fusion: SUSTAIN-6 NEJM p1 (cosine 0.730), p2 (0.589), p1 (0.612), p6 (0.734), "
                   "p5 (0.635), all from the SUSTAIN-6 paper, each with document, page and chunk ID."),
        "fails": ("Q8 (multiple-risk-factor cohort): the right paper is retrieved, but its key result (HHF HR 0.64, "
                  "in the abstract on page 2 of a manuscript with line numbers in the text) ranks below page-3 "
                  "chunks, so the answer gave the cohort's CV death/HHF HR 0.84 instead. Next fix: section-aware "
                  "chunking that keeps each abstract whole and strips line numbers."),
    },
    {   # ---------------- M2
        "design": [
            ("Dense similarity top 5; BM25 keywords; hybrid BM25 + dense + parent-document fused with RRF",
             "Hybrid RRF, top 5. On the 8 answerable test questions the expected page was in the top 5 for 88% "
             "vs 38% with dense search alone (document hit rate 100% for both)"),
            ("Free-form answer; 'use these passages' prompt (plain RAG); numbered [S#] passages with strict rules",
             "Numbered passages, compressed to relevant sentences; rules: copy numbers exactly, no outside "
             "knowledge, say so if unsupported. Untraceable numbers: 0% (plain LLM 4.7%), and every one is cited"),
            ("Source list at the end; one citation per document; inline [S#] per sentence and table row",
             "Inline [S#] plus a Source column in tables, checked automatically: 30 of 30 cited numbers found in "
             "their cited source. The Source-column rule cut uncited numbers in a LEADER answer from 16 to 0"),
        ],
        "code_image": "screenshots/M2_retrieval.png",      # advanced_retrievers.py lines 51-90
        "code_title": "# advanced_retrievers.py: HybridRetriever (trimmed)",
        "code": [
            "scores = self.bm25.get_scores(self._tokenize(query))",
            "bm25 = sorted((i for i, s in enumerate(scores) if s > 0),",
            "              key=lambda i: scores[i], reverse=True)[:2*k]",
            "dense = self.vector_store.query(query, top_k=2 * k)",
            "parent = self.parent_retriever.search_parent(query, 2*k)",
            "rrf = {}",
            "for rank, i in enumerate(bm25, 1):",
            "    cid = self.chunks[i].chunk_id",
            "    rrf[cid] = rrf.get(cid, 0) + 0.5 / (60 + rank)",
            "for r in dense:",
            '    cid = r["chunk_id"]',
            '    rrf[cid] = rrf.get(cid, 0) + 0.5 / (60 + r["rank"])',
            "for r in parent:",
            '    cid = r["parent_chunk_id"]',
            '    rrf[cid] = rrf.get(cid, 0) + 0.5 / (60 + r["rank"])',
            "top = sorted(rrf, key=rrf.get, reverse=True)[:k]",
        ],
        "steps": [
            "BM25 finds exact terms (drug, trial names); MiniLM finds meaning",
            "Parent-document search matches 50-word windows and returns the whole chunk",
            "Reciprocal rank fusion merges the three rankings; top 5 kept",
            "Prompt gives numbered [S#] passages, compressed to relevant sentences, with citation rules",
        ],
        "hardest": ("Citations were silently ignored: the model wrote 【S3】 and [S1, S3], so 0 of 5 sources "
                    "counted as cited and no number was checked against its source. Found by reading the raw model "
                    "output. Fixed with a citation normaliser and a rule that every table row ends with a Source "
                    "column."),
        "metrics": [("82%", "Context precision@5"),
                    ("100%", "Faithfulness (35 of 35 numbers)"),
                    ("100%", "Citation accuracy (30 numbers)")],
        "query": ("In the GRADE study, which drugs were most effective at achieving and maintaining the target "
                  "glycated hemoglobin level?"),
        "example_image": "ex_m2_live_answer.png",
        "output": ("Glargine and liraglutide were \"significantly, albeit modestly, more effective\" [S1]; sitagliptin "
                   "least effective; all 5 passages from the GRADE paper (p1, p6, p8-p10); verification PASSED."),
        "fails": ("Q3 'Did dapagliflozin reduce MACE?': the conclusion was right, but the abstract chunk with HR 0.93 "
                  "(0.84-1.03) was not in the top 5, so the answer gave no statistics (key facts 0%); an earlier run "
                  "quoted a subgroup-table value instead. Next fix: mark table chunks in metadata and prefer prose "
                  "passages for main results."),
    },
    {   # ---------------- M3
        "design": [
            ("One LLM call; a single ReAct agent; a LangGraph graph of role agents with gates",
             "LangGraph: planner, retrieval, evidence gate, analysis, answer, verifier, plus a revision edge. "
             "Routing correct on 10 of 10 test questions (8 answered, 2 off-topic refused)"),
            ("Let the LLM do arithmetic; Python calculators as LangChain tools; also a search tool",
             "bind_tools with 2 calculators + search: right tool chosen 2 of 2 times, 6 of 6 calls succeeded. "
             "Without a tool, an earlier answer had an unverifiable '17% lower risk', which the verifier flagged"),
            ("Plain function chain; LangGraph TypedDict state; plus chat memory (checkpointer)",
             "Typed shared state (question, plan, chunks, tool calls, report) gives a full trace of every step. "
             "No chat memory: each clinical question is answered and audited on its own"),
        ],
        "code_image": "screenshots/M3_tool_agent.png",     # tool_agent.py lines 30-70
        "code_title": "# tool_agent.py: LangChain tool-calling loop",
        "code": [
            "llm = primary.bind_tools(tools)          # Gemini",
            "if len(models) > 1:",
            "    llm = llm.with_fallbacks([m.bind_tools(tools)",
            "                              for m in models[1:]])",
            "messages = [SystemMessage(system), HumanMessage(prompt)]",
            "for _ in range(MAX_ROUNDS):",
            "    ai = llm.invoke(messages)",
            "    messages.append(ai)",
            "    if not ai.tool_calls:              # final answer",
            '        return {"content": ai.text, "tool_calls": log}',
            "    for call in ai.tool_calls:",
            "        try:",
            '            result = by_name[call["name"]].invoke(call["args"])',
            "        except Exception as e:",
            '            result = f"Tool error: {e}"',
            '        log.append({"name": call["name"], "result": result})',
            "        messages.append(ToolMessage(json.dumps(result),",
            '                        tool_call_id=call["id"]))',
        ],
        "steps": [
            "Planner picks target papers and search queries (LLM + rules), flags off-topic",
            "Gate: answer only if best passage similarity is at least 0.40 and on topic",
            "Answer agent calls LangChain tools: risk calculator, HR-to-% calculator, search",
            "Verifier checks every number; if it finds problems the graph sends the answer back once",
        ],
        "hardest": ("The verifier passed a wrong answer: SUSTAIN-6 'HR 0.74 (0.51-1.08)'. Both numbers are real, "
                    "but that CI belongs to non-fatal MI. Found by reading answers during evaluation. Fixed with an "
                    "LLM outcome reviewer and a LangGraph revision edge; in the final run it caught this error and "
                    "the revised answer gave the correct 0.74 (0.58-0.95)."),
        "metrics": [("100%", "Routing accuracy (10 of 10)"),
                    ("100%", "Tool-call success (6 of 6 calls)"),
                    ("4.4 s", "Average latency per query")],
        "query": ("What was the absolute risk reduction and number needed to treat for the primary outcome in "
                  "the LEADER trial?"),
        "example_image": "ex_m3_live_tools.png",
        "output": ("calculate_risk_reduction(control 694/4672, treatment 608/4668) returned ARR 1.83 points and "
                   "NNT 55; search_trial_evidence added the passage giving the paper's own NNT (66 over 3 years). "
                   "Verifier: 11 numbers backed, 4 computed by the calculator, PASSED."),
        "fails": ("Q5 passed verification while wrong: the answer gave HR 0.74 with the nonfatal-MI interval "
                  "(0.51-1.08), and the model passed that interval to hazard_ratio_to_risk_reduction "
                  "(49% to -8%). The sentence was cited \"[S1, Calc]\": the normaliser did not split it, and the reviewer "
                  "is told to skip [Calc] values. Fixed after the run: citations split, reviewer sees tool inputs."),
    },
    {   # ---------------- M4
        "design": [
            ("Gradio chat; Streamlit; FastAPI + HTML/JS page",
             "FastAPI + HTML: shows the answer, every agent step, tool calls, the verification report and the "
             "passages. Tests and evaluation use the same /api/query. Browser-tested at 1366 and 800 px wide"),
            ("Ragas (LLM-judged); manual review; custom metrics on a 10-query set with answers quoted from the PDFs",
             "Custom, reproducible metrics: key-fact recall, hit rate@5, faithfulness, citation accuracy. No extra "
             "judge calls on free-tier API limits; 2 off-topic queries test refusal"),
            ("Console prints; per-step trace in the API response; saved JSON runs with a validity check",
             "Each run saves every answer, trace and tool call as JSON + Markdown. A validity check flags runs "
             "where answers came from offline mode; it caught three such runs"),
        ],
        "code_image": "screenshots/M4_evaluation.png",     # run_evaluation.py key_fact_recall .. retrieval_metrics
        "code_title": "# evaluation/run_evaluation.py: scoring",
        "code": [
            "def retrieval_metrics(chunks, q):",
            '    rel = [doc_matches(c["doc_name"], q["expected_docs"])',
            "           for c in chunks]",
            "    first = next((i for i, r in enumerate(rel, 1) if r), None)",
            '    return {"hit": any(rel),',
            '            "rr": 1 / first if first else 0.0,',
            '            "precision": sum(rel) / len(chunks)}',
            "",
            "def key_fact_recall(answer, facts):",
            "    hits = 0",
            "    for f in facts:",
            '        if re.fullmatch(r"[\\d.]+", f):      # by value',
            '            src = [{"text": answer}]',
            "            hits += bool(find_claim_source(f, src))",
            "        else:",
            "            hits += f.lower() in normalize_text(answer).lower()",
            "    return hits / len(facts)",
        ],
        "steps": [
            "Web UI posts the question to FastAPI /api/query",
            "UI shows the answer, agent trace, tool calls, verification report and passages",
            "Evaluation runs 10 test queries through the system, a plain LLM and plain RAG",
            "Scores key facts, retrieval and citations; saves JSON + Markdown; checks the run is valid",
        ],
        "hardest": ("Evaluation numbers were silently invalid: free-tier API limits (first Groq's daily tokens, then "
                    "Gemini's per-minute requests) made some answers fall back to offline mode. Found because "
                    "baseline time dropped to 0.2 s. Fixed with a validity check, request timeouts, retries and "
                    "pauses; we also moved the project from Groq to Google Gemini."),
        "metrics": [("71%", "Answer correctness (key facts)"),
                    ("4.4 s", "Median response time"),
                    ("0% vs 4.7%", "Untraceable numbers: ours vs LLM")],
        "query": "Who won the 2022 FIFA World Cup?",
        "example_image": "ex_m4_live_refusal.png",
        "example_note": "Evaluation-run baselines: plain LLM \"Argentina won...\"; plain RAG \"no mention of...\"",
        "output": ("System: planner flags it off-topic, ABSTAINED in 0.9 s. Plain LLM: \"Argentina won the 2022 "
                   "FIFA World Cup...\". Plain RAG: \"...there is no mention of the 2022 FIFA World Cup...\"."),
        "fails": ("Key-fact recall favours the model's own memory: the plain LLM scored 79% against our 71%, because "
                  "Gemini already knows these famous trials, and Q3 scored 0% although its conclusion was right. "
                  "Next fix: more and less famous questions (sub-analyses), repeated runs to measure variance, and "
                  "per-claim grading against the expected answer."),
    },
]

SYSTEM_EVAL = [  # metric, baseline, ours, notes
    ("Answer correctness (key-fact recall)", "Plain LLM 79%  ·  plain RAG 58%", "71%",
     "8 answerable queries; the model already knows these famous trials"),
    ("Numbers not traceable to the source paper", "Plain LLM 4.7%  ·  plain RAG 0%", "0%",
     "35 numbers in system answers; 30 cited and checked against their source, 5 uncited"),
    ("Questions routed correctly (answer vs refuse)", "Plain LLM 9 of 10  ·  plain RAG 9 of 10", "10 of 10",
     "Plain LLM answered Q10 (World Cup); plain RAG refused the answerable Q2"),
]
REFERENCES = ("Data: SUSTAIN-6 (NEJM 2016;375:1834), LEADER (NEJM 2016;375:311), DECLARE-TIMI 58 (NEJM "
              "2019;380:347), GRADE (NEJM 2022;387:1063), ADA Standards of Care 2026 §9-10, 2 DECLARE sub-analyses and 1 review; DOIs "
              "in data_sources.md. Models: all-MiniLM-L6-v2 (Reimers & Gurevych 2019); Google Gemini "
              "gemini-3.5-flash-lite / gemini-3.5-flash. Methods: BM25 (Robertson & Zaragoza 2009), reciprocal "
              "rank fusion (Cormack et al. 2009), LangGraph, LangChain. Code: "
              "github.com/Dharani12072002/clinical-trial-intelligence-agent")

NOTES = {
    2: "Introduce the project and the four modules. Repository link at the bottom.",
    3: ("Problem: exact trial results are buried in long papers; chatbots invent numbers. Walk the diagram top to "
        "bottom: indexing (M1), the LangGraph agents (M3) with hybrid retrieval (M2), the verifier's revision loop, "
        "then the UI and evaluation (M4)."),
    4: "Owners match the presenters. Every requirement is implemented; point to the module for each.",
}

# ---------------------------------------------------------------------------- helpers

A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def style_run(run, text=None, color=None, italic=False, bold=None, size=None):
    """Set run text and turn a template prompt (orange italic) into normal text."""
    if text is not None:
        run.text = text
    rPr = run._r.get_or_add_rPr()
    if italic is False and "i" in rPr.attrib:
        del rPr.attrib["i"]
    if bold is not None:
        rPr.set("b", "1" if bold else "0")
    if size:
        rPr.set("sz", str(size))
    if color:
        for f in rPr.findall(qn("a:solidFill")):
            rPr.remove(f)
        fill = etree.Element(qn("a:solidFill"))
        if len(color) == 6 and all(c in "0123456789ABCDEF" for c in color):
            etree.SubElement(fill, qn("a:srgbClr"), val=color)
        else:
            etree.SubElement(fill, qn("a:schemeClr"), val=color)
        pos = 1 if len(rPr) and rPr[0].tag == qn("a:ln") else 0
        rPr.insert(pos, fill)


HERE = __import__("pathlib").Path(__file__).resolve().parent


def add_fitted_picture(slide, path, left, top, width, height, margin=0, max_w=None, valign="middle", name=None):
    """Add an image scaled to fit (left, top, width, height) minus margin, centred horizontally."""
    from PIL import Image
    w_px, h_px = Image.open(path).size
    box_w, box_h = width - 2 * margin, height - 2 * margin
    if max_w:
        box_w = min(box_w, max_w)
    scale = min(box_w / w_px, box_h / h_px)
    w, h = int(w_px * scale), int(h_px * scale)
    x = left + (width - w) // 2
    y = top + margin + ((box_h - h) // 2 if valign == "middle" else 0)
    pic = slide.shapes.add_picture(str(path), x, y, width=w, height=h)
    if name:
        pic.name = name
    return pic


def runs_of(shape):
    return [r for p in shape.text_frame.paragraphs for r in p.runs]


def find_shape(slide, text):
    for sh in slide.shapes:
        if sh.has_text_frame and text in sh.text_frame.text:
            return sh
    raise KeyError(f"no shape containing {text!r} on slide")


def find_run(slide, text):
    for sh in slide.shapes:
        if sh.has_text_frame:
            for r in runs_of(sh):
                if r.text == text:
                    return r
    raise KeyError(f"no run {text!r}")


def fill_prompt(slide, prompt, text, color="tx1", size=None, bold=None):
    style_run(find_run(slide, prompt), text, color=color, size=size, bold=bold)


def set_lines(shape, para_index, lines, color, size=None):
    """Replace one template paragraph with several, cloned from it (keeps bullets, fonts, spacing)."""
    paras = shape.text_frame.paragraphs
    tmpl = paras[para_index]._p
    parent = tmpl.getparent()
    anchor = tmpl
    for line in lines:
        p = copy.deepcopy(tmpl)
        rs = p.findall(qn("a:r"))
        for extra in rs[1:]:
            p.remove(extra)
        anchor.addnext(p)
        anchor = p
    parent.remove(tmpl)
    new_paras = shape.text_frame.paragraphs
    start = para_index
    for line, para in zip(lines, new_paras[start:start + len(lines)]):
        style_run(para.runs[0], line, color=color, size=size)


def set_cell(cell, text, size=None):
    style_run(cell.text_frame.paragraphs[0].runs[0], text, color="tx1", size=size)
    for extra in cell.text_frame.paragraphs[0].runs[1:]:
        extra._r.getparent().remove(extra._r)


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------------------------------------------------------------------------- build

prs = Presentation(TEMPLATE)
S = list(prs.slides)  # index 0 is the instruction slide, removed at the end

# Slide 2: title
s = S[1]
fill_prompt(s, "[Project title]", "Clinical Trial Intelligence Agent", color="lt1")
for module, name, roll in TEAM:
    card = find_shape(s, {"M1": "Data and indexing", "M2": "Retrieval and grounding",
                          "M3": "Agents and orchestration", "M4": "Interface and evaluation"}[module])
    rs = runs_of(card)
    style_run(next(r for r in rs if r.text == "[Name]"), name, color="lt1")
    style_run(next(r for r in rs if r.text == "[Roll No]"), roll, color="accent2")
fill_prompt(s, "[repository URL]", "github.com/Dharani12072002/clinical-trial-intelligence-agent", color="accent2")
set_notes(s, NOTES[2] + " Team number still to be filled in.")

# Slide 3: problem and architecture
s = S[2]
fill_prompt(s, "[The problem in 2 lines: who struggles with what today]",
            "Clinicians and students need exact trial results (hazard ratios, CIs) fast, but they are buried in "
            "long papers, and chatbots invent numbers.", size=1300)
fill_prompt(s, "[Primary user and one example question they would ask]",
            "Clinical researchers and students: \"What was the absolute risk reduction in LEADER?\"", size=1300)
fill_prompt(s, "[Input → output in one line, and why RAG plus agents rather than a plain LLM]",
            "Question in, cited answer out, every number checked against the paper. RAG grounds it in 9 T2D "
            "papers; agents plan, calculate and verify, which a plain LLM cannot.", size=1300)
placeholder = find_shape(s, "[Paste your architecture diagram here]")
placeholder._element.getparent().remove(placeholder._element)
pic = s.shapes.add_picture(DIAGRAM, Inches(5.27), Inches(1.47), width=Inches(7.39))
pic.name = "Architecture diagram"
set_notes(s, NOTES[3])

# Slide 4: who built what
s = S[3]
table = next(sh for sh in s.shapes if sh.has_table).table
rows = [
    ("Dinesh Babu J, 25MDS004", "PDF loader, recursive chunker, ChromaDB index and ingestion script",
     "PyMuPDF, LangChain text splitter, MiniLM-L6-v2, ChromaDB"),
    ("Mehanthika, 25MDS007", "Hybrid retriever (BM25 + dense + parent, RRF), compression, grounding prompt, citation and number checks",
     "rank-bm25, ChromaDB, sentence-transformers"),
    ("Sivadharani R, 25MDS011", "LangGraph agent graph with revision loop, LangChain tool-calling agent and tools",
     "LangGraph, LangChain (ChatGoogleGenerativeAI, tools), Google Gemini"),
    ("Dhanya Shree, 25MDS002", "FastAPI API and web UI, pytest suite, 10-query evaluation with baselines",
     "FastAPI, HTML/JS, pytest"),
]
for r_i, (owner, comps, libs) in enumerate(rows, start=1):
    set_cell(table.cell(r_i, 1), owner, size=1200)
    set_cell(table.cell(r_i, 2), comps, size=1150)
    set_cell(table.cell(r_i, 3), libs, size=1150)
checks = {
    "Document loading and chunking": "✓  M1 (PyMuPDF + recursive splitter)",
    "Vector DB semantic search": "✓  M1, M2 (ChromaDB + hybrid)",
    "Prompt engineering": "✓  M2 (grounding and citation rules)",
    "Tool-calling agents (LangChain)": "✓  M3 (bind_tools, 3 tools)",
    "Stateful workflow (LangGraph)": "✓  M3 (StateGraph, typed state)",
    "Multi-agent workflow": "✓  M3 (5 agents + revision loop)",
    "Monitoring and evaluation": "✓  M4 (trace, verifier, eval set)",
    "Gradio or equivalent UI": "✓  M4 (FastAPI + web UI)",
}
for label, value in checks.items():
    card = find_shape(s, label)
    style_run(next(r for r in runs_of(card) if r.text == "[✓/✗, module]"), value, color="accent1", size=1150)
set_notes(s, NOTES[4])

# Member sections: divider, design, implementation, results (slides 5-8, 9-12, 13-16, 17-20)
for m, (member, (module, name, roll)) in enumerate(zip(MEMBERS, TEAM)):
    base = 4 + 4 * m
    div, des, imp, res = S[base], S[base + 1], S[base + 2], S[base + 3]

    fill_prompt(div, "[Name]", name, color="lt1")
    fill_prompt(div, "[Roll No]", roll, color="accent2")
    set_notes(div, f"{name} ({roll}) presents {module}.")

    t = next(sh for sh in des.shapes if sh.has_table).table
    for r_i, (options, choice) in enumerate(member["design"], start=1):
        set_cell(t.cell(r_i, 1), options, size=1150)
        set_cell(t.cell(r_i, 2), choice, size=1150)
    set_notes(des, "Each choice states what was compared and the measurement that decided it.")

    code = find_shape(imp, "# Core code")
    style_run(code.text_frame.paragraphs[0].runs[0], member["code_title"])
    set_lines(code, 1, member["code"], color="E2E8F0", size=1100)
    if member.get("code_image"):
        # VS Code screenshot of the real file, fitted inside the dark code box (text removed).
        tf = code.text_frame
        for para in list(tf.paragraphs)[1:]:
            para._p.getparent().remove(para._p)
        for r in tf.paragraphs[0].runs:
            r.text = ""
        add_fitted_picture(imp, HERE / member["code_image"], code.left, code.top, code.width, code.height,
                           margin=Inches(0.12), name="Code screenshot")
    steps = find_shape(imp, "[Step 1]")
    for para, step in zip(steps.text_frame.paragraphs, member["steps"]):
        style_run(para.runs[0], step, color="tx1", size=1300)
    fill_prompt(imp, "[What went wrong, how you found it, what fixed it]", member["hardest"], size=1150)
    set_notes(imp, "Code is from the repository (trimmed). Be ready to change it live.")

    for (value, label), card_label in zip(member["metrics"], [
            ("Documents / chunks indexed", "Index build time", "Retrieval hit rate @k"),
            ("Context precision", "Faithfulness", "Citation accuracy"),
            ("Routing accuracy", "Tool-call success rate", "Average latency per query"),
            ("Answer relevancy", "Median response time", "Baseline vs system")][m]):
        card = find_shape(res, card_label)
        rs = runs_of(card)
        style_run(next(r for r in rs if r.text == "[value]"), value, color="accent1")
        style_run(next(r for r in rs if r.text == card_label), label)
    style_run(find_run(res, "Suggested metrics; replace with the ones you measured, on the test set you submitted."),
              RUN_NOTE)
    fill_prompt(res, "[a real query]", member["query"], size=1200)
    out_run = find_run(res, "[what your module produced: chunks, tool call, trace or answer with sources]")
    style_run(out_run, member["output"], color="tx1", size=1200)
    example = find_shape(res, "Query:")
    for label_run in runs_of(example):
        if label_run.text.strip() in ("Query:", "Output:"):
            style_run(label_run, size=1200)
    if member.get("example_image"):
        # Real app screenshot instead of the text output: one-line query, image fills the rest of the box.
        query_para, output_para = example.text_frame.paragraphs[0], example.text_frame.paragraphs[1]
        for r in query_para.runs:
            style_run(r, size=1100)
        output_para._p.getparent().remove(output_para._p)
        # The grey panel behind the text box is taller than the text box: fit the image to the panel.
        around = [sh for sh in res.shapes if sh is not example
                  and sh.left <= example.left and sh.top <= example.top
                  and sh.left + sh.width >= example.left + example.width
                  and sh.top + sh.height > example.top + example.height]
        panel = min(around, key=lambda sh: sh.width * sh.height, default=example)
        query_lines = 1 + len(member["query"]) // 95
        top = example.top + Inches(0.02 + 0.2 * query_lines)
        bottom = panel.top + panel.height - Inches(0.1)
        note = member.get("example_note")
        if note:
            bottom -= Inches(0.3)
        pic = add_fitted_picture(res, HERE / member["example_image"], example.left, top, example.width,
                                 bottom - top, margin=Inches(0.1), max_w=Inches(5.9), valign="top",
                                 name="Example output screenshot")
        if note:
            box = res.shapes.add_textbox(example.left + Inches(0.2), pic.top + pic.height + Inches(0.06),
                                         example.width - Inches(0.4), Inches(0.26))
            box.text_frame.word_wrap = True
            run = box.text_frame.paragraphs[0].add_run()
            style_run(run, note, color="tx1", size=1050)
    fill_prompt(res, "[One real failure case, why it happens, and your next fix]", member["fails"], size=1200)
    set_notes(res, "All numbers come from the logged evaluation run named at the top of the slide.")

# Slide 21: system evaluation and references
s = S[20]
t = next(sh for sh in s.shapes if sh.has_table).table
for r_i, row in enumerate(SYSTEM_EVAL, start=1):
    for c_i, value in enumerate(row):
        set_cell(t.cell(r_i, c_i), value, size=1150)
fill_prompt(s, "[Datasets, models and papers used, with links]", REFERENCES, size=1100)
set_notes(s, "Backup slide, shown only if asked. Baselines use the same model (gemini-3.5-flash-lite) and test set.")

# Remove the instruction slide (slide 1)
sld_ids = prs.slides._sldIdLst
first = list(sld_ids)[0]
prs.part.drop_rel(first.get(qn("r:id")))
sld_ids.remove(first)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
