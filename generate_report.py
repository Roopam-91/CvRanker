"""
generate_report.py — Build the CS[02] capstone report as a Word document.
Run: python generate_report.py
"""

from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Inches, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy

CHARTS_DIR = Path("data/charts")
OUT_PATH   = Path("CV_Sorter_Report.docx")

# ── Colour palette ─────────────────────────────────────────────────────────────
NAVY   = RGBColor(0x1F, 0x49, 0x7D)
TEAL   = RGBColor(0x17, 0x75, 0x76)
DARK   = RGBColor(0x26, 0x26, 0x26)
LIGHT  = RGBColor(0x60, 0x60, 0x60)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
GREEN  = RGBColor(0x19, 0x8F, 0x54)
YELLOW = RGBColor(0xBF, 0x8B, 0x00)
RED    = RGBColor(0xC0, 0x39, 0x2B)


# ── Helpers ────────────────────────────────────────────────────────────────────
def set_cell_bg(cell, hex_color: str):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  hex_color)
    tcPr.append(shd)


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    run = p.runs[0] if p.runs else p.add_run(text)
    run.font.color.rgb = NAVY if level == 1 else TEAL
    run.font.bold = True
    run.font.size = Pt(18 if level == 1 else 14 if level == 2 else 12)
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after  = Pt(6)
    return p


def add_para(doc, text, bold=False, italic=False, size=11, color=None, indent=0, space_after=6):
    p   = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size  = Pt(size)
    run.font.bold  = bold
    run.font.italic = italic
    run.font.color.rgb = color or DARK
    p.paragraph_format.left_indent  = Cm(indent)
    p.paragraph_format.space_after  = Pt(space_after)
    p.paragraph_format.space_before = Pt(0)
    return p


def add_bullet(doc, text, level=0):
    p   = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    run.font.size      = Pt(11)
    run.font.color.rgb = DARK
    p.paragraph_format.left_indent = Cm(0.5 + level * 0.5)
    p.paragraph_format.space_after = Pt(3)
    return p


def add_divider(doc):
    p  = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    pb  = OxmlElement("w:pBdr")
    bot = OxmlElement("w:bottom")
    bot.set(qn("w:val"),   "single")
    bot.set(qn("w:sz"),    "4")
    bot.set(qn("w:space"), "1")
    bot.set(qn("w:color"), "AAAAAA")
    pb.append(bot)
    pPr.append(pb)
    p.paragraph_format.space_after  = Pt(8)
    p.paragraph_format.space_before = Pt(8)


def add_image_if_exists(doc, path, width=Inches(6)):
    if Path(path).exists():
        doc.add_picture(str(path), width=width)
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        add_para(doc, f"[Chart not found: {path}]", italic=True, color=LIGHT)


def add_code_block(doc, text):
    p   = doc.add_paragraph()
    run = p.add_run(text)
    run.font.name = "Courier New"
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x2E, 0x2E, 0x2E)
    p.paragraph_format.left_indent  = Cm(1)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after  = Pt(4)
    set_cell_shade = None  # unused here
    shading_elm = OxmlElement("w:shd")
    shading_elm.set(qn("w:val"),   "clear")
    shading_elm.set(qn("w:color"), "auto")
    shading_elm.set(qn("w:fill"),  "F4F4F4")
    p._p.get_or_add_pPr().append(shading_elm)
    return p


# ── Spearman results table ─────────────────────────────────────────────────────
SPEARMAN_DATA = [
    ("IT Business Consultant",      0.635, 0.475, 0.464, "BM25"),
    ("HR Technology Specialist",    0.536, 0.509, 0.787, "LLM"),
    ("Senior Software / IT Engineer", 0.513, 0.525, 0.686, "LLM"),
]

# ── UI Rankings (from screenshot — IT Business Consultant) ─────────────────────
UI_RANKINGS = [
    (1,  "16899268",    6.4,  8.4, 3.1, 7.5, "green"),
    (2,  "33176873",    4.9,  6.4, 3.1, 7.5, "green"),
    (3,  "25990239",    4.4,  4.9, 3.4, 6.2, "yellow"),
    (4,  "44624796",    4.3,  5.8, 3.8, 3.5, "yellow"),
    (5,  "22323967",    4.2,  4.4, 3.6, 4.5, "yellow"),
    (6,  "36856210",    4.2,  4.2, 4.4, 4.2, "yellow"),
    (7,  "27096471",    4.1,  5.1, 5.2, 3.5, "yellow"),
    (8,  "15119529",    3.9,  3.5, 3.4, 4.2, "yellow"),
    (9,  "43311839",    3.8,  3.0, 3.5, 4.2, "yellow"),
    (10, "Kevin L. Trostle", 3.7, 3.8, 4.6, 3.5, "yellow"),
    (11, "14206561",    3.6,  5.1, 4.2, 2.5, "yellow"),
    (12, "33241454",    3.5,  4.8, 3.0, 3.2, "yellow"),
    (13, "Christopher Townes", 3.4, 3.1, 4.5, 3.0, "yellow"),
    (14, "16852973",    3.2,  0.4, 4.7, 3.2, "yellow"),
    (15, "86549455",    3.1,  3.2, 4.1, 2.5, "yellow"),
    (16, "15139979",    2.8,  2.5, 4.5, 2.2, "yellow"),
    (17, "ROOPAM SAMAL", 2.5, 2.5, 3.8, 2.0, "yellow"),
    (18, "54227873",    1.8,  2.8, 3.5, 1.0, "red"),
    (19, "11877150",    1.7,  2.8, 3.7, 0.5, "red"),
    (20, "74552449",    1.0,  1.3, 4.1, 0.5, "red"),
    (21, "79041971",    0.2,  0.2, 3.6, 0.0, "red"),
]

COLOR_MAP = {"green": "D4EDDA", "yellow": "FFF3CD", "red": "F8D7DA"}


def build_spearman_table(doc):
    headers = ["Job Description", "BM25 ρ", "Embedding ρ", "LLM ρ", "Best Arm"]
    tbl = doc.add_table(rows=1 + len(SPEARMAN_DATA), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header row
    hdr = tbl.rows[0]
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        set_cell_bg(cell, "1F497D")
        run = cell.paragraphs[0].add_run(h)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.size = Pt(10)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Data rows
    for r_idx, (jd, bm25, emb, llm, best) in enumerate(SPEARMAN_DATA):
        row = tbl.rows[r_idx + 1]
        vals = [jd, f"{bm25:.3f}", f"{emb:.3f}", f"{llm:.3f}", best]
        bg   = "EAF4FB"
        for c_idx, val in enumerate(vals):
            cell = row.cells[c_idx]
            set_cell_bg(cell, bg)
            run  = cell.paragraphs[0].add_run(val)
            run.font.size = Pt(10)
            if c_idx == 0:
                run.font.bold = True
                run.font.color.rgb = NAVY
            elif c_idx == 4:
                run.font.bold = True
                run.font.color.rgb = GREEN
            else:
                score = float(val)
                run.font.color.rgb = GREEN if score >= 0.7 else (YELLOW if score >= 0.5 else RED)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT

    doc.add_paragraph()


def build_rankings_table(doc):
    headers = ["Rank", "Candidate", "Weighted", "BM25", "Embedding", "LLM"]
    tbl = doc.add_table(rows=1 + len(UI_RANKINGS), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    hdr = tbl.rows[0]
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        set_cell_bg(cell, "177576")
        run = cell.paragraphs[0].add_run(h)
        run.font.bold      = True
        run.font.color.rgb = WHITE
        run.font.size      = Pt(9)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    for r_idx, (rank, name, weighted, bm25, emb, llm, color) in enumerate(UI_RANKINGS):
        row = tbl.rows[r_idx + 1]
        vals = [str(rank), name, f"{weighted:.1f}", f"{bm25:.1f}", f"{emb:.1f}", f"{llm:.1f}"]
        bg   = COLOR_MAP[color]
        for c_idx, val in enumerate(vals):
            cell = row.cells[c_idx]
            set_cell_bg(cell, bg)
            run  = cell.paragraphs[0].add_run(val)
            run.font.size = Pt(9)
            if c_idx == 1:
                run.font.bold = True
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx != 1 else WD_ALIGN_PARAGRAPH.LEFT

    doc.add_paragraph()


# ── Main document builder ──────────────────────────────────────────────────────
def build_report():
    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin    = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin   = Cm(2.8)
        section.right_margin  = Cm(2.8)

    # ── Title Page ────────────────────────────────────────────────────────────
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run("CV Sorter")
    r.font.size      = Pt(28)
    r.font.bold      = True
    r.font.color.rgb = NAVY

    t2 = doc.add_paragraph()
    t2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = t2.add_run("A Three-Arm Ablation Study of LLM, Embedding, and BM25-Based Resume Ranking")
    r2.font.size      = Pt(14)
    r2.font.italic    = True
    r2.font.color.rgb = TEAL

    doc.add_paragraph()
    t3 = doc.add_paragraph()
    t3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = t3.add_run("CS[02] Capstone Project Report  ·  IIT Kharagpur  ·  2026")
    r3.font.size      = Pt(11)
    r3.font.color.rgb = LIGHT

    add_divider(doc)
    doc.add_paragraph()

    # ── Abstract ──────────────────────────────────────────────────────────────
    add_heading(doc, "Abstract")
    add_para(doc, (
        "Manual resume screening is a significant bottleneck in modern hiring pipelines. "
        "This project presents CV Sorter, a comparative system that evaluates three distinct "
        "ranking approaches against a set of job descriptions: (1) a BM25 keyword baseline, "
        "(2) semantic cosine similarity using a Sentence-BERT embedding model (all-MiniLM-L6-v2), "
        "and (3) an LLM-based scorer powered by Google Gemini that evaluates each candidate "
        "against a generated ideal candidate profile — termed a 'golden resume'. "
        "Resumes are sourced from the Kaggle resume dataset and supplemented with local PDF files. "
        "Structured information is extracted from each resume using Gemini and stored in SQLite and "
        "ChromaDB. All three arms produce ranked lists per job description, which are evaluated via "
        "Spearman rank correlation against human-curated ground truth. Results show that BM25 leads "
        "for consultant-type roles, while the LLM arm consistently achieves the highest correlation "
        "for technical and HR roles, demonstrating the value of semantic and contextual understanding "
        "in candidate ranking."
    ))
    add_divider(doc)

    # ── 1. Introduction ───────────────────────────────────────────────────────
    add_heading(doc, "1. Introduction")
    add_para(doc, (
        "Recruiting teams routinely receive hundreds of applications per job posting. "
        "Traditional keyword-matching systems (ATS) frequently miss qualified candidates "
        "whose resumes use different terminology, while over-ranking candidates who keyword-stuff. "
        "Recent advances in large language models and dense embeddings offer richer representations "
        "of both job requirements and candidate experience. However, it remains unclear how much "
        "these methods outperform simpler baselines in realistic settings."
    ))
    add_para(doc, (
        "CV Sorter is built as a rigorous ablation study with three independently runnable arms. "
        "Each arm scores every resume against every job description on a 0–10 scale. "
        "A Streamlit UI surfaces the results with a weighted composite score, and a full "
        "evaluation pipeline computes Spearman rank correlation against manually assigned ground truth."
    ))
    add_divider(doc)

    # ── 2. Problem Statement ──────────────────────────────────────────────────
    add_heading(doc, "2. Problem Statement")
    add_para(doc, (
        "Given a pool of N candidate resumes and a set of job descriptions (JDs), "
        "rank each resume by its fit to each JD such that the resulting ranked list "
        "is as close as possible to the ordering a human domain expert would produce. "
        "The system must:"
    ))
    add_bullet(doc, "Handle both plain-text and PDF resume formats.")
    add_bullet(doc, "Operate without manual annotation of individual resumes at inference time.")
    add_bullet(doc, "Support multiple JDs simultaneously and be extensible to new roles.")
    add_bullet(doc, "Produce interpretable scores with fit/gap reasoning per candidate.")
    add_bullet(doc, "Be measurable against human ground truth via a standard rank correlation metric.")
    add_divider(doc)

    # ── 3. Objectives ─────────────────────────────────────────────────────────
    add_heading(doc, "3. Objectives")
    add_bullet(doc, "Build a BM25 keyword-based baseline ranker (Arm 1) as the interpretable lower bound.")
    add_bullet(doc, "Build a Sentence-BERT cosine similarity ranker (Arm 2) to capture semantic meaning beyond keywords.")
    add_bullet(doc, "Build an LLM-based ranker (Arm 3) using Gemini to score candidates against a generated ideal profile.")
    add_bullet(doc, "Implement an automated ingestion pipeline for Kaggle data and local resume/JD files with SHA-256 change detection.")
    add_bullet(doc, "Evaluate all three arms against manually curated ground truth using Spearman rank correlation (ρ).")
    add_bullet(doc, "Provide an interactive Streamlit UI with weighted composite scores, filtering, and CSV export.")
    add_bullet(doc, "Design the system to be cloud-ready (GCS + Airflow) for production deployment.")
    add_divider(doc)

    # ── 4. Methodology ────────────────────────────────────────────────────────
    add_heading(doc, "4. Methodology")

    add_heading(doc, "4.1 Tools and Technologies", level=2)
    tech_data = [
        ("Component",       "Tool / Library",                         "Purpose"),
        ("LLM",             "Google Gemini (gemini-2.5-pro)",          "Resume extraction, JD parsing, golden resume generation, LLM scoring"),
        ("Embeddings",      "sentence-transformers (all-MiniLM-L6-v2)", "Semantic cosine similarity scoring"),
        ("Vector Store",    "ChromaDB (HNSW cosine)",                  "Persistent embedding storage and retrieval"),
        ("Relational DB",   "SQLite (capstone.db)",                    "Resumes, scores, JDs, golden resumes, file hashes"),
        ("BM25",            "rank-bm25 (BM25Okapi)",                   "Keyword baseline scoring"),
        ("Data",            "Kaggle snehaanbhawal/resume-dataset",      "20 sample resumes across 6 categories"),
        ("PDF Parsing",     "pdfplumber",                               "Text extraction from PDF resumes and JDs"),
        ("UI",              "Streamlit",                                "Interactive rankings dashboard"),
        ("Evaluation",      "scipy.stats.spearmanr",                   "Rank correlation vs ground truth"),
        ("Visualisation",   "matplotlib + seaborn",                    "Heatmaps, bar charts, candidate charts"),
        ("Orchestration",   "main.py + shell scripts",                 "End-to-end pipeline runner"),
        ("LLM Alt.",        "Ollama (OpenAI-compat. API)",              "Local model fallback via .env LLM_PROVIDER"),
    ]
    tbl = doc.add_table(rows=len(tech_data), cols=3)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row_data in enumerate(tech_data):
        for c_idx, val in enumerate(row_data):
            cell = tbl.rows[r_idx].cells[c_idx]
            bg = "1F497D" if r_idx == 0 else ("F0F4F8" if r_idx % 2 == 0 else "FFFFFF")
            set_cell_bg(cell, bg)
            run = cell.paragraphs[0].add_run(val)
            run.font.size = Pt(9)
            run.font.bold = (r_idx == 0)
            run.font.color.rgb = WHITE if r_idx == 0 else (NAVY if c_idx == 0 else DARK)
    doc.add_paragraph()

    add_heading(doc, "4.2 Dataset", level=2)
    add_para(doc, (
        "The primary dataset is the Kaggle resume corpus (snehaanbhawal/resume-dataset — 2,484 resumes). "
        "20 resumes are sampled across 6 categories per SAMPLE_CONFIG:"
    ))
    add_bullet(doc, "Information Technology: 6 resumes")
    add_bullet(doc, "Engineering: 4 resumes")
    add_bullet(doc, "Consultant: 3 resumes")
    add_bullet(doc, "HR: 3 resumes")
    add_bullet(doc, "Finance: 2 resumes")
    add_bullet(doc, "Banking: 2 resumes")
    add_para(doc, (
        "An additional resume (Roopam_Samal_1.pdf) is loaded from the local resumes/ folder, "
        "bringing the total to 21 candidates. Four job descriptions are maintained in job_descriptions/: "
        "IT Engineer (jd_it), IT Business Consultant (jd_consultant), "
        "HR Technology Specialist (jd_hr), and a Databricks role (jd_databricks)."
    ))

    add_heading(doc, "4.3 Workflow and Conceptual Framework", level=2)
    add_para(doc, (
        "The pipeline follows five sequential steps, each independently runnable:"
    ))
    add_bullet(doc, "Ingest: Download Kaggle data, scan local folders, extract structured JSON via Gemini, store in SQLite + ChromaDB. SHA-256 hashing ensures only new/changed files are re-processed.")
    add_bullet(doc, "Golden Resume Generation: For each JD, Gemini generates an ideal candidate profile (role, min experience, required/preferred skills, experience profile). Cached to data/golden_resumes/.")
    add_bullet(doc, "Arm 1 — BM25: Tokenise resume text (skills boosted 3×) and JD required skills. Score via BM25Okapi, normalise to 0–10.")
    add_bullet(doc, "Arm 2 — Embedding: Encode resume and JD text with all-MiniLM-L6-v2. Compute cosine similarity, scale to 0–10. JD text is capped at 300 chars to respect the 256-token model limit.")
    add_bullet(doc, "Arm 3 — LLM: For each resume, prompt Gemini (or Ollama) with the golden resume and candidate profile. Model returns JSON with score (0–10), fit sentence, and gaps sentence.")

    add_heading(doc, "4.4 Architecture", level=2)
    add_para(doc, "The system architecture is illustrated below. The full Mermaid source is in architecture.mmd.", italic=True, color=LIGHT)
    add_image_if_exists(doc, CHARTS_DIR / "evaluation.png", width=Inches(6.2))
    add_para(doc, "Figure 1: Spearman ρ heatmap and arm comparison bar chart across all JDs.", italic=True, color=LIGHT, size=9)

    add_heading(doc, "4.5 Modules and Their Functionality", level=2)
    modules = [
        ("config.py",         "Single source of truth — all paths, model names, API keys, SAMPLE_CONFIG, SKILL_NORMALISER."),
        ("ingest.py",         "Downloads Kaggle dataset, scans local folders (JDs + resumes), runs Gemini extraction, stores in SQLite + ChromaDB, generates golden resumes. Auto-triggers re-scoring if new content detected."),
        ("storage.py",        "All SQLite and ChromaDB access. Lazy singletons for encoder and Chroma collection. Tables: resumes, score_cache, job_descriptions, golden_resumes, file_hashes."),
        ("score_bm25.py",     "Arm 1: BM25Okapi keyword baseline. Skills repeated 3× in corpus for boosting. Scores normalised 0–10. Runs per-JD, saves to score_cache."),
        ("score_embedding.py","Arm 2: Sentence-BERT cosine similarity. Encodes resume and JD text, computes cosine sim scaled to 0–10. Runs per-JD, saves to score_cache."),
        ("score_llm.py",      "Arm 3: Gemini (default) or Ollama scorer. Loads golden resume, calls LLM per candidate, parses JSON response (score, fit, gaps). Configurable TOP_MATCH_THRESHOLD=7.0. Saves to score_cache."),
        ("evaluate.py",       "Loads GROUND_TRUTH (manually ranked filenames per JD), computes Spearman ρ for each arm, generates heatmap + bar chart (evaluation.png), per-JD candidate horizontal bar charts, shortlist/reject narrative, and failure case analysis."),
        ("app.py",            "Streamlit UI. Rankings tab: weighted score (BM25×0.2, Embedding×0.3, LLM×0.5), colour-coded table (green ≥7, yellow 4–7, red <4), min-years filter, CSV export. Resume Viewer tab. Rerank button re-runs ingest.py."),
        ("main.py",           "Full pipeline orchestrator: init_db → ingest → golden_resumes → bm25 → embedding → llm → evaluate. Supports --wipe, --skip-ingest, --only-ingest flags."),
    ]
    for mod, desc in modules:
        p = doc.add_paragraph()
        r1 = p.add_run(f"{mod}  ")
        r1.font.name       = "Courier New"
        r1.font.size       = Pt(10)
        r1.font.bold       = True
        r1.font.color.rgb  = TEAL
        r2 = p.add_run(desc)
        r2.font.size       = Pt(10)
        r2.font.color.rgb  = DARK
        p.paragraph_format.left_indent  = Cm(0.5)
        p.paragraph_format.space_after  = Pt(4)

    add_divider(doc)

    # ── 5. Results and Analysis ───────────────────────────────────────────────
    add_heading(doc, "5. Results and Analysis")

    add_heading(doc, "5.1 Spearman Rank Correlation vs Ground Truth", level=2)
    add_para(doc, (
        "After manual ranking of all 21 resumes per JD (best fit first), "
        "Spearman ρ was computed between each arm's ranked output and the ground truth. "
        "Higher ρ indicates stronger agreement with human judgement."
    ))
    build_spearman_table(doc)
    add_para(doc, "Table 1: Spearman ρ for each arm across three evaluated JDs.", italic=True, color=LIGHT, size=9)

    add_para(doc, "Key observations:")
    add_bullet(doc, "LLM arm achieves the highest ρ for both technical (IT Engineer, ρ=0.686) and HR roles (HR Specialist, ρ=0.787).")
    add_bullet(doc, "BM25 surprisingly leads for the IT Business Consultant JD (ρ=0.635), likely because consultant role requirements map well to explicit keyword overlap.")
    add_bullet(doc, "Embedding arm is competitive with BM25 for IT Engineer (ρ=0.525 vs 0.513) but lags for HR and Consultant roles.")
    add_bullet(doc, "All arms achieve statistically significant correlations (p < 0.05 across all JDs).")
    add_bullet(doc, "Engineer, Money Team (jd_databricks) was excluded from evaluation as ground truth was not set.")

    add_heading(doc, "5.2 IT Business Consultant — UI Rankings (from Streamlit)", level=2)
    add_para(doc, (
        "The table below reflects the weighted rankings displayed in the CV Sorter Streamlit UI "
        "(BM25×0.2 + Embedding×0.3 + LLM×0.5) for the IT Business Consultant JD. "
        "Colour coding: green ≥7.0, yellow 4.0–6.9, red <4.0."
    ))
    build_rankings_table(doc)
    add_para(doc, "Table 2: Weighted rankings for IT Business Consultant from Streamlit UI.", italic=True, color=LIGHT, size=9)

    add_heading(doc, "5.3 Per-JD Candidate Score Visualisations", level=2)
    for chart, caption in [
        ("candidates_jd_consultant.png", "Figure 2: IT Business Consultant — all candidates scored by all three arms (ordered by LLM score)."),
        ("candidates_jd_hr.png",         "Figure 3: HR Technology Specialist — all candidates scored by all three arms."),
        ("candidates_jd_it.png",         "Figure 4: Senior Software / IT Engineer — all candidates scored by all three arms."),
    ]:
        add_image_if_exists(doc, CHARTS_DIR / chart, width=Inches(6.2))
        add_para(doc, caption, italic=True, color=LIGHT, size=9)
        doc.add_paragraph()

    add_heading(doc, "5.4 Failure Case Analysis", level=2)
    add_para(doc, (
        "Cases where the embedding arm deviates from ground truth by ≥2 rank positions "
        "but the LLM arm does not:"
    ))
    failure_cases = [
        ("IT Business Consultant", [
            "33241454 (IT Support): GT=8, Emb=3, LLM=7 — LLM correctly recognises project management and IT experience; embedding misses this.",
            "27096471 (HR Consultant): GT=3, Emb=11, LLM=8 — LLM correctly rewards consulting experience and process improvement; embedding ranks too low.",
            "74552449 (Banking): GT=18, Emb=4, LLM=20 — Embedding incorrectly promotes this candidate; LLM correctly penalises lack of IT/consulting background.",
        ]),
        ("HR Technology Specialist", [
            "25990239 (IT Training): GT=7, Emb=15, LLM=1 — LLM correctly identifies strong IT and training background as transferable to HR tech; embedding misses.",
            "86549455 (Finance): GT=5, Emb=20, LLM=9 — Embedding severely underranks; LLM recognises HR-adjacent skills in finance candidate.",
        ]),
        ("Senior Software / IT Engineer", [
            "43311839 (Consultant): GT=1, Emb=9, LLM=2 — LLM correctly ranks the software consultant first; embedding misses REST API and SQL relevance.",
            "Christopher Townes: GT=7, Emb=13, LLM=6 — LLM rescues by recognising IT operations alignment; embedding underranks.",
        ]),
    ]
    for jd_name, cases in failure_cases:
        add_para(doc, jd_name, bold=True, color=NAVY)
        for c in cases:
            add_bullet(doc, c)

    add_divider(doc)

    # ── 6. Conclusion ─────────────────────────────────────────────────────────
    add_heading(doc, "6. Conclusion")
    add_para(doc, (
        "CV Sorter demonstrates that LLM-based ranking via a 'golden resume' intermediary "
        "consistently matches or exceeds simpler approaches for most role types. "
        "The golden resume mechanism decouples scoring from pool size, making it robust to varying "
        "candidate counts. BM25 remains a strong and interpretable baseline — its competitive "
        "performance on the consultant JD suggests that role-specific keyword density matters and "
        "that LLMs are not universally superior."
    ))
    add_para(doc, "Key contributions:")
    add_bullet(doc, "Three independently runnable, comparable scoring arms with a common storage layer.")
    add_bullet(doc, "SHA-256 hash-based incremental ingestion — only changed files are re-processed.")
    add_bullet(doc, "Golden resume generation as a JD normalisation step for LLM scoring.")
    add_bullet(doc, "Rigorous Spearman ρ evaluation against human ground truth.")
    add_bullet(doc, "Dual LLM provider support (Gemini + Ollama) for cost-flexibility.")

    add_para(doc, "Possible extensions and improvements:", bold=True)
    add_bullet(doc, "Replace Kaggle sampling with live GCS ingestion via Airflow DAG (architecture already mapped).")
    add_bullet(doc, "Fine-tune the embedding model on domain-specific resume–JD pairs.")
    add_bullet(doc, "Add bias analysis across demographic proxies (name, institution).")
    add_bullet(doc, "Expand ground truth to all four JDs including jd_databricks.")
    add_bullet(doc, "Implement A/B testing framework to evaluate golden resume quality.")
    add_bullet(doc, "Upgrade from deprecated google-generativeai to google.genai SDK (Python ≥3.10 required).")

    add_divider(doc)

    # ── Architecture Mermaid reference ────────────────────────────────────────
    add_heading(doc, "Appendix: Architecture Diagram (Mermaid)")
    add_para(doc, "The full system architecture is defined in architecture.mmd (project root). Render with:", italic=True, color=LIGHT)
    add_code_block(doc, "npx @mermaid-js/mermaid-cli -i architecture.mmd -o architecture.png")
    add_para(doc, "Or paste the contents of architecture.mmd into https://mermaid.live for an interactive view.", italic=True, color=LIGHT, size=9)

    doc.save(OUT_PATH)
    print(f"Report saved: {OUT_PATH}")


if __name__ == "__main__":
    build_report()
