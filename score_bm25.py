"""
score_bm25.py — Arm 1: BM25 keyword baseline scoring.
No LLM, no embeddings. Pure keyword overlap via BM25Okapi.
This is the baseline that semantic and LLM arms should beat.

Run directly:
    python score_bm25.py
"""

import logging
import re
import sys
from typing import Optional

import pandas as pd
from rank_bm25 import BM25Okapi

from storage import init_db, load_all_resumes, save_scores, load_jds

log = logging.getLogger(__name__)


def tokenise(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9#+.]+", text.lower())


def score_bm25(
    resumes: list[dict],
    jd: dict,
) -> list[dict]:
    """
    Score all resumes against one JD using BM25.
    Returns list of {resume_id, filename, candidate_name, score, reason}
    sorted by score descending.
    """
    corpus = [
        tokenise(
            r["raw_text"] + " " +
            " ".join(r["skills"]) * 3  # boost skill weight
        )
        for r in resumes
    ]
    bm25  = BM25Okapi(corpus)
    query = tokenise(
        " ".join(jd["required_skills"]) + " " + jd["jd_text"]
    )
    raw_scores = bm25.get_scores(query)

    # Normalise to 0-10
    mn, mx = raw_scores.min(), raw_scores.max()
    scores = ((raw_scores - mn) / (mx - mn + 1e-9)) * 10

    results = []
    for r, s in zip(resumes, scores):
        matched = (
            {sk.lower() for sk in r["skills"]} &
            {sk.lower() for sk in jd["required_skills"]}
        )
        results.append({
            "resume_id":      r["resume_id"],
            "filename":       r["filename"],
            "candidate_name": r["candidate_name"],
            "score":          round(float(s), 2),
            "reason": (
                f"BM25 {s:.1f}/10. "
                f"Matched skills: {', '.join(matched) or 'none'}"
            ),
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1
    return results


def run_bm25(resumes: Optional[list[dict]] = None) -> dict[str, list[dict]]:
    """Run BM25 scoring for all JDs. Returns {jd_id: ranked_results}."""
    init_db()
    if resumes is None:
        resumes = load_all_resumes()

    if not resumes:
        log.error("No resumes found. Run ingest.py first.")
        return {}

    all_results = {}
    for jd in load_jds():
        log.info("BM25 scoring: %s", jd["title"])
        results = score_bm25(resumes, jd)
        save_scores(results, jd["jd_id"], "bm25")
        all_results[jd["jd_id"]] = results

        df = pd.DataFrame(results)[["rank", "candidate_name", "score", "reason"]]
        print(f"\n── {jd['title']} ──")
        print(df.to_string(index=False))

    return all_results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    run_bm25()
