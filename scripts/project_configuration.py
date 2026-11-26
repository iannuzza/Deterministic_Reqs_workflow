"""Validated project and SysML output settings shared by workflow consumers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_SYSML_MODEL_PATH = Path(
    "artifacts/stage2_mirco_arc/sysml/SystemArchitecture.sysml"
)


class ProjectConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class SysMLModelAddress:
    model_dir: Path
    system_path: Path
    manifest_path: Path
    findings: tuple[str, ...]


def load_project_context(repo_root: Path) -> dict[str, Any]:
    path = repo_root / "config/project_context.json"
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProjectConfigurationError(f"PROJECT_CONTEXT_INVALID: {exc}") from exc
    if not isinstance(payload, dict):
        raise ProjectConfigurationError("PROJECT_CONTEXT_INVALID: expected a JSON object")
    return payload


def project_id(repo_root: Path) -> str:
    context = load_project_context(repo_root)
    if "project_name" not in context:
        return repo_root.name
    value = context["project_name"]
    if not isinstance(value, str) or not value.strip():
        raise ProjectConfigurationError("PROJECT_CONTEXT_INVALID: project_name must be a non-empty string")
    return value.strip()


def sysml_identifier(value: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", value or "")
    name = "".join(word[:1].upper() + word[1:] for word in words) or "Unnamed"
    return "Block_" + name if name[0].isdigit() else name


def project_identifiers(repo_root: Path) -> tuple[str, ...]:
    context = load_project_context(repo_root)
    values = [project_id(repo_root)] if "project_name" in context else []
    address = resolve_sysml_model_address(repo_root)
    if "sysml_model_path" in context or address.findings or address.manifest_path.exists():
        if address.findings:
            raise ProjectConfigurationError("; ".join(address.findings))
        values.append(sysml_identifier(address.system_path.stem))
    configured = context.get("project_identifiers", [])
    if not isinstance(configured, list) or any(not isinstance(value, str) or not value.strip() for value in configured):
        raise ProjectConfigurationError("PROJECT_CONTEXT_INVALID: project_identifiers must be a list of non-empty strings")
    values.extend(value.strip() for value in configured)
    return tuple(dict.fromkeys(value for value in values if value))


def _configured_model_path(repo_root: Path, context: dict[str, Any]) -> Path:
    value = context.get("sysml_model_path")
    if value is None:
        return repo_root / DEFAULT_SYSML_MODEL_PATH
    if not isinstance(value, str) or not value.strip():
        raise ProjectConfigurationError("PROJECT_CONTEXT_INVALID: sysml_model_path must be a non-empty relative path")
    relative = Path(value.strip().replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ProjectConfigurationError("PROJECT_CONTEXT_INVALID: sysml_model_path must remain inside the repository")
    model_dir = (repo_root / DEFAULT_SYSML_MODEL_PATH.parent).resolve()
    candidate = (repo_root / relative).resolve()
    if candidate.parent != model_dir or candidate.suffix.casefold() != ".sysml":
        raise ProjectConfigurationError(
            "PROJECT_CONTEXT_INVALID: sysml_model_path must be a .sysml file directly under "
            + DEFAULT_SYSML_MODEL_PATH.parent.as_posix()
        )
    return candidate


def resolve_sysml_model_address(repo_root: Path) -> SysMLModelAddress:
    context = load_project_context(repo_root)
    model_dir = (repo_root / DEFAULT_SYSML_MODEL_PATH.parent).resolve()
    configured = _configured_model_path(repo_root, context)
    manifests = sorted(model_dir.parent.glob("*architecture_model_manifest.json"))
    manifest_path = manifests[0] if len(manifests) == 1 else model_dir.parent / "architecture_model_manifest.json"
    findings: list[str] = []
    system_path = configured
    if len(manifests) > 1:
        findings.append("SYSML_MANIFEST_ADDRESS_AMBIGUOUS: " + ", ".join(path.name for path in manifests))
    elif manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"SYSML_MANIFEST_INVALID: {exc}")
        else:
            address = manifest.get("model_path") if isinstance(manifest, dict) else None
            if not isinstance(address, str) or not address.strip():
                findings.append("SYSML_SYSTEM_MODEL_ADDRESS_UNRESOLVED")
            else:
                candidate = Path(address.strip().replace("\\", "/"))
                candidate = candidate if candidate.is_absolute() else repo_root / candidate
                candidate = candidate.resolve()
                if candidate.parent != model_dir or candidate.suffix.casefold() != ".sysml":
                    findings.append("SYSML_SYSTEM_MODEL_ADDRESS_OUTSIDE_OUTPUT")
                else:
                    if "sysml_model_path" in context and candidate != configured:
                        findings.append("SYSML_SYSTEM_MODEL_CONFIG_MISMATCH")
                    system_path = candidate
    return SysMLModelAddress(model_dir, system_path, manifest_path, tuple(findings))


def sysml_system_definition(repo_root: Path) -> str:
    address = resolve_sysml_model_address(repo_root)
    if address.findings:
        raise ProjectConfigurationError("; ".join(address.findings))
    return sysml_identifier(address.system_path.stem)
