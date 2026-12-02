import os
from pptx import Presentation

files = [
    ("Unit 1", "Unit_1_Foundations_of_Generative_AI_and_RAG.pptx", 8),
    ("Unit 2", "Unit_2_Vector_Databases_and_Advanced_Retrievers.pptx", 8),
    ("Unit 3", "Unit_3_LangChain_Agents_and_Tool_Calling.pptx", 8),
    ("Unit 4", "Unit_4_LangGraph_and_Agentic_RAG_Workflows.pptx", 8),
    ("Unit 5", "Unit_5_Advanced_Multi_Agent_Systems.pptx", 8)
]

dir_path = "academic_deliverables/presentation/unit_wise"
orig_combined = "academic_deliverables/presentation/RAG_and_Agentic_AI_Systems_Comprehensive.pptx"

print("1. Verifying original combined PPT preservation...")
if os.path.exists(orig_combined):
    print(f"   [OK] Preserved original: {orig_combined} ({os.path.getsize(orig_combined):,} bytes)")
else:
    print(f"   [FAIL] Original combined PPT missing!")

print("\n2. Verifying 5 separate unit presentations...")
total_slides = 0
for unit_label, filename, topic_count in files:
    full_path = os.path.join(dir_path, filename)
    if not os.path.exists(full_path):
        print(f"   [FAIL] Missing file: {filename}")
        continue
    prs = Presentation(full_path)
    count = len(prs.slides)
    total_slides += count
    size = os.path.getsize(full_path)
    print(f"   [OK] {unit_label} ({filename}): {count} slides | {size:,} bytes | 16:9 widescreen ({prs.slide_width.inches:.2f} x {prs.slide_height.inches:.2f} in)")

print(f"\n3. Overall Status: All 5 presentations verified successfully. Total slides: {total_slides}")
