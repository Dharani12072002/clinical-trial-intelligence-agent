"""Architecture diagram for slide 3, in the template's colours. Output: architecture.png"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

NAVY, TEAL, ORANGE, GREY, LIGHT, EDGE = "#1F2A44", "#0F766E", "#B45309", "#475569", "#F1F5F9", "#CBD5E1"
plt.rcParams["font.family"] = "Calibri"

W, H = 15.0, 10.2
fig, ax = plt.subplots(figsize=(7.5, 5.1), dpi=300)
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
fig.subplots_adjust(0, 0, 1, 1)


def box(x0, x1, yc, h, title, body="", badge=None, agent=False, fill=None):
    y0 = yc - h / 2
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, h, boxstyle="round,pad=0,rounding_size=0.18",
                                fc=fill or ("white" if agent else LIGHT), ec=TEAL if agent else EDGE,
                                lw=1.3 if agent else 0.9, zorder=2))
    ty = yc + (0.36 if body else 0)
    ax.text((x0 + x1) / 2, ty, title, ha="center", va="center", fontsize=9.2, fontweight="bold", color=NAVY, zorder=3)
    if body:
        ax.text((x0 + x1) / 2, yc - 0.22, body, ha="center", va="center", fontsize=7.3, color=GREY,
                linespacing=1.15, zorder=3)
    if badge:
        ax.add_patch(FancyBboxPatch((x0 - 0.08, y0 + h - 0.28), 0.7, 0.4, boxstyle="round,pad=0,rounding_size=0.1",
                                    fc=ORANGE, ec="none", zorder=4))
        ax.text(x0 + 0.27, y0 + h - 0.08, badge, ha="center", va="center", fontsize=6.6, color="white",
                fontweight="bold", zorder=5)
    return (x0, x1, y0, y0 + h)


def arrow(x0, y0, x1, y1, label=None, color=GREY, rad=0.0, lx=None, ly=None):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=1,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=0.9, shrinkA=0, shrinkB=0,
                                mutation_scale=7, connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text(lx if lx is not None else (x0 + x1) / 2, ly if ly is not None else (y0 + y1) / 2, label,
                fontsize=6.8, color=color, ha="center", va="center", style="italic",
                bbox=dict(fc="white", ec="none", pad=0.6), zorder=6)


# Row 1: indexing (M1)
y1 = 9.25
pdfs = box(0.25, 3.35, y1, 1.3, "9 clinical PDFs", "NEJM trials, ADA 2026,\nsub-analyses", badge="M1")
chunk = box(4.0, 7.75, y1, 1.3, "Load and chunk", "PyMuPDF text, recursive\nchunks 1600 / 160 chars", badge="M1")
index = box(8.4, 14.75, y1, 1.3, "Index", "MiniLM embeddings (384-d) in ChromaDB,\n613 chunks + BM25 keyword index", badge="M1")
arrow(3.35, y1, 4.0, y1)
arrow(7.75, y1, 8.4, y1)

# LangGraph frame (M3)
ax.add_patch(FancyBboxPatch((0.15, 2.55), 14.7, 5.55, boxstyle="round,pad=0,rounding_size=0.25",
                            fc="none", ec=TEAL, lw=1.0, ls=(0, (4, 3)), zorder=0))
ax.text(0.4, 7.88, "LangGraph StateGraph: shared typed state, conditional routing, revision loop   (M3)",
        fontsize=7.8, color=TEAL, fontweight="bold", va="center", ha="left")

# Row 2: question -> planner -> retrieval -> gate -> abstain
y2 = 6.55
q = box(0.4, 2.15, y2, 1.45, "Question", "from the\nweb UI")
plan = box(2.75, 5.75, y2, 1.45, "Planner agent", "LLM + rules: target\ndocuments, search queries,\noff-topic check", badge="M3", agent=True)
ret = box(6.35, 9.75, y2, 1.45, "Retrieval agent", "BM25 + dense + parent-doc\nsearch, RRF fusion, top 5", badge="M2", agent=True)
gx, gy = 11.05, y2
ax.add_patch(Polygon([[gx, gy + 0.75], [gx + 0.85, gy], [gx, gy - 0.75], [gx - 0.85, gy]], closed=True,
                     fc="white", ec=TEAL, lw=1.1, zorder=2))
ax.text(gx, gy, "Enough\nevidence?", ha="center", va="center", fontsize=7.2, color=NAVY, fontweight="bold", zorder=3)
abst = box(12.4, 14.6, y2, 1.45, "Abstain", "off-topic or weak\nevidence: no answer", agent=True)
arrow(2.15, y2, 2.75, y2)
arrow(5.75, y2, 6.35, y2)
arrow(9.75, y2, gx - 0.85, y2)
arrow(gx + 0.85, y2, 12.4, y2, "no", lx=11.98, ly=y2 + 0.2)
arrow(11.6, y1 - 0.65, 8.9, y2 + 0.73, "search", rad=0.0, lx=10.6, ly=7.95)

# Row 3: analysis -> final answer (tools) -> verification, with revision loop
y3 = 3.85
ana = box(10.1, 14.6, y3, 1.5, "Analysis agent", "extracts hazard ratios,\n95% CIs and P values", badge="M3", agent=True)
fin = box(5.25, 9.5, y3, 1.5, "Final Answer agent", "LangChain tool calling: risk and\nHR calculators, extra search;\ncites every fact as [S#]", badge="M3", agent=True)
ver = box(0.4, 4.65, y3, 1.5, "Verification agent", "numbers vs cited source, CI pairs,\ncitations, LLM outcome reviewer", badge="M3", agent=True)
arrow(gx, gy - 0.75, gx, y3 + 0.75, "yes", lx=gx + 0.25, ly=5.25)
arrow(10.1, y3, 9.5, y3)
arrow(5.25, y3, 4.65, y3)
arrow(2.5, y3 - 0.75, 7.35, y3 - 0.75, "problems found: revise once", color=ORANGE, rad=0.45, lx=4.95, ly=2.82)

# Row 4: interface and evaluation (M4)
y4 = 1.2
ui = box(0.4, 7.0, y4, 1.4, "FastAPI + web UI", "cited answer, agent trace, tool calls,\nverification report, retrieved passages", badge="M4")
ev = box(7.6, 14.6, y4, 1.4, "Evaluation", "10-query test set: hit rate, faithfulness,\ncitation accuracy, plain LLM / RAG baselines", badge="M4")
arrow(1.6, y3 - 0.75, 1.6, y4 + 0.7, "answer", lx=1.6, ly=2.2)
ax.annotate("", xy=(7.6, y4), xytext=(7.0, y4), arrowprops=dict(arrowstyle="<|-|>", color=GREY, lw=0.8, mutation_scale=6))

out = sys.argv[1] if len(sys.argv) > 1 else "architecture.png"
fig.savefig(out, dpi=300)
print("saved", out)
