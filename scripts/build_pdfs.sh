#!/usr/bin/env bash
# Exporte la documentation CargoTrust en PDF (docs/pdf/, < 10 Mo chacun), hors ligne.
# Moteurs essayés : pandoc + weasyprint, pandoc + Chromium headless, sinon reportlab (Python pur).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
"$PY" scripts/build_pdfs.py "$@"
