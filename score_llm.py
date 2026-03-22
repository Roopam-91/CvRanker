"""
score_llm.py — Arm 3: LLM-based candidate scoring.
Supports two providers, controlled by LLM_PROVIDER in .env:
  - gemini  (default): Gemini API via google-generativeai
  - ollama:            Local model via Ollama's OpenAI-compatible API

Run directly:
    python score_llm.py
"""

import json
import logging
import re
import sys
import time
from typing import Optional

import pandas as pd

from config import LLM_PROVIDER, GEMINI_API_KEY, GEMINI_MODEL, OLLAMA_URL, OLLAMA_MODEL
from storage import init_db, load_all_resumes, save_scores, load_golden_resume, load_jds

log = logging.getLogger(__name__)

SCORE_PROMPT = """You are a senior technical recruiter evaluating a candidate against an ideal profile.

IDEAL CANDIDATE PROFILE:
{golden_resume}

CANDIDATE PROFILE:
Filename: {filename}
Name: {candidate_name}
Skills: {skills}
Experience: {years_exp} years | {role_category}
Summary: {summary}

Score this candidate against the ideal profile on a scale of 0.0 to 10.0.
- Skills marked [critical] in the ideal profile carry the most weight.
- Skills marked [required] are important but not disqualifying if absent.
- Skills marked [preferred] are nice-to-have.

Respond ONLY as valid JSON (no markdown):
{{
  "score": 7.5,
  "fit": "one sentence on strongest alignment with the ideal profile",
  "gaps": "one sentence on most significant gap vs the ideal profile"
}}"""


def get_model():
    """Return a model handle based on LLM_PROVIDER."""
    if LLM_PROVIDER == "ollama":
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("openai package required for Ollama: pip install openai")
        log.info("Using Ollama provider — model: %s  url: %s", OLLAMA_MODEL, OLLAMA_URL)
        return OpenAI(base_url=OLLAMA_URL, api_key="ollama")

    # Default: Gemini
    import google.generativeai as genai
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not set in .env")
    genai.configure(api_key=GEMINI_API_KEY)
    log.info("Using Gemini provider — model: %s", GEMINI_MODEL)
    return genai.GenerativeModel(GEMINI_MODEL)


def _call_gemini(model, prompt: str) -> str:
    resp = model.generate_content(prompt, request_options={"timeout": 60})
    return resp.text


def _call_ollama(client, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        timeout=120,
    )
    return resp.choices[0].message.content


def _score_one(model, resume: dict, golden_resume: str) -> dict:
    """Score a single candidate against the golden resume. Returns score dict."""
    prompt = SCORE_PROMPT.format(
        golden_resume=golden_resume,
        filename=resume["filename"],
        candidate_name=resume["candidate_name"],
        skills=", ".join(resume["skills"]),
        years_exp=resume["years_exp"],
        role_category=resume["role_category"],
        summary=resume["summary"] or "N/A",
    )
    try:
        raw_text = _call_ollama(model, prompt) if LLM_PROVIDER == "ollama" else _call_gemini(model, prompt)
        raw      = re.sub(r"^```(?:json)?|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
        result   = json.loads(raw)
        return {
            "resume_id":      resume["resume_id"],
            "filename":       resume["filename"],
            "candidate_name": resume["candidate_name"],
            "score":          round(float(result["score"]), 2),
            "reason":         f"Fit: {result['fit']} | Gaps: {result['gaps']}",
        }
    except (json.JSONDecodeError, KeyError, ValueError):
        log.warning("Non-JSON response for %s — using fallback", resume["filename"])
    except Exception as e:
        log.warning("LLM error for %s: %s — using fallback", resume["filename"], e)

    return {
        "resume_id":      resume["resume_id"],
        "filename":       resume["filename"],
        "candidate_name": resume["candidate_name"],
        "score":          5.0,
        "reason":         "Fit: N/A | Gaps: N/A",
    }


def score_llm(
    model,
    resumes: list[dict],
    jd: dict,
) -> list[dict]:
    """
    Score all resumes against one JD using the pre-generated golden resume.
    Each candidate is scored independently — absolute, pool-size-agnostic.
    """
    golden_resume = load_golden_resume(jd["jd_id"])
    if golden_resume is None:
        log.error(
            "No golden resume found for JD '%s'. Run ingest first.", jd["jd_id"]
        )
        raise RuntimeError(f"Missing golden resume for {jd['jd_id']}")

    scored = []
    for i, resume in enumerate(resumes):
        log.info(
            "  [%d/%d] Scoring: %s",
            i + 1, len(resumes), resume["candidate_name"]
        )
        result = _score_one(model, resume, golden_resume)
        scored.append(result)
        if i < len(resumes) - 1:
            time.sleep(1)

    scored.sort(key=lambda x: x["score"], reverse=True)
    for rank, item in enumerate(scored, 1):
        item["rank"] = rank

    return scored


import os
TOP_MATCH_THRESHOLD  = float(os.getenv("TOP_MATCH_THRESHOLD", 7.0))
BELOW_PAR_THRESHOLD  = float(os.getenv("BELOW_PAR_THRESHOLD", 5.0))


def _print_results(title: str, results: list[dict]) -> None:
    print(f"\n{'═' * 70}")
    print(f"  {title}")
    print(f"{'═' * 70}")

    top     = [r for r in results if r["score"] >= TOP_MATCH_THRESHOLD]
    all_low = all(r["score"] < BELOW_PAR_THRESHOLD for r in results)

    for r in results:
        score_str = f"{r['score']:.1f}/10"
        marker    = "  ★ TOP MATCH" if r["score"] >= TOP_MATCH_THRESHOLD else ""
        print(f"  #{r['rank']:>2}  {score_str}  {r['candidate_name']:<25}{marker}")
        print(f"       {r['reason']}")
        print()

    if top:
        print(f"  → {len(top)} top match(es) at or above {TOP_MATCH_THRESHOLD}/10: "
              f"{', '.join(r['candidate_name'] for r in top)}")
    if all_low:
        print(f"\n  ⚠ No strong candidates — all scores below {BELOW_PAR_THRESHOLD}/10.")
        print(f"    Consider revising the JD or expanding the candidate pool.")

    print(f"{'═' * 70}\n")


def run_llm(
    resumes: Optional[list[dict]] = None,
) -> dict[str, list[dict]]:
    """Run LLM scoring for all JDs."""
    init_db()
    if resumes is None:
        resumes = load_all_resumes()

    if not resumes:
        log.error("No resumes found. Run ingest.py first.")
        return {}

    model       = get_model()
    all_results = {}

    jds = load_jds()
    for i, jd in enumerate(jds):
        log.info("LLM scoring: %s (%d/%d)",
                 jd["title"], i+1, len(jds))

        results = score_llm(model, resumes, jd)
        save_scores(results, jd["jd_id"], "llm")
        all_results[jd["jd_id"]] = results

        _print_results(jd["title"], results)

        if i < len(jds) - 1:
            time.sleep(2)

    return all_results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    run_llm()
