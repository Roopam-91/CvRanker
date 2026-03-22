#!/bin/bash
# ingestion.sh — run the full ingestion pipeline (JDs + resumes + scoring).
# Usage: bash ingestion.sh
#        bash ingestion.sh --wipe    # wipe all data and re-index from scratch

cd "$(dirname "$0")"

source venv/bin/activate

echo "Starting ingestion..."
python ingest.py "$@"
