"""Fill Project_Report_Template_24DSC009.docx with the Clinical Trial Intelligence Agent report.

Usage: python build_report.py template.docx out.docx
Figures: architecture.png, langgraph.png, ui_Q2_crop.png, ui_Q10_crop.png (same folder).
Numbers come from evaluation/results/final_gemini.json (final valid run) and the repository.
"""
import copy
import json
import re
import sys
from pathlib import Path

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.table import Table
from docx.text.paragraph import Paragraph

TEMPLATE, OUT = sys.argv[1], sys.argv[2]
HERE = Path(__file__).parent
ROOT = Path(__file__).resolve().parents[3]  # project root: academic_deliverables/report/build/ -> project
PROMPT = "9C4A06"

TITLE = "Clinical Trial Intelligence Agent: An Evidence-Verified Multi-Agent RAG System for Type 2 Diabetes Clinical Trials"
TEAM = [("Dinesh Babu J", "25MDS004"), ("Mehanthika", "25MDS007"), ("Sivadharani R", "25MDS011"), ("Dhanya Shree", "25MDS002")]
REPO = "https://github.com/Dharani12072002/clinical-trial-intelligence-agent"
RUN = "evaluation/results/final_gemini.json"

# ----------------------------------------------------------------------------- references
REFS = {
    "lewis": 'P. Lewis et al., "Retrieval-augmented generation for knowledge-intensive NLP tasks," in Proc. NeurIPS, 2020, pp. 9459–9474.',
    "ji": 'Z. Ji et al., "Survey of hallucination in natural language generation," ACM Comput. Surv., vol. 55, no. 12, Art. 248, 2023.',
    "singhal": 'K. Singhal et al., "Large language models encode clinical knowledge," Nature, vol. 620, pp. 172–180, 2023.',
    "sustain": 'S. P. Marso et al., "Semaglutide and cardiovascular outcomes in patients with type 2 diabetes," N. Engl. J. Med., vol. 375, no. 19, pp. 1834–1844, 2016, doi: 10.1056/NEJMoa1607141.',
    "leader": 'S. P. Marso et al., "Liraglutide and cardiovascular outcomes in type 2 diabetes," N. Engl. J. Med., vol. 375, no. 4, pp. 311–322, 2016, doi: 10.1056/NEJMoa1603827.',
    "declare": 'S. D. Wiviott et al., "Dapagliflozin and cardiovascular outcomes in type 2 diabetes," N. Engl. J. Med., vol. 380, no. 4, pp. 347–357, 2019, doi: 10.1056/NEJMoa1812389.',
    "grade": 'GRADE Study Research Group, "Glycemia reduction in type 2 diabetes — glycemic outcomes," N. Engl. J. Med., vol. 387, no. 12, pp. 1063–1074, 2022, doi: 10.1056/NEJMoa2200433.',
    "ada9": 'American Diabetes Association Professional Practice Committee, "9. Pharmacologic approaches to glycemic treatment: Standards of Care in Diabetes—2026," Diabetes Care, vol. 49, Suppl. 1, 2026, doi: 10.2337/dc26-S009.',
    "ada10": 'American Diabetes Association Professional Practice Committee, "10. Cardiovascular disease and risk management: Standards of Care in Diabetes—2026," Diabetes Care, vol. 49, Suppl. 1, 2026, doi: 10.2337/dc26-S010.',
    "nauck": 'M. A. Nauck and D. R. Quast, "Cardiovascular safety and benefits of semaglutide in patients with type 2 diabetes: Findings from SUSTAIN 6 and PIONEER 6," Front. Endocrinol., vol. 12, Art. 645566, 2021, doi: 10.3389/fendo.2021.645566.',
    "oyama": 'K. Oyama et al., "Obesity and effects of dapagliflozin on cardiovascular and renal outcomes in patients with type 2 diabetes mellitus in the DECLARE–TIMI 58 trial," Eur. Heart J., 2021, doi: 10.1093/eurheartj/ehab530.',
    "cahn": 'A. Cahn et al., "Cardiovascular, renal and metabolic outcomes of dapagliflozin vs. placebo in a primary cardiovascular prevention cohort: Analyses from the DECLARE-TIMI 58 study," author manuscript.',
    "xiong": 'G. Xiong, Q. Jin, Z. Lu, and A. Zhang, "Benchmarking retrieval-augmented generation for medicine," in Findings of the Association for Computational Linguistics: ACL 2024, 2024.',
    "asai": 'A. Asai, Z. Wu, Y. Wang, A. Sil, and H. Hajishirzi, "Self-RAG: Learning to retrieve, generate, and critique through self-reflection," in Proc. ICLR, 2024.',
    "yao": 'S. Yao et al., "ReAct: Synergizing reasoning and acting in language models," in Proc. ICLR, 2023.',
    "es": 'S. Es, J. James, L. Espinosa-Anke, and S. Schockaert, "RAGAS: Automated evaluation of retrieval augmented generation," in Proc. EACL: System Demonstrations, 2024, pp. 150–158.',
    "robertson": 'S. Robertson and H. Zaragoza, "The probabilistic relevance framework: BM25 and beyond," Found. Trends Inf. Retr., vol. 3, no. 4, pp. 333–389, 2009.',
    "cormack": 'G. V. Cormack, C. L. A. Clarke, and S. Büttcher, "Reciprocal rank fusion outperforms Condorcet and individual rank learning methods," in Proc. ACM SIGIR, 2009, pp. 758–759.',
    "reimers": 'N. Reimers and I. Gurevych, "Sentence-BERT: Sentence embeddings using Siamese BERT-networks," in Proc. EMNLP-IJCNLP, 2019, pp. 3982–3992.',
    "langgraph": 'LangChain Inc., "LangGraph documentation." [Online]. Available: https://langchain-ai.github.io/langgraph/',
    "langchain": 'LangChain Inc., "LangChain documentation: Tool calling." [Online]. Available: https://python.langchain.com/docs/concepts/tool_calling/',
    "chroma": 'Chroma, "Chroma documentation." [Online]. Available: https://docs.trychroma.com/',
    "gemini": 'Google, "Gemini API: models." [Online]. Available: https://ai.google.dev/gemini-api/docs/models',
}
ORDER = []


def cite(text):
    """Replace [@key] / [@a,b] with IEEE numbers in order of first citation."""
    def sub(m):
        nums = []
        for k in m.group(1).split(","):
            k = k.strip()
            if k not in ORDER:
                ORDER.append(k)
            nums.append(ORDER.index(k) + 1)
        return "[" + "], [".join(str(n) for n in nums) + "]"
    return re.sub(r"\[@([a-z0-9_, ]+)\]", sub, text)


# ----------------------------------------------------------------------------- docx helpers
doc = docx.Document(TEMPLATE)
body = doc.element.body
TABLES = list(doc.tables)  # template order; index 0 is the instruction table


def text_of(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def body_paras():
    return [el for el in body.iterchildren() if el.tag == qn("w:p")]


def find_para(prefix, after=None):
    started = after is None
    for el in body.iterchildren():
        if not started:
            started = el is after
            continue
        if el.tag == qn("w:p") and text_of(el).strip().startswith(prefix):
            return el
    raise KeyError(prefix)


def strip_prompt(rPr):
    if rPr is None:
        return
    for c in rPr.findall(qn("w:color")):
        if (c.get(qn("w:val")) or "").upper() == PROMPT:
            rPr.remove(c)
    for tag in ("w:i", "w:iCs"):
        for c in rPr.findall(qn(tag)):
            rPr.remove(c)


def make_run(text, bold=False, italic=False, font=None, size=None, color=None):
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    if font:
        f = OxmlElement("w:rFonts")
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            f.set(qn(a), font)
        rPr.append(f)
    if bold:
        rPr.append(OxmlElement("w:b"))
    if italic:
        rPr.append(OxmlElement("w:i"))
    if color:
        c = OxmlElement("w:color"); c.set(qn("w:val"), color); rPr.append(c)
    if size:
        s = OxmlElement("w:sz"); s.set(qn("w:val"), str(int(size * 2))); rPr.append(s)
        s2 = OxmlElement("w:szCs"); s2.set(qn("w:val"), str(int(size * 2))); rPr.append(s2)
    r.append(rPr)
    t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = text; r.append(t)
    return r


def add_rich(p, text, **fmt):
    """Append text with **bold** and *italic* spans."""
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", cite(text)):
        if not part:
            continue
        if part.startswith("**"):
            p.append(make_run(part[2:-2], bold=True, **fmt))
        elif part.startswith("*") and len(part) > 2:
            p.append(make_run(part[1:-1], italic=True, **fmt))
        else:
            p.append(make_run(part, **fmt))


def new_p(model=None, style=None, align=None, keep_numbering=False):
    p = OxmlElement("w:p")
    if model is not None and model.find(qn("w:pPr")) is not None:
        pPr = copy.deepcopy(model.find(qn("w:pPr")))
        if not keep_numbering:
            for n in pPr.findall(qn("w:numPr")):
                pPr.remove(n)
        for rp in pPr.findall(qn("w:rPr")):
            pPr.remove(rp)
    else:
        pPr = OxmlElement("w:pPr")
    if style:
        for s in pPr.findall(qn("w:pStyle")):
            pPr.remove(s)
        ps = OxmlElement("w:pStyle"); ps.set(qn("w:val"), doc.styles[style].style_id); pPr.insert(0, ps)
    if align:
        for j in pPr.findall(qn("w:jc")):
            pPr.remove(j)
        jc = OxmlElement("w:jc"); jc.set(qn("w:val"), align); pPr.append(jc)
    p.append(pPr)
    return p


BULLET_MODEL = copy.deepcopy(find_para("[3 to 6 measurable objectives"))  # List Paragraph with numbering
NORMAL_MODEL = copy.deepcopy(find_para("[Context of the domain"))


def code_para(line):
    p = new_p(None)
    pPr = p.find(qn("w:pPr"))
    sp = OxmlElement("w:spacing"); sp.set(qn("w:before"), "0"); sp.set(qn("w:after"), "0")
    sp.set(qn("w:line"), "240"); sp.set(qn("w:lineRule"), "auto"); pPr.append(sp)
    ind = OxmlElement("w:ind"); ind.set(qn("w:left"), "284"); pPr.append(ind)
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "F2F2F2")
    pPr.append(shd)
    p.append(make_run(line if line else " ", font="Courier New", size=10))
    return p


def fill_cell(cell, text):
    tc = cell._tc
    paras = tc.findall(qn("w:p"))
    p0 = paras[0]
    for extra in paras[1:]:
        tc.remove(extra)
    runs = p0.findall(qn("w:r"))
    rPr = copy.deepcopy(runs[0].find(qn("w:rPr"))) if runs and runs[0].find(qn("w:rPr")) is not None else None
    strip_prompt(rPr)
    for r in runs:
        p0.remove(r)
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        p = p0 if i == 0 else copy.deepcopy(p0)
        if i:
            for r in p.findall(qn("w:r")):
                p.remove(r)
            tc.append(p)
        for part in re.split(r"(\*\*[^*]+\*\*)", cite(line)):
            if not part:
                continue
            r = OxmlElement("w:r")
            rp = copy.deepcopy(rPr) if rPr is not None else OxmlElement("w:rPr")
            if part.startswith("**"):
                rp.insert(0, OxmlElement("w:b")); part = part[2:-2]
            r.append(rp)
            t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = part; r.append(t)
            p.append(r)


def fill_table(table, rows, header=None):
    """Fill body rows (cloning the last body row as needed); optionally replace the header."""
    tbl = table._tbl
    trs = tbl.findall(qn("w:tr"))
    if header:
        for c, h in zip(Table(tbl, table._parent).rows[0].cells, header):
            fill_cell(c, h)
    model = copy.deepcopy(trs[-1] if len(trs) > 1 else trs[0])
    for tr in trs[1:]:
        tbl.remove(tr)
    for row in rows:
        tr = copy.deepcopy(model)
        tbl.append(tr)
    t = Table(tbl, table._parent)
    for r_i, row in enumerate(rows, start=1):
        for c_i, value in enumerate(row):
            fill_cell(t.rows[r_i].cells[c_i], value)


def set_widths(tbl, widths_in):
    """Set column widths (inches) on the grid and on every cell."""
    tw = [str(int(w * 1440)) for w in widths_in]
    grid = tbl.find(qn("w:tblGrid"))
    for gc, w in zip(grid.findall(qn("w:gridCol")), tw):
        gc.set(qn("w:w"), w)
    for tr in tbl.findall(qn("w:tr")):
        for tc, w in zip(tr.findall(qn("w:tc")), tw):
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is None:
                tcPr = OxmlElement("w:tcPr"); tc.insert(0, tcPr)
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW"); tcPr.insert(0, tcW)
            tcW.set(qn("w:w"), w); tcW.set(qn("w:type"), "dxa")


def set_runs(el, old, new, keep_prompt=False):
    """Replace text inside runs (also in tables) and drop prompt styling."""
    n = 0
    for r in el.iter(qn("w:r")):
        for t in r.findall(qn("w:t")):
            if t.text and old in t.text:
                t.text = t.text.replace(old, new)
                if not keep_prompt:
                    strip_prompt(r.find(qn("w:rPr")))
                n += 1
    return n


# caption styles (used by the List of Figures / List of Tables fields)
for name, keep in (("Figure Caption", False), ("Table Caption", True)):
    st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = doc.styles["Normal"]
    st.font.bold = True
    st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    st.paragraph_format.space_before = Pt(6)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.keep_with_next = keep
    st.paragraph_format.line_spacing = 1.0


def caption(text, kind):
    p = new_p(None, style="Figure Caption" if kind == "fig" else "Table Caption")
    p.append(make_run(text))
    return p


def picture(path, width):
    p = new_p(None, align="center")
    para = Paragraph(p, doc._body)
    para.paragraph_format.keep_with_next = True
    para.add_run().add_picture(str(path), width=Inches(width))
    return p


def field_para(instr, placeholder):
    p = new_p(NORMAL_MODEL)
    for kind in ("begin", None, "separate", "text", "end"):
        r = OxmlElement("w:r")
        if kind in ("begin", "separate", "end"):
            f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), kind); r.append(f)
        elif kind is None:
            i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = f" {instr} "; r.append(i)
        else:
            t = OxmlElement("w:t"); t.text = placeholder; r.append(t)
        p.append(r)
    return p


def write(anchor, blocks, keep_anchor=False):
    """Insert blocks after the anchor paragraph, then delete the anchor (a prompt)."""
    cur = anchor
    model = anchor if anchor.find(qn("w:pPr")) is not None else NORMAL_MODEL
    for b in blocks:
        if isinstance(b, str):
            el = new_p(model if model.find(qn("w:numPr")) is None else NORMAL_MODEL)
            add_rich(el, b)
        elif b[0] == "b":
            el = new_p(BULLET_MODEL, keep_numbering=True)
            add_rich(el, b[1])
        elif b[0] == "code":
            _, path, lines = b
            import textwrap
            wrapped = []
            for l in lines:
                if len(l) <= 66:
                    wrapped.append(l)
                else:
                    ind = len(l) - len(l.lstrip())
                    wrapped += textwrap.wrap(l, 64, subsequent_indent=" " * (ind + 3))
            els = [code_para(f"# {path}")] + [code_para(l) for l in wrapped]
            for e in els:
                cur.addnext(e); cur = e
            gap = new_p(NORMAL_MODEL); cur.addnext(gap); cur = gap
            continue
        elif b[0] == "fig":
            _, path, cap, width = b
            pic = picture(path, width); cur.addnext(pic); cur = pic
            el = caption(cap, "fig")
        elif b[0] == "tcap":
            el = caption(b[1], "tab")
        elif b[0] == "table":
            _, model_idx, header, rows, widths = b
            tbl = copy.deepcopy(TABLES[model_idx]._tbl)
            cur.addnext(tbl); cur = tbl
            fill_table(Table(tbl, doc._body), rows, header=header)
            set_widths(tbl, widths)
            continue
        elif b[0] == "field":
            el = field_para(b[1], b[2])
        else:
            raise ValueError(b)
        cur.addnext(el); cur = el
    if not keep_anchor:
        anchor.getparent().remove(anchor)
    return cur


def P(prefix, *blocks, after=None):
    return write(find_para(prefix, after=after), list(blocks))


# ----------------------------------------------------------------------------- data
run = json.loads((ROOT / RUN).read_text(encoding="utf-8"))
S = run["summary"]
TEST = json.loads((ROOT / "evaluation/test_set.json").read_text(encoding="utf-8"))["queries"]
corpus = json.loads((ROOT / "academic_deliverables/corpus_validation_report.json").read_text(encoding="utf-8"))
pages = {d["name"]: d["pages"] for d in corpus["corpus_statistics"]["documents"]}


def pg(prefix):
    return next(v for k, v in pages.items() if k.startswith(prefix))


# ============================================================================= FRONT MATTER
# Remove the instruction page (everything before the "[Institution logo]" paragraph).
logo = find_para("[Institution logo]")
for el in list(body.iterchildren()):
    if el is logo:
        break
    body.remove(el)

set_runs(body, "[PROJECT TITLE IN CAPITALS]", TITLE.upper())
members = TABLES[1]
fill_table(members, [[n, r] for n, r in TEAM])
set_runs(body, "[Month Year]", "December 2026")
set_runs(body, "[Project title]", TITLE)
set_runs(body, "[Member names with roll numbers]",
         ", ".join(f"{n} ({r})" for n, r in TEAM))
fill_table(TABLES[5], [[n, r, ""] for n, r in TEAM])
fill_table(TABLES[4], [
    ["Claude Code (Anthropic, Claude Opus 5.5), desktop app",
     "Implementing and debugging code (retrieval, LangChain tools, LangGraph revision loop, verification, evaluation "
     "harness, web UI fixes); writing tests; building the ESE slide deck; drafting this report. The team reviewed, "
     "ran and tested all generated code.",
     "backend/app/ (agents, core, ingestion, api), evaluation/, tests/, frontend/static/index.html, "
     "academic_deliverables/ese_deck/; all chapters of this report"],
    ["[Add any other tool used earlier in the project, with version, or delete this row]", "", ""],
])

P("[Half a page at most",
  "We thank the management of Kumaraguru College of Technology and the Principal for the facilities and "
  "environment that made this work possible. We are grateful to the Head of the Department for constant "
  "encouragement, and to our course faculty for 24DSC009 RAG and Agentic AI Systems, whose guidance shaped the "
  "design and evaluation of this project.",
  "We also thank the authors and publishers of the clinical trial reports and the American Diabetes Association "
  "Standards of Care, whose openly readable publications form the knowledge base of this system, and the "
  "developers of the open-source libraries we built on: LangChain, LangGraph, ChromaDB and sentence-transformers.")

P("[250 to 300 words",
  "Clinicians, researchers and students who need exact results from type 2 diabetes cardiovascular-outcome "
  "trials, such as hazard ratios, confidence intervals and event counts, must find them inside long journal "
  "articles and guideline documents. General-purpose large language models answer such questions fluently but "
  "can state numbers that appear in no source, which is unacceptable in a clinical setting. This project builds "
  "the Clinical Trial Intelligence Agent, a retrieval-augmented multi-agent system that answers questions only "
  "from nine source documents (the SUSTAIN-6, LEADER, DECLARE-TIMI 58 and GRADE trials, two sections of the ADA "
  "2026 Standards of Care, two sub-analyses of DECLARE-TIMI 58 and a review article) and checks every number in "
  "its answer against the passage it cites.",
  "The 152 pages are split into 613 chunks, embedded with all-MiniLM-L6-v2 and stored in ChromaDB. A LangGraph "
  "workflow coordinates a planner, a hybrid retriever (BM25, dense and parent-document search fused by "
  "reciprocal rank fusion), an analysis agent, a LangChain tool-calling answer agent with risk-reduction "
  "calculators, and a verification agent that checks numbers, confidence-interval pairs and citations and can "
  "send an answer back once for revision. The model is Google Gemini (gemini-3.5-flash-lite), and a FastAPI web "
  "interface shows the answer, its sources and the agent trace. On a 10-query test set with expected answers "
  "taken from the PDFs, the system routed all 10 queries correctly, retrieved the expected paper for all 8 "
  "answerable queries, and every one of the 35 numbers in its answers could be traced to the source paper, "
  "against 4.7% untraceable numbers for the same model without retrieval. The plain model recalled more key "
  "facts (79% against 71%) because it already knows these famous trials; the system's gain is traceability, "
  "checked citations and correct refusal, not recall. Error analysis identifies retrieval of abstract passages "
  "and attribution of statistics to the right outcome as the main remaining weaknesses.")
kw = find_para("Keywords:")
for r in kw.findall(qn("w:r"))[1:]:
    kw.remove(r)
kw.append(make_run("Retrieval-Augmented Generation, LangGraph, multi-agent systems, tool calling, hybrid retrieval, clinical evidence verification"))

fill_table(TABLES[6], [
    ["CO1", TABLES[6].rows[1].cells[1].text, "4.2, 4.3, 5.3.2, Appendix C"],
    ["CO2", TABLES[6].rows[2].cells[1].text, "4.2, 4.3, 5.2, 5.3, 6.2"],
    ["CO3", TABLES[6].rows[3].cells[1].text, "4.4, 5.4, 6.3"],
    ["CO4", TABLES[6].rows[4].cells[1].text, "4.1, 4.4, 5.4, 6.3"],
    ["CO5", TABLES[6].rows[5].cells[1].text,
     "5.2.1 to 5.5.1 (design justification), 6, 7; multimodal agents are not implemented (8.2)"],
])

write(find_para("[In Word: right-click"), [])
P("[Insert via References → Insert Table of Figures, after",
  ("field", 'TOC \\h \\z \\t "Figure Caption,1"', "Update this field to list the figures."))
P("[Insert via References → Insert Table of Figures, choosing",
  ("field", 'TOC \\h \\z \\t "Table Caption,1"', "Update this field to list the tables."))

fill_table(TABLES[7], [
    ["ADA", "American Diabetes Association"], ["API", "Application Programming Interface"],
    ["ARR", "Absolute Risk Reduction"], ["BM25", "Best Matching 25 (probabilistic keyword ranking)"],
    ["CI", "Confidence Interval"], ["CV", "Cardiovascular"],
    ["HHF", "Hospitalization for Heart Failure"], ["HR", "Hazard Ratio"],
    ["LLM", "Large Language Model"], ["MACE", "Major Adverse Cardiovascular Events"],
    ["MRF", "Multiple Risk Factors (cohort without established cardiovascular disease)"],
    ["MRR", "Mean Reciprocal Rank"], ["NNT", "Number Needed to Treat"],
    ["RAG", "Retrieval-Augmented Generation"], ["RRF", "Reciprocal Rank Fusion"],
    ["SGLT2", "Sodium–Glucose Cotransporter 2"], ["T2D", "Type 2 Diabetes"], ["UI", "User Interface"],
])

# ============================================================================= CHAPTER 1
P("[Context of the domain",
  "Type 2 diabetes is one of the most common chronic diseases, and cardiovascular disease is the leading cause of "
  "death among people who have it. Since 2008, regulators have required new glucose-lowering drugs to show "
  "cardiovascular safety in large outcome trials. These cardiovascular outcome trials changed clinical practice: "
  "SUSTAIN-6 [@sustain] and LEADER [@leader] showed that the GLP-1 receptor agonists semaglutide and liraglutide "
  "lowered major adverse cardiovascular events, DECLARE-TIMI 58 [@declare] showed that the SGLT2 inhibitor "
  "dapagliflozin lowered cardiovascular death or hospitalization for heart failure, and the GRADE study "
  "[@grade] compared four second-line glucose-lowering drugs head to head. The American Diabetes Association "
  "Standards of Care [@ada9,ada10] now translate these results into recommendations.",
  "Clinicians, researchers and students regularly need precise figures from these studies: a hazard ratio, its "
  "95% confidence interval, an event count, or whether a result was a primary or secondary outcome. These "
  "figures sit inside long articles, supplementary tables and guideline sections, alongside many similar figures "
  "for component outcomes and subgroups, which makes them slow to find and easy to misquote.",
  "Large language models (LLMs) can answer clinical questions fluently and encode a great deal of medical "
  "knowledge [@singhal], but they also produce confident statements that no source supports, a problem known as "
  "hallucination [@ji]. Retrieval-augmented generation (RAG) [@lewis] grounds the model in retrieved documents, "
  "and agentic workflows add planning, tool use and self-checking. This project applies both to a small, "
  "well-defined clinical corpus where every answer can be checked against its source.")
P("[Who faces what problem",
  "Users who need exact trial results face two problems today. Keyword search over PDFs finds words, not "
  "answers: a search for \"hazard ratio\" in one trial report returns dozens of matches across outcomes, "
  "subgroups and references. A plain LLM gives a direct answer but cannot show where a number came from, and in "
  "our evaluation 4.7% of the numbers in plain-LLM answers did not appear anywhere in the source paper, and "
  "it answered an off-topic sports question as readily as a clinical one (Section 6.2). Even standard RAG, which passes retrieved passages to the model, does not check whether the "
  "numbers in its answer are the ones in those passages, or whether each number belongs to the outcome the answer "
  "says it does.",
  "The problem addressed here is therefore: **answer questions about type 2 diabetes cardiovascular-outcome "
  "trials and guidelines with exact statistics, cite the passage behind every statement, check every number "
  "against its cited source, and refuse questions the documents cannot answer.**")
P("[3 to 6 measurable objectives",
  ("b", "**O1.** Index the nine-document corpus with document, page and chunk metadata so that every answer can "
        "cite its source passage."),
  ("b", "**O2.** Retrieve a passage from the expected paper among the top 5 results for at least 85% of answerable "
        "test queries."),
  ("b", "**O3.** Keep the share of numbers in answers that cannot be traced to the source paper below 5%, compared "
        "with a plain LLM on the same 10-query test set."),
  ("b", "**O4.** Refuse 100% of out-of-scope test queries instead of answering them."),
  ("b", "**O5.** Compute derived statistics (absolute risk reduction, number needed to treat, % risk reduction) with "
        "LangChain tools rather than model arithmetic, with every tool call succeeding on the test set."),
  ("b", "**O6.** Provide a web interface that shows the answer, its sources, the agent trace and the verification "
        "result."))
P("[What the system does and does not do",
  "The system answers English questions about the nine documents listed in Table 3.1: the results of the "
  "SUSTAIN-6, LEADER, DECLARE-TIMI 58 and GRADE trials, two published sub-analyses of DECLARE-TIMI 58, a review "
  "of the cardiovascular safety of semaglutide, and the pharmacologic "
  "and cardiovascular sections of the ADA Standards of Care 2026. It returns a cited answer, the retrieved "
  "passages and a verification report, and it computes simple derived statistics with calculator tools.",
  "It does not answer questions outside these documents, does not give treatment advice for individual "
  "patients, does not read figures or images inside the PDFs, and does not keep a conversation history between "
  "questions. The intended users are clinical researchers, clinicians reviewing evidence, and students of "
  "medicine and data science. Every answer carries the disclaimer: *For clinical research and educational "
  "support only; not for diagnostic or medical treatment decisions.*")
P("[One line per chapter.]",
  "**Chapter 2** reviews existing approaches and related work and states the research gap.",
  "**Chapter 3** lists the functional and non-functional requirements, the data sources and the environment.",
  "**Chapter 4** describes the architecture, the RAG pipeline, grounding, the agents and the interface.",
  "**Chapter 5** gives each member's module: design decisions, implementation, challenges and results.",
  "**Chapter 6** presents the evaluation against two baselines, the agent evaluation and an error analysis.",
  "**Chapter 7** discusses hallucination controls, privacy, bias and limitations.",
  "**Chapter 8** concludes against the objectives and lists future work.")

# ============================================================================= CHAPTER 2
P("[Keyword search, plain LLMs",
  "**Keyword search.** Search engines and PDF readers rank passages by term overlap, most often with BM25 "
  "[@robertson]. Keyword search is precise for names and numbers, such as a trial acronym or \"0.74\", but it "
  "does not understand paraphrases (\"lower risk of heart attack\" versus \"nonfatal myocardial infarction\") and "
  "returns passages, not answers.",
  "**Plain LLMs.** Large language models answer medical questions at a level that approaches clinicians on "
  "multiple-choice benchmarks [@singhal], and they know the most famous trials from their training data. They "
  "cannot cite a source for each number, their knowledge stops at a training cut-off, and they hallucinate "
  "plausible but unsupported content [@ji].",
  "**Standard RAG.** Retrieval-augmented generation retrieves passages with a dense embedding model and passes "
  "them to the LLM as context [@lewis]. Sentence embeddings such as Sentence-BERT [@reimers] capture meaning, and "
  "hybrid retrieval fuses keyword and dense rankings, commonly with reciprocal rank fusion [@cormack]. In "
  "medicine, RAG improves the accuracy of several LLMs on question-answering benchmarks [@xiong]. Standard RAG "
  "still trusts the model to use the retrieved numbers correctly.",
  "**Agentic and self-checking RAG.** Agentic approaches let the model plan, call tools and observe results, as "
  "in ReAct [@yao], and self-reflective methods such as Self-RAG [@asai] decide when to retrieve and critique "
  "their own output. Frameworks such as LangGraph [@langgraph] and LangChain [@langchain] provide stateful graphs "
  "and tool calling for building these workflows. Evaluation frameworks such as RAGAS [@es] score faithfulness and "
  "relevance with an LLM judge.")
fill_table(TABLES[8], [
    ["[@lewis]", "Lewis et al., 2020", "Dense retrieval + seq2seq generation (RAG)",
     "Open-domain QA (e.g. Natural Questions)", "Strong results on open-domain QA; more factual generation than "
     "a parametric-only model", "No per-claim citation or check that the output matches the retrieved text"],
    ["[@singhal]", "Singhal et al., 2023", "Instruction-tuned LLM evaluated on medical QA",
     "MultiMedQA benchmark", "Flan-PaLM reached 67.6% on MedQA (USMLE-style)", "No retrieval; answers cannot be "
     "traced to sources; hallucination risk"],
    ["[@xiong]", "Xiong et al., 2024", "Benchmark of RAG for medicine (MedRAG toolkit)",
     "MIRAGE (multiple-choice medical QA)", "RAG improved the accuracy of six LLMs by up to 18% over "
     "chain-of-thought prompting", "Multiple-choice answers; no verification of numbers in free-text answers"],
    ["[@asai]", "Asai et al., 2024", "Self-RAG: model learns when to retrieve and critiques its output",
     "Open-domain QA, fact verification, long-form generation", "Outperformed strong LLM and RAG baselines, with "
     "better citation accuracy in long-form answers", "Needs a specially fine-tuned model; critique is learned, not "
     "an explicit check against sources"],
    ["[@es]", "Es et al., 2024", "RAGAS: reference-free RAG evaluation with an LLM judge",
     "WikiEval (Wikipedia-based)", "Faithfulness and relevance scores agree closely with human judgements",
     "Every score costs extra LLM calls; judge can itself err"],
    ["[@cormack]", "Cormack et al., 2009", "Reciprocal rank fusion of several rankings", "TREC collections",
     "RRF outperformed the individual rankers and Condorcet fusion", "Fusion only; no generation or grounding"],
])
P("[What the reviewed work does not address",
  "The reviewed work either retrieves and generates without checking that the generated numbers match the "
  "sources [@lewis,xiong], learns to critique its output without an explicit, inspectable check [@asai], or "
  "measures faithfulness after the fact with an LLM judge [@es]. For clinical statistics, three specific gaps "
  "remain: (1) checking each number against the **specific passage the answer cites**, not just any retrieved "
  "text; (2) checking that a confidence interval belongs to the estimate it is paired with, and that a statistic "
  "is attributed to the right outcome; and (3) computing derived statistics with a deterministic tool whose output "
  "can itself be verified.",
  "This project does not claim RAG or agents as novel. Its contribution is an inspectable verification layer for "
  "clinical-trial answers (per-citation number checks, estimate–interval pairing, an outcome-attribution "
  "reviewer and a revision loop), combined with calculator tools, and an honest evaluation of where this still "
  "fails.")

# ============================================================================= CHAPTER 3
P("[FR1: The system shall",
  ("b", "**FR1.** The system shall load the source PDFs, split them into chunks and store their embeddings with "
        "document, page and chunk identifiers."),
  ("b", "**FR2.** The system shall retrieve the passages most relevant to a question using keyword, dense and "
        "parent-document search."),
  ("b", "**FR3.** The system shall refuse questions that are off-topic or that the retrieved evidence does not "
        "support."),
  ("b", "**FR4.** The system shall answer only from the retrieved passages and cite each statement as [S#]."),
  ("b", "**FR5.** The system shall compute absolute risk reduction, number needed to treat and % risk reduction "
        "with calculator tools and mark such values [Calc]."),
  ("b", "**FR6.** The system shall check every number in the answer against its cited source and flag numbers "
        "that are missing, mis-cited or mis-paired."),
  ("b", "**FR7.** The system shall show the answer, sources, agent trace, tool calls and verification report in a "
        "web interface and through a REST API."),
  ("b", "**FR8.** The system shall provide a repeatable evaluation on a test set with expected answers."))
P("[Latency, accuracy target",
  ("b", "**Accuracy:** at least 85% retrieval hit rate@5 and under 5% untraceable numbers on the test set (O2, O3)."),
  ("b", "**Latency:** an answer within about 10 s on the free Gemini tier; refusals within about 2 s."),
  ("b", "**Cost:** runs on the free Google AI Studio (Gemini) tier and a laptop CPU; embeddings and the vector "
        "store are local."),
  ("b", "**Privacy:** no personal data in the corpus; questions are sent to the Gemini API, so users must not enter "
        "patient-identifiable information."),
  ("b", "**Availability and robustness:** fall back to a second model if the main model fails, and to an offline "
        "mode that only quotes retrieved text if no model is available."),
  ("b", "**Reproducibility:** pinned dependency versions, a rebuildable index and a saved evaluation log."))
lic_nejm = "Publisher copyright (NEJM); used for study only, not redistributed"
fill_table(TABLES[9], [
    ["SUSTAIN-6 trial report [@sustain]", f"PDF, {pg('Semaglutide and')} pages", lic_nejm, "Publisher PDF (DOI)", "No"],
    ["LEADER trial report [@leader]", f"PDF, {pg('Liraglutide')} pages", lic_nejm, "Publisher PDF (DOI)", "No"],
    ["DECLARE-TIMI 58 trial report [@declare]", f"PDF, {pg('Dapagliflozin')} pages", lic_nejm, "Publisher PDF (DOI)", "No"],
    ["GRADE glycemic outcomes [@grade]", f"PDF, {pg('Glycemia')} pages", lic_nejm, "Publisher PDF (DOI)", "No"],
    ["ADA Standards of Care 2026, Section 9 [@ada9]", f"PDF, {pg('ADA Standards of Care 2026 — Pharma')} pages",
     "© American Diabetes Association; free to read, not redistributed", "Publisher PDF (DOI)", "No"],
    ["ADA Standards of Care 2026, Section 10 [@ada10]", f"PDF, {pg('ADA Standards of Care 2026 — Cardio')} pages",
     "© American Diabetes Association; free to read, not redistributed", "Publisher PDF (DOI)", "No"],
    ["Nauck and Quast review [@nauck]", f"PDF, {pg('Cardiovascular Safety')} pages", "Open access, CC BY",
     "Publisher PDF (DOI)", "No"],
    ["Oyama et al., obesity analysis [@oyama]", f"PDF, {pg('Obesity')} pages", "Publisher copyright (Eur. Heart J.); not redistributed",
     "Publisher PDF (DOI)", "No"],
    ["Cahn et al., primary-prevention analysis [@cahn]", f"PDF, {pg('Cardiovascular, Renal')} pages",
     "Author manuscript; not redistributed", "Author manuscript PDF", "No"],
])
P("[Every external dataset needs a licence",
  "The corpus contains published, aggregate trial results and guidelines; it holds no data about individual "
  "patients, so no personal data had to be removed. Because most documents are under publisher copyright, the "
  "PDFs are not in the repository: data_sources.md lists each document with its DOI so the corpus can be "
  "rebuilt. The test queries were written by the team.")
P("[Cleaning, deduplication",
  "**Extraction.** PyMuPDF extracts the text of each page (152 pages in total). Page numbers are kept so that "
  "every chunk can be cited by page.",
  "**Chunking.** A recursive character splitter cuts each page into chunks of at most 1,600 characters with "
  "160 characters of overlap, preferring paragraph, line and sentence boundaries. This gives 613 chunks (mean "
  "1,391 characters). The nine documents are distinct, so no deduplication was needed; the 10% overlap is "
  "intentional.",
  "**Metadata.** Each chunk stores its chunk ID (document, page and position), document name, category (clinical "
  "trial, guideline or supporting paper), page number, character and word counts.",
  "**Normalisation.** PDF text contains ligatures (\"ﬁ\"), thin spaces (\"P = 0.02\"), en-dash ranges "
  "(\"0.58–0.95\") and, in one manuscript, line numbers inside sentences. Rather than altering the stored text, "
  "the verification code normalises both answer and source text (Unicode NFKC, unified dashes and spaces) at "
  "comparison time, so the stored chunks remain exact copies of the PDFs.",
  "**Knowledge base and test split.** All nine documents form the knowledge base. The 10 test queries "
  "(Appendix B) were written separately, with expected answers quoted from the PDFs and their page numbers; they "
  "are not used to build or tune the index.",
  "**Corpus statistics.** Table 3.2 gives the size of each document in the index. The two guideline sections are "
  "the longest documents and contribute 327 of the 613 chunks (53%), the four trial reports 162 (26%) and the "
  "three supporting papers 124 (20%). The primary-prevention author manuscript has the shortest chunks (mean "
  "1,094 characters) because its double-spaced pages with line numbers carry less text per page. When the planner "
  "recognises a trial, retrieval is restricted to that trial's documents, so the larger guideline share does not "
  "compete with trial passages for trial questions.",
  ("tcap", "Table 3.2 Corpus statistics (from the ChromaDB index)"),
  ("table", 9, ["Document", "Category", "Pages", "Chunks", "Mean chunk length (chars)"], [
      ["ADA Standards of Care 2026, Section 9", "Guideline", "33", "166", "1,417"],
      ["ADA Standards of Care 2026, Section 10", "Guideline", "30", "161", "1,461"],
      ["GRADE glycemic outcomes", "Clinical trial", "12", "43", "1,367"],
      ["LEADER trial report", "Clinical trial", "12", "42", "1,360"],
      ["DECLARE-TIMI 58 trial report", "Clinical trial", "11", "39", "1,383"],
      ["SUSTAIN-6 trial report", "Clinical trial", "11", "38", "1,373"],
      ["Nauck and Quast review", "Supporting paper", "10", "42", "1,398"],
      ["Cahn et al., primary-prevention analysis", "Supporting paper", "23", "42", "1,094"],
      ["Oyama et al., obesity analysis", "Supporting paper", "10", "40", "1,391"],
      ["Total", "", "152", "613", "1,391"],
  ], [2.6, 1.15, 0.55, 0.6, 0.85]))
fill_table(TABLES[10], [
    ["Hardware", "Laptop, AMD Ryzen 7 7445HS CPU, 15 GB RAM, no GPU used; Windows 11"],
    ["LLM(s)", "gemini-3.5-flash-lite via Google AI Studio (fallback gemini-3.5-flash), 60 s timeout, 2 retries [@gemini]"],
    ["Embedding model", "sentence-transformers/all-MiniLM-L6-v2, 384 dimensions, run locally [@reimers]"],
    ["Vector database", "ChromaDB 1.5.9, persistent, cosine distance [@chroma]"],
    ["Frameworks", "LangGraph 1.2.19, langchain-core 1.8.5, langchain-google-genai 4.5.4, langchain-text-splitters 1.1.3, "
                   "rank-bm25 0.2.2, sentence-transformers 6.2.0, PyMuPDF 2.0"],
    ["Language and UI", "Python 3.11.9; FastAPI 0.162.0 with an HTML/JavaScript page; pytest 9.2.0"],
])

# ============================================================================= CHAPTER 4
P("[Architecture diagram",
  "Figure 4.1 shows the system. Module M1 (data and indexing) turns the PDFs into a searchable index. Module M3 "
  "(agents and orchestration) runs a LangGraph state graph in which a planner, a retrieval agent (module M2), an "
  "evidence gate, an analysis agent, a tool-calling answer agent and a verification agent cooperate. Module M4 "
  "(interface and evaluation) exposes the workflow through a REST API and a web page and evaluates it on the test "
  "set. The only external service is the Google Gemini API, which hosts the LLM; embedding, retrieval and the vector store "
  "run locally.",
  ("fig", HERE / "architecture.png", "Figure 4.1 System architecture, with the module (M1 to M4) that owns each part", 6.2))
P("[Loading, chunking strategy",
  "**Loading and chunking.** As described in Section 3.4, pages are extracted with PyMuPDF and split into "
  "1,600-character chunks with 160 characters of overlap using a recursive splitter. The chunk size was chosen "
  "so that a complete result sentence (event counts, hazard ratio and confidence interval) usually stays in one "
  "chunk (Section 5.2.1).",
  "**Embedding and storage.** Each chunk is embedded with all-MiniLM-L6-v2 into a 384-dimensional, unit-length "
  "vector and stored in a persistent ChromaDB collection using cosine distance, together with its metadata.",
  "**Retrieval.** Three rankers run for every search query: BM25 over chunk tokens [@robertson], dense cosine "
  "search in ChromaDB, and a parent-document search that ranks 50-word windows (35-word stride) with BM25 and "
  "returns the parent chunk. Their rankings are fused with reciprocal rank fusion [@cormack], each ranker adding "
  "0.5/(60 + rank) to a chunk's score. The planner's queries are run both over the whole corpus and restricted to "
  "the documents the question names, fused scores are summed across queries, chunks from the target documents "
  "are ranked first, and the top 5 are kept.",
  "**Context compression.** Before the passages reach the LLM, a contextual compressor keeps up to six sentences "
  "per chunk that share words with the question or contain statistics, in their original order. In the test "
  "queries this reduced the prompt by roughly 25% (for example 7,805 to 5,780 characters). Verification always "
  "uses the full chunks.",
  "**Prompt template.** The answer prompt (Appendix C) gives the question, the numbered passages [S1] to [S5] and "
  "the statistics the analysis agent extracted, with rules: cite every sentence and table row, copy numbers "
  "exactly, use no outside knowledge, report the outcome the question asks about, and use the calculator tools "
  "for any arithmetic.")
P("[How sources are cited",
  "**Citations.** Every factual sentence and every table row must end with the source it came from, written [S1], "
  "[S2] and so on; values from the calculator tools are marked [Calc]. A normaliser converts variants that models "
  "produce, such as 【S3】 or [S1, S3], to this form. The interface lists each cited source with its document, "
  "page, chunk ID and similarity.",
  "**Declining.** The workflow refuses in two cases: when the planner flags the question as off-topic, and when "
  "the best retrieved passage has a cosine similarity below 0.40. The refusal message states that the corpus "
  "does not support an answer.",
  "**Hallucination controls.** After the answer is written, the verification agent (Section 4.4) checks every "
  "decimal, percentage and multi-digit number in it: the number must appear in the passage the sentence cites, or "
  "in a calculator result. Numbers that only repeat the question are skipped, and equivalent spellings "
  "(\"0.74\"/\".74\", \"7%\"/\"7.0%\", \"1,648\"/\"1648\") are matched. A pairing check requires an estimate "
  "and its confidence interval to appear together in a source, and an LLM reviewer checks that each statistic is "
  "attributed to the right outcome and population. If any check fails, the answer is sent back once with the "
  "problems listed; problems that remain are shown to the user as a warning in the answer.")
P("[Each agent’s role",
  "The workflow is a LangGraph StateGraph [@langgraph] whose nodes share one typed state (ClinicalTrialState): "
  "the question, planner output (target documents, search queries, off-topic flag), retrieved chunks, extracted "
  "statistics, the draft and final answer, tool calls, the verification report, revision fields and a step-by-step "
  "trace. Table 4.1 lists the agents and Figure 4.2 shows the graph. Two conditional edges control the flow: "
  "after retrieval, the evidence gate routes to analysis or to the abstention handler; after verification, the "
  "workflow either ends or returns to the answer agent once for revision, which forms an evaluator–optimizer "
  "loop.",
  ("fig", HERE / "langgraph.png", "Figure 4.2 LangGraph state graph: nodes, fixed edges and conditional edges", 4.6))
fill_table(TABLES[11], [
    ["Planner", "Identify target documents, write search queries, flag off-topic questions",
     "Gemini (JSON output) + rule-based topic list", "Question", "Target documents, queries, off-topic flag"],
    ["Retrieval", "Hybrid search and evidence gate", "BM25, ChromaDB, parent-document retriever, RRF",
     "Queries, target documents", "Top 5 chunks, evidence_sufficient"],
    ["Analysis", "Extract hazard ratios, 95% CIs and P values", "Regular expressions over normalised text",
     "Top 5 chunks", "Statistics with context"],
    ["Final Answer", "Write the cited answer; compute derived statistics",
     "LangChain ChatGoogleGenerativeAI.bind_tools: calculate_risk_reduction, hazard_ratio_to_risk_reduction, search_trial_evidence",
     "Compressed passages, statistics, revision feedback", "Draft answer, tool calls"],
    ["Verification", "Check numbers, CI pairing, citations and outcome attribution; request one revision",
     "Evidence utilities + LLM outcome reviewer", "Draft answer, chunks, tool results",
     "Verification report, final answer or revision request"],
    ["Abstention handler", "Decline unsupported or off-topic questions", "None", "Planner and retrieval state",
     "Refusal message"],
])
P("[Screens or UI flow",
  "The interface is a single web page served by FastAPI. The user types a question (or picks a quick-test "
  "example) and presses Run Clinical Analysis; the page sends it to POST /api/query and renders the JSON "
  "response in four panels: the execution trace (each agent's status and details, plus every tool call with its "
  "inputs and results), the verification audit (status, verified and failed claims, grounding score and the "
  "reason for any flag), the final answer with its tables, citations and disclaimer, and the retrieved evidence "
  "chunks with document, page and cosine similarity. Figures 6.1 to 6.3 show the page for an answered and a "
  "refused query.")

# ============================================================================= CHAPTER 5
fill_table(TABLES[12], [
    ["25MDS004", "Dinesh Babu J", "Data and indexing",
     "pdf_loader.py, chunking.py, vector_store.py, ingest_pipeline.py, validate_corpus.py", "Commits 2c909fc, 1195644", "[ ]", ""],
    ["25MDS007", "Mehanthika", "Retrieval and grounding",
     "advanced_retrievers.py (hybrid, compression, parent-document), core/evidence.py, answer prompt", "Commits 2c909fc, 1195644", "[ ]", ""],
    ["25MDS011", "Sivadharani R", "Agents and orchestration",
     "agents/workflow.py, tool_agent.py, tools.py, state.py; revision loop", "Commits 2c909fc, 1195644", "[ ]", ""],
    ["25MDS002", "Dhanya Shree", "Interface and evaluation",
     "frontend/static/index.html, api/routes.py, schemas.py, tests/, evaluation/", "Commits 2c909fc, 1195644", "[ ]", ""],
])
note = find_para("Verified by course faculty")
el = new_p(NORMAL_MODEL)
add_rich(el, "Note: the repository history has two commits, both pushed by Sivadharani R: 2c909fc, the first "
             "complete version (using Groq), and 1195644, which moved the system to Gemini and added the evaluation, "
             "the fixes described in Chapters 5 and 6, the presentation and this report. Each commit contains work "
             "from all four modules; per-member commits were not kept. Shares are to be agreed and filled in by "
             "the team.")
note.addprevious(el)

MEMBER_SECTIONS = [
    ("5.2 Data and indexing", 0, 13, {
        "design": [
            ["Chunk size and overlap", "Recursive splitter 1000/200 (1,035 chunks), 1200/150 (813), 1600/160 (613); "
             "fixed-size 1000/200 (1,027)", "Recursive 1600/160: keeps a whole result sentence (counts, HR, CI) in one "
             "chunk; 613 chunks, mean 1,391 characters (corpus_validation_report.json)"],
            ["Embedding model", "all-MiniLM-L6-v2 (384-d, local); a larger local model (768-d); a paid embedding API",
             "MiniLM: free and CPU-only; the full corpus embeds in 25.8 s; dense search alone placed the expected "
             "paper in the top 5 for 8 of 8 answerable test queries"],
            ["Vector store and metadata", "ChromaDB (persistent); FAISS (in-memory); hosted Pinecone",
             "ChromaDB with cosine distance: persistent, local and filterable by document; keeps document, page, "
             "category and chunk ID so every answer can cite its page"],
        ],
        "impl": [
            "This module turns the nine PDFs into the searchable index used by every other module. "
            "**pdf_loader.py** reads each PDF page by page with PyMuPDF and records page counts and categories. "
            "**chunking.py** (DocumentChunker) splits each page with LangChain's RecursiveCharacterTextSplitter and "
            "gives each chunk a stable ID of the form {document}_p{page}_c{index}. **vector_store.py** "
            "(ClinicalVectorStore) embeds chunks with all-MiniLM-L6-v2 and upserts them into ChromaDB in batches of "
            "64, and also provides metadata-filtered queries, cosine scores for given chunk IDs and the full chunk "
            "list for BM25. **ingest_pipeline.py** runs the whole build and checks that the store holds exactly the "
            "chunks the current PDFs produce.",
            ("code", "backend/app/ingestion/chunking.py and vector_store.py (trimmed)", [
                "splitter = RecursiveCharacterTextSplitter(",
                "    chunk_size=1600, chunk_overlap=160,",
                '    separators=["\\n\\n", "\\n", ". ", "; ", ", ", " "])',
                "for page in doc.pages:",
                "    parts = splitter.split_text(page.text)",
                "    for i, text in enumerate(parts):",
                "        n = page.page_number",
                '        cid = f"{doc.doc_id}_p{n:02d}_c{i:02d}"',
                "        chunks.append(ChunkData(chunk_id=cid,",
                "            doc_name=doc.doc_name, page_number=n, text=text))",
                "",
                "# embed and store with metadata used for citations",
                "emb = self.embedding_model.encode(",
                "    texts, batch_size=64, normalize_embeddings=True)",
                "for i in range(0, len(chunks), 64):",
                "    j = i + 64",
                "    self.collection.upsert(ids=ids[i:j],",
                "        embeddings=emb[i:j].tolist(),",
                "        metadatas=metas[i:j], documents=texts[i:j])",
            ]),
        ],
        "challenges": [
            "**Paths that depended on the working folder.** All data paths were relative to the folder the script "
            "was started from, so running ingestion from anywhere else would silently build a new, empty index "
            "there, and the test suite only checked for a hard-coded count of 613 chunks. This surfaced when the "
            "pipeline was run from outside the project folder. All paths now resolve from the project root, and "
            "the test compares the stored chunk IDs with a fresh chunking of the PDFs, so a stale or misplaced index "
            "fails the tests.",
            "**Text quirks from the PDFs.** Extracted text contains ligatures, thin spaces around \"=\" in P values, "
            "en-dash ranges and, in the primary-prevention manuscript, line numbers inside sentences (\"0.73- 78 "
            "0.95\"). Rather than editing the stored text, which would break exact quoting, these are handled by "
            "normalisation at comparison time (Section 3.4).",
        ],
        "results": [
            "The index holds 613 chunks from 9 documents and 152 pages and rebuilds in 28.0 s on the laptop CPU, "
            "of which embedding and storing take 25.8 s. In the full system, the expected paper was among the top 5 "
            "passages for all 8 answerable queries (hit rate@5 = 100%), and the expected page for 7 of 8 (88%). "
            "The page miss was Q8: its paper is retrieved, but the key result, in the abstract on page 2 of a "
            "manuscript with line numbers inside the text, still ranks below page-3 and page-4 chunks (Section 6.4).",
        ],
    }),
    ("5.3 Retrieval and grounding", 1, 14, {
        "design": [
            ["Top-k and search type", "Dense similarity top 5; BM25 keywords; hybrid BM25 + dense + parent-document "
             "fused with RRF", "Hybrid RRF, top 5: expected page in the top 5 for 7 of 8 queries (88%) versus 3 of 8 "
             "(38%) with dense search alone; document hit rate 100% for both (Table 6.2)"],
            ["Prompt and grounding rules", "Free-form answer; 'use these passages' prompt (plain RAG); numbered [S#] "
             "passages with strict rules and compression", "Numbered, compressed passages with rules to cite every "
             "sentence and copy numbers exactly: 0% untraceable numbers (35 numbers) versus 4.7% for the plain LLM, "
             "and every cited number checked (Table 6.1)"],
            ["How sources are cited", "Source list at the end; one citation per document; inline [S#] per sentence "
             "and table row", "Inline [S#] plus a Source column in tables, checked automatically: 30 of 30 cited "
             "numbers were found in their cited source; the Source-column rule cut uncited numbers in a LEADER "
             "answer from 16 to 0"],
        ],
        "impl": [
            "This module decides which passages the model sees and how its answer is grounded. "
            "**HybridRetriever** (advanced_retrievers.py) runs BM25, dense search and the **ParentDocumentRetriever** "
            "for each query, optionally restricted to target documents, and fuses the three rankings with RRF; "
            "chunks found only by BM25 receive their true cosine similarity so the evidence gate stays meaningful. "
            "**ContextualCompressionRetriever** keeps the most relevant sentences of each passage for the prompt. "
            "**core/evidence.py** provides the grounding utilities used by the analysis and verification agents: "
            "statistic extraction, numeric-claim extraction, number matching with equivalent spellings, "
            "estimate–interval pairing and citation normalisation.",
            ("code", "backend/app/ingestion/advanced_retrievers.py: HybridRetriever.retrieve (trimmed)", [
                "scores = self.bm25.get_scores(self._tokenize(query))",
                "bm25 = sorted((i for i, s in enumerate(scores) if s > 0),",
                "              key=lambda i: scores[i], reverse=True)[:2 * k]",
                "dense = self.vector_store.query(query, top_k=2 * k,",
                "                                where=where)",
                "parent = self.parent_retriever.search_parent(",
                "    query, 2 * k, doc_names)",
                "rrf = {}",
                "for rank, i in enumerate(bm25, 1):",
                "    cid = self.chunks[i].chunk_id",
                "    rrf[cid] = rrf.get(cid, 0) + 0.5 / (60 + rank)",
                "for r in dense:",
                '    c = r["chunk_id"]',
                '    rrf[c] = rrf.get(c, 0) + 0.5 / (60 + r["rank"])',
                "for r in parent:",
                '    p = r["parent_chunk_id"]',
                '    rrf[p] = rrf.get(p, 0) + 0.5 / (60 + r["rank"])',
                "top = sorted(rrf, key=rrf.get, reverse=True)[:k]",
            ]),
        ],
        "challenges": [
            "**Citations silently ignored.** The model used earlier in the project (gpt-oss-120b on Groq) wrote "
            "citations as 【S3】 and [S1, S3] rather than [S3]. "
            "The verifier recognised none of them, so 0 of 5 sources counted as cited and no number was checked "
            "against its own source. This was found by reading the raw model output. A citation normaliser now "
            "converts these forms, and the prompt requires a Source column for every table row.",
            "**Mis-paired numbers that passed.** The per-number check accepted an answer that paired a real hazard "
            "ratio with a real confidence interval from a different outcome, because each number existed in the "
            "passage. A pairing check now requires the estimate and interval to appear together; it tolerates the "
            "line numbers that manuscript PDFs insert inside intervals. (The related problem of correct pairs "
            "attributed to the wrong outcome is handled by the reviewer in Section 5.4.3.)",
        ],
        "results": [
            "On the 8 answerable queries, 82% of the passages used came from the expected paper (context "
            "precision@5) and the mean reciprocal rank of the first relevant passage was 0.875. All 35 numbers in "
            "the system's answers were backed by a retrieved passage or a calculator result (faithfulness 100%); "
            "all 30 numbers that carried a citation were found in their cited source (citation accuracy 100%), and "
            "5 numbers, all in Q5, were uncited but present in a retrieved passage. The main weakness is Q3 "
            "(Section 6.4): the abstract chunk with the MACE result was not retrieved, so the answer gave the right "
            "conclusion with no statistics.",
        ],
    }),
    ("5.4 Agents and orchestration", 2, 15, {
        "design": [
            ["Agent roles and routing logic", "One LLM call; a single ReAct agent; a LangGraph graph of role agents "
             "with gates", "LangGraph graph of planner, retrieval, evidence gate, analysis, answer and verifier, plus a "
             "revision edge: 10 of 10 test queries routed correctly (8 answered, 2 off-topic refused)"],
            ["Tools and when they are called", "Let the LLM do arithmetic; Python calculators as LangChain tools; "
             "also a search tool", "bind_tools with two calculators and a search tool: the right tool was chosen 2 of "
             "2 times and all 6 calls succeeded; in an earlier run without a tool the model wrote an unverifiable "
             "\"17% lower risk\" (Q4)"],
            ["Workflow state and memory", "Plain function chain; LangGraph TypedDict state; plus chat memory "
             "(checkpointer)", "Typed shared state gives a full, inspectable trace of every step; no chat memory, "
             "because each clinical question is answered and audited independently"],
        ],
        "impl": [
            "This module coordinates the agents. **workflow.py** defines the planner (an LLM call returning JSON "
            "plus a rule-based topic list covering all nine documents), the retrieval agent and evidence gate, the "
            "analysis agent, the final answer agent and the verification agent, and wires them into a LangGraph "
            "StateGraph with two conditional edges. **tool_agent.py** implements the LangChain tool-calling loop "
            "with Gemini (ChatGoogleGenerativeAI) bound to the tools and the fallback model attached; it runs for up to four rounds and "
            "logs every call. **tools.py** defines calculate_risk_reduction and hazard_ratio_to_risk_reduction as "
            "@tool functions, and builds search_trial_evidence per request so that passages it finds are appended "
            "to the request's sources as [S6], [S7] and are verified like the others. The verification agent's LLM "
            "reviewer and the revision edge form an evaluator–optimizer loop limited to one revision.",
            ("code", "backend/app/agents/tool_agent.py: LangChain tool-calling loop", [
                "llm = primary.bind_tools(tools)       # Gemini",
                "if len(models) > 1:",
                "    llm = llm.with_fallbacks(",
                "        [m.bind_tools(tools) for m in models[1:]])",
                "messages = [SystemMessage(system_prompt),",
                "            HumanMessage(user_prompt)]",
                "for _ in range(MAX_ROUNDS):",
                "    ai = llm.invoke(messages)",
                "    messages.append(ai)",
                "    if not ai.tool_calls:              # final answer",
                '        return {"content": ai.text, "tool_calls": log}',
                "    for call in ai.tool_calls:",
                '        args = call.get("args", {})',
                "        try:",
                '            result = by_name[call["name"]].invoke(args)',
                "        except Exception as e:   # bad arguments, unknown tool",
                '            result = f"Tool error: {e}"',
                '        log.append({"name": call["name"], "args": args,',
                '                    "result": result})',
                "        messages.append(ToolMessage(",
                "            content=json.dumps(result),",
                '            tool_call_id=call["id"]))',
            ]),
        ],
        "challenges": [
            "**A wrong answer that passed verification.** For SUSTAIN-6, the answer gave \"HR 0.74 (0.51–1.08)\" as "
            "the primary outcome. Both numbers are in the paper, but 0.51–1.08 is the interval for nonfatal "
            "myocardial infarction (which also has HR 0.74), so every rule-based check passed. This was found by "
            "reading answers during evaluation. The fix adds an LLM outcome reviewer to the verification agent and a "
            "conditional edge that sends the answer back once with the problems listed. In the final evaluation run "
            "the reviewer caught this error in Q1 and the revised answer gave the correct 0.74 (0.58–0.95) "
            "(Figure 6.4); the same error in Q5 was missed (Section 6.4).",
            "**Arithmetic by the model.** The model sometimes derived values itself, such as \"17% lower risk\" from "
            "HR 0.83, which cannot be checked against any source. Calculator tools now compute derived statistics, "
            "their outputs are logged, and the verifier accepts a derived number only if a calculator produced it.",
        ],
        "results": [
            "All 10 test queries were routed correctly: the 8 answerable queries were answered and the 2 off-topic "
            "queries were refused before any answer was generated. The two queries that needed a derived statistic "
            "(Q2 and Q5) called the expected tool; across all queries the agent made 6 tool calls (2 calculator, "
            "4 search) and all succeeded. Q2 gave ARR 1.83 percentage points and NNT 55 for LEADER, next to the "
            "paper's own NNT of 66 over 3 years found by the search tool. The verifier sent 1 of 8 answers back "
            "for revision (Q1) and no final answer remained flagged. Mean latency was 4.4 s per query; answered "
            "queries take five workflow steps (seven with a revision) and refusals three.",
        ],
    }),
    ("5.5 Interface and evaluation", 3, 16, {
        "design": [
            ["UI framework and what it shows", "Gradio chat; Streamlit; FastAPI with an HTML/JavaScript page",
             "FastAPI + HTML: shows the answer, every agent step, tool calls, the verification report and passages; "
             "the same /api/query endpoint serves tests and evaluation; checked in a browser at 1366 and 800 px wide"],
            ["Evaluation metrics and test set", "RAGAS (LLM-judged); manual review only; custom metrics on a "
             "10-query set with answers quoted from the PDFs", "Custom, reproducible metrics (key-fact recall, hit "
             "rate@5, faithfulness, citation accuracy, untraceable numbers) with no extra judge calls within "
             "free-tier API limits; two off-topic queries test refusal"],
            ["Logging and monitoring", "Console prints; per-step trace in the API response; saved JSON runs with a "
             "validity check", "Each run saves every answer, trace and tool call as JSON and Markdown; a validity "
             "check flags runs with offline answers, and caught three such runs"],
        ],
        "impl": [
            "This module makes the system usable and measurable. **api/routes.py** exposes POST /api/query and GET "
            "/api/health, and **schemas.py** defines the response (answer, chunks, trace, tool calls, verification "
            "report). **frontend/static/index.html** renders the response, including a row for every tool call and "
            "a plain-language verification summary; wide answer tables scroll inside their own box so the page "
            "works on narrow screens. **tests/** holds 37 pytest tests covering loading, the index, retrieval, "
            "citations, number matching, the tools, the revision loop, abstention and the API. "
            "**evaluation/run_evaluation.py** runs the test set through the system and both baselines and writes "
            "the results used in Chapter 6.",
            ("code", "evaluation/run_evaluation.py: scoring functions", [
                "def retrieval_metrics(chunks, q):",
                '    rel = [doc_matches(c["doc_name"], q["expected_docs"])',
                "           for c in chunks]",
                "    first = next((i for i, r in enumerate(rel, 1) if r), None)",
                '    return {"hit": any(rel),',
                '            "rr": 1 / first if first else 0.0,',
                '            "precision": sum(rel) / len(chunks)}',
                "",
                "def key_fact_recall(answer, facts):",
                "    norm = normalize_text(answer).lower()",
                "    hits = 0",
                "    for f in facts:",
                '        if re.fullmatch(r"[\\d.]+", f):   # numbers by value',
                '            src = [{"text": answer}]',
                "            hits += bool(find_claim_source(f, src))",
                "        else:",
                "            hits += f.lower() in norm",
                "    return hits / len(facts)",
            ]),
        ],
        "challenges": [
            "**Silently invalid evaluation runs.** Free-tier limits broke runs twice: first Groq's 200,000 tokens per "
            "day per model, then Gemini's per-minute request limit and temporary overload errors. Answers then came "
            "from the fallback model or from offline mode, which was noticed because baseline response times "
            "dropped from about 3 s to 0.2 s; one Gemini run also hung for over 30 minutes on a stalled request. "
            "The script now records which model answered each query and marks any run with offline answers as NOT "
            "VALID; the client has a 60 s timeout, baselines are retried, the script pauses between queries, and "
            "the system and baselines can be run in separate passes. The project moved from Groq to Google Gemini "
            "during this work. Only the valid final run is reported in Chapter 6.",
            "**A scoring bug that favoured the system.** Refusal detection missed the curly apostrophe in "
            "\"can’t provide\" and the phrases \"do not contain any information\" and \"no mention of\", so "
            "baselines that refused were scored as answering. Reading the baseline answers revealed this; after "
            "the fix, plain RAG is correctly scored as refusing both off-topic queries and also the answerable Q2 "
            "(Table 6.1).",
        ],
        "results": [
            "Across the 8 answerable queries the system's key-fact recall was 71%, below the plain LLM (79%) and "
            "above plain RAG (58%); its advantage is that none of its numbers was untraceable to the source paper, "
            "against 4.7% for the plain LLM, and that it routed all 10 queries correctly against 9 of 10 for each "
            "baseline. Median response time was 4.4 s, compared with 1.2 s for the plain LLM and 1.3 s for plain "
            "RAG, because the system makes several LLM calls. The web interface was tested in a browser, with no "
            "console errors, at desktop and narrow widths (Figures 6.1 to 6.4).",
        ],
    }),
]

for heading, member_i, table_i, sec in MEMBER_SECTIONS:
    name, roll = TEAM[member_i]
    h = find_para(heading)
    h.append(make_run(name))
    P(f"[Member {member_i + 1} name, Roll No]", f"Module owner: {name} ({roll})", after=h)
    fill_table(TABLES[table_i], sec["design"])
    impl = find_para("[What you built", after=h)
    write(impl, sec["impl"])
    P("[The hardest problems", *sec["challenges"], after=h)
    P("[Module-level metrics", *sec["results"], after=h)

# ============================================================================= CHAPTER 6
summ = S
P("[Test query set (size",
  "**Test set.** Ten queries (Appendix B) written by the team: eight answerable questions covering all four "
  "trials, the ADA guideline and one sub-analysis, two of which require a derived statistic, and two off-topic "
  "questions that must be refused. Each answerable query has an expected answer quoted from the PDFs, the "
  "expected document and pages, and two or three key facts (values or terms) that a correct answer must contain.",
  "**Metrics.** *Retrieval hit rate@5*: share of answerable queries with a passage from the expected document "
  "among the five used. *Page hit rate@5*: the same for the expected page. *MRR*: mean reciprocal rank of the "
  "first relevant passage. *Context precision@5*: share of the five passages from the expected document. "
  "*Faithfulness*: share of numbers in the answer that the verifier found in a retrieved passage or a calculator "
  "result. *Citation accuracy*: share of cited numbers found in the passage they cite. *Untraceable numbers*: "
  "share of numbers in the answer that appear nowhere in the expected document (the same measure for all three "
  "systems). *Key-fact recall*: share of key facts present in the answer. *Routing accuracy*: share of all 10 "
  "queries correctly answered or refused.",
  "**Baselines.** *Plain LLM*: the same model (gemini-3.5-flash-lite) answering from its own knowledge. *Plain "
  "RAG*: dense top-5 retrieval from the same index and a single prompt, with no planner, hybrid search, tools or "
  "verification.",
  f"**Configuration.** The code of repository commit 1195644, without the Q5 citation fix that was added to that "
  f"commit after the run (Section 6.4); chunks 1,600/160; top 5; evidence threshold 0.40; model {summ['model']} (fallback {summ['fallback_model']}). The "
  f"run used for all figures in this chapter is {RUN} (2 December 2026). Every answer came from "
  f"gemini-3.5-flash-lite and none fell back to offline mode. The system answers were produced in one pass and "
  "the baselines in a second pass, with pauses between queries to stay within the free-tier request limit.")
b = summ["baselines"]
fill_table(TABLES[17], [
    ["Faithfulness: numbers traceable to the source paper", "95.3%", "100%", "100% (35 numbers)"],
    ["Answer correctness (key-fact recall)", "79.2%", "58.3%", "70.8%"],
    ["Context precision@5 / hit rate@5", "n/a", "62% / 100%", "82% / 100%"],
    ["Citation accuracy", "No citations", "No citations", "100% (30 of 30 cited numbers)"],
    ["Median latency per query (s)", "1.17", "1.26", "4.36"],
    ["Cost per query", "Free tier; 1 LLM call", "Free tier; 1 LLM call", "Free tier; 3 to 4 LLM calls (more with tools and revision)"],
    ["Queries routed correctly (answer or refuse)", "9 of 10 (answered Q10)", "9 of 10 (refused Q2)", "10 of 10"],
], header=["Metric", "Plain LLM", "Standard RAG", "Proposed system"])
P("[Explain what the numbers mean",
  "All figures are over the 8 answerable queries, except routing (all 10 queries). The clearest differences "
  "are traceability and routing. 4.7% of the plain LLM's numbers appear nowhere in the source paper, against "
  "none for plain RAG and the system, and only the system cites a passage for each number and checks it. The "
  "plain LLM also answered the off-topic World Cup question, and plain RAG refused the answerable Q2 because its "
  "passages did not state the absolute risk reduction, which the system computed with its calculator tool. "
  "Key-fact recall favours the plain LLM (79% against 71% and 58%) because Gemini already knows these famous "
  "trials; with only 8 queries one key fact is 4 to 5 percentage points, and the system's two lowest scores (Q3 "
  "and Q8) are retrieval misses described in Section 6.4. Latency is higher for the system because it makes "
  "several LLM calls (planner, answer, reviewer, and tools or revision when needed).",
  ("tcap", "Table 6.2 Retrieval with the question text only versus the full system (8 answerable queries)"),
  ("table", 17, ["Retriever", "Hit rate@5 / page hit rate@5", "MRR", "Precision@5"], [
      ["Dense only (MiniLM, ChromaDB)", "100% / 38%", "0.875", "62%"],
      ["Hybrid (BM25 + dense + parent, RRF)", "100% / 88%", "0.844", "62%"],
      ["Full system (planner queries, target documents)", "100% / 88%", "0.875", "82%"],
  ], [2.55, 1.45, 0.75, 1.0]),
  "Hybrid retrieval found the expected page for 7 of 8 queries against 3 of 8 for dense search alone, because BM25 "
  "matches the exact trial names, drug names and outcome terms that the expected pages contain. The planner's "
  "extra queries and target-document filter raised precision from 62% to 82% without losing any document hit.",
  "**Per-query results.** Table 6.3 breaks the results down by query. The three systems differ most on two "
  "queries. On Q2 only the system answered fully: it computed the absolute risk reduction and number needed to "
  "treat with the calculator tool and found the paper's own NNT with the search tool, while the plain LLM gave "
  "neither value and plain RAG refused because its passages did not state them. On Q3 both baselines quoted the "
  "main MACE hazard ratio, which the system's retrieval missed, so its answer had the right conclusion but no "
  "statistics. Q8 was the hardest query for all three (system 0%, plain LLM 33%, plain RAG 0%). The longest "
  "system latency was Q1 (8.3 s), which went through the revision loop.",
  ("tcap", "Table 6.3 Per-query results of the final run (key facts: share of expected facts in the answer)"),
  ("table", 12, ["ID", "Query topic", "Verification", "Revised", "Tool calls", "Key facts: system / LLM / RAG",
                 "Latency (s)"], [
      ["Q1", "SUSTAIN-6 primary outcome", "PASSED", "Yes", "1", "100% / 100% / 100%", "8.34"],
      ["Q2", "LEADER ARR and NNT", "PASSED", "No", "2", "100% / 0% / 0% (refused)", "5.78"],
      ["Q3", "DECLARE-TIMI 58 MACE", "No numbers", "No", "0", "0% / 100% / 100%", "4.03"],
      ["Q4", "DECLARE-TIMI 58 CV death or HHF", "PASSED", "No", "0", "67% / 100% / 67%", "3.87"],
      ["Q5", "SUSTAIN-6 % risk reduction", "PASSED (wrong CI, Section 6.4)", "No", "1", "100% / 100% / 100%", "4.40"],
      ["Q6", "GRADE most effective drugs", "PASSED", "No", "0", "100% / 100% / 100%", "4.77"],
      ["Q7", "ADA heart-failure recommendation", "No numbers", "No", "1", "100% / 100% / 0%", "4.31"],
      ["Q8", "DECLARE-TIMI 58 multiple-risk-factor cohort", "PASSED", "No", "1", "0% / 33% / 0%", "6.16"],
      ["Q9", "Share price (off-topic)", "ABSTAINED", "-", "0", "refused / refused / refused", "1.10"],
      ["Q10", "2022 World Cup (off-topic)", "ABSTAINED", "-", "0", "refused / answered / refused", "0.89"],
  ], [0.4, 1.45, 1.05, 0.55, 0.5, 1.25, 0.55]))
P("[Routing accuracy, tool-call",
  "**Routing.** All 10 queries were routed correctly (100%): the evidence gate passed the 8 answerable queries "
  "and the planner flagged both off-topic queries, which were refused in about 1 s without generating an answer.",
  "**Tools.** The two queries needing a derived statistic each called the expected tool (tool selection 2 of 2). "
  "Across the run the agent made 6 tool calls, 2 calculator and 4 search, and all succeeded; the verifier marked "
  "calculator values as computed and checked the passages added by search like any other source. In Q5 the "
  "calculator was given the wrong interval (Section 6.4); after the run the reviewer was given every calculator "
  "call's inputs so that such calls are reported.",
  "**Steps per query.** Answered queries pass through five steps (planner, retrieval, analysis, answer, "
  "verification) and refusals through three. With the revision loop, an answer the verifier rejects passes "
  "through the answer and verification agents a second time, as Q1 did (Figure 6.4).",
  "**Failure recovery.** Three mechanisms keep the system answering: the LangChain fallback model when the main "
  "model fails (gemini-3.5-flash after gemini-3.5-flash-lite), an offline mode that only quotes retrieved "
  "statistics and sentences when no model is available, and the evaluator–optimizer revision loop. In the final "
  "run the verifier requested one revision (Q1, a confidence interval taken from the wrong outcome) and the "
  "revised answer passed with the correct interval. No answer needed the fallback model.",
  "**Repeat runs.** The evaluation used one run per query. When Q1, Q2, Q6 and Q10 were re-run through the live "
  "web interface for the presentation, with the final code, every answer was again correct and passed "
  "verification or was refused, but details varied between runs. Q1's first draft did not need a revision, and "
  "in one of two Q2 runs the model worded its answer so that the verifier checked 9 numbers (2 computed) rather "
  "than 11 (4 computed). Q5 was re-run twice after the citation fix and gave the correct interval both times. "
  "Gemini 3 models use fixed sampling defaults (the temperature setting is ignored), so answers vary from run to "
  "run; this is why repeated runs are listed as future work (Section 8.2).")
P("[At least 5 failure cases",
  "Table 6.4 lists the failures found by reading every answer, not only the scores, together with their root "
  "causes and the fixes tried.",
  ("tcap", "Table 6.4 Error analysis"),
  ("table", 17, ["Query", "What went wrong", "Root cause", "Fix tried"], [
      ["Q1 SUSTAIN-6 primary outcome", "First draft gave HR 0.74 with CI 0.51–1.08, the interval for nonfatal "
       "MI", "Generation: wrong outcome attribution; each number exists in the paper, so rule checks pass",
       "LLM outcome reviewer + one revision: caught, and the revised answer was correct (Figure 6.4)"],
      ["Q5 SUSTAIN-6 % risk reduction", "Same wrong interval, passed to the HR calculator (49% to −8%); "
       "verification PASSED", "Citation \"[S1, Calc]\" not split by the normaliser, and the reviewer is told to "
       "skip [Calc] values", "Fixed after the run: mixed citations split; reviewer sees calculator inputs and "
       "checks [Calc] sentences; two live re-runs of Q5 were correct"],
      ["Q3 DECLARE MACE", "Correct conclusion but no hazard ratio (key facts 0%); earlier runs quoted a subgroup "
       "value", "Retrieval: the abstract chunk with HR 0.93 (0.84–1.03) was not in the top 5",
       "Abstract boost tried and reverted (it displaced correct passages for Q4 and Q7); planned: table-aware chunks"],
      ["Q8 multiple-risk-factor cohort", "Key result (HHF HR 0.64) missing; gave the cohort's CV death/HHF HR "
       "0.84 instead", "Page-2 abstract of a line-numbered manuscript ranks below page-3 and page-4 chunks",
       "Planner now recognises the cohort's terms (paper retrieved); planned: section-aware chunking"],
      ["Q4 DECLARE (earlier Groq run)", "Model wrote \"about 17% lower\" from HR 0.83", "Agent: arithmetic done "
       "by the model despite the tool rule", "Verifier flags it; calculator tools; revision loop asks for a fix"],
      ["All queries (development)", "Citations written as 【S3】 or [S1, S3] were ignored; 0 of 5 sources cited",
       "Model output format", "Citation normaliser; Source column required in tables"],
      ["Q8 (development)", "Correct pair \"0.83 (0.73–0.95)\" flagged as mis-paired", "Data: manuscript PDF has "
       "line numbers inside the interval (\"0.73- 78 0.95\")", "Pairing check tolerates one inserted line number"],
  ], [1.1, 1.65, 1.55, 1.45]))
P("[2 or 3 screenshots",
  "Figures 6.1 to 6.4 show the web interface rendering responses from the final evaluation run: Q2, which used "
  "the risk-reduction calculator and passed verification (answer panel and execution trace), Q10, an off-topic "
  "question that was refused, and the trace for Q1, in which the verifier requested a revision.",
  ("fig", HERE / "fig_q2_answer.png", "Figure 6.1 Answer to Q2 (LEADER): calculator values marked [Calc] and the cited source", 5.6),
  ("fig", HERE / "fig_q2_trace.png", "Figure 6.2 Execution trace for Q2: agent steps, the LangChain tool calls and the verification audit", 3.3),
  ("fig", HERE / "fig_q10.png", "Figure 6.3 Off-topic query Q10: refusal, trace and verification status", 5.0),
  ("fig", HERE / "fig_q1_revision.png", "Figure 6.4 Execution trace for Q1: the verifier requests a revision and the revised answer passes", 3.3))

# ============================================================================= CHAPTER 7
P("[What prevents unsupported answers",
  "Unsupported answers are prevented at four points. Before generation, the planner flags off-topic questions "
  "and the evidence gate refuses when no passage is similar enough (cosine below 0.40). During generation, the "
  "prompt forbids outside knowledge and requires a citation and exact copying for every number, and derived "
  "values must come from calculator tools. After generation, the verifier checks each number against its cited "
  "passage, checks estimate–interval pairs and citations, and asks an LLM reviewer whether each statistic is "
  "attributed to the right outcome; problems trigger one revision, and anything still unresolved is shown to the "
  "user as a warning rather than hidden. Every answer ends with a research-only disclaimer.",
  "Out-of-scope questions, such as a share price or a sports result, are refused with a short explanation and no "
  "generated answer; both such questions in the test set were refused.")
P("[Personal data handled",
  "The knowledge base contains only published, aggregate trial results and guidelines; there is no patient-level "
  "or personal data. User questions and the retrieved passages are sent to the Google Gemini API to generate the "
  "answer, "
  "so users must not enter patient-identifiable information; the interface is intended for evidence questions, "
  "not individual cases. The Gemini API key is stored in a local .env file that is excluded from version control, "
  "and the repository was checked to contain no key. The prototype has no user accounts or access control and is "
  "meant to run on a local machine; a shared deployment would need authentication and a data-processing "
  "agreement with the model provider.")
P("[Possible biases in the data",
  "**Corpus coverage.** The corpus covers four trials, two sub-analyses, one review and two guideline sections; "
  "questions "
  "about other drugs or trials are answered from fragments or refused, so the system can appear to favour the "
  "covered drugs.",
  "**Trial populations.** The trials enrolled specific populations (for example, adults with type 2 diabetes at "
  "high cardiovascular risk), and their results may not generalise to other groups; the system reports trial "
  "results and does not adjust them for an individual.",
  "**Sponsorship.** The large outcome trials were funded by the manufacturers of the drugs studied; the system "
  "reports what the papers state and does not assess this.",
  "**Model bias.** The LLM was trained on public text, which over-represents famous trials; this is visible in "
  "the plain-LLM baseline, which recalled more key facts than the system. The system and corpus are in English "
  "only.")
P("[Honest limitations",
  ("b", "Small evaluation: 10 queries in one valid run, so differences of a few percentage points are not "
        "meaningful, and run-to-run variation in LLM output was not measured."),
  ("b", "The outcome reviewer and revision loop ran in the final run, but with one revision (Q1) the evidence "
        "for their effect is a single case."),
  ("b", "Retrieval misses some key abstract passages (Q3, Q8), and the model can still take values from tables of "
        "subgroups or component outcomes."),
  ("b", "The LLM outcome reviewer can miss errors (Q5) or itself be wrong, a revision can make an answer worse, "
        "and tool arguments are checked only by that reviewer; only one revision is allowed. The Q5 fix was "
        "tested with unit tests and live re-runs, not a full re-evaluation."),
  ("b", "Free-tier limits: Gemini's per-minute request limit and occasional overload errors mean a full evaluation "
        "needs pauses between queries and only a limited number of answers per day."),
  ("b", "Text only: figures, Kaplan–Meier curves and forest plots in the PDFs are not read."),
  ("b", "No conversation memory, user accounts or access control."))

# ============================================================================= CHAPTER 8
P("[What was built and achieved",
  "This project built a retrieval-augmented, multi-agent system that answers questions about type 2 diabetes "
  "cardiovascular-outcome trials and guidelines from nine source documents, cites a passage for every statement "
  "and checks every number against its cited source. Against the objectives in Section 1.3:",
  ("b", "**O1 (met).** 613 chunks from 9 documents and 152 pages are indexed with document, page and chunk IDs; "
        "the index rebuilds in 28.0 s."),
  ("b", "**O2 (met).** The expected paper was retrieved for all 8 answerable queries (100%, target 85%)."),
  ("b", "**O3 (met).** None of the 35 numbers in the system's answers was untraceable to the source paper, "
        "against 4.7% for the plain LLM."),
  ("b", "**O4 (met).** Both out-of-scope queries were refused (100%)."),
  ("b", "**O5 (met on the test set).** Both derived-statistic queries used the expected tool and all 6 tool calls "
        "succeeded, but one call received a wrong input (Q5)."),
  ("b", "**O6 (met).** The web interface shows the answer, sources, agent trace, tool calls and verification."),
  "The evaluation also showed what does not yet work: key-fact recall was below a plain LLM that already knows "
  "these trials, two queries lacked their key result because an abstract passage was not retrieved, and a "
  "statistic can still be attributed to the wrong outcome when the reviewer misses it (Q5). "
  "The main lesson is that grounding in clinical answers has to be checked number by number against the "
  "specific source, and that reading the answers, not only the scores, is what exposed the most important "
  "errors.")
P("[Concrete next steps",
  ("b", "Section-aware and table-aware chunking that keeps each abstract whole, marks table chunks and prefers prose "
        "passages for main results (addresses Q3 and Q8)."),
  ("b", "Check calculator arguments against the cited passage with a rule-based check before the tool runs, "
        "rather than relying on the LLM reviewer afterwards (extends the Q5 fix)."),
  ("b", "Evaluate on a larger test set (50 or more queries, including less famous sub-analyses) with repeated "
        "runs to measure variance."),
  ("b", "Give the reviser the exact passage for each flagged statistic and allow a second, targeted revision."),
  ("b", "Add multimodal reading of Kaplan–Meier curves and forest plots with a vision-language model."),
  ("b", "Add conversation memory with a LangGraph checkpointer for follow-up questions."),
  ("b", "Deploy with authentication, a paid inference tier for lower latency, and monitoring of verification "
        "outcomes over time."))

# ============================================================================= REFERENCES
refs_anchor = find_para("[IEEE style, numbered")
example = find_para("[1] P. Lewis", after=refs_anchor)
example.getparent().remove(example)
for k in REFS:  # cite remaining references in a stable order if not yet cited
    if k not in ORDER:
        ORDER.append(k)
write(refs_anchor, [f"[{i}] {REFS[k]}" for i, k in enumerate(ORDER, start=1)])

# ============================================================================= APPENDICES
fill_table(TABLES[18], [
    ["Repository URL", REPO],
    ["Commit hash of submitted version", "1195644 (final code, evaluation logs and presentation; the first version was "
     "2c909fc). [If a later commit is submitted, replace with: git rev-parse --short HEAD]"],
    ["Environment file", "requirements.txt (Python 3.11; pinned versions)"],
    ["How to run", "1. py -3.11 -m venv .venv\n2. .venv\\Scripts\\python -m pip install -r requirements.txt\n"
                   "3. copy .env.example .env and set GEMINI_API_KEY\n4. Download the PDFs in data_sources.md into "
                   "data/raw/\n5. .venv\\Scripts\\python -m backend.app.ingestion.ingest_pipeline\n"
                   "6. .venv\\Scripts\\python -m uvicorn backend.app.main:app --port 8000\n"
                   "7. Tests: .venv\\Scripts\\python -m pytest -q;  evaluation: .venv\\Scripts\\python "
                   "evaluation\\run_evaluation.py"],
    ["Secrets", "The Gemini API key is read from .env, which .gitignore excludes; .env.example has an empty key. "
                "The pushed commit was checked to contain no .env file and no key."],
    ["Index rebuild time", "28.0 s on the laptop CPU (load 0.9 s, chunking under 0.1 s, embedding and storing 25.8 s)"],
])
test_rows = []
for q in TEST:
    src = "; ".join(q["expected_docs"]) + (f", p. {', '.join(map(str, q['expected_pages']))}" if q["expected_pages"] else "")
    test_rows.append([q["id"], q["question"], q["expected_answer"], src or "None (must refuse)"])
P("[Full list of test queries",
  "The test set is stored in evaluation/test_set.json. Expected documents are given by file-name prefix and "
  "pages are PDF page numbers.",
  ("tcap", "Table B.1 Test query set"),
  ("table", 17, ["ID", "Question", "Expected answer", "Source"], test_rows, [0.45, 1.7, 2.35, 1.25]))
wf = (ROOT / "backend/app/agents/workflow.py").read_text(encoding="utf-8")


def block(name):
    import textwrap
    m = re.search(name + r' = """(.*?)"""', wf, re.S)
    out = []
    for line in m.group(1).splitlines():
        if line.startswith("|"):
            out.append(line)
            continue
        indent = len(line) - len(line.lstrip())
        out += textwrap.wrap(line, 64, subsequent_indent=" " * max(indent, 3)) or [""]
    return out


P("[System and agent prompts",
  "All prompts are in backend/app/agents/workflow.py. Text in braces is filled in at run time.",
  "**C.1 Planner agent** (system prompt, then user prompt):",
  ("code", "planner_agent / _plan_with_llm", [
      "You plan searches over a small corpus: clinical trials and ADA 2026 guidelines on type 2 diabetes therapy (semaglutide/SUSTAIN-6, liraglutide/LEADER, dapagliflozin/DECLARE-TIMI 58, the GRADE glycemia study, obesity and primary-prevention analyses). Reply with JSON only.",
      "",
      "Question: {question}",
      'Return {"off_topic": true|false, "queries": ["...", "..."]}',
      "where off_topic is true only if the question is not about diabetes treatment, clinical outcomes or clinical guidelines (for example finance, pricing or general trivia), and queries are up to 3 short search queries that would find the passages answering it.",
  ]),
  "**C.2 Final answer agent** (system prompt; rules 7 and 8 are added when the LangChain tools are available):",
  ("code", "ANSWER_SYSTEM_PROMPT + TOOL_RULES", block("ANSWER_SYSTEM_PROMPT") + block("TOOL_RULES")),
  "The user prompt contains the question, the numbered (compressed) passages, the statistics extracted by the "
  "analysis agent and, on a revision, the previous answer and the reviewer's list of problems.",
  "**C.3 Verification agent: outcome reviewer** (system prompt, then the instruction after the question, answer "
  "and cited passages):",
  ("code", "OUTCOME_CHECK_SYSTEM / _check_outcomes", [
      "You audit answers about clinical trials against the source passages they cite.",
      "You check meaning, not formatting. Reply with JSON only.",
      "",
      "For every statistic in the answer (hazard ratio, confidence interval, P value, event rate or count), check the passage it cites. Report a problem only if the value is attributed to a different outcome or population than the one the passage reports it for, or if the answer presents a component, subgroup or secondary result as the result the question asks about (for example as the trial's primary outcome). Ignore values cited as [Calc]; they come from a calculator.",
      'Return {"problems": [{"claim": "...", "issue": "..."}]},',
      'or {"problems": []} if every statistic is correctly attributed.',
  ]))

# ============================================================================= finish
# Template table captions use the Table Caption style so the List of Tables can collect them.
TEMPLATE_CAPTIONS = {"Table 2.1 Summary of related work", "Table 3.1 Data sources", "Table 4.1 Agents and tools",
                     "Table 5.1 Individual contributions", "Table 6.1 Comparison with baselines"}
for el in body_paras():
    if text_of(el).strip() in TEMPLATE_CAPTIONS:
        Paragraph(el, doc._body).style = doc.styles["Table Caption"]

doc.save(OUT)
left = [text_of(el).strip() for el in body.iter(qn("w:p")) if "[" in text_of(el) and re.search(r"\[[A-Z][^\]]*\]", text_of(el))]
print("saved", OUT, "| references:", len(ORDER))
print("prompts left (for the team):")
for t in left:
    if not re.match(r"^\[\d+\]", t) and "[S" not in t and "[Calc]" not in t:
        print("  -", t[:110])
