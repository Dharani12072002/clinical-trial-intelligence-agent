"""Figure 4.2: the compiled LangGraph StateGraph (nodes and edges as reported by get_graph())."""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

NAVY, TEAL, ORANGE, GREY, LIGHT = "#1F2A44", "#0F766E", "#B45309", "#475569", "#F1F5F9"
plt.rcParams["font.family"] = "Times New Roman"
fig, ax = plt.subplots(figsize=(6.0, 6.6), dpi=300)
ax.set_xlim(0, 10); ax.set_ylim(0, 11); ax.axis("off"); fig.subplots_adjust(0, 0, 1, 1)


def node(x, y, label, sub="", w=3.6, h=0.85, terminal=False, fs=10.5):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.2",
                                fc=NAVY if terminal else "white", ec=NAVY if terminal else TEAL, lw=1.2))
    ax.text(x, y + (0.14 if sub else 0), label, ha="center", va="center", fontsize=fs, fontweight="bold",
            color="white" if terminal else NAVY, family="monospace" if not terminal else None)
    if sub:
        ax.text(x, y - 0.2, sub, ha="center", va="center", fontsize=8.5, color=GREY)


def edge(x0, y0, x1, y1, label=None, cond=False, rad=0.0, lx=None, ly=None, color=GREY):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.0, ls="--" if cond else "-",
                                mutation_scale=10, connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text(lx if lx is not None else (x0 + x1) / 2, ly if ly is not None else (y0 + y1) / 2, label,
                fontsize=8.5, color=color, ha="center", va="center", style="italic",
                bbox=dict(fc="white", ec="none", pad=1.0))


X = 3.6
node(X, 10.3, "START", w=1.8, h=0.6, terminal=True)
node(X, 9.1, "planner_agent", "target documents, queries, off-topic flag")
node(X, 7.7, "retrieval_agent", "hybrid retrieval; sets evidence_sufficient")
node(7.85, 6.3, "insufficient_evidence_handler", "abstain: no answer", w=3.9, fs=8.3)
node(X, 6.3, "analysis_agent", "HR / CI / P extraction")
node(X, 4.9, "final_answer_agent", "LangChain tools; cited draft")
node(X, 3.5, "verification_agent", "checks; may set needs_revision")
node(X, 1.9, "END", w=1.8, h=0.6, terminal=True)

edge(X, 10.0, X, 9.53)
edge(X, 8.67, X, 8.13)
edge(X, 7.27, X, 6.73, "sufficient", cond=True, lx=X - 0.95)
edge(X + 1.8, 7.55, 7.1, 6.73, "insufficient", cond=True, lx=6.9, ly=7.35)
edge(X, 5.87, X, 5.33)
edge(X, 4.47, X, 3.93)
edge(X, 3.07, X, 2.2, "needs_revision = False", cond=True, lx=X - 1.45, ly=2.65)
edge(X - 1.8, 3.35, X - 1.8, 4.75, "revise once\n(needs_revision)", cond=True, rad=-0.6, lx=0.75, ly=4.1, color=ORANGE)
edge(7.85, 5.87, X + 0.9, 2.05, cond=False, rad=-0.15)

ax.text(5, 0.95, "Solid: fixed edge.  Dashed: conditional edge (evidence_routing, verification_routing).",
        ha="center", fontsize=8.5, color=GREY)
ax.text(5, 0.5, "Shared state: ClinicalTrialState (TypedDict) passed between all nodes.",
        ha="center", fontsize=8.5, color=GREY)
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "langgraph.png", dpi=300)
print("saved")
