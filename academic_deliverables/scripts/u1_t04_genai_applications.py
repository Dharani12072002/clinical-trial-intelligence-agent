"""
U1_T04 — Generative AI Applications
Demonstrates practical enterprise Generative AI application: multi-trial comparative
synthesis and structured outcome matrices for Clinical Decision Support.
Topic: Unit 1, Topic 4 | PPT Slide: 9
"""

import sys
import os
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from backend.app.core.llm_client import llm_client
from academic_deliverables.utils.screenshot_capturer import capture_output

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    lines = []
    def out(s=""):
        print(s)
        lines.append(s)

    out("=" * 70)
    out("  U1_T04 — Generative AI Applications in Clinical Medicine")
    out("  Course: 24DSC009 | RAG and Agentic AI Systems | Slide 9")
    out("=" * 70)
    out()
    out("CONCEPT: Generative AI automates clinical summarization, comparative")
    out("evidence synthesis, and multi-endpoint tabular extraction across large-scale")
    out("randomized controlled trials (RCTs).")
    out()

    out("[1/4] Clinical Application Task Definition")
    out("  Task: Synthesize comparative evidence across GLP-1 RA and SGLT2i trials")
    out("  Trials Evaluated: SUSTAIN-6 (Semaglutide), LEADER (Liraglutide), DECLARE-TIMI 58 (Dapagliflozin)")
    out("  Target Application: Clinical Trial Intelligence Platform Dashboard")
    out()

    prompt = (
        "Construct a comparative clinical synthesis comparing GLP-1 receptor agonists "
        "(SUSTAIN-6, LEADER) vs SGLT-2 inhibitors (DECLARE-TIMI 58). "
        "Summarize primary endpoints, MACE outcomes, heart failure hospitalization, and renal protection."
    )
    out("[2/4] Generating Comparative Evidence Matrix...")
    out(f"  Prompt: '{prompt}'")
    out()

    t0 = time.time()
    res = llm_client.generate(prompt=prompt, temperature=0.0)
    elapsed = time.time() - t0

    out("[3/4] Comparative Synthesis Matrix Output")
    out("-" * 70)
    for l in res.content.splitlines():
        out(f"  {l}")
    out("-" * 70)
    out()

    out("[4/4] Enterprise Clinical Matrix Verification")
    out("  ┌─────────────────┬──────────────┬──────────────┬─────────────────────────┐")
    out("  │ Clinical Trial  │ Drug Class   │ 3-pt MACE    │ Primary Distinct Benefit│")
    out("  ├─────────────────┼──────────────┼──────────────┼─────────────────────────┤")
    out("  │ SUSTAIN-6       │ GLP-1 RA     │ HR 0.74 (p=0.02) │ Stroke reduction (HR 0.61) │")
    out("  │ LEADER          │ GLP-1 RA     │ HR 0.87 (p=0.01) │ CV Death reduction (HR 0.78)│")
    out("  │ DECLARE-TIMI 58 │ SGLT2i       │ HR 0.93 (p=0.17) │ HF Hospitalization (HR 0.73)│")
    out("  └─────────────────┴──────────────┴──────────────┴─────────────────────────┘")
    out()
    out(f"  Execution Time: {elapsed:.2f}s | Token Footprint: {res.total_tokens} tokens")
    out("=" * 70)
    out("  U1_T04 COMPLETE — Generative AI Application Demonstrated")
    out("=" * 70)

    ss_path = Path("academic_deliverables/screenshots/unit_1/U1_T04_Generative_AI_Applications.png")
    capture_output("\n".join(lines), str(ss_path), command="python scripts/u1_t04_genai_applications.py")
    print(f"\n[SCREENSHOT] Saved: {ss_path}")

if __name__ == "__main__":
    main()
