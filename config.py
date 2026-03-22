"""
config.py — single source of truth for all paths, model names, and constants.
Edit this file to change model, paths, or sampling config.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR           = Path(__file__).parent
DATA_DIR           = BASE_DIR / "data"
DB_PATH            = DATA_DIR / "capstone.db"
CHROMA_DIR         = str(DATA_DIR / "chroma")
CHARTS_DIR         = DATA_DIR / "charts"
GOLDEN_RESUMES_DIR = DATA_DIR / "golden_resumes"
JD_DIR             = BASE_DIR / "job_descriptions"
RESUMES_DIR        = BASE_DIR / "resumes"

for d in [DATA_DIR, CHARTS_DIR, GOLDEN_RESUMES_DIR, JD_DIR, RESUMES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── LLM provider ──────────────────────────────────────────────────────────────
# Set LLM_PROVIDER=gemini (default) or LLM_PROVIDER=ollama in .env
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")

# Gemini settings (used when LLM_PROVIDER=gemini)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL   = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")

# Ollama settings (used when LLM_PROVIDER=ollama)
OLLAMA_URL   = os.getenv("OLLAMA_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "mistral")

# ── Embedding model ───────────────────────────────────────────────────────────
EMBED_MODEL = os.getenv("EMBED_MODEL", "all-MiniLM-L6-v2")

# ── Kaggle dataset ────────────────────────────────────────────────────────────
KAGGLE_DATASET = os.getenv("KAGGLE_DATASET", "snehaanbhawal/resume-dataset")

# Which categories to sample and how many per category
SAMPLE_CONFIG = {
    "INFORMATION-TECHNOLOGY": 6,
    "ENGINEERING":            4,
    "CONSULTANT":             3,
    "HR":                     3,
    "FINANCE":                2,
    "BANKING":                2,
}

# ── Skill normaliser ──────────────────────────────────────────────────────────
SKILL_NORMALISER = {
    "ms excel":         "Excel",
    "microsoft excel":  "Excel",
    "ms office":        "MS Office",
    "microsoft office": "MS Office",
    "dot net":          ".NET",
    "dotnet":           ".NET",
    "ms sql":           "SQL Server",
    "mssql":            "SQL Server",
    "sap fico":         "SAP",
    "sap hana":         "SAP",
    "tally erp":        "Tally",
    "tally erp 9":      "Tally",
}

# Job descriptions are loaded from the job_descriptions/ folder by ingest.py.
# To add or change a JD, add or edit a .txt or .pdf file in that folder.
