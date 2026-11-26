"""Prepare an isolated copy of the active workflow for the unchanged GUI/CLI."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import stat
import subprocess
from process_launch import popen_background
import sys
from datetime import datetime, timezone
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


MARKER = Path("config") / "validation_mode.json"


def find_validation_trial(source_root: Path) -> Path | None:
    source_root = source_root.resolve()
    validation_root = source_root / "artifacts" / "validation"
    markers = sorted(
        validation_root.glob("*/config/validation_mode.json"),
        key=lambda path: path.stat().st_mtime, reverse=True,
    )
    for marker in markers:
        payload = json.loads(marker.read_text(encoding="utf-8"))
        if Path(payload["source_root"]).resolve() != source_root or payload.get("status") != "ready_for_isolated_review":
            continue
        trial = Path(payload["trial_root"]).resolve()
        if trial != marker.parent.parent.resolve() or validation_root not in trial.parents:
            raise ValueError(f"Invalid validation trial root in {marker}")
        if not (trial / "scripts" / "workflow_gui.py").is_file():
            raise ValueError(f"The validation GUI is missing from {trial}")
        return trial
    return None


def _copy_file(source: str, target: str) -> str:
    path = Path(source)
    if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError(f"Validation copies cannot follow links: {path}")
    if path.suffix.casefold() in {".sqlite", ".sqlite3", ".db"}:
        original = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        copied = sqlite3.connect(target)
        try:
            original.backup(copied)
        finally:
            copied.close()
            original.close()
        return target
    return shutil.copy2(source, target)


def _ignore(directory: str, names: list[str]) -> list[str]:
    ignored = []
    for name in names:
        path = Path(directory) / name
        if name in {".git", ".venv", "__pycache__", "validation"} or name.endswith(("-wal", "-shm", ".pyc")) or name.startswith("~$"):
            ignored.append(name)
        elif path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            raise ValueError(f"Validation copies cannot follow links: {path}")
    return ignored


def _rebase_config(value, source_root: Path, target_root: Path):
    if isinstance(value, dict):
        return {
            key: item if key in {"governed_source_context", "approval"}
            else _rebase_config(item, source_root, target_root)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_rebase_config(item, source_root, target_root) for item in value]
    if isinstance(value, str) and Path(value).is_absolute():
        try:
            relative = Path(value).relative_to(source_root)
        except ValueError:
            return value
        return str(target_root / relative)
    return value


def prepare_trial(source_root: Path, trial_root: Path, pilot_workbook: Path) -> dict:
    source_root = source_root.resolve()
    trial_root = trial_root.resolve()
    pilot_workbook = pilot_workbook.resolve()
    validation_root = source_root / "artifacts" / "validation"
    if validation_root not in trial_root.parents or trial_root == pilot_workbook.parent:
        raise ValueError("Choose a separate trial directory below artifacts\\validation.")
    if (source_root / MARKER).exists():
        raise ValueError("Prepare a trial from the standard project, not from another trial.")
    if not pilot_workbook.is_file() or validation_root not in pilot_workbook.parents:
        raise ValueError("The pilot workbook must exist inside the source validation directory.")
    if pilot_workbook.with_name("~$" + pilot_workbook.name).exists():
        raise ValueError("Save and close the pilot workbook before preparing the trial.")
    marker = trial_root / MARKER
    if trial_root.exists():
        if not marker.is_file():
            raise ValueError("The trial directory already exists without a validation marker; it will not be overwritten.")
        previous = json.loads(marker.read_text(encoding="utf-8"))
        if previous.get("source_root") != str(source_root) or previous.get("trial_root") != str(trial_root):
            raise ValueError("The existing trial belongs to a different source or destination.")
        if previous.get("status") != "ready_for_isolated_review":
            raise ValueError("The existing trial is incomplete; choose a fresh directory.")
        return previous
    trial_root.mkdir(parents=True)
    for directory in ("scripts", "config", "data", "specs", "templates", "tests", "retrieval", ".github", "docs"):
        source = source_root / directory
        if source.is_dir():
            shutil.copytree(source, trial_root / directory, ignore=_ignore, copy_function=_copy_file)
    for name in ("requirements.txt", "README.md", ".gitignore"):
        source = source_root / name
        if source.is_file():
            shutil.copy2(source, trial_root / name)
    context = json.loads((source_root / "config" / "project_context.json").read_text(encoding="utf-8"))
    selected_rag = set()
    for value in context.values():
        if isinstance(value, str):
            parts = Path(value).parts
            if len(parts) > 1 and parts[0] == "artifacts":
                selected_rag.add(parts[1])
    artifact_root = trial_root / "artifacts"
    artifact_root.mkdir()
    for source in (source_root / "artifacts").iterdir():
        if not source.is_dir() or source.name == "validation":
            continue
        if source.name.startswith("rag_") and source.name not in selected_rag:
            continue
        shutil.copytree(source, artifact_root / source.name, ignore=_ignore, copy_function=_copy_file)
    validation_copy = artifact_root / "validation"
    validation_copy.mkdir()
    for source in validation_root.iterdir():
        if source.is_file() and source.suffix.casefold() in {".json", ".csv", ".md", ".xlsx"} and not source.name.startswith("~$"):
            _copy_file(str(source), str(validation_copy / source.name))
    for config in (trial_root / "config").glob("*.json"):
        payload = json.loads(config.read_text(encoding="utf-8-sig"))
        rebased = _rebase_config(payload, source_root, trial_root)
        if rebased != payload:
            config.write_text(json.dumps(rebased, indent=2) + "\n", encoding="utf-8")
    pilot_copy = trial_root / "artifacts" / "validation" / pilot_workbook.parent.name
    shutil.copytree(pilot_workbook.parent, pilot_copy, ignore=_ignore, copy_function=_copy_file)
    mapping_root = trial_root / "artifacts" / "stage1_specs"
    mapping_root.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pilot_workbook, mapping_root / "architecture_mapping_preview.xlsx")
    for directory in ("figure_images", "descriptive_evidence"):
        source = pilot_workbook.parent / directory
        if source.is_dir():
            shutil.copytree(source, mapping_root / directory, ignore=_ignore, copy_function=_copy_file)
    for name in (
        "figure_format_review.json", "figure_description_proposals.json",
        "graphical_descriptive_reuse.json", "approval_history.jsonl",
    ):
        source = pilot_workbook.parent / name
        if source.is_file():
            shutil.copy2(source, mapping_root / name)
    retrieval_context = pilot_workbook.with_name("figure_retrieval_context.json")
    if retrieval_context.is_file():
        payload = json.loads(retrieval_context.read_text(encoding="utf-8"))
        cache = Path(payload["rag_db_path"])
        if not cache.is_absolute():
            cache = source_root / cache
        from retrieval.index_store import rag_database_path
        from retrieval.source_evidence import merge_source_evidence
        from build_rag_index import index_cached_sources
        database = rag_database_path(trial_root)
        if cache.resolve() != rag_database_path(source_root):
            try:
                relative_cache = cache.resolve().relative_to(pilot_workbook.parent)
            except ValueError as exc:
                raise ValueError("A legacy pilot cache must be inside its evidence directory.") from exc
            copied_cache = pilot_copy / relative_cache
            if not copied_cache.is_file():
                raise FileNotFoundError("The isolated source evidence cache was not copied.")
            merge_source_evidence(database, copied_cache)
        elif not database.is_file():
            raise FileNotFoundError("The project-wide retrieval database was not copied into the trial.")
        index_cached_sources(trial_root, database)
        cloned_context = {
            "schema_version": 1, "rag_db_path": str(database.relative_to(trial_root)),
        }
        for folder in (pilot_copy, mapping_root):
            (folder / "figure_retrieval_context.json").write_text(
                json.dumps(cloned_context, indent=2) + "\n", encoding="utf-8",
            )
    result = {
        "mode": "validation", "source_root": str(source_root), "trial_root": str(trial_root),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pilot_workbook": str(pilot_copy / pilot_workbook.name),
        "mapping_workbook": str(mapping_root / "architecture_mapping_preview.xlsx"),
        "status": "preparing", "official_integration": False,
        "generation_gates_bypassed": False,
    }
    marker.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    from graphical_evidence_pilot import refresh_saved_figure_review
    refreshed = refresh_saved_figure_review(trial_root, mapping_root / "architecture_mapping_preview.xlsx")
    result["eligible_figure_descriptions"] = len(refreshed["eligible_record_ids"])
    result["status"] = "ready_for_isolated_review"
    marker.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    executable = sys.executable.replace("'", "''")
    (trial_root / "Start_Validation_GUI.ps1").write_text(
        f"& '{executable}' (Join-Path $PSScriptRoot 'scripts\\workflow_gui.py')\n", encoding="utf-8",
    )
    (trial_root / "Start_Validation_GUI.cmd").write_text(
        f'@"{sys.executable}" "%~dp0scripts\\workflow_gui.py"\r\n', encoding="utf-8",
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--trial-root", required=True, type=Path)
    parser.add_argument("--pilot-workbook", required=True, type=Path)
    parser.add_argument("--open-gui", action="store_true")
    args = parser.parse_args()
    result = prepare_trial(args.source_root, args.trial_root, args.pilot_workbook)
    print(json.dumps(result, indent=2))
    if args.open_gui:
        root = Path(result["trial_root"])
        popen_background(
            [sys.executable, str(root / "scripts" / "workflow_gui.py")],
            cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


if __name__ == "__main__":
    main()
