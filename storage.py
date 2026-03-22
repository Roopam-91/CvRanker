"""
storage.py — SQLite and ChromaDB initialisation and helpers.
All database access goes through this module.
"""

import json
import sqlite3
import logging
from pathlib import Path
from typing import Optional

import chromadb
from sentence_transformers import SentenceTransformer

from config import DB_PATH, CHROMA_DIR, EMBED_MODEL, GOLDEN_RESUMES_DIR

log = logging.getLogger(__name__)

# ── Lazy singletons ───────────────────────────────────────────────────────────
_encoder:    Optional[SentenceTransformer] = None
_chroma_col: Optional[chromadb.Collection] = None


def get_encoder() -> SentenceTransformer:
    global _encoder
    if _encoder is None:
        log.info("Loading sentence encoder: %s", EMBED_MODEL)
        _encoder = SentenceTransformer(EMBED_MODEL)
    return _encoder


def get_chroma_col() -> chromadb.Collection:
    global _chroma_col
    if _chroma_col is None:
        client = chromadb.PersistentClient(path=CHROMA_DIR)
        _chroma_col = client.get_or_create_collection(
            "resumes", metadata={"hnsw:space": "cosine"})
    return _chroma_col


# ── SQLite schema ─────────────────────────────────────────────────────────────
def init_db() -> None:
    """Create tables if they don't exist."""
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS resumes (
            resume_id      TEXT PRIMARY KEY,
            filename       TEXT,
            candidate_name TEXT,
            skills         TEXT,
            years_exp      INTEGER,
            role_category  TEXT,
            summary        TEXT,
            raw_text       TEXT,
            indexed_at     TEXT
        );
        CREATE TABLE IF NOT EXISTS score_cache (
            resume_id  TEXT,
            jd_id      TEXT,
            arm        TEXT,
            score      REAL,
            reason     TEXT,
            PRIMARY KEY (resume_id, jd_id, arm)
        );
        CREATE TABLE IF NOT EXISTS job_descriptions (
            jd_id          TEXT PRIMARY KEY,
            title          TEXT,
            jd_text        TEXT,
            required_skills TEXT,
            min_years      INTEGER
        );
        CREATE TABLE IF NOT EXISTS golden_resumes (
            jd_id      TEXT PRIMARY KEY,
            file_path  TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS file_hashes (
            file_path  TEXT PRIMARY KEY,
            file_type  TEXT,
            hash       TEXT,
            indexed_at TEXT
        );
    """)
    conn.commit()
    conn.close()
    log.info("SQLite initialised: %s", DB_PATH)


# ── Resume helpers ────────────────────────────────────────────────────────────
def get_existing_ids() -> set:
    conn = sqlite3.connect(DB_PATH)
    ids  = {r[0] for r in conn.execute("SELECT resume_id FROM resumes")}
    conn.close()
    return ids


def save_resume(rid: str, fname: str, extracted: dict, raw: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """INSERT OR REPLACE INTO resumes
           (resume_id,filename,candidate_name,skills,years_exp,
            role_category,summary,raw_text,indexed_at)
           VALUES(?,?,?,?,?,?,?,?,datetime('now'))""",
        (
            rid, fname,
            extracted.get("candidate_name", "Unknown"),
            json.dumps(extracted.get("skills", [])),
            extracted.get("years_exp", 0),
            extracted.get("role_category", "other"),
            extracted.get("summary", ""),
            raw[:5000],
        )
    )
    conn.commit()
    conn.close()


def save_to_chroma(rid: str, fname: str, extracted: dict, raw: str) -> None:
    col = get_chroma_col()
    enc = get_encoder()

    embed_text = (
        f"Name: {extracted.get('candidate_name', '')}\n"
        f"Skills: {', '.join(extracted.get('skills', []))}\n"
        f"Exp: {extracted.get('years_exp', 0)}yr "
        f"{extracted.get('role_category', '')}\n"
        f"Summary: {extracted.get('summary', '')}\n"
        f"{raw[:800]}"
    )
    emb = enc.encode([embed_text])[0].tolist()
    col.upsert(
        ids=[rid],
        documents=[embed_text],
        embeddings=[emb],
        metadatas=[{
            "filename":       fname,
            "candidate_name": extracted.get("candidate_name", "Unknown"),
            "role_category":  extracted.get("role_category", "other"),
            "years_exp":      str(extracted.get("years_exp", 0)),
            "skills_str":     " ".join(extracted.get("skills", [])),
        }]
    )


def load_all_resumes() -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT resume_id,filename,candidate_name,skills,"
        "years_exp,role_category,summary,raw_text FROM resumes"
    ).fetchall()
    conn.close()
    return [{
        "resume_id":      r[0],
        "filename":       r[1],
        "candidate_name": r[2],
        "skills":         json.loads(r[3]),
        "years_exp":      r[4],
        "role_category":  r[5],
        "summary":        r[6],
        "raw_text":       r[7],
    } for r in rows]


# ── Score cache helpers ───────────────────────────────────────────────────────
def save_scores(scores: list[dict], jd_id: str, arm: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    for s in scores:
        conn.execute(
            """INSERT OR REPLACE INTO score_cache
               (resume_id,jd_id,arm,score,reason) VALUES(?,?,?,?,?)""",
            (s["resume_id"], jd_id, arm, s["score"], s.get("reason", ""))
        )
    conn.commit()
    conn.close()


def load_scores(jd_id: str, arm: str) -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT resume_id,score,reason FROM score_cache "
        "WHERE jd_id=? AND arm=?",
        (jd_id, arm)
    ).fetchall()
    conn.close()
    return [{"resume_id": r[0], "score": r[1], "reason": r[2]}
            for r in rows]


# ── JD helpers ────────────────────────────────────────────────────────────────
def save_jds(jds: list[dict]) -> None:
    conn = sqlite3.connect(DB_PATH)
    for jd in jds:
        conn.execute(
            """INSERT OR REPLACE INTO job_descriptions
               (jd_id,title,jd_text,required_skills,min_years)
               VALUES(?,?,?,?,?)""",
            (jd["jd_id"], jd["title"], jd["jd_text"].strip(),
             json.dumps(jd["required_skills"]), jd["min_years"])
        )
    conn.commit()
    conn.close()


def load_jds() -> list[dict]:
    """Load all job descriptions from the database."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT jd_id,title,jd_text,required_skills,min_years "
        "FROM job_descriptions"
    ).fetchall()
    conn.close()
    return [{
        "jd_id":           r[0],
        "title":           r[1],
        "jd_text":         r[2],
        "required_skills": json.loads(r[3]),
        "min_years":       r[4],
    } for r in rows]


# ── Golden resume helpers ─────────────────────────────────────────────────────
def save_golden_resume(jd_id: str, content: str) -> str:
    """Write golden resume text to file and persist the path in DB."""
    file_path = GOLDEN_RESUMES_DIR / f"{jd_id}.txt"
    file_path.write_text(content, encoding="utf-8")
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """INSERT OR REPLACE INTO golden_resumes (jd_id, file_path, created_at)
           VALUES (?, ?, datetime('now'))""",
        (jd_id, str(file_path))
    )
    conn.commit()
    conn.close()
    return str(file_path)


def load_golden_resume(jd_id: str) -> Optional[str]:
    """Return golden resume text for a JD, or None if not generated yet."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT file_path FROM golden_resumes WHERE jd_id = ?", (jd_id,)
    ).fetchone()
    conn.close()
    if row is None:
        return None
    return Path(row[0]).read_text(encoding="utf-8")


def golden_resume_exists(jd_id: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT 1 FROM golden_resumes WHERE jd_id = ?", (jd_id,)
    ).fetchone()
    conn.close()
    return row is not None


# ── File hash helpers ─────────────────────────────────────────────────────────
def get_file_hash(file_path: str) -> Optional[str]:
    """Return stored hash for a file path, or None if not yet indexed."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT hash FROM file_hashes WHERE file_path = ?", (file_path,)
    ).fetchone()
    conn.close()
    return row[0] if row else None


def save_file_hash(file_path: str, file_type: str, hash_val: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """INSERT OR REPLACE INTO file_hashes (file_path, file_type, hash, indexed_at)
           VALUES (?, ?, ?, datetime('now'))""",
        (file_path, file_type, hash_val)
    )
    conn.commit()
    conn.close()


def wipe_all() -> None:
    """Delete all data — use for re-indexing from scratch."""
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        DELETE FROM resumes;
        DELETE FROM score_cache;
        DELETE FROM job_descriptions;
    """)
    conn.commit()
    conn.close()

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    try:
        client.delete_collection("resumes")
    except Exception:
        pass
    global _chroma_col
    _chroma_col = client.get_or_create_collection(
        "resumes", metadata={"hnsw:space": "cosine"})
    log.info("All data wiped.")
