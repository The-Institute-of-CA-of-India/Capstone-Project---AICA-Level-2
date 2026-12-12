#!/usr/bin/env bash
# Sahakar Audit Grade v1.0.2 - Linux/macOS launcher (Windows users: double-click launch.bat)
set -e; cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || { echo "Python 3.11+ required"; exit 1; }
[ -d .venv ] || $PY -m venv .venv
. .venv/bin/activate
python -c "import streamlit, pandas, openpyxl, docx, pdfplumber, plotly, anthropic, pytest" 2>/dev/null || pip install -r requirements.txt
[ "$1" = "--test" ] && python -m pytest tests -q
exec python -m streamlit run app.py --browser.gatherUsageStats false
