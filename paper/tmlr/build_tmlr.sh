#!/usr/bin/env bash
# Build the anonymized TMLR submission PDF, supplementary ZIP, and run checks.
set -euo pipefail

export PATH="/Library/TeX/texbin:/opt/homebrew/bin:$HOME/.local/bin:$PATH"

TMLR_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$TMLR_DIR/../.." && pwd)"
DIST_DIR="$TMLR_DIR/dist"
mkdir -p "$DIST_DIR"

cd "$TMLR_DIR"
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null
bibtex main >/dev/null
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null

cp "$TMLR_DIR/main.pdf" "$DIST_DIR/signed_is_not_true_tmlr.pdf"

cd "$REPO_ROOT"
if command -v uv >/dev/null 2>&1; then
  PY_RUNNER=(uv run --extra dev python)
else
  PY_RUNNER=(python3)
fi

"${PY_RUNNER[@]}" paper/tmlr/make_anonymous_supplement.py "$DIST_DIR/signed_is_not_true_supplementary.zip"
"${PY_RUNNER[@]}" paper/tmlr/verify_submission.py \
  "$DIST_DIR/signed_is_not_true_tmlr.pdf" \
  "$DIST_DIR/signed_is_not_true_supplementary.zip"
