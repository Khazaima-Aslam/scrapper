#!/usr/bin/env bash
# Opens LeadFinder in your browser (macOS / Linux).
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi
streamlit run app.py
