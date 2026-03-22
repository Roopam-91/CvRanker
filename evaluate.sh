#!/bin/bash
# evaluate.sh — stop any running Streamlit instance and restart the UI.
# Usage: bash evaluate.sh

cd "$(dirname "$0")"

# Stop existing Streamlit
if pkill -f "streamlit run app.py --server.headless" 2>/dev/null || pkill -f "streamlit run app.py" 2>/dev/null; then
    echo "Stopped existing Streamlit process."
    sleep 1
fi

# Activate venv
source venv/bin/activate

# Start fresh
echo "Starting Streamlit..."
streamlit run app.py --server.headless true
