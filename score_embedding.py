"""
score_embedding.py — Arm 2: Sentence-BERT embedding cosine similarity.
No LLM. Captures semantic meaning beyond keyword overlap.

Run directly:
    python score_embedding.py
"""

import logging
import sys
from typing import Optional

import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

from storage import init_db, load_all_resumes, save_scores, get_encoder, load_jds

log = logging.getLogger(__name__)


def resume_to_text(r: dict) -> str:
    return (
        f"Candidate: {r['candidate_name']}\n"
        f"Skills: {', '.join(r['skills'])}\n"
        f"Experience: {r['years_exp']} years as {r['role_category']}\n"
        f"Summary: {r['summary']}\n"
        f"{r['raw_text'][:600]}"
    )


def jd_to_text(jd: dict) -> str:
    # Limit jd_text to 300 chars — all-MiniLM-L6-v2 has a 256-token limit.
    # Long JDs (e.g. with company boilerplate) push the actual requirements
    # beyond the cutoff. required_skills (Gemini-extracted) carry the signal.
    return (
        f"Job: {jd['title']}\n"
        f"Required skills: {', '.join(jd['required_skills'])}\n"
        f"Description: {jd['jd_text'][:300]}"
    )


def score_embedding(
    resumes: list[dict],
    jd: dict,
) -> list[dict]:
    """
    Score all resumes against one JD using cosine similarity.
    Returns list sorted by score descending.
    """
    encoder  = get_encoder()
    jd_text  = jd_to_text(jd)
    jd_embed = encoder.encode([jd_text])

    results = []
    for r in resumes:
        r_text  = resume_to_text(r)
        r_embed = encoder.encode([r_text])
        sim     = cosine_similarity(jd_embed, r_embed)[0][0]
        score   = round(float(sim) * 10, 2)

        matched = (
            {s.lower() for s in r["skills"]} &
            {s.lower() for s in jd["required_skills"]}
        )
        results.append({
            "resume_id":      r["resume_id"],
            "filename":       r["filename"],
            "candidate_name": r["candidate_name"],
            "score":          score,
            "reason": (
                f"Semantic similarity {score:.1f}/10. "
                f"Matched: {', '.join(matched) or 'none'}"
            ),
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1
    return results


def run_embedding(
    resumes: Optional[list[dict]] = None,
) -> dict[str, list[dict]]:
    """Run embedding scoring for all JDs."""
    init_db()
    if resumes is None:
        resumes = load_all_resumes()

    if not resumes:
        log.error("No resumes found. Run ingest.py first.")
        return {}

    all_results = {}
    for jd in load_jds():
        log.info("Embedding scoring: %s", jd["title"])
        results = score_embedding(resumes, jd)
        save_scores(results, jd["jd_id"], "embedding")
        all_results[jd["jd_id"]] = results

        df = pd.DataFrame(results)[["rank","candidate_name","score","reason"]]
        print(f"\n── {jd['title']} ──")
        print(df.to_string(index=False))

    return all_results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    run_embedding()
