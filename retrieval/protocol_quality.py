"""Automatic protocol import/readability diagnostics; no user approval gate."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


READABILITY_LIMITS = {"small_native_text_pt": 6.0, "large_raster_page_fraction": 0.01, "low_raster_dpi": 150.0}


def _diagnostic_excel(path: Path, report: dict) -> None:
    workbook = Workbook()
    workbook.remove(workbook.active)
    summary = workbook.create_sheet("Summary")
    summary.append(["Protocol import diagnostics", "Automatic checks; NOT a user-approval workbook"])
    for key in ("protocol_type", "specification_id", "revision", "variant", "title"):
        summary.append([key, report["reference_metadata"][key]])
    for key in ("status", "reference_id", "source_sha256", "expected_pages", "checked_pages",
                "native_text_pages", "graphics_pages", "embedded_images", "warning_pages",
                "warning_groups", "integrity_failures", "semantic_coverage"):
        summary.append([key, json.dumps(report[key]) if isinstance(report[key], (list, dict)) else report[key]])
    summary.append(["Reading the report", "Warnings identify measurable risks, not proven semantic errors. "
                    "Small native text and isolated glyph warnings are separate from unreadable images. "
                    "Use the linked cached page and native RAG text to inspect a warning."])

    def table(name, headers, rows):
        sheet = workbook.create_sheet(name)
        sheet.append(headers)
        for values in rows:
            sheet.append(values)
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
        return sheet

    table("Pages", ["PDF page", "Native text characters", "Page image size", "Raster blocks",
                   "Vector records", "Status", "Details", "Cached source page"], [
        [item["page"], item["native_characters"], str(item["page_image_size"]),
         item["raster_blocks"], item["vector_records"], item["status"],
         "\n".join(item["warnings"]), item.get("page_view", "")]
        for item in report["pages"]
    ])
    table("Images", ["PDF page", "Layout item", "Kind", "Native pixels", "Effective DPI",
                    "Source bbox", "Status", "Details", "Cached source page"], [
        [item["page"], item["item"], item["kind"], str(item.get("native_pixels", "")),
         str(item.get("effective_dpi", "")), str(item.get("bbox", "")),
         item["status"], item["details"], item.get("page_view", "")]
        for item in report["images"]
    ])
    table("Gaps", ["Kind", "PDF page", "Finding", "Impact", "Cached source page"], [
        [item["kind"], item.get("page", ""), item["finding"], item["impact"], item.get("page_view", "")]
        for item in report["gaps"]
    ])
    table("Source Inventory", ["Kind", "Caption-like source text", "PDF page",
                               "Source character span", "Classification", "Cached source page"], [
        [item["kind"], item["caption"], item["page"], f"{item['start']}:{item['end']}",
         "Inventory candidate; not a claim of a unique semantically interpreted figure/table.",
         report["page_views"].get(str(item["page"]), "")]
        for item in report["inventory"]
    ])
    for sheet in workbook:
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        for cells in sheet.iter_rows(min_row=2):
            for cell in cells:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if isinstance(cell.value, str):
                    if len(cell.value) > 32767:
                        raise ValueError("A protocol diagnostic cell exceeds Excel's text limit.")
                    cell.data_type = "s"
                    if cell.value in {"OK", "DECODED", "PASS_INTEGRITY"}:
                        cell.fill = PatternFill("solid", fgColor="C6EFCE")
                    elif cell.value in {"WARNING", "READABILITY_RISK", "READABILITY_WARNING", "PASS_WITH_READABILITY_WARNINGS"}:
                        cell.fill = PatternFill("solid", fgColor="F4B183")
                    elif cell.value in {"ERROR", "INTEGRITY_ERROR", "FAILED_INTEGRITY"}:
                        cell.fill = PatternFill("solid", fgColor="FFC7CE")
            last = cells[-1]
            if sheet.title != "Summary" and last.value:
                last.hyperlink = os.path.relpath(str(last.value), str(path.parent))
                page_column = 0 if sheet.title in {"Pages", "Images"} else (1 if sheet.title == "Gaps" else 2)
                last.value = "Open cached PDF page " + str(cells[page_column].value)
                last.font = Font(color="0563C1", underline="single")
        for column in range(1, sheet.max_column + 1):
            letter = sheet.cell(1, column).column_letter
            sheet.column_dimensions[letter].width = 65 if column >= sheet.max_column - 1 else 24
    workbook.save(path)
    workbook.close()


def protocol_readability_report(repo_root: Path, reference_id: str, *, refresh: bool = False) -> dict:
    from retrieval.protocol_specifications import (
        _packet_path, export_protocol_page_view, protocol_library_settings, protocol_page_evidence,
        protocol_reference, protocol_review_packet,
    )

    settings = protocol_library_settings(repo_root)
    reference = protocol_reference(repo_root, reference_id, require_indexed=False)
    folder = _packet_path(settings, reference).parent
    json_path, excel_path = folder / "import_readability.json", folder / "import_readability.xlsx"
    if not refresh and json_path.is_file() and excel_path.is_file():
        existing = json.loads(json_path.read_text(encoding="utf-8"))
        if existing["source_sha256"] != reference["source_sha256"]:
            raise ValueError("Protocol readability report belongs to another source revision.")
        if existing["reference_metadata"] != reference:
            existing["reference_metadata"] = reference
            _diagnostic_excel(excel_path, existing)
            json_path.write_text(json.dumps(existing, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        return existing
    if reference["status"] != "indexed":
        raise ValueError("Protocol import is incomplete and has no saved diagnostics: " + reference["error"])
    packet = protocol_review_packet(repo_root, reference_id)
    report = {
        "schema_version": 1, "reference_id": reference_id, "source_sha256": reference["source_sha256"],
        "reference_metadata": reference,
        "expected_pages": reference["page_count"], "checked_pages": 0, "native_text_pages": 0,
        "graphics_pages": 0, "embedded_images": 0, "warning_pages": [], "integrity_failures": 0,
        "pages": [], "images": [], "gaps": [], "page_views": {},
        "inventory": packet["source_inventory"], "diagnostic_limits": READABILITY_LIMITS,
        "semantic_coverage": "Import integrity/readability diagnostics, NOT exhaustive semantic understanding of every diagram.",
        "user_approval_required": False, "requirements_extracted_or_created": False,
        "json_report": str(json_path), "excel_report": str(excel_path), "PDF_reparsed": False, "OCR_run": False,
    }
    inventory_pages = {item["page"] for item in packet["source_inventory"]}
    for page_number in range(1, reference["page_count"] + 1):
        warnings, failures = [], []
        try:
            page = protocol_page_evidence(repo_root, reference_id, page_number)
        except ValueError as exc:
            report["integrity_failures"] += 1
            report["gaps"].append({"kind": "MISSING_SOURCE_PAGE", "page": page_number,
                                   "finding": str(exc), "impact": "Import integrity failure."})
            continue
        report["checked_pages"] += 1
        if page["text"].strip():
            report["native_text_pages"] += 1
        else:
            warnings.append("No native text: graphical labels are not searchable without an additional verified interpretation.")
        size = []
        try:
            with Image.open(BytesIO(page["page_png"])) as image:
                image.load()
                size = list(image.size)
        except (OSError, UnidentifiedImageError) as exc:
            failures.append("Cached page PNG cannot be decoded: " + str(exc))
        isolated, running, small = 0, [], []
        raster_blocks = [block for block in page["layout"].get("blocks", []) if block.get("type") == 1]
        for block in page["layout"].get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if "\ufffd" in text:
                        if not text.replace("\ufffd", "").strip():
                            isolated += text.count("\ufffd")
                        else:
                            running.append(text)
                    if text.strip() and 0 < span.get("size", 0) <= READABILITY_LIMITS["small_native_text_pt"]:
                        small.append(text)
        if isolated:
            warnings.append(f"{isolated} isolated undecoded symbol(s); often bullets/special glyphs, not proof of missing technical text.")
        if running:
            warnings.append("Undecoded symbols within native text: " + " | ".join(running))
        if small:
            warnings.append(f"{len(small)} native text span(s) at or below 6 pt; vector/native text may still be readable when enlarged.")
        page_images = []
        rect = page["geometry"]["rect"]
        page_area = max(1.0, (rect[2] - rect[0]) * (rect[3] - rect[1]))
        for index, block in enumerate(raster_blocks):
            report["embedded_images"] += 1
            bbox = block["bbox"]
            width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
            dpi = min(block["width"] * 72 / width, block["height"] * 72 / height) if width > 0 and height > 0 else 0
            detail, status = "Original embedded raster retained.", "DECODED"
            try:
                encoded = block["image"]
                if not isinstance(encoded, dict) or encoded.get("encoding") != "base64":
                    raise ValueError("Unsupported cached embedded-image encoding.")
                data = base64.b64decode(encoded["data"], validate=True)
                with Image.open(BytesIO(data)) as original:
                    original.load()
            except (OSError, UnidentifiedImageError, ValueError, TypeError, KeyError) as exc:
                detail, status = "Embedded raster cannot be decoded: " + str(exc), "ERROR"
                failures.append(detail)
            if width * height / page_area >= READABILITY_LIMITS["large_raster_page_fraction"] and dpi < READABILITY_LIMITS["low_raster_dpi"]:
                detail += f" Large displayed image has approximately {dpi:.1f} DPI: potential small-label readability risk."
                warnings.append(detail)
                if status != "ERROR":
                    status = "READABILITY_RISK"
            page_images.append({"page": page_number, "item": index, "kind": "embedded_raster",
                                "native_pixels": [block["width"], block["height"]], "effective_dpi": round(dpi, 1),
                                "bbox": bbox, "status": status, "details": detail})
        if page["vectors"]:
            page_images.append({"page": page_number, "item": "", "kind": "native_vector_graphics",
                                "status": "SOURCE_PRESERVED", "details": "Vector/layout source retained; not automatically graded for semantic interpretation."})
        if raster_blocks or page["vectors"]:
            report["graphics_pages"] += 1
        if warnings:
            report["warning_pages"].append(page_number)
        report["integrity_failures"] += len(failures)
        page_view = ""
        if warnings or page_number in inventory_pages:
            try:
                page_view = str(export_protocol_page_view(repo_root, reference_id, page_number))
                report["page_views"][str(page_number)] = page_view
            except ValueError as exc:
                failures.append(str(exc))
                report["integrity_failures"] += 1
        for message in failures + warnings:
            report["gaps"].append({
                "kind": "INTEGRITY_ERROR" if message in failures else "READABILITY_WARNING",
                "page": page_number, "finding": message, "page_view": page_view,
                "impact": "Import/evidence must be repaired." if message in failures else "Inspect source evidence; warning is not an approval request or proof that the page is unreadable.",
            })
        for item in page_images:
            item["page_view"] = page_view
        report["images"].extend(page_images)
        report["pages"].append({
            "page": page_number, "native_characters": len(page["text"].strip()), "page_image_size": size,
            "raster_blocks": len(raster_blocks), "vector_records": len(page["vectors"]),
            "status": "ERROR" if failures else ("WARNING" if warnings else "OK"),
            "warnings": failures + warnings, "isolated_symbol_warnings": isolated,
            "running_text_symbol_warnings": len(running), "small_text_spans": len(small), "page_view": page_view,
        })
    report["gaps"].append({
        "kind": "ANALYSIS_COVERAGE",
        "finding": "This automatic audit does not establish exhaustive semantic interpretation of every diagram/table.",
        "impact": "Unassessed coverage, not a failed import, an unreadable-image finding or a request to approve the standard.",
    })
    report["warning_groups"] = {
        "isolated_symbols": [page["page"] for page in report["pages"] if page["isolated_symbol_warnings"]],
        "symbols_within_native_text": [page["page"] for page in report["pages"] if page["running_text_symbol_warnings"]],
        "small_native_text": [page["page"] for page in report["pages"] if page["small_text_spans"]],
        "low_resolution_rasters": sorted({item["page"] for item in report["images"]
                                          if item["status"] == "READABILITY_RISK"}),
        "missing_native_text": [page["page"] for page in report["pages"] if not page["native_characters"]],
    }
    report["status"] = "FAILED_INTEGRITY" if report["integrity_failures"] else (
        "PASS_WITH_READABILITY_WARNINGS" if report["warning_pages"] else "PASS_INTEGRITY"
    )
    _diagnostic_excel(excel_path, report)
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    packet["import_readability"] = {
        key: report[key] for key in ("status", "checked_pages", "native_text_pages", "graphics_pages",
                                    "embedded_images", "warning_pages", "integrity_failures",
                                    "semantic_coverage", "user_approval_required", "json_report", "excel_report")
    }
    _packet_path(settings, reference).write_text(
        json.dumps(packet, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    return report
