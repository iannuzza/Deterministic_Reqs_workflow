#!/usr/bin/env python3
"""Run Stage 1 requirements workflow through Gate 1 validation.

This dedicated runner executes:
1) OCR extraction
2) Taxonomy cross-check/update
3) RAG index build
4) Stage 1 requirements generation
5) RAG crosscheck of requirements
6) Requirements coverage crosscheck agent
7) Gate 1 validation
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
from process_launch import run_background
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class CmdStep:
    name: str
    args: List[str]


def _validate_cached_source_inputs(repo_root: Path) -> None:
    root_text = str(repo_root.resolve())
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    from retrieval.source_context import retrieve_source_context

    context = json.loads((repo_root / "config/project_context.json").read_text(encoding="utf-8"))
    source_file = str(context["source_spec_path"]).replace("\\", "/")
    cached = retrieve_source_context(repo_root, source_file)
    if cached["status"] != "INDEXED" or not cached.get("source_sha256"):
        raise ValueError(f"Cached-only Stage 1 requires complete immutable source evidence: {cached['issues']}")
    index = repo_root / "artifacts/stage1_requirements/ocr_extracts/index.csv"
    with index.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    expected_pages = list(range(1, len(cached["page_texts"]) + 1))
    if sorted(int(row["page"]) for row in rows) != expected_pages:
        raise ValueError("Cached-only Stage 1 index has missing or duplicate source pages.")
    for row in rows:
        if row["source_file"].replace("\\", "/") != source_file:
            raise ValueError("Cached-only Stage 1 index mixes source identities.")
        text_path = Path(row["text_file"])
        if not text_path.is_absolute():
            text_path = repo_root / text_path
        if text_path.read_text(encoding="utf-8").strip() != cached["page_texts"][int(row["page"]) - 1].strip():
            raise ValueError(f"Cached-only Stage 1 index text differs from cached source page {row['page']}.")
    if not (repo_root / "artifacts/stage1_requirements/taxonomy_crosscheck.md").is_file():
        raise ValueError("Cached-only Stage 1 requires the existing taxonomy crosscheck report.")
    print(f"Cached Stage 1 prerequisites: PASS ({len(rows)} pages, revision {cached['source_sha256']})")


def _run(repo_root: Path, step: CmdStep) -> int:
    cmd = [sys.executable, *step.args]
    print(f"\n{step.name}: START")
    print("Command:", " ".join(cmd))
    rc = run_background(cmd, cwd=repo_root).returncode
    if rc != 0:
        print(f"{step.name}: FAIL (exit={rc})")
        return rc
    print(f"{step.name}: PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached-source-only", action="store_true",
                        help="Validate and reuse current cached OCR/taxonomy/RAG inputs; do not extract or rebuild.")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent

    if args.cached_source_only:
        try:
            _validate_cached_source_inputs(repo_root)
        except (OSError, ValueError, KeyError) as exc:
            print(f"Stage 1 runner: FAIL (cached prerequisites: {exc})")
            return 1
    print("Stage 1 requirements full flow")
    print("This run will generate and validate:")
    print("- artifacts/stage1_requirements/ocr_extracts/index.csv")
    print("- artifacts/stage1_requirements/taxonomy_crosscheck.md")
    print("- artifacts/stage1_requirements/requirements_raw.md")
    print("- artifacts/stage1_requirements/requirements_summary.csv")
    print("- artifacts/stage1_requirements/requirements_summary.md")
    print("- artifacts/stage1_requirements/duplicate_source_req_ids.csv")
    print("- artifacts/stage1_requirements/requirements_rag_crosscheck.md")
    print("- artifacts/stage1_requirements/coverage_crosscheck.md")
    print("- artifacts/stage1_requirements/missing_requirements_candidates.csv")
    print("- artifacts/orchestrator/stage_01_report.md")
    print("- artifacts/orchestrator/stage_01_result.md")

    sync_cmd = [sys.executable, "scripts/sync_repo_memory_local.py", "--quiet"]
    sync_rc = run_background(sync_cmd, cwd=repo_root).returncode
    if sync_rc != 0:
        print(f"Stage 1 runner: FAIL (memory sync exit={sync_rc})")
        return sync_rc

    steps = [
        CmdStep("Stage 1.1 OCR extraction", ["scripts/extract_requirements_ocr.py", "--spec-folder", "specs"]),
        CmdStep(
            "Stage 1.2 Taxonomy crosscheck/update",
            ["scripts/run_taxonomy_crosscheck_update.py", "--index-csv", "artifacts/stage1_requirements/ocr_extracts/index.csv"],
        ),
        CmdStep("Stage 1.3 Build RAG index", ["scripts/build_rag_index.py"]),
        CmdStep(
            "Stage 1.4 Generate Stage 1 requirements",
            [
                "scripts/generate_stage1_requirements.py",
                "--index",
                "artifacts/stage1_requirements/ocr_extracts/index.csv",
                "--raw",
                "artifacts/stage1_requirements/requirements_raw.md",
                "--summary-csv",
                "artifacts/stage1_requirements/requirements_summary.csv",
                "--summary-md",
                "artifacts/stage1_requirements/requirements_summary.md",
                "--stage-report",
                "artifacts/orchestrator/stage_01_report.md",
                "--min-target",
                "100",
            ],
        ),
        CmdStep(
            "Stage 1.5 Crosscheck requirements vs RAG",
            [
                "scripts/crosscheck_stage1_requirements_rag.py",
                "--summary-csv",
                "artifacts/stage1_requirements/requirements_summary.csv",
                "--index-csv",
                "artifacts/stage1_requirements/ocr_extracts/index.csv",
                "--summary-md",
                "artifacts/stage1_requirements/requirements_summary.md",
                "--raw-md",
                "artifacts/stage1_requirements/requirements_raw.md",
                "--stage-report",
                "artifacts/orchestrator/stage_01_report.md",
                "--crosscheck-report",
                "artifacts/stage1_requirements/requirements_rag_crosscheck.md",
            ],
        ),
        CmdStep(
            "Stage 1.6 Requirements coverage crosscheck agent",
            ["scripts/run_requirements_coverage_crosscheck_agent.py"],
        ),
        CmdStep("Stage 1.7 Validate Gate 1", ["scripts/validate_stage1_gate.py"]),
    ]

    cached_producers = {
        "scripts/extract_requirements_ocr.py",
        "scripts/run_taxonomy_crosscheck_update.py",
        "scripts/build_rag_index.py",
    }
    for step in steps:
        if args.cached_source_only and step.args[0] in cached_producers:
            print(f"\n{step.name}: REUSED (validated cached prerequisites; producer not run)")
            continue
        rc = _run(repo_root, step)
        if rc != 0:
            return rc

    print("\nStage 1 runner: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
