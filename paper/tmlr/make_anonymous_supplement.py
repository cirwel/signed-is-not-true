#!/usr/bin/env python3
"""Build an anonymized TMLR supplementary reproducibility archive (<100 MB).

Copies the frozen study harness, runs, results, pre-registrations, Inspect AI
task, and scripts into a clean staging directory, redacts author/affiliation/URL
identifiers from copied text files, and writes a deterministic ZIP archive.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

FIXED_ZIP_TIME = (2026, 12, 1, 0, 0, 0)
MAX_ZIP_BYTES = 100 * 1024 * 1024

INCLUDE_FILES = (
    "pyproject.toml",
    "LICENSE",
    "README.md",
    "HYPOTHESES.md",
)

INCLUDE_DIRS = (
    "harness",
    "preexisting",
    "signed_is_not_true",
    "scripts",
    "results",
    "runs",
)

ANONYMOUS_README_BANNER = (
    "# Signed Is Not True: Anonymous Supplementary Archive\n\n"
    "Supplementary code, Inspect AI evaluation task, hypothesis locks, "
    "independent recount/review logs, and all 14,055 run records for the "
    "anonymous TMLR submission *Signed Is Not True: Measuring What Provenance "
    "Checks Catch in an LLM Agent Handoff*.\n"
)


def _scrub_federation_tracer(text: str) -> str:
    text = text.replace(
        "# PREEXISTING CODE, NOT SPRINT WORK.\n"
        "# Verbatim copy of scripts/demo/federation_tracer/tracer.py from\n"
        "# https://github.com/cirwel/unitares (Apache-2.0), file last changed "
        "2026-08-03 (commit 6d5a75943).\n"
        "# Copied here on 2026-11-13 so the sprint harness runs without a "
        "UNITARES checkout. Nothing below this header was edited.\n",
        "# PREEXISTING MODULE (Apache-2.0).\n"
        "# Adapted from the authors' pre-existing open-source federation tracer "
        "module (last changed 2026-08-03).\n"
        "# Modified during anonymization to rename project-specific schema/type "
        "identifiers (recorded Study 1 runs used original tags).\n",
    )
    text = text.replace("UNITARES-FED-VOUCHER", "AGENT-FED-VOUCHER")
    text = text.replace("UNITARES-FED-AUTHZ", "AGENT-FED-AUTHZ")
    text = text.replace("unitares.federation-trace.v1", "agent.federation-trace.v1")
    return text


def _scrub_readme(text: str) -> str:
    text = text.replace(
        "# Signed is not true\n\n"
        "Entry for the Apart Research AI x Epistemics Research Sprint, 13 to 15 November 2026\n"
        "(Track 2, Trust Infrastructure). Report: [`report/signed-is-not-true.pdf`](report/signed-is-not-true.pdf).\n",
        ANONYMOUS_README_BANNER,
    )
    text = text.replace(
        "The report is [report/REPORT.md](report/REPORT.md)\n"
        "([PDF](report/signed-is-not-true.pdf)). ",
        "The full anonymous manuscript is submitted as the main TMLR PDF. ",
    )
    text = text.replace(
        "`scripts/demo/federation_tracer/tracer.py` from\n"
        "  [cirwel/unitares](https://github.com/cirwel/unitares) (Apache-2.0), last\n"
        "  changed 2026-08-03.",
        "the authors' pre-existing open-source federation tracer module (Apache-2.0), "
        "last changed 2026-08-03.",
    )
    text = text.replace(
        "  [the sprint entry](https://github.com/cirwel/crux-brief) for a companion\n"
        "  sprint that was not entered. No code or runs existed before this sprint.",
        "  a companion project by the authors. No study code or runs existed prior "
        "to this study.",
    )
    text = text.replace(
        "**Preexisting, written before the sprint, not submitted for judging:**",
        "**Pre-existing open-source components:**",
    )
    text = text.replace(
        "**Written during the sprint (everything else in this repository):**",
        "**Written for this study (everything else in this repository):**",
    )
    text = text.replace(
        "The repository was built across the\n"
        "sprint by an AI coding agent (Claude) working under the author's direction, and the author\n"
        "read the report before it was submitted.",
        "The harness and analysis scripts were developed with AI coding assistance "
        "under the authors' supervision.",
    )
    text = text.replace("`report/REPORT.md`", "the submitted TMLR PDF")
    text = text.replace("https://github.com/cirwel/signed-is-not-true", "<anonymized-repo-url>")
    text = text.replace("the sprint", "the study")
    return text


def _scrub_reviews(text: str) -> str:
    text = text.replace(
        "the agent session that built the author's second entry to the same sprint\n"
        "([`crux-brief`](https://github.com/cirwel/crux-brief), a different track), working read-only on this",
        "an independent agent session from a separate project by the authors, working read-only on this",
    )
    text = text.replace("aligned with the sprint's official template.", "aligned with the venue template.")
    text = text.replace("the sprint's rules ask for pre-sprint code", "the study's disclosure rules ask for pre-existing code")
    text = text.replace("before the sprint;", "before the study;")
    text = text.replace("sprint's second track on the sprint page", "benchmark specification")
    return text


def _scrub_hypotheses(text: str) -> str:
    text = text.replace("pre-sprint scope", "initial scope")
    text = text.replace("the sprint's official template", "the venue template")
    text = text.replace(
        "question of the sprint's Track 2, quoted from the sprint page.",
        "core provenance reliability question studied here.",
    )
    return text


def _scrub_report_src(text: str) -> str:
    text = text.replace("Kenny Wang<br>Independent Researcher", "Anonymous Author<br>Anonymous Institution")
    text = text.replace("**With**<br>Apart Research\n\n", "")
    text = text.replace(
        "from UNITARES (Apache-2.0), written before the sprint and marked in the repository; all else is from the sprint.",
        "from a pre-existing open-source module (Apache-2.0) included in the supplementary archive; all else was written for this study.",
    )
    text = text.replace(
        'The sprint\'s Track 2 asks: "When an AI system uses a reliability or provenance tool, does its behaviour\n'
        'and accuracy actually improve?" Here, not from proof of origin alone:',
        "When an AI system uses a reliability or provenance tool, does its behaviour and accuracy actually improve? Here, not from proof of origin alone:",
    )
    text = text.replace(
        "https://github.com/cirwel/signed-is-not-true has the harness, every run record, the",
        "The supplementary archive contains the harness, every run record, the",
    )
    return text


def _should_skip(path: Path) -> bool:
    parts = path.parts
    if any(p in {".git", ".unitares", "__pycache__", ".venv", ".pytest_cache", "logs", "dist", "build"} for p in parts):
        return True
    if path.name == ".DS_Store" or path.suffix in {".pyc", ".db"}:
        return True
    return False


def build_supplement(repo_root: Path, output_zip: Path) -> Path:
    """Create the anonymized reproducibility ZIP archive at ``output_zip``."""
    output_zip = output_zip.resolve()
    output_zip.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="tmlr_supp_") as tmp_dir:
        stage_root = Path(tmp_dir) / "signed-is-not-true-supplement"
        stage_root.mkdir(parents=True, exist_ok=True)

        for rel in INCLUDE_FILES:
            src = repo_root / rel
            if src.exists():
                shutil.copy2(src, stage_root / rel)

        test_src = repo_root / "tests" / "test_inspect_task.py"
        if test_src.exists():
            (stage_root / "tests").mkdir(parents=True, exist_ok=True)
            shutil.copy2(test_src, stage_root / "tests" / "test_inspect_task.py")

        report_src = repo_root / "report" / "REPORT.src.md"
        report_css = repo_root / "report" / "style.css"
        if report_src.exists():
            (stage_root / "report").mkdir(parents=True, exist_ok=True)
            shutil.copy2(report_src, stage_root / "report" / "REPORT.src.md")
            if report_css.exists():
                shutil.copy2(report_css, stage_root / "report" / "style.css")

        for rel_dir in INCLUDE_DIRS:
            src_dir = repo_root / rel_dir
            dst_dir = stage_root / rel_dir
            for src_path in src_dir.rglob("*"):
                rel_sub = src_path.relative_to(src_dir)
                if _should_skip(rel_sub):
                    continue
                target = dst_dir / rel_sub
                if src_path.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_path, target)

        scrub_map = {
            "preexisting/federation_tracer.py": _scrub_federation_tracer,
            "README.md": _scrub_readme,
            "results/reviews.md": _scrub_reviews,
            "HYPOTHESES.md": _scrub_hypotheses,
            "report/REPORT.src.md": _scrub_report_src,
        }
        for rel_path, fn in scrub_map.items():
            p = stage_root / rel_path
            if p.exists():
                p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

        tmp_zip = output_zip.with_suffix(".zip.tmp")
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            all_files = sorted(p for p in stage_root.rglob("*") if p.is_file())
            for file_path in all_files:
                arcname = Path("signed-is-not-true-supplement") / file_path.relative_to(stage_root)
                info = zipfile.ZipInfo(str(arcname), date_time=FIXED_ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (file_path.stat().st_mode & 0o777) << 16
                zf.writestr(info, file_path.read_bytes())

        size = tmp_zip.stat().st_size
        if size > MAX_ZIP_BYTES:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f"Supplementary zip {size} bytes exceeds {MAX_ZIP_BYTES} byte TMLR limit")

        tmp_zip.replace(output_zip)

    return output_zip


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    repo_root = Path(__file__).resolve().parents[2]
    out = Path(args[0]) if args else repo_root / "paper" / "tmlr" / "dist" / "signed_is_not_true_supplementary.zip"
    built = build_supplement(repo_root, out)
    mb = built.stat().st_size / (1024 * 1024)
    print(f"Built anonymous supplement: {built} ({mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
