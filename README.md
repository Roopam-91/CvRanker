# CV Sorter — CS[02] Capstone

Three-arm ablation: BM25 keyword baseline vs embedding cosine similarity vs Gemini LLM comparative ranking.

---

## Setup

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate        # Mac/Linux
# venv\Scripts\activate         # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Add your Gemini API key
cp .env.example .env
# Edit .env → set GEMINI_API_KEY=AIza...your key...
```

Get your Gemini API key at: https://aistudio.google.com/app/apikey

---

## Folder structure

```
CvRanker/
├── job_descriptions/      # one .txt or .pdf file per job description
│   ├── jd_it.txt
│   ├── jd_consultant.txt
│   └── jd_hr.txt
├── resumes/               # drop additional resume files here (.txt or .pdf)
├── data/                  # created automatically
│   ├── capstone.db        # SQLite — resumes, scores, JDs, file hashes
│   ├── chroma/            # ChromaDB vector store
│   └── charts/            # evaluation charts
├── config.py              # paths, model name, sampling config
├── ingest.py              # data ingestion pipeline
├── storage.py             # SQLite + ChromaDB helpers
├── score_bm25.py          # Arm 1: BM25 keyword baseline
├── score_embedding.py     # Arm 2: sentence-BERT cosine similarity
├── score_llm.py           # Arm 3: Gemini comparative ranking
├── evaluate.py            # Spearman correlation + charts
├── app.py                 # Streamlit UI
└── main.py                # full pipeline runner
```

---

## How to add a Job Description

1. Copy `job_descriptions/_template.txt`, rename it (without the leading `_`), and fill in your details.
2. The filename stem becomes the `jd_id` — e.g. `jd_data_engineer.txt` → `jd_id = jd_data_engineer`.
3. Write the job description as free-form text. Gemini will extract the title, required skills, and minimum years from it automatically.
4. Run `python ingest.py` (or `python main.py`). Only new or changed files are re-indexed — unchanged files are skipped via SHA-256 hash check.

**Example file** (`job_descriptions/jd_data_engineer.txt`):
```
Data Engineer

We are looking for a Data Engineer to build and maintain our data pipelines.
Required: Python, SQL, Apache Spark, Airflow, AWS or GCP.
Experience with data modelling, ETL design, and dbt preferred.
Minimum 3 years of experience.
```

---

## How to add Resumes

The default dataset is the Kaggle resume dataset (`snehaanbhawal/resume-dataset`), sampled per `SAMPLE_CONFIG` in `config.py`.

To index **additional resumes**:

1. Drop `.txt` or `.pdf` resume files into the `resumes/` folder.
2. Run `python ingest.py`. New and changed files are indexed; unchanged files are skipped.

Both sources are combined — Kaggle resumes and folder resumes are treated identically after ingestion.

---

## Run

### Full pipeline (recommended first run)
```bash
python main.py
```

### Individual steps
```bash
python ingest.py              # ingest JDs + Kaggle data + resumes/ folder
python ingest.py --wipe       # wipe all data and re-index from scratch
python score_bm25.py          # Arm 1: BM25 keyword baseline
python score_embedding.py     # Arm 2: semantic cosine similarity
python score_llm.py           # Arm 3: Gemini comparative ranking
python evaluate.py            # Spearman correlation + charts
```

### Streamlit UI
```bash
streamlit run app.py
# Opens at http://localhost:8501
```

---

## Ground Truth (required for evaluation)

After running `python ingest.py`, a summary table prints showing all indexed resumes. Read this table and manually rank the resumes per JD — best fit first.

Open `evaluate.py` and fill in `GROUND_TRUTH`:

```python
GROUND_TRUTH = {
    "jd_it": [
        "46260230_INFORMATION-TECHNOLOGY.txt",   # rank 1 (best IT fit)
        "14789139_INFORMATION-TECHNOLOGY.txt",   # rank 2
        # ... all resume filenames in your preferred order
    ],
    "jd_consultant": [...],
    "jd_hr":         [...],
}
```

Then run `python evaluate.py` to see the Spearman correlation table.

---

## Customisation

**Change which Kaggle categories to sample** — edit `SAMPLE_CONFIG` in `config.py`

**Change model** — edit `GEMINI_MODEL` in `config.py` or set in `.env`
- Stable options: `gemini-2.0-flash-001`, `gemini-2.0-flash`
- Latest: `gemini-2.5-pro`

**Re-index from scratch**:
```bash
python ingest.py --wipe
```

---

## Hash-based change detection

Every JD file and resume file is SHA-256 hashed on ingest. The hash is stored in SQLite (`file_hashes` table). On subsequent runs:
- If the hash is unchanged → file is skipped.
- If the file is new or its content has changed → it is re-indexed.

This applies to both `job_descriptions/` and `resumes/` folder files. Kaggle resumes use a separate ID-based deduplication.

---

## Future: GCS + Airflow

The folder structure maps directly to GCS bucket prefixes:

| Local | GCS |
|-------|-----|
| `job_descriptions/` | `gs://your-bucket/job_descriptions/` |
| `resumes/` | `gs://your-bucket/resumes/` |

`ingest_jds_from_folder()` and `ingest_resumes_from_folder()` in `ingest.py` swap `Path.glob()` for `gcs_client.list_blobs()`. The hash check, Gemini extraction, and downstream scoring pipeline stay identical. Each ingest function becomes an Airflow task in a DAG.
