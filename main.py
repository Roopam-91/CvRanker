"""
main.py — Run the full CV Sorter pipeline end to end.

Usage:
    python main.py              # ingest + all scoring arms
    python main.py --wipe       # wipe data first, then full pipeline
    python main.py --skip-ingest  # skip ingest, just score + evaluate
    python main.py --only-ingest  # ingest only

Individual steps can also be run directly:
    python ingest.py [--wipe]
    python score_bm25.py
    python score_embedding.py
    python score_llm.py
    python evaluate.py

Start the UI:
    streamlit run app.py
"""

import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("main")


def main():
    parser = argparse.ArgumentParser(description="CV Sorter pipeline")
    parser.add_argument("--wipe",         action="store_true",
                        help="Wipe all data and re-index")
    parser.add_argument("--skip-ingest",  action="store_true",
                        help="Skip ingest, go straight to scoring")
    parser.add_argument("--only-ingest",  action="store_true",
                        help="Run ingest only, skip scoring")
    args = parser.parse_args()

    from storage import init_db
    init_db()

    # ── Step 1: Ingest ────────────────────────────────────────────────────────
    resumes = None
    if not args.skip_ingest:
        log.info("=" * 50)
        log.info("STEP 1: Ingest")
        log.info("=" * 50)
        from ingest import run_ingest
        resumes = run_ingest(wipe=args.wipe)
    else:
        from storage import load_all_resumes
        resumes = load_all_resumes()
        log.info("Skipped ingest. Loaded %d existing resumes.", len(resumes))

    if args.only_ingest:
        log.info("Ingest complete. Stopping as requested.")
        return

    if not resumes:
        log.error("No resumes available. Run ingest first.")
        sys.exit(1)

    # ── Step 1b: Golden resumes ───────────────────────────────────────────────
    log.info("Ensuring golden resumes exist for all JDs...")
    from ingest import generate_golden_resumes, get_model
    from storage import load_jds
    generate_golden_resumes(get_model(), load_jds())

    # ── Step 2: BM25 ─────────────────────────────────────────────────────────
    log.info("=" * 50)
    log.info("STEP 2: BM25 keyword baseline")
    log.info("=" * 50)
    from score_bm25 import run_bm25
    run_bm25(resumes)

    # ── Step 3: Embedding ─────────────────────────────────────────────────────
    log.info("=" * 50)
    log.info("STEP 3: Embedding cosine similarity")
    log.info("=" * 50)
    from score_embedding import run_embedding
    run_embedding(resumes)

    # ── Step 4: LLM ───────────────────────────────────────────────────────────
    log.info("=" * 50)
    log.info("STEP 4: Gemini LLM comparative scoring")
    log.info("=" * 50)
    from score_llm import run_llm
    run_llm(resumes)

    # ── Step 5: Evaluate ──────────────────────────────────────────────────────
    log.info("=" * 50)
    log.info("STEP 5: Evaluation")
    log.info("=" * 50)
    from evaluate import run_evaluation, GROUND_TRUTH  # noqa: E402
    if any(GROUND_TRUTH.values()):
        run_evaluation(resumes)
    else:
        log.warning(
            "GROUND_TRUTH not filled in — skipping evaluation.\n"
            "Fill in evaluate.py then run: python evaluate.py"
        )

    log.info("=" * 50)
    log.info("Pipeline complete.")
    log.info("Start UI with: streamlit run app.py")
    log.info("=" * 50)


if __name__ == "__main__":
    main()
