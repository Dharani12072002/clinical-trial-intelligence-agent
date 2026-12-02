"""
U2_T10 — Similarity Search Techniques
Demonstrates three distinct distance/similarity metrics supported by ChromaDB:
  1. Cosine similarity/distance
  2. Squared L2 (Euclidean) distance
  3. Inner Product (dot product, for normalized vectors)
Uses metric-specific formulas (NOT a single S = 1-d generalization).
Topic: Unit 2, Topic 10 | PPT Slide: 16
"""

import sys
import os
import numpy as np
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)


def cosine_sim(a, b):
    """True cosine similarity: dot(a,b) / (||a|| * ||b||)"""
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def cosine_dist(a, b):
    """ChromaDB cosine distance: d = 1 - cosine_sim"""
    return 1.0 - cosine_sim(a, b)


def l2_dist_sq(a, b):
    """Squared Euclidean distance: ||a - b||^2"""
    return float(np.sum((a - b) ** 2))


def l2_similarity(d_sq):
    """L2 similarity from squared distance: S = 1/(1+d)  (d = squared L2)"""
    return 1.0 / (1.0 + d_sq)


def inner_product_raw(a, b):
    """Raw inner product (dot product): a · b"""
    return float(np.dot(a, b))


def inner_product_dist(a, b):
    """ChromaDB IP distance: d = 1 - (a · b)  for NORMALIZED vectors"""
    return 1.0 - inner_product_raw(a, b)


def ip_similarity_normalized(a, b):
    """
    For unit-normalized vectors, dot product = cosine similarity.
    ChromaDB IP space: d = 1 - (a · b), so S = 1 - d = a · b
    """
    return inner_product_raw(a, b)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    from sentence_transformers import SentenceTransformer
    from academic_deliverables.utils.screenshot_capturer import capture_output

    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    out("=" * 68)
    out("  U2_T10 — Similarity Search Techniques")
    out("  Course: 24DSC009 | RAG and Agentic AI Systems | Slide 16")
    out("=" * 68)
    out()
    out("CONCEPT: Different metrics measure 'closeness' differently.")
    out("         Choosing the right metric depends on the embedding")
    out("         model and whether vectors are unit-normalized.")
    out()

    # ── Load model ──────────────────────────────────────────────
    out("[1/5] Loading all-MiniLM-L6-v2 (384-dim)...")
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    out("      Model loaded.")
    out()

    # ── Sample sentences ─────────────────────────────────────────
    sentences = [
        "Liraglutide reduced cardiovascular mortality in LEADER trial (HR 0.78)",
        "Semaglutide demonstrated MACE-3 reduction in SUSTAIN-6 (HR 0.74)",
        "Glycemia reduction improves HbA1c levels in Type 2 Diabetes patients",
        "Dapagliflozin reduces heart failure hospitalization risk significantly"
    ]
    out("[2/5] Encoding 4 clinical sentences (384-dim)...")
    embeddings_raw = model.encode(sentences, convert_to_numpy=True, normalize_embeddings=False)
    embeddings_norm = model.encode(sentences, convert_to_numpy=True, normalize_embeddings=True)
    out(f"      Embedding shape: {embeddings_norm.shape}")
    out(f"      ||v[0]|| (raw)  : {np.linalg.norm(embeddings_raw[0]):.6f}")
    out(f"      ||v[0]|| (norm) : {np.linalg.norm(embeddings_norm[0]):.6f}  [unit vector]")
    out()

    # Reference pair: sentences 0 (liraglutide) vs 1 (semaglutide) — similar
    a_n, b_n = embeddings_norm[0], embeddings_norm[1]  # normalized
    a_r, b_r = embeddings_raw[0], embeddings_raw[1]    # raw

    # ── Metric 1: Cosine ─────────────────────────────────────────
    out("[3/5] METRIC 1 — Cosine Distance/Similarity")
    out("  Formula:  cosine_sim(a,b) = dot(a,b) / (||a|| * ||b||)")
    out("  ChromaDB: d_cosine = 1 - cosine_sim  →  d ∈ [0, 2]")
    out("  Similarity (corrected): S_cosine = 1 - d_cosine ∈ [-1, 1]")
    out()
    c_dist = cosine_dist(a_n, b_n)
    c_sim  = 1.0 - c_dist
    out(f"  Query: Liraglutide (LEADER) vs Semaglutide (SUSTAIN-6)")
    out(f"    cosine_sim(a,b)  = {cosine_sim(a_n, b_n):.6f}")
    out(f"    d_cosine        = {c_dist:.6f}")
    out(f"    S_cosine = 1-d  = {c_sim:.6f}  ← semantic similarity")
    out()
    # Dissimilar pair: liraglutide vs HbA1c
    c_n, d_n = embeddings_norm[0], embeddings_norm[2]
    cd2 = cosine_dist(c_n, d_n)
    out(f"  Query: Liraglutide (LEADER) vs HbA1c (less related)")
    out(f"    d_cosine        = {cd2:.6f}")
    out(f"    S_cosine        = {1.0-cd2:.6f}  ← lower = less similar")
    out()

    # ── Metric 2: L2 ─────────────────────────────────────────────
    out("[4/5] METRIC 2 — Squared L2 (Euclidean) Distance")
    out("  Formula:  d_L2 = ||a - b||^2  (sum of squared differences)")
    out("  ChromaDB: returns d_L2 directly (NOT d^0.5)")
    out("  Similarity: S_L2 = 1 / (1 + d_L2)   ∈ (0, 1]")
    out("  NOTE: S_L2 formula differs from cosine! Not S = 1 - d.")
    out()
    l2 = l2_dist_sq(a_r, b_r)
    sl2 = l2_similarity(l2)
    out(f"  Query: Liraglutide (LEADER) vs Semaglutide (SUSTAIN-6)")
    out(f"    d_L2 (squared)  = {l2:.6f}")
    out(f"    S_L2 = 1/(1+d)  = {sl2:.6f}")
    out()
    l2b = l2_dist_sq(embeddings_raw[0], embeddings_raw[2])
    out(f"  Query: Liraglutide vs HbA1c")
    out(f"    d_L2 (squared)  = {l2b:.6f}")
    out(f"    S_L2            = {l2_similarity(l2b):.6f}  ← lower = less similar")
    out()

    # ── Metric 3: Inner Product ──────────────────────────────────
    out("[5/5] METRIC 3 — Inner Product (for NORMALIZED vectors)")
    out("  Raw IP:   a · b  (depends on vector magnitude)")
    out("  ChromaDB: d_IP = 1 - (a · b)  for NORMALIZED vectors")
    out("  Similarity: S_IP = 1 - d_IP = a · b = cosine_sim  (when ||v||=1)")
    out("  NOTE: For unit-normalized vectors, IP == cosine_sim.")
    out("        For unnormalized vectors, IP is magnitude-biased.")
    out()
    ip_raw  = inner_product_raw(a_n, b_n)
    ip_dist = inner_product_dist(a_n, b_n)
    ip_sim  = ip_similarity_normalized(a_n, b_n)
    out(f"  Query: Liraglutide (LEADER) vs Semaglutide (SUSTAIN-6) [normalized]")
    out(f"    a · b (raw IP)  = {ip_raw:.6f}")
    out(f"    d_IP = 1-(a·b)  = {ip_dist:.6f}")
    out(f"    S_IP = 1-d_IP   = {ip_sim:.6f}  ← equals cosine_sim ✓")
    out()

    # ── Comparison Table ─────────────────────────────────────────
    out("─" * 68)
    out("  METRIC COMPARISON SUMMARY")
    out("─" * 68)
    out(f"  {'Metric':<18} {'Distance':<12} {'Similarity Formula':<28} {'S Value':<10}")
    out("  " + "-" * 62)
    out(f"  {'Cosine':<18} {c_dist:<12.6f} {'S = 1 - d':<28} {c_sim:<10.6f}")
    out(f"  {'Squared L2':<18} {l2:<12.6f} {'S = 1/(1+d)':<28} {sl2:<10.6f}")
    out(f"  {'Inner Product':<18} {ip_dist:<12.6f} {'S = 1-d = a·b (norm)':<28} {ip_sim:<10.6f}")
    out()
    out("  KEY DISTINCTION:")
    out("    - Cosine: orientation-only; magnitude-invariant.")
    out("    - L2: magnitude-sensitive; penalizes outlier dimensions.")
    out("    - IP: magnitude-sensitive; biased toward longer vectors.")
    out("    - This project uses COSINE (all-MiniLM-L6-v2 + normalized).")
    out()
    out("=" * 68)
    out("  U2_T10 COMPLETE — Similarity Metrics Demonstrated")
    out("=" * 68)

    ss_path = Path("academic_deliverables/screenshots/unit2/U2_T10_Similarity_Metrics.png")
    capture_output("\n".join(lines), str(ss_path))
    print(f"\n[SCREENSHOT] Saved: {ss_path} ({ss_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
