"""
ingest.py — download Kaggle dataset, clean text, extract structured
            JSON via Gemini, store in SQLite + ChromaDB.

Run directly:
    python ingest.py
    python ingest.py --wipe     # wipe all data and re-index from scratch
"""

import argparse
import glob
import hashlib
import json
import logging
import re
import sys
import time

import google.generativeai as genai
import kagglehub
import pandas as pd

import hashlib as _hashlib
import pdfplumber

from config import (
    GEMINI_API_KEY, GEMINI_MODEL,
    KAGGLE_DATASET, SAMPLE_CONFIG, SKILL_NORMALISER,
    JD_DIR, RESUMES_DIR,
)
from storage import (
    init_db, get_existing_ids, save_resume,
    save_to_chroma, load_all_resumes, wipe_all,
    save_golden_resume, golden_resume_exists,
    save_jds, load_jds,
    get_file_hash, save_file_hash,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("ingest")


# ── Gemini setup ──────────────────────────────────────────────────────────────
def get_model():
    if not GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY not set. "
            "Copy .env.example to .env and add your key."
        )
    genai.configure(api_key=GEMINI_API_KEY)
    return genai.GenerativeModel(GEMINI_MODEL)


# ── Text cleaning ─────────────────────────────────────────────────────────────
def clean_resume_text(raw: str) -> str:
    """Remove scraping artifacts from livecareer.com text."""
    text = str(raw) if raw and str(raw) != "nan" else ""
    text = re.sub(r'http\S+|www\.\S+', '', text)
    text = re.sub(r'LiveCareer.*?\n', '', text, flags=re.IGNORECASE)
    text = re.sub(r'Copyright.*?\n', '', text, flags=re.IGNORECASE)
    text = re.sub(r'Privacy Policy.*?\n', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    return text.strip()


def normalise_skills(skills: list) -> list:
    out = []
    for s in skills:
        out.append(SKILL_NORMALISER.get(s.lower().strip(), s.strip()))
    return list(dict.fromkeys(out))


# ── Extraction prompt ─────────────────────────────────────────────────────────
EXTRACT_PROMPT = """Extract from this resume. Respond ONLY as JSON (no markdown):
{{
  "candidate_name": "Full Name or Unknown",
  "skills": ["Skill1", "Skill2"],
  "years_exp": 0,
  "role_category": "software_engineer|data_engineer|ml_engineer|frontend_engineer|devops|hr_specialist|consultant|finance|other",
  "summary": "2-3 sentence professional summary"
}}
Rules:
- skills: extract ALL skills from the ENTIRE resume — technical, tools, soft skills
- years_exp: total professional years as integer, 0 if unclear
- role_category: pick single best fit
- Read the complete resume before responding

Full resume text:
{text}"""


def gemini_extract(model, text: str) -> dict:
    """Call Gemini to extract structured data from resume text."""
    cleaned = clean_resume_text(text)
    try:
        resp = model.generate_content(
            EXTRACT_PROMPT.format(text=cleaned),
            request_options={"timeout": 60},
        )
        raw  = re.sub(
            r"^```(?:json)?|```$", "",
            resp.text.strip(), flags=re.MULTILINE
        ).strip()
        data = json.loads(raw)
        data["skills"] = normalise_skills(data.get("skills", []))
        return data
    except json.JSONDecodeError:
        log.warning("Non-JSON response from Gemini — using fallback")
        return _fallback(text)
    except Exception as e:
        log.warning("Gemini error: %s — using fallback", e)
        return _fallback(text)


def _fallback(text: str) -> dict:
    return {
        "candidate_name": "Unknown",
        "skills":         [],
        "years_exp":      0,
        "role_category":  "other",
        "summary":        str(text)[:200],
    }


# ── Dataset loading ───────────────────────────────────────────────────────────
def load_dataset() -> pd.DataFrame:
    log.info("Downloading Kaggle dataset: %s", KAGGLE_DATASET)
    path      = kagglehub.dataset_download(KAGGLE_DATASET)
    csv_files = glob.glob(path + "/**/*.csv", recursive=True)
    if not csv_files:
        raise FileNotFoundError(f"No CSV found under {path}")
    log.info("Found CSV: %s", csv_files[0])
    df = pd.read_csv(csv_files[0])
    log.info("Dataset shape: %s", df.shape)
    log.info("Categories:\n%s", df["Category"].value_counts().to_string())
    return df


def select_resumes(df: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for cat, n in SAMPLE_CONFIG.items():
        subset = df[df["Category"] == cat]
        if len(subset) == 0:
            log.warning("Category '%s' not found — skipping", cat)
            continue
        frames.append(subset.head(n))
        log.info("  ✓ %s: %d selected", cat, min(n, len(subset)))
    selected = pd.concat(frames).reset_index(drop=True)
    log.info("Total selected: %d resumes", len(selected))
    return selected


# ── Golden resume generation ──────────────────────────────────────────────────
GOLDEN_RESUME_PROMPT = """You are a senior recruiter. Generate a compressed ideal candidate profile for the role below.
Output ONLY plain text in exactly this format (no markdown, no extra commentary):

ROLE: <job title>
MIN EXPERIENCE: <N> years

REQUIRED SKILLS:
- <Skill> [critical|required|preferred]
- ...

EXPERIENCE PROFILE:
- <concise bullet describing ideal background>
- ...

KEY QUALIFICATIONS:
- <concise bullet>
- ...

Job Title: {title}
Job Description: {jd_text}
Required Skills: {required_skills}
Minimum Years: {min_years}"""


def generate_golden_resumes(model, jds: list[dict]) -> None:
    """Generate and store a golden resume for each JD. Skips if already exists."""
    for jd in jds:
        if golden_resume_exists(jd["jd_id"]):
            log.info("  ↩ golden resume exists for: %s", jd["title"])
            continue

        log.info("Generating golden resume for: %s", jd["title"])
        prompt = GOLDEN_RESUME_PROMPT.format(
            title=jd["title"],
            jd_text=jd["jd_text"].strip(),
            required_skills=", ".join(jd["required_skills"]),
            min_years=jd["min_years"],
        )
        try:
            resp = model.generate_content(
                prompt,
                request_options={"timeout": 60},
            )
            content = resp.text.strip()
        except Exception as e:
            log.warning("Failed to generate golden resume for %s: %s", jd["title"], e)
            continue

        path = save_golden_resume(jd["jd_id"], content)
        log.info("  ✓ Saved golden resume: %s", path)
        time.sleep(1)


# ── File text extraction ──────────────────────────────────────────────────────
def _read_file(path) -> str:
    """Extract plain text from a .txt or .pdf file."""
    if str(path).lower().endswith(".pdf"):
        with pdfplumber.open(path) as pdf:
            return "\n".join(
                page.extract_text() or "" for page in pdf.pages
            )
    return path.read_text(encoding="utf-8", errors="ignore")


def _sha256(path) -> str:
    return _hashlib.sha256(path.read_bytes()).hexdigest()


# ── JD extraction from file ───────────────────────────────────────────────────
JD_EXTRACT_PROMPT = """Extract structured information from this job description.
Respond ONLY as JSON (no markdown):
{{
  "title": "Job Title",
  "required_skills": ["Skill1", "Skill2"],
  "min_years": 0
}}
Rules:
- title: concise job title
- required_skills: list every required/preferred skill mentioned
- min_years: minimum years of experience as integer, 0 if not specified

Job description text:
{text}"""


def _gemini_extract_jd(model, text: str, jd_id: str) -> dict:
    try:
        resp = model.generate_content(
            JD_EXTRACT_PROMPT.format(text=text),
            request_options={"timeout": 60},
        )
        raw = re.sub(
            r"^```(?:json)?|```$", "",
            resp.text.strip(), flags=re.MULTILINE
        ).strip()
        data = json.loads(raw)
        return {
            "jd_id":           jd_id,
            "title":           data.get("title", jd_id),
            "jd_text":         text,
            "required_skills": data.get("required_skills", []),
            "min_years":       int(data.get("min_years", 0)),
        }
    except Exception as e:
        log.warning("JD extraction failed for %s: %s — using fallback", jd_id, e)
        return {
            "jd_id":           jd_id,
            "title":           jd_id,
            "jd_text":         text,
            "required_skills": [],
            "min_years":       0,
        }


def ingest_jds_from_folder(model) -> int:
    """Scan job_descriptions/ for .txt/.pdf files. Index new or changed files. Returns count of new items."""
    files = [
        f for f in list(JD_DIR.glob("*.txt")) + list(JD_DIR.glob("*.pdf"))
        if not f.name.startswith("_")
    ]
    if not files:
        log.info("No JD files found in %s", JD_DIR)
        return 0

    log.info("Scanning %d JD file(s) in %s", len(files), JD_DIR)
    new, skipped = 0, 0
    to_save = []

    for f in sorted(files):
        file_key = str(f)
        current_hash = _sha256(f)
        stored_hash  = get_file_hash(file_key)

        if stored_hash == current_hash:
            log.info("  ↩ unchanged: %s", f.name)
            skipped += 1
            continue

        jd_id = f.stem  # filename without extension = jd_id
        log.info("  ↳ indexing: %s", f.name)
        text = _read_file(f)
        jd   = _gemini_extract_jd(model, text, jd_id)
        to_save.append(jd)
        save_file_hash(file_key, "jd", current_hash)
        log.info("    ✓ %s — %s | skills: %s",
                 jd_id, jd["title"], ", ".join(jd["required_skills"][:4]))
        new += 1
        time.sleep(1)

    if to_save:
        save_jds(to_save)

    log.info("JDs: %d indexed, %d unchanged", new, skipped)
    return new


def ingest_resumes_from_folder(model) -> int:
    """Scan resumes/ for .txt/.pdf files. Index new or changed files. Returns count of new items."""
    files = list(RESUMES_DIR.glob("*.txt")) + list(RESUMES_DIR.glob("*.pdf"))
    if not files:
        log.info("No extra resume files found in %s", RESUMES_DIR)
        return 0

    log.info("Scanning %d resume file(s) in %s", len(files), RESUMES_DIR)
    existing = get_existing_ids()
    new, skipped = 0, 0

    for f in sorted(files):
        file_key     = str(f)
        current_hash = _sha256(f)
        stored_hash  = get_file_hash(file_key)

        if stored_hash == current_hash:
            log.info("  ↩ unchanged: %s", f.name)
            skipped += 1
            continue

        rid = _hashlib.sha256(file_key.encode()).hexdigest()[:12]
        log.info("  ↳ indexing: %s", f.name)
        raw       = _read_file(f)
        extracted = gemini_extract(model, raw)

        if extracted.get("candidate_name") == "Unknown":
            extracted["candidate_name"] = f.stem

        save_resume(rid, f.name, extracted, raw)
        save_to_chroma(rid, f.name, extracted, raw)
        save_file_hash(file_key, "resume", current_hash)
        log.info("    ✓ %s | %dyr | %s",
                 extracted.get("candidate_name", "?")[:20],
                 extracted.get("years_exp", 0),
                 ", ".join(extracted.get("skills", [])[:4]))
        new += 1
        time.sleep(1)

    log.info("Folder resumes: %d indexed, %d unchanged", new, skipped)
    return new


# ── Main pipeline ─────────────────────────────────────────────────────────────
def run_ingest(wipe: bool = False) -> list[dict]:
    init_db()

    if wipe:
        log.info("Wiping all existing data...")
        wipe_all()

    model = get_model()

    # ── Step 0: Ingest JDs from folder ────────────────────────────────────────
    log.info("Ingesting JDs from folder...")
    new_jds = ingest_jds_from_folder(model)

    # ── Step 1: Kaggle resumes ────────────────────────────────────────────────
    df       = load_dataset()
    selected = select_resumes(df)
    existing = get_existing_ids()

    # Build work list
    to_process = []
    for _, row in selected.iterrows():
        rid   = hashlib.sha256(str(row["ID"]).encode()).hexdigest()[:12]
        fname = f"{row['ID']}_{row['Category'].replace(' ', '_')}.txt"
        if rid in existing:
            log.info("  ↩ skip (already indexed): %s", fname)
            continue
        to_process.append({
            "rid":   rid,
            "fname": fname,
            "raw":   str(row["Resume_str"]),
            "cat":   row["Category"],
        })

    log.info(
        "\n%d new to process | %d already indexed",
        len(to_process), len(existing)
    )

    if not to_process:
        log.info("Nothing to do — all Kaggle resumes already indexed.")

    # Extract + save each resume
    for i, item in enumerate(to_process, 1):
        log.info(
            "[%d/%d] %s — %s",
            i, len(to_process), item["cat"], item["fname"]
        )
        extracted = gemini_extract(model, item["raw"])

        # Fallback name: use Kaggle ID if Gemini couldn't find one
        if extracted.get("candidate_name") == "Unknown":
            extracted["candidate_name"] = item["fname"].split("_")[0]

        save_resume(item["rid"], item["fname"], extracted, item["raw"])
        save_to_chroma(item["rid"], item["fname"], extracted, item["raw"])

        log.info(
            "  ✓ %s | %dyr | %s",
            extracted.get("candidate_name", "?")[:20],
            extracted.get("years_exp", 0),
            ", ".join(extracted.get("skills", [])[:4]),
        )

        # Polite delay — respect free tier rate limits
        if i < len(to_process):
            time.sleep(1)

    # ── Step 2: Additional resumes from folder ────────────────────────────────
    log.info("Ingesting resumes from folder...")
    new_folder = ingest_resumes_from_folder(model)
    new_kaggle = len(to_process)

    resumes = load_all_resumes()
    log.info("\n✓ Ingest complete — %d resumes indexed", len(resumes))

    generate_golden_resumes(model, load_jds())

    # Print summary table
    import pandas as pd
    summary = pd.DataFrame([{
        "Category":  r["filename"].split("_", 1)[1].replace(".txt", "")
                     if "_" in r["filename"] else "?",
        "Candidate": r["candidate_name"],
        "Role":      r["role_category"],
        "Exp":       r["years_exp"],
        "Skills":    ", ".join(r["skills"][:4]),
    } for r in resumes])
    print("\n" + "═" * 70)
    print(summary.to_string(index=False))
    print("═" * 70 + "\n")

    # ── Step 3: Score only if new content was found ───────────────────────────
    total_new = new_jds + new_kaggle + new_folder
    if total_new == 0:
        log.info("Nothing new — skipping scoring. Scores are up to date.")
        log.info("✓ All done. Run: streamlit run app.py")
        return resumes

    log.info("New content found (%d item(s)) — running all scoring arms.", total_new)

    log.info("=" * 50)
    log.info("STEP 3: Scoring — BM25")
    log.info("=" * 50)
    from score_bm25 import run_bm25
    run_bm25(resumes)

    log.info("=" * 50)
    log.info("STEP 4: Scoring — Embedding")
    log.info("=" * 50)
    from score_embedding import run_embedding
    run_embedding(resumes)

    log.info("=" * 50)
    log.info("STEP 5: Scoring — LLM")
    log.info("=" * 50)
    from score_llm import run_llm
    run_llm(resumes)

    log.info("✓ All done. Run: streamlit run app.py")
    return resumes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest resumes")
    parser.add_argument(
        "--wipe", action="store_true",
        help="Wipe all existing data and re-index from scratch"
    )
    args = parser.parse_args()
    run_ingest(wipe=args.wipe)
