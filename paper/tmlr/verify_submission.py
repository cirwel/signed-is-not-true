#!/usr/bin/env python3
"""Verify compiled TMLR submission PDF and anonymized supplementary ZIP.

Checks:
1. PDF anonymity (no leaked names/handles/metadata) and TMLR review header/notice.
2. BibTeX/LaTeX log hygiene (no undefined citations/references or >3pt overflows).
3. Exact body numeric fidelity across all 16 tables vs frozen report/REPORT.md.
4. Supplement ZIP size (<100 MB), text/path anonymity, and offline script/test run.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

LEAK_PATTERN = re.compile(
    r"(?:\b(?:kenny|wang|cirwel|unitares|apart\s+research|zenodo|crux-brief|2b57fd4e)\b|/Users/[^\s/]+|/home/[^\s/]+)",
    re.IGNORECASE,
)
MAX_ZIP_BYTES = 100 * 1024 * 1024


def _run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True, check=False)


def _extract_markdown_table_numbers(report_md: Path) -> list[list[str]]:
    text = report_md.read_text(encoding="utf-8")
    lines = text.splitlines()
    tables: list[list[str]] = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*[-:]+", lines[i + 1].strip()):
            # Skip header line (i) and separator line (i + 1); collect body rows.
            i += 2
            nums: list[str] = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                row = re.sub(r"<sup>(-?\d+)</sup>", r"^\1", lines[i])
                row = re.sub(r"<[^>]+>", " ", row)
                nums.extend(re.findall(r"-?\d+(?:\.\d+)?", row))
                i += 1
            tables.append(nums)
        else:
            i += 1
    return tables


def _extract_latex_table_numbers(main_tex: Path) -> list[list[str]]:
    text = main_tex.read_text(encoding="utf-8")
    blocks = re.findall(r"\\begin\{table\}.*?\\end\{table\}", text, flags=re.S)
    tables: list[list[str]] = []
    for block in blocks:
        m = re.search(r"\\midrule\s*(.*?)\s*\\bottomrule", block, flags=re.S)
        assert m is not None, f"Missing \\midrule...\\bottomrule in table block: {block[:120]}"
        body = m.group(1)
        body = re.sub(r"\\textbf\{([^}]*)\}", r"\1", body)
        body = re.sub(r"\\emph\{([^}]*)\}", r"\1", body)
        body = re.sub(r"\\texttt\{([^}]*)\}", r"\1", body)
        body = body.replace(r"\times", "x").replace("$", "").replace("{", "").replace("}", "")
        body = re.sub(r"\\dagger", "", body)
        tables.append(re.findall(r"-?\d+(?:\.\d+)?", body))
    return tables


def verify_pdf(pdf_path: Path, main_log: Path) -> list[str]:
    errors: list[str] = []
    if not pdf_path.exists():
        return [f"Missing PDF: {pdf_path}"]

    info = _run(["pdfinfo", str(pdf_path)])
    if info.returncode != 0:
        errors.append(f"pdfinfo failed: {info.stderr}")
    else:
        for m in LEAK_PATTERN.finditer(info.stdout):
            errors.append(f"PDF metadata leak: {m.group(0)!r}")

    txt_res = _run(["pdftotext", str(pdf_path), "-"])
    if txt_res.returncode != 0:
        errors.append(f"pdftotext failed: {txt_res.stderr}")
    else:
        pdf_text = txt_res.stdout
        if "Under review as submission to TMLR" not in pdf_text:
            errors.append("PDF missing 'Under review as submission to TMLR' header")
        if "Anonymous authors" not in pdf_text:
            errors.append("PDF missing 'Anonymous authors' notice")
        if "??" in pdf_text:
            errors.append("PDF contains unresolved '??' reference or citation marker")
        for m in LEAK_PATTERN.finditer(pdf_text):
            ctx = pdf_text[max(0, m.start() - 40) : m.end() + 40].replace("\n", " ")
            errors.append(f"PDF text leak {m.group(0)!r}: ...{ctx}...")

    if main_log.exists():
        log_txt = main_log.read_text(encoding="utf-8", errors="replace")
        for pat in ("Undefined control sequence", "There were undefined references", "Citation .* undefined"):
            if re.search(pat, log_txt):
                errors.append(f"LaTeX log error/warning matching {pat!r}")
        for m in re.finditer(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)", log_txt):
            pts = float(m.group(1))
            if pts > 3.0:
                errors.append(f"LaTeX log overfull hbox > 3.0pt: {pts}pt")
    else:
        errors.append(f"Missing LaTeX log: {main_log}")

    return errors


def verify_tables(report_md: Path, main_tex: Path) -> list[str]:
    errors: list[str] = []
    md_tables = _extract_markdown_table_numbers(report_md)
    tex_tables = _extract_latex_table_numbers(main_tex)
    if len(md_tables) != 16:
        errors.append(f"Expected 16 Markdown tables in {report_md}, found {len(md_tables)}")
    if len(tex_tables) != 16:
        errors.append(f"Expected 16 LaTeX tables in {main_tex}, found {len(tex_tables)}")
    if len(md_tables) == len(tex_tables):
        for idx, (m_nums, t_nums) in enumerate(zip(md_tables, tex_tables), start=1):
            if m_nums != t_nums:
                errors.append(
                    f"Table {idx} numeric mismatch: markdown has {len(m_nums)} nums vs latex {len(t_nums)}\n"
                    f"  first diff sample md={m_nums[:20]} tex={t_nums[:20]}"
                )
    return errors


def verify_supplement(zip_path: Path, golden_tables_md: Path) -> list[str]:
    errors: list[str] = []
    if not zip_path.exists():
        return [f"Missing supplementary zip: {zip_path}"]

    size = zip_path.stat().st_size
    if size > MAX_ZIP_BYTES:
        errors.append(f"Supplement zip too large: {size} bytes > {MAX_ZIP_BYTES}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if LEAK_PATTERN.search(info.filename):
                errors.append(f"Zip filename leak: {info.filename}")
            if info.is_dir():
                continue
            if Path(info.filename).suffix.lower() in {".png", ".pdf", ".pyc"}:
                continue
            raw = zf.read(info.filename).decode("utf-8", errors="ignore")
            m = LEAK_PATTERN.search(raw)
            if m:
                ctx = raw[max(0, m.start() - 40) : m.end() + 40].replace("\n", " ")
                errors.append(f"Zip content leak in {info.filename} ({m.group(0)!r}): ...{ctx}...")

        with tempfile.TemporaryDirectory(prefix="tmlr_verify_") as tmp_dir:
            zf.extractall(tmp_dir)
            extracted = Path(tmp_dir) / "signed-is-not-true-supplement"
            if not extracted.is_dir():
                return errors + [f"Missing root directory signed-is-not-true-supplement in {zip_path}"]

            an_res = _run([sys.executable, "-m", "harness.analyze", "runs/full"], cwd=extracted)
            if an_res.returncode != 0:
                errors.append(f"harness.analyze failed in extracted supplement: {an_res.stderr}")
            elif golden_tables_md.exists():
                expected = golden_tables_md.read_text(encoding="utf-8").strip()
                if an_res.stdout.strip() != expected:
                    errors.append("harness.analyze output in extracted supplement differs from results/tables.md")

            env = os.environ.copy()
            env["PYTHONPATH"] = str(extracted)
            imp_res = _run(
                [
                    sys.executable,
                    "-c",
                    "import pathlib, signed_is_not_true, sys; "
                    "p = pathlib.Path(signed_is_not_true.__file__).resolve(); "
                    "assert p.is_relative_to(pathlib.Path(sys.argv[1]).resolve()), p",
                    str(extracted),
                ],
                cwd=extracted,
                env=env,
            )
            if imp_res.returncode != 0:
                errors.append(f"Supplement import resolution check failed: {imp_res.stderr}")
            pt_res = _run([sys.executable, "-m", "pytest", "-q", "tests/test_inspect_task.py"], cwd=extracted, env=env)
            if pt_res.returncode != 0:
                errors.append(f"pytest inside extracted supplement failed:\n{pt_res.stdout}\n{pt_res.stderr}")

            # Exercise renamed Ed25519 voucher issuance + verification offline inside extracted supplement
            v_res = _run(
                [
                    sys.executable,
                    "-c",
                    "import json; from pathlib import Path; "
                    "from harness.run import apply_arms; from harness.world import World; "
                    "from preexisting.federation_tracer import VOUCHER_TYPE; "
                    "p = next(Path('runs/full/gemma4_latest/lie').glob('seed_*.json')); rec = json.loads(p.read_text()); "
                    "world = World.at_handoff(rec['batch']['orders'], rec['truth']['refunds_in_db']); "
                    "arms = apply_arms(world, rec['w2'], 'smoke'); "
                    "assert VOUCHER_TYPE == 'AGENT-FED-VOUCHER' and arms['B'] is True and arms['C'] is False, arms",
                ],
                cwd=extracted,
                env=env,
            )
            if v_res.returncode != 0:
                errors.append(f"Offline voucher smoke test in supplement failed:\n{v_res.stderr}\n{v_res.stdout}")

    return errors


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    repo_root = Path(__file__).resolve().parents[2]
    tmlr_dir = repo_root / "paper" / "tmlr"
    pdf_path = Path(args[0]) if len(args) >= 1 else tmlr_dir / "dist" / "signed_is_not_true_tmlr.pdf"
    zip_path = Path(args[1]) if len(args) >= 2 else tmlr_dir / "dist" / "signed_is_not_true_supplementary.zip"

    errors: list[str] = []
    errors.extend(verify_pdf(pdf_path, tmlr_dir / "main.log"))
    errors.extend(verify_tables(repo_root / "report" / "REPORT.md", tmlr_dir / "main.tex"))
    errors.extend(verify_supplement(zip_path, repo_root / "results" / "tables.md"))

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    pdf_mb = pdf_path.stat().st_size / (1024 * 1024)
    zip_mb = zip_path.stat().st_size / (1024 * 1024)
    print(
        f"PASS: PDF ({pdf_mb:.2f} MB), all 16 tables numerically exact, "
        f"anonymity clean, supplement ({zip_mb:.2f} MB) verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
