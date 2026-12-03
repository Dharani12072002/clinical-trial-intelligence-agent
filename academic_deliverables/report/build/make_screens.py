"""Render the real web UI with logged answers from evaluation/results/before_fixes.json.

Builds the same JSON the API returns (/api/query) for two logged queries, injects it into a copy of
frontend/static/index.html via the page's own renderResults(), and writes HTML files to screenshot.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(r"D:\RAG project\project")
OUT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import logging; logging.disable(logging.WARNING)  # noqa: E401,E702
import chromadb  # noqa: E402
from backend.app.core.config import settings  # noqa: E402

run = json.loads((ROOT / "evaluation/results/before_fixes.json").read_text(encoding="utf-8"))
rows = {r["id"]: r for r in run["rows"]}
col = chromadb.PersistentClient(path=str(settings.CHROMA_PERSIST_DIR)).get_collection(settings.COLLECTION_NAME)

# Step labels used by the code at the time of the logged run.
ACTIONS = {
    "Planner Agent": "Clinical Question Decomposition",
    "Retrieval Agent": "Hybrid BM25 + Dense + Parent-Document Retrieval (RRF)",
    "Analysis Agent": "Clinical Parameter Extraction",
    "Final Answer Agent": "LangChain Tool-Calling Agent & Cited Synthesis",
    "Verification Agent": "Numerical & Citation Fact-Checking",
    "Fallback Handler": "Abstention on Insufficient Evidence",
}
DISCLAIMER = ("\n\n---\n*Disclaimer: For clinical research and educational support only; "
              "not for diagnostic or medical treatment decisions.*")


def response_for(qid):
    s = rows[qid]["system"]
    ids = [c["chunk_id"] for c in s["chunks"]]
    texts = dict(zip(*[col.get(ids=ids, include=["documents"])[k] for k in ("ids", "documents")])) if ids else {}
    chunks = [{**c, "text": texts.get(c["chunk_id"], "")} for c in s["chunks"]]
    steps = []
    for line in s["steps"]:
        m = re.match(r"(.+?): \[(\w+)\] (.*)", line)
        steps.append({"agent": m.group(1), "action": ACTIONS.get(m.group(1), ""), "status": m.group(2), "details": m.group(3)})
    answer = s["answer"]
    if s["answered"]:
        cited = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", answer) if 1 <= int(n) <= len(chunks)})
        sources = "\n\n### Sources\n" + "\n".join(
            f"[S{i}] **{chunks[i-1]['doc_name']}**, Page {chunks[i-1]['page_number']} "
            f"(Chunk ID: `{chunks[i-1]['chunk_id']}`, Cosine Sim: {chunks[i-1]['similarity']:.4f})" for i in cited)
        answer = answer + sources + DISCLAIMER
    return {
        "question": rows[qid]["question"], "final_answer": answer, "evidence_sufficient": s["answered"],
        "retrieved_chunks": chunks if s["answered"] else [], "synthesized_findings": [],
        "verification_report": s["verification"], "workflow_steps": steps,
        "tool_calls": s["tool_calls"], "elapsed_seconds": s["latency_s"],
    }


html = (ROOT / "frontend/static/index.html").read_text(encoding="utf-8")
for qid in ("Q2", "Q10"):
    data = response_for(qid)
    inject = ("<script>window.addEventListener('load', () => {"
              f"document.getElementById('questionInput').value = {json.dumps(data['question'])};"
              f"renderResults({json.dumps(data)});"
              "});</script></body>")
    page = html.replace("</body>", inject, 1)
    (OUT / f"ui_{qid}.html").write_text(page, encoding="utf-8")
    print("wrote", OUT / f"ui_{qid}.html")
