"""Tests for TMLR LaTeX table parity and anonymized supplement packaging."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
TMLR_DIR = REPO_ROOT / "paper" / "tmlr"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_tmlr_tables_match_frozen_report() -> None:
    verify = _load_module("verify_submission", TMLR_DIR / "verify_submission.py")
    errors = verify.verify_tables(REPO_ROOT / "report" / "REPORT.md", TMLR_DIR / "main.tex")
    assert errors == []


def test_tmlr_latex_source_has_no_identity_leaks() -> None:
    verify = _load_module("verify_submission", TMLR_DIR / "verify_submission.py")
    main_tex = (TMLR_DIR / "main.tex").read_text(encoding="utf-8")
    assert "\\usepackage{tmlr}" in main_tex
    assert not re.search(r"^\s*\\usepackage\[(?:accepted|preprint)\]\{tmlr\}", main_tex, re.M)
    matches = verify.LEAK_PATTERN.findall(main_tex)
    assert matches == []
