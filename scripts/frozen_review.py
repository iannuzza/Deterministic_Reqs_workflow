"""Complete immutable review payload and original image assets for validation snapshots."""

from __future__ import annotations

import base64
import hashlib
import json
import math
from pathlib import Path
from typing import Callable

from canonical_store import fingerprint
from governed_descriptive_scope import FIGURE_DOCUMENTS, figure_reuse_documents


REVIEW_SHEETS = {
    "Architecture Mapping Review": "review_decision",
    "Descriptive Content Review": "review_decision",
    "Shared Evidence Destinations": "review_decision",
    "Figure Requirements Review": "mapping_review_decision",
}
APPROVED = {"approved", "reassigned"}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_crop_revision(
    repo_root: Path, baseline: dict, proposal: dict, image_path: Path,
) -> dict:
    import base64
    require_validation_mode(repo_root)
    if not image_path.resolve().is_relative_to((repo_root / "artifacts/validation/figure_crop_review").resolve()):
        raise ValueError("Crop image must belong to this validation review.")
    figures = _crop_bound_figures(baseline, {
        **proposal, "mapping_ids": [item["candidate_id"] for item in proposal["destinations"]],
    })
    if not figures or proposal.get("status") != "proposed":
        raise ValueError("Crop has no eligible snapshot-bound figure.")
    figure = figures[0]
    row = figure["review"]
    if (proposal["source_file"] != row["source_file"] or proposal["page"] != int(row["page"])
            or proposal["caption"] != figure["caption"]
            or any(item["asset_sha256"] != proposal["original_sha256"] for item in figures)
            or {item["candidate_id"] for item in proposal["destinations"]}
            != {item["candidate_id"] for item in figures}):
        raise ValueError("Crop source, caption or approved mapping binding changed.")
    mode = proposal.get("image_source", "cached_page_crop")
    regions = proposal["regions"]
    if mode not in {"cached_native_raster", "cached_page_crop", "cached_source_native_render"}:
        raise ValueError("Unsupported crop pixel source.")
    report_path = image_path.parent.parent / "review.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    relative = image_path.relative_to(report_path.parent).as_posix()
    matches = [item for item in report["figures"]
               if item.get("figure_id") == proposal["figure_id"]
               and item.get("source_sha256") == proposal["source_sha256"]
               and Path(item.get("proposed_image", "")).as_posix() == relative]
    if len(matches) != 1:
        raise ValueError("Crop must match one saved S2 preparation record.")
    saved = matches[0]
    for key in ("source_file", "source_sha256", "page", "caption", "original_sha256",
                "regions", "image_source", "render_scale", "render_policy", "proposed_sha256"):
        if proposal.get(key) != saved.get(key):
            raise ValueError("Reviewed crop bytes changed." if key == "proposed_sha256"
                             else "Reviewed source/region/render policy changed: " + key)
    if (not regions or any(type(part.get("page")) is not int or part["page"] < 1
            or len(part.get("region", [])) != 4
            or any(not math.isfinite(value) for value in part["region"])
            or part["region"][0] >= part["region"][2] or part["region"][1] >= part["region"][3]
            for part in regions)):
        raise ValueError("Reviewed crop has invalid source geometry.")
    report_data = saved.get("render_fidelity")
    if proposal.get("render_fidelity") != report_data:
        raise ValueError("Saved S2 rendering diagnostics changed.")
    rendering_warning = proposal.get("render_fidelity_warning")
    if report_data is not None:
        if not isinstance(report_data, dict) or report_data.get("status") not in {"PASS", "FAIL"}:
            raise ValueError("Saved S2 rendering diagnostics are invalid.")
        if report_data["status"] == "FAIL":
            rendering_warning = report_data
    from PIL import Image
    data = image_path.read_bytes()
    if _digest(data) != proposal["proposed_sha256"]:
        raise ValueError("Reviewed crop bytes changed.")
    with Image.open(image_path) as actual:
        if actual.size != (saved["width"], saved["height"]):
            raise ValueError("Reviewed crop dimensions changed.")
        if saved.get("rgb_sha256") and _digest(actual.convert("RGB").tobytes()) != saved["rgb_sha256"]:
            raise ValueError("Reviewed crop pixels changed.")
        width, height = actual.size
    return {"figure_id": figure["figure_id"], "caption": figure["caption"], "source_file": row["source_file"],
            "source_sha256": row["source_sha256"], "page": proposal["page"], "regions": regions,
            "image_source": mode, "original_sha256": proposal["original_sha256"],
            "mapping_ids": sorted(item["candidate_id"] for item in figures),
            "asset_sha256": _digest(data), "asset_base64": base64.b64encode(data).decode("ascii"),
            "width": width, "height": height,
            **({key: proposal[key] for key in ("render_scale", "render_policy")}
               if mode == "cached_source_native_render" else {}),
            **({"render_fidelity": proposal["render_fidelity"]} if "render_fidelity" in proposal else {}),
            **({"render_fidelity_warning": rendering_warning} if rendering_warning is not None else {})}


def _reviewed_rendering_warning(crop: dict, report: dict) -> dict:
    message = (
        f"[WARNING] User-approved crop '{crop['caption']}' ({crop['source_file']}): "
        f"{report['lost_stroke_count']} missing/faded regions; "
        f"{report['spurious_ink_count']} spurious ink regions. "
        "Heuristic findings retained; explicit review accepts the unchanged image, not a technical PASS."
    )
    return {key: crop[key] for key in
            ("figure_id", "caption", "source_file", "source_sha256", "asset_sha256")} | {
                "report": report, "message": message,
            }


def require_validation_mode(repo_root: Path) -> None:
    path = repo_root / "config/validation_mode.json"
    if not path.is_file() or json.loads(path.read_text(encoding="utf-8")).get("mode") != "validation":
        raise ValueError("Complete review publication is limited to Test/Validation mode.")


def prepare_crop_review(repo_root: Path, snapshot_id: str) -> list[dict]:
    from graphical_evidence_pilot import write_snapshot_crop_proposals

    baseline = resolve_review_bundle(repo_root, snapshot_id)
    current = list_crop_revisions(repo_root, snapshot_id)
    covered = {(row["crop"]["source_sha256"], row["crop"]["figure_id"])
               for row in [*current, *baseline.get("crop_revisions", [])]}
    missing = {figure["figure_id"] for figure in baseline["figures"]
               if (figure["review"]["source_sha256"], figure["figure_id"]) not in covered}
    if missing:
        directory = repo_root / "artifacts/validation/figure_crop_review" / snapshot_id
        versions = [int(path.name.removeprefix("revision-")) for path in directory.glob("revision-*")
                    if path.is_dir() and path.name.removeprefix("revision-").isdigit()]
        revision = (max([1, *versions, *(row["crop"].get("proposal_revision", 1) for row in current)]) + 1
                    if directory.exists() else 1)
        write_snapshot_crop_proposals(repo_root, snapshot_id, revision=revision,
                                      figure_ids=sorted(missing), native_resolution=True)
    return stage_crop_revisions(repo_root, snapshot_id)


def stage_crop_revisions(repo_root: Path, snapshot_id: str) -> list[dict]:
    from canonical_store import connect, record_audit, utc_now
    baseline = resolve_review_bundle(repo_root, snapshot_id)
    recorded = list_crop_revisions(repo_root, snapshot_id, include_history=True)
    directory = repo_root / "artifacts/validation/figure_crop_review" / snapshot_id
    reports = [directory / "review.json", *directory.glob("revision-*/review.json")]
    selected = {}
    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report["snapshot_id"] != snapshot_id:
            raise ValueError("Crop report snapshot binding changed.")
        revision = report.get("revision", 1)
        for proposal in report["figures"]:
            key = (proposal["source_sha256"], proposal["figure_id"])
            previous = selected.get(key)
            if previous is None or revision > previous[0]:
                selected[key] = (revision, proposal, path)
    values = []
    for revision, proposal, path in selected.values():
        if proposal["status"] == "proposed":
            image_path = path.parent / proposal["proposed_image"]
            crop = validate_crop_revision(repo_root, baseline, proposal, image_path)
            existing = [row for row in recorded
                        if row["crop"]["source_sha256"] == proposal["source_sha256"]
                        and row["crop"]["figure_id"] == proposal["figure_id"]
                        and row["crop"].get("proposal_revision", 1) == revision]
            if existing:
                if (len(existing) != 1 or fingerprint(existing[0]["crop"]) != existing[0]["content_fingerprint"]
                        or any(existing[0]["crop"].get(key) != crop.get(key) for key in
                               ("asset_sha256", "regions", "mapping_ids", "render_policy", "render_scale"))):
                    raise ValueError("Saved crop review binding changed.")
                continue
        else:
            matches = _crop_bound_figures(baseline, {
                **proposal, "mapping_ids": [item["candidate_id"] for item in proposal["destinations"]],
            })
            if not matches:
                raise ValueError("Unresolved crop is not bound to this snapshot.")
            figure = matches[0]
            crop = {"figure_id": figure["figure_id"], "caption": figure["caption"],
                    "source_file": figure["review"]["source_file"], "source_sha256": proposal["source_sha256"],
                    "image_source": "unresolved", "status": "unresolved", "reason": proposal["reason"],
                    "mapping_ids": sorted(figure["candidate_id"] for figure in matches)}
            if "render_fidelity_failure" in proposal:
                crop["render_fidelity_failure"] = proposal["render_fidelity_failure"]
            image_path = path.parent / proposal["original_image"]
        crop.update(base_snapshot_id=snapshot_id, base_workbook_sha256=baseline["workbook_sha256"],
                    proposal_revision=revision, review_image=image_path.relative_to(repo_root).as_posix())
        values.append(crop)
    connection = connect(repo_root)
    try:
        snapshot = connection.execute("SELECT project_id FROM snapshots WHERE snapshot_id=? AND status='approved'", (snapshot_id,)).fetchone()
        if snapshot is None:
            raise ValueError("Crop review requires an approved base snapshot.")
        with connection:
            for crop in values:
                digest = fingerprint(crop)
                identity = "crop-" + digest[:24]
                name = snapshot_id + ":" + crop["source_sha256"] + ":" + crop["figure_id"]
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO profile_revisions(profile_revision_id,project_id,profile_kind,profile_name,"
                    "revision_number,profile_payload_json,content_fingerprint,lifecycle_state,approval_state,created_at) "
                    "VALUES(?,?,'figure_crop',?,?,?,?,'under_review','pending',?)",
                    (identity, snapshot[0], name, digest, json.dumps(crop, sort_keys=True), digest, utc_now()))
                if cursor.rowcount:
                    record_audit(connection, project_id=snapshot[0], event_type="figure_crop_staged",
                                 entity_type="profile_revision", entity_id=identity, actor="deterministic-crop-review",
                                 payload={"base_snapshot_id": snapshot_id, "figure_id": crop["figure_id"]})
    finally:
        connection.close()
    return list_crop_revisions(repo_root, snapshot_id)


def current_crop_revisions(rows: list[dict]) -> list[dict]:
    selected = {}
    for row in rows:
        crop = row["crop"]
        key = (crop["base_snapshot_id"], crop["source_sha256"], crop["figure_id"])
        previous = selected.get(key)
        revision = crop.get("proposal_revision", 1)
        if previous is not None and revision == previous["crop"].get("proposal_revision", 1):
            raise ValueError("Conflicting crop decisions for the same proposal revision.")
        if previous is None or revision > previous["crop"].get("proposal_revision", 1):
            selected[key] = row
    return list(selected.values())


def list_crop_revisions(repo_root: Path, snapshot_id: str, *, include_history: bool = False) -> list[dict]:
    from canonical_store import connect
    require_validation_mode(repo_root)
    connection = connect(repo_root)
    try:
        rows = connection.execute("SELECT * FROM profile_revisions WHERE profile_kind='figure_crop' ORDER BY created_at,profile_revision_id").fetchall()
        result = [{**dict(row), "crop": json.loads(row["profile_payload_json"])} for row in rows
              if json.loads(row["profile_payload_json"]).get("base_snapshot_id") == snapshot_id]
        return result if include_history else current_crop_revisions(result)
    finally:
        connection.close()


def decide_crop_revision(
    repo_root: Path, revision_id: str, decision: str, reviewer: str, *,
    notify: Callable[[str], None] | None = None,
) -> str:
    from canonical_store import connect, record_audit, utc_now
    require_validation_mode(repo_root)
    if decision not in {"approved", "rejected"} or not reviewer.strip():
        raise ValueError("An explicit reviewer and approve/reject decision are required.")
    connection = connect(repo_root)
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM profile_revisions WHERE profile_revision_id=? AND profile_kind='figure_crop'", (revision_id,)).fetchone()
            if row is None or row["approval_state"] not in {"pending", "approved", "rejected"}:
                raise ValueError("Crop revision is missing or has an unsupported review state.")
            crop = json.loads(row["profile_payload_json"])
            if fingerprint(crop) != row["content_fingerprint"]:
                raise ValueError("Crop revision fingerprint changed.")
            family = connection.execute("SELECT profile_payload_json FROM profile_revisions WHERE project_id=? "
                                        "AND profile_kind='figure_crop' AND profile_name=?",
                                        (row["project_id"], row["profile_name"])).fetchall()
            if any(json.loads(item[0]).get("proposal_revision", 1) > crop.get("proposal_revision", 1) for item in family):
                raise ValueError("Only the current crop revision can receive a new decision.")
            warning = None
            if crop.get("status") == "unresolved":
                if decision == "approved":
                    raise ValueError("An unresolved crop cannot be approved; generate a new proposal first.")
            elif decision == "approved":
                baseline = resolve_review_bundle(repo_root, crop["base_snapshot_id"])
                proposal = {**crop, "status": "proposed", "proposed_sha256": crop["asset_sha256"],
                            "destinations": [{"candidate_id": value} for value in crop["mapping_ids"]]}
                checked = validate_crop_revision(
                    repo_root, baseline, proposal, repo_root / crop["review_image"])
                if checked["asset_sha256"] != crop["asset_sha256"]:
                    raise ValueError("Reviewed crop binding changed.")
                if "render_fidelity_warning" in checked:
                    warning = _reviewed_rendering_warning(crop, checked["render_fidelity_warning"])
                    (notify or print)(warning["message"])
            if row["approval_state"] == decision:
                return revision_id
            previous_revision_id = ""
            now = utc_now()
            if row["approval_state"] == "pending":
                connection.execute(
                    "UPDATE profile_revisions SET lifecycle_state=?,approval_state=?,approved_by=?,approved_at=? "
                    "WHERE profile_revision_id=? AND approval_state='pending'",
                    (decision, decision, reviewer.strip(), now, revision_id))
            else:
                previous_revision_id = revision_id
                crop = {**crop, "proposal_revision": crop.get("proposal_revision", 1) + 1,
                        "supersedes_profile_revision_id": revision_id}
                digest = fingerprint(crop)
                revision_id = "crop-" + digest[:24]
                connection.execute(
                    "INSERT INTO profile_revisions(profile_revision_id,project_id,profile_kind,profile_name,"
                    "revision_number,profile_payload_json,content_fingerprint,lifecycle_state,approval_state,"
                    "approved_by,approved_at,created_at) VALUES(?,?,'figure_crop',?,?,?,?,?,?,?,?,?)",
                    (revision_id, row["project_id"], row["profile_name"], digest,
                     json.dumps(crop, sort_keys=True), digest, decision, decision, reviewer.strip(), now, now))
            record_audit(connection, project_id=row["project_id"], event_type="figure_crop_" + decision,
                         entity_type="profile_revision", entity_id=revision_id, actor=reviewer.strip(),
                         payload={"base_snapshot_id": crop["base_snapshot_id"], "asset_sha256": crop.get("asset_sha256", ""),
                                  "supersedes_profile_revision_id": previous_revision_id,
                                  **({"render_fidelity_warning": warning} if warning is not None else {})})
            return revision_id
    finally:
        connection.close()


def _crop_bound_figures(payload: dict, crop: dict) -> list[dict]:
    figures = [figure for figure in payload.get("figures", [])
               if figure.get("figure_id") == crop["figure_id"]
               and figure["review"].get("source_sha256") == crop["source_sha256"]
               and FIGURE_DOCUMENTS.intersection(figure_reuse_documents(figure["review"]["reuse_documents"]))]
    if {figure["candidate_id"] for figure in figures} == set(crop["mapping_ids"]):
        return figures
    # Older approvals bind only SRS/DRS mapping rows; never widen their authority.
    legacy = [figure for figure in figures
              if {"SRS", "DRS"}.intersection(figure_reuse_documents(figure["review"]["reuse_documents"]))]
    return legacy if {figure["candidate_id"] for figure in legacy} == set(crop["mapping_ids"]) else []


def _crop_matches_frozen_figures(payload: dict, crop: dict) -> bool:
    fields = ("figure_id", "source_sha256", "source_file", "page", "caption", "original_sha256", "mapping_ids")
    if any(not crop.get(field) for field in fields):
        return False
    figures = _crop_bound_figures(payload, crop)
    return bool(figures) and (
        {figure["candidate_id"] for figure in figures} == set(crop["mapping_ids"])
        and all(figure["caption"] == crop["caption"]
                and figure["asset_sha256"] == crop["original_sha256"]
                and figure["review"].get("source_file") == crop["source_file"]
                and str(figure["review"].get("page", "")) == str(crop["page"])
                for figure in figures)
    )


def bind_approved_crop_revisions(repo_root: Path, bundle: dict, project_id: str) -> dict:
    import copy
    from canonical_store import connect
    payload = validate_review_bundle(bundle)
    connection = connect(repo_root)
    try:
        rows = connection.execute("SELECT * FROM profile_revisions WHERE project_id=? AND profile_kind='figure_crop' "
                                  "ORDER BY profile_revision_id", (project_id,)).fetchall()
        inherited_warnings = {}
        for warning_row in connection.execute(
            "SELECT w.value FROM snapshots s, "
            "json_each(s.metadata_json,'$.review_bundle.payload.render_fidelity_warnings') w "
            "WHERE s.project_id=? AND s.status='approved'", (project_id,),
        ):
            warning = json.loads(warning_row[0])
            inherited_warnings[warning["profile_revision_id"]] = warning
    finally:
        connection.close()
    candidates = []
    for row in rows:
        crop = json.loads(row["profile_payload_json"])
        if (crop.get("base_workbook_sha256") == payload["workbook_sha256"]
                or _crop_matches_frozen_figures(payload, crop)):
            candidates.append({**dict(row), "crop": crop})
    selected = []
    rendering_warnings = []
    for row in current_crop_revisions(candidates):
        crop = row["crop"]
        if row["approval_state"] not in {"approved", "rejected"} or not row["approved_by"] or not row["approved_at"]:
            raise ValueError("Explicit crop review is required before freeze: " + crop["caption"])
        if fingerprint(crop) != row["content_fingerprint"]:
            raise ValueError("Canonical crop revision changed: " + row["profile_revision_id"])
        if row["approval_state"] == "rejected":
            continue
        data = base64.b64decode(crop["asset_base64"], validate=True)
        if _digest(data) != crop["asset_sha256"]:
            raise ValueError("Approved crop bytes changed: " + crop["caption"])
        report = crop.get("render_fidelity_warning")
        if report is None and crop.get("render_fidelity", {}).get("status") == "FAIL":
            report = crop["render_fidelity"]
        inherited = inherited_warnings.get(row["profile_revision_id"])
        if report is None and inherited is not None:
            if any(inherited.get(key) != crop.get(key) for key in
                   ("figure_id", "source_file", "source_sha256", "asset_sha256")):
                raise ValueError("Frozen rendering warning asset binding changed.")
            report = inherited["report"]
        if report is not None:
            warning = {
                **_reviewed_rendering_warning(crop, report),
                "profile_revision_id": row["profile_revision_id"],
                "approved_by": row["approved_by"], "approved_at": row["approved_at"],
            }
            rendering_warnings.append(warning)
            print(warning["message"])
        if not crop.get("render_fidelity") and report is None:
            print(f"[WARNING] Historical approved crop '{crop['caption']}': "
                  "no stored S2 rendering assessment; approved bytes reused without regeneration.")
        selected.append({"profile_revision_id": row["profile_revision_id"], "content_fingerprint": row["content_fingerprint"],
                         "approved_by": row["approved_by"], "approved_at": row["approved_at"], "crop": crop})
    by_id = {revision["profile_revision_id"]: revision for revision in selected}
    superseded = set()
    baselines = {}
    for revision in selected:
        crop = revision["crop"]
        key = (crop["source_sha256"], crop["figure_id"])
        peers = [value for value in selected
                 if (value["crop"]["source_sha256"], value["crop"]["figure_id"]) == key]
        if len(peers) < 2:
            continue
        baseline_id = crop["base_snapshot_id"]
        if baseline_id not in baselines:
            baselines[baseline_id] = resolve_review_bundle(repo_root, baseline_id)
        for predecessor in baselines[baseline_id].get("crop_revisions", []):
            previous_crop = predecessor["crop"]
            if (previous_crop["source_sha256"], previous_crop["figure_id"]) != key:
                continue
            previous_id = predecessor["profile_revision_id"]
            if previous_id in by_id:
                if (previous_id == revision["profile_revision_id"]
                        or by_id[previous_id] != predecessor):
                    raise ValueError("Frozen crop predecessor differs from canonical approval: " + previous_id)
                superseded.add(previous_id)
    selected = [revision for revision in selected if revision["profile_revision_id"] not in superseded]
    if by_id and not selected:
        raise ValueError("Conflicting frozen crop predecessor cycle.")
    if not selected:
        return bundle
    result = copy.deepcopy(bundle)
    result["payload"]["crop_revisions"] = selected
    result["payload"].pop("render_fidelity_warnings", None)
    if rendering_warnings:
        selected_ids = {revision["profile_revision_id"] for revision in selected}
        result["payload"]["render_fidelity_warnings"] = [
            warning for warning in rendering_warnings if warning["profile_revision_id"] in selected_ids
        ]
    for revision in selected:
        crop = revision["crop"]
        result["payload"]["assets"][crop["asset_sha256"]] = crop["asset_base64"]
    result["fingerprint"] = fingerprint(result["payload"])
    validate_review_bundle(result)
    return result


def _frozen_source_bindings(repo_root: Path) -> set[tuple]:
    from canonical_store import connect
    connection = connect(repo_root)
    try:
        figures = connection.execute(
            "SELECT f.value FROM snapshots s, json_each(s.metadata_json,'$.review_bundle.payload.figures') f "
            "WHERE s.status='approved'",
        ).fetchall()
    finally:
        connection.close()
    bindings = set()
    for stored in figures:
        figure = json.loads(stored[0])
        review = figure["review"]
        bindings.add((figure["figure_id"], review["source_sha256"], figure["asset_sha256"],
                      *(str(review.get(key)) for key in ("source_file", "page", "region_bbox_pdf_points"))))
    imported = repo_root / "config/verified_figure_source_bindings.json"
    if imported.is_file():
        records = json.loads(imported.read_text(encoding="utf-8"))
        for record in records:
            bindings.add(tuple(record[key] for key in (
                "figure_id", "source_sha256", "asset_sha256", "source_file", "page", "region_bbox_pdf_points",
            )))
    return bindings


def _verify_image(
    repo_root: Path, workbook_path: Path, row: dict, image_path: Path, *, frozen_bindings: set[tuple],
) -> None:
    from graphical_evidence_pilot import _prepared_figure

    digest = _digest(image_path.read_bytes())
    key = (row["figure_id"], row["source_sha256"], digest,
           *(str(row.get(field)) for field in ("source_file", "page", "region_bbox_pdf_points")))
    if key in frozen_bindings:
        return
    prepared = _prepared_figure(repo_root, row["source_sha256"], row["figure_id"])
    if prepared is not None:
        proposal = prepared[0]
        if (proposal["source_file"] != row["source_file"] or str(proposal["page"]) != str(row["page"])
                or proposal["original_sha256"] != digest):
            raise ValueError("Source image differs from the saved S2 preparation.")
        return
    raise ValueError("Source image has no matching saved S2 preparation or frozen source binding.")


def collect_review_bundle(repo_root: Path, workbook_path: Path, profile: dict) -> dict:
    from openpyxl import load_workbook
    from graphical_evidence_pilot import (
        _read_review_rows, _review_errors, reviewed_image_path,
    )

    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close the architecture review workbook before freeze.")
    before = _digest(workbook_path.read_bytes())
    sheets = {}
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        for sheet in workbook.worksheets:
            if sheet.title in {
                "Review Baseline", "Figure Review Baseline", "Descriptive Source Audit",
                "Architecture Inventory Audit", "Figure Interpretation Gaps",
            }:
                continue
            rows = sheet.iter_rows()
            headers = [str(cell.value or "").strip() for cell in next(rows, ())]
            decisions = [name for name in headers if name.casefold().endswith("review_decision")]
            if not decisions:
                continue
            approved_rows = []
            for number, cells in enumerate(rows, 2):
                values = {name: cell.value if isinstance(cell.value, (str, int, float, bool))
                          or cell.value is None else cell.value.isoformat()
                          for name, cell in zip(headers, cells)}
                decision = REVIEW_SHEETS.get(sheet.title)
                active = values.get("record_state", "active") == "active"
                is_approved = (str(values.get(decision, "")).casefold() in APPROVED if decision
                               else any(str(values.get(name, "")).casefold() in APPROVED for name in decisions))
                if not is_approved or not active:
                    continue
                if not decision:
                    raise ValueError(f"Unsupported approved review surface: {sheet.title}!{number}")
                if any(cell.data_type == "f" for cell in cells):
                    raise ValueError(f"Formula in approved review row: {sheet.title}!{number}")
                approved_rows.append({"row": number, "values": values})
            if sheet.title in REVIEW_SHEETS:
                sheets[sheet.title] = {"headers": headers, "rows": approved_rows}
    finally:
        workbook.close()
    missing = set(REVIEW_SHEETS) - set(sheets)
    if missing:
        raise ValueError("Missing review surfaces: " + ", ".join(sorted(missing)))
    approved_ids = {str(item["values"]["candidate_id"]) for item in sheets["Figure Requirements Review"]["rows"]}
    errors = [item for item in _review_errors(workbook_path)
              if set(item.get("affected_records", ())) & approved_ids]
    if errors:
        raise ValueError("Figure Requirements Review approved items invalid: " + json.dumps(errors, sort_keys=True))
    figures = []
    assets = {}
    image_errors = []
    verified = set()
    frozen_bindings = _frozen_source_bindings(repo_root)
    row_numbers = {str(item["values"]["candidate_id"]): item["row"]
                   for item in sheets["Figure Requirements Review"]["rows"]}
    for row in _read_review_rows(workbook_path):
        if row["candidate_id"] not in approved_ids:
            continue
        if row.get("publication_sections_json"):
            from snapshot_publication import reviewed_figure_sections
            from graphical_evidence_pilot import _figure_retrieval_database
            from retrieval.source_context import retrieve_page_evidence
            reviewed_figure_sections(row)
            native = retrieve_page_evidence(
                _figure_retrieval_database(repo_root, workbook_path), row["source_file"],
                row["source_sha256"], int(row["page"]))
            text = native["text"].strip()
            if not text or text not in row.get("source_context", ""):
                raise ValueError(f"Figure Requirements Review!{row_numbers[row['candidate_id']]} "
                                 f"{row['candidate_id']}: publication context is not the exact cached native page.")
        evidence = json.loads(row["evidence_text"])
        if _digest(row["evidence_text"].encode("utf-8")) != row["evidence_sha256"]:
            raise ValueError("Figure evidence hash mismatch: " + row["candidate_id"])
        image = reviewed_image_path(workbook_path, row)
        data = image.read_bytes()
        digest = _digest(data)
        binding = (digest, row["source_file"], row["source_sha256"], row["page"],
                   row["region_bbox_pdf_points"], json.dumps(evidence.get("image_regions"), sort_keys=True))
        if binding not in verified:
            try:
                _verify_image(repo_root, workbook_path, row, image, frozen_bindings=frozen_bindings)
            except (ValueError, FileNotFoundError) as exc:
                image_errors.append(f"Figure Requirements Review!{row_numbers[row['candidate_id']]} "
                                    f"{row['candidate_id']} {row['figure_id']}: {exc}")
                continue
            verified.add(binding)
        caption = str(evidence.get("caption") or "").strip()
        documents = figure_reuse_documents(row["reuse_documents"])
        if not caption or not documents or not documents <= FIGURE_DOCUMENTS:
            raise ValueError("Missing caption or approved reuse destination: " + row["candidate_id"])
        assets[digest] = base64.b64encode(data).decode("ascii")
        figures.append({"candidate_id": row["candidate_id"], "figure_id": row["figure_id"],
                        "caption": caption, "asset_sha256": digest, "review": row})
    if image_errors:
        raise ValueError("Approved image verification failed:\n" + "\n".join(image_errors))
    if {item["candidate_id"] for item in figures} != approved_ids:
        raise ValueError("Approved figure set differs from frozen figure set.")
    if _digest(workbook_path.read_bytes()) != before or workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Review workbook changed or opened during freeze.")
    payload = {"version": 1, "workbook_sha256": before, "sheets": sheets,
               "architecture_profile": profile, "figures": figures, "assets": assets}
    from ipos_documentation import validate_documentary_figure_bindings
    validate_documentary_figure_bindings(payload)
    return {"payload": payload, "fingerprint": fingerprint(payload)}


def validate_review_bundle(bundle: dict) -> dict:
    payload = bundle.get("payload", {})
    if payload.get("version") != 1 or fingerprint(payload) != bundle.get("fingerprint"):
        raise ValueError("Frozen review payload is missing, unsupported or changed.")
    if set(payload.get("sheets", {})) != set(REVIEW_SHEETS):
        raise ValueError("Frozen review surface coverage is incomplete.")
    approved_ids = {str(item["values"]["candidate_id"])
                    for item in payload["sheets"]["Figure Requirements Review"]["rows"]}
    figures = payload.get("figures", [])
    if len(figures) != len(approved_ids) or {item["candidate_id"] for item in figures} != approved_ids:
        raise ValueError("Frozen approved figure coverage is incomplete or duplicated.")
    for digest, encoded in payload.get("assets", {}).items():
        if _digest(base64.b64decode(encoded, validate=True)) != digest:
            raise ValueError("Frozen image hash mismatch: " + digest)
    crops = payload.get("crop_revisions", [])
    crop_keys = set()
    for revision in crops:
        crop = revision["crop"]
        if (not revision.get("approved_by") or not revision.get("approved_at")
                or fingerprint(crop) != revision.get("content_fingerprint")
                or (crop.get("base_workbook_sha256") != payload["workbook_sha256"]
                    and not _crop_matches_frozen_figures(payload, crop))
                or payload["assets"].get(crop["asset_sha256"]) != crop["asset_base64"]):
            raise ValueError("Frozen crop approval or asset binding changed.")
        key = (crop["source_sha256"], crop["figure_id"])
        if key in crop_keys:
            raise ValueError("Conflicting approved crop revisions for one source figure.")
        crop_keys.add(key)
        mapped = _crop_bound_figures(payload, crop)
        if (not mapped or {item["candidate_id"] for item in mapped} != set(crop["mapping_ids"])
                or any(item["caption"] != crop["caption"] or item["asset_sha256"] != crop["original_sha256"]
                       or item["review"]["source_file"] != crop["source_file"] for item in mapped)):
            raise ValueError("Frozen crop differs from approved figure or destination bindings.")
    if ({item["asset_sha256"] for item in figures} | {item["crop"]["asset_sha256"] for item in crops}) != set(payload.get("assets", {})):
        raise ValueError("Frozen figure assets are missing or unreferenced.")
    if "architecture_profile" in payload:
        from ipos_documentation import validate_documentary_figure_bindings
        validate_documentary_figure_bindings(payload)
    return payload


def resolve_review_bundle(repo_root: Path, snapshot_id: str) -> dict:
    from snapshot_manager import resolve_approved_snapshot

    snapshot = resolve_approved_snapshot(repo_root, snapshot_id=snapshot_id)
    metadata = json.loads(snapshot["metadata_json"] or "{}")
    if "review_bundle" not in metadata:
        raise ValueError(f"Snapshot {snapshot_id} has no frozen figure review; run approved S2B freeze.")
    return metadata["review_bundle"]["payload"]