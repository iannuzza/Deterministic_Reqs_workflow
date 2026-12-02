"""Typed metadata and deterministic rendering for source-ID-bearing table requirements."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Iterable, Mapping, Pattern


SOURCE_TABLE_METADATA_VERSION = 1
INTERCONNECT_MEMORY_MAP_KIND = "top_level_interconnect_memory_map"
MEMORY_MAP_REQUIRED_FIELDS = ("start_address", "end_address", "address_block")


def decode_source_table_metadata(value: object) -> dict[str, object] | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid source table metadata JSON: {exc}") from exc
    else:
        decoded = value
    if not isinstance(decoded, dict):
        raise ValueError("Source table metadata must be a JSON object.")
    return decoded


def is_interconnect_memory_map_metadata(value: object) -> bool:
    metadata = decode_source_table_metadata(value)
    return bool(metadata and metadata.get("kind") == INTERCONNECT_MEMORY_MAP_KIND)


def validate_interconnect_memory_map_metadata(
    value: object,
    *,
    expected_source_req_id: str = "",
    require_source_provenance: bool = True,
) -> dict[str, object]:
    metadata = decode_source_table_metadata(value)
    if metadata is None or metadata.get("kind") != INTERCONNECT_MEMORY_MAP_KIND:
        raise ValueError("Expected top-level interconnect memory-map metadata.")
    if metadata.get("schema_version") != SOURCE_TABLE_METADATA_VERSION:
        raise ValueError("Unsupported source table metadata version.")
    for field in ("native_title", "source_section", "source_file", "source_req_id"):
        if not str(metadata.get(field) or "").strip():
            raise ValueError(f"Memory-map metadata is missing {field}.")
    if expected_source_req_id and metadata["source_req_id"] != expected_source_req_id:
        raise ValueError("Memory-map metadata source_req_id does not match the requirement.")
    headers = metadata.get("source_headers")
    native_fields = metadata.get("native_fields")
    fields = metadata.get("fields")
    if not isinstance(headers, list) or not headers or not all(isinstance(item, str) and item.strip() for item in headers):
        raise ValueError("Memory-map metadata has no complete native source header list.")
    if not isinstance(native_fields, dict) or not isinstance(fields, dict):
        raise ValueError("Memory-map metadata must preserve native and normalized field maps.")
    if any(not str(fields.get(key) or "").strip() for key in MEMORY_MAP_REQUIRED_FIELDS):
        raise ValueError("Memory-map metadata is missing a required address/block/access field.")
    if any(header not in native_fields for header in headers):
        raise ValueError("Memory-map metadata does not preserve every source header/value pair.")
    if require_source_provenance:
        provenance = metadata.get("provenance")
        if not isinstance(provenance, dict):
            raise ValueError("Memory-map metadata has no source provenance.")
        if not re.fullmatch(r"[0-9a-f]{64}", str(provenance.get("source_revision_sha256") or "")):
            raise ValueError("Memory-map metadata has no immutable source revision SHA-256.")
        if not re.fullmatch(r"[0-9a-f]{64}", str(provenance.get("span_sha256") or "")):
            raise ValueError("Memory-map metadata has no cached source span SHA-256.")
        for field in ("source_page", "span_start_char", "span_end_char", "line_start", "line_end"):
            if type(provenance.get(field)) is not int or int(provenance[field]) < 0:
                raise ValueError(f"Memory-map provenance has an invalid {field}.")
        if int(provenance["source_page"]) < 1 or int(provenance["span_end_char"]) <= int(provenance["span_start_char"]):
            raise ValueError("Memory-map source span is empty or has an invalid page.")
        if int(provenance["line_end"]) < int(provenance["line_start"]):
            raise ValueError("Memory-map OCR line span is reversed.")
    return metadata


def memory_map_table_identity(metadata: Mapping[str, object]) -> str:
    provenance = metadata.get("provenance")
    if not isinstance(provenance, Mapping):
        return ""
    identity = {
        "source_file": metadata.get("source_file", ""),
        "source_revision_sha256": provenance.get("source_revision_sha256", ""),
        "source_page": provenance.get("source_page", 0),
        "source_section": metadata.get("source_section", ""),
        "table_caption": metadata.get("table_caption", ""),
        "source_headers": metadata.get("source_headers", []),
    }
    return hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def memory_map_requirement_statement(metadata_value: object) -> str:
    metadata = validate_interconnect_memory_map_metadata(metadata_value, require_source_provenance=False)
    fields = metadata["fields"]
    access = str(fields.get("access") or "").strip()
    access_clause = f" (Direct Access: {access})" if access else ""
    return (
        "The interconnect shall map "
        f"{fields['address_block']} to the address range {fields['start_address']} through "
        f"{fields['end_address']}{access_clause}."
    )


def _markdown_cell(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().replace("|", r"\|")


def render_interconnect_memory_map_table(
    entries: Iterable[tuple[Mapping[str, object], str, str]],
) -> list[str]:
    materialized = list(entries)
    if not materialized:
        return []
    table_ids = {memory_map_table_identity(metadata) for metadata, _drs_id, _covers in materialized}
    if "" in table_ids or len(table_ids) != 1:
        raise ValueError("A rendered memory-map table must contain one source table identity.")
    first = validate_interconnect_memory_map_metadata(materialized[0][0])
    headers = [str(header) for header in first["source_headers"]]
    rendered_headers = headers + ["DRS Requirement ID", "Covers"]
    lines = [
        f"###### {first.get('table_caption') or first['native_title']}",
        "",
        "| " + " | ".join(_markdown_cell(header) for header in rendered_headers) + " |",
        "| " + " | ".join("---" for _ in rendered_headers) + " |",
    ]
    ordered = sorted(
        materialized,
        key=lambda item: int(item[0]["provenance"]["line_start"]),  # type: ignore[index]
    )
    for metadata, drs_req_id, covers in ordered:
        validated = validate_interconnect_memory_map_metadata(metadata)
        if validated["source_headers"] != first["source_headers"]:
            raise ValueError("Memory-map rows with different native headers cannot share one table.")
        native_fields = validated["native_fields"]
        row = [_markdown_cell(native_fields[header]) for header in headers]
        row.extend((_markdown_cell(drs_req_id), _markdown_cell(covers)))
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    return lines


def parse_interconnect_memory_map_page(
    page_text: str,
    *,
    source_file: str,
    source_revision_sha256: str,
    page: int,
    req_id_pattern: Pattern[str],
) -> list[dict[str, object]]:
    """Parse an aligned, source-ID-bearing interconnect memory-map table."""
    section_matches = re.finditer(
        r"(?im)^\s*(?P<number>\d+(?:\.\d+)*\.?)\s*(?P<title>(?=[^\r\n]*(?:xbar|crossbar|interconnect))"
        r"(?=[^\r\n]*memory\s+map(?:ping)?)[^\r\n]+)\s*$",
        page_text,
    )
    section_match = next(
        (match for match in section_matches
         if not re.search(r"\.{2,}|\s\d+\s*$", match.group("title"))),
        None,
    )
    if not section_match:
        return []
    title = re.sub(r"\s+", " ", section_match.group("title")).strip()
    source_section = f"{section_match.group('number')} {title}".strip()
    lines = page_text.splitlines(keepends=True)
    starts: list[int] = []
    offsets: list[int] = []
    cursor = 0
    for line in lines:
        offsets.append(cursor)
        starts.append(cursor)
        cursor += len(line)
    header_index = None
    header_matches: list[re.Match[str]] = []
    for index, line in enumerate(lines):
        clean = line.rstrip("\r\n")
        labels = (
            r"\b(?:[A-Za-z]+\s+)?base\s+start(?:\s{1,2}address)?\b|\bstart(?:\s{1,2}address)?\b",
            r"\b(?:[A-Za-z]+\s+)?base\s+end(?:\s{1,2}address)?\b|\bend(?:\s{1,2}address)?\b",
            r"\b(?:address|memory)\s+block\b|\bblock(?:\s+name)?\b",
            r"\bdirect(?:\s+access)?\b|\baccess(?:\s+type)?\b",
            r"\b(?:req(?:uirement)?|spec)\s*[_ -]*id\b",
        )
        matches = [re.search(pattern, clean, re.IGNORECASE) for pattern in labels]
        if all(matches):
            header_matches = [match for match in matches if match is not None]
            column_positions = [match.start() for match in header_matches]
            if column_positions != sorted(column_positions):
                raise ValueError(f"Ambiguous memory-map table header on source page {page}.")
            header_index = index
            break
    if header_index is None:
        raise ValueError(f"Memory-map section on source page {page} has no complete native table header.")
    column_positions = [match.start() for match in header_matches]
    if len(set(column_positions)) != len(column_positions):
        raise ValueError(f"Overlapping memory-map table columns on source page {page}.")

    caption = ""
    caption_match = re.search(r"(?im)^\s*(Table\s+\d+\s*:\s*.+?)\s*$", page_text)
    if caption_match:
        caption = re.sub(r"\s+", " ", caption_match.group(1)).strip()

    header_continuation = lines[header_index + 1].rstrip("\r\n") if header_index + 1 < len(lines) else ""
    headers = [re.sub(r"\s+", " ", match.group(0)).strip() for match in header_matches]
    for column, match in enumerate(header_matches[:2]):
        if not headers[column].casefold().endswith("address"):
            continuation_value = header_continuation[max(0, column_positions[column] - 4):column_positions[column] + 24].strip().split()
            if continuation_value and continuation_value[0].casefold() == "address":
                headers[column] += " address"
    if not headers[3].casefold().endswith("access"):
        if re.search(r"\baccess\b", header_continuation, re.IGNORECASE):
            headers[3] += " Access"
    block_access_boundary = round((column_positions[2] + column_positions[3]) / 2) + 2
    address_pattern = r"(?:0x[0-9a-f]+(?:_[0-9a-f]+)*|\d[\d_]*)"
    row_start_re = re.compile(rf"^\s*(?P<address>{address_pattern})(?![A-Za-z0-9_])", re.IGNORECASE)
    row_indices = []
    for index, line in enumerate(lines):
        if index <= header_index:
            continue
        row_start = row_start_re.match(line.rstrip("\r\n"))
        if row_start and row_start.start("address") < column_positions[1]:
            row_indices.append(index)
    records: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    for row_number, start_index in enumerate(row_indices):
        stop_index = row_indices[row_number + 1] if row_number + 1 < len(row_indices) else len(lines)
        segment_lines = lines[start_index:stop_index]
        caption_line = next(
            (index for index, line in enumerate(segment_lines)
             if re.match(r"^\s*Table\s+\d+\s*:", line, re.IGNORECASE)),
            None,
        )
        if caption_line is not None:
            segment_lines = segment_lines[:caption_line]
        segment_text = "".join(segment_lines)
        id_matches = list(req_id_pattern.finditer(segment_text))
        ids = [match.group("reqid").upper() for match in id_matches]
        if len(ids) > 1:
            raise ValueError(f"Memory-map row on page {page}, line {start_index + 1} contains multiple configured Req_IDs.")
        if not ids:
            continue
        source_req_id = ids[0]
        if source_req_id in seen_ids:
            raise ValueError(f"Duplicate memory-map source Req_ID {source_req_id} on page {page}.")
        seen_ids.add(source_req_id)
        first = segment_lines[0].rstrip("\r\n")
        address_match = re.match(
            rf"^\s*(?P<start>{address_pattern})\s+(?P<end>{address_pattern})(?![A-Za-z0-9_])",
            first,
            re.IGNORECASE,
        )
        if address_match is None:
            raise ValueError(f"Memory-map row {source_req_id} has incomplete address cells on page {page}.")
        start_address = address_match.group("start")
        end_address = address_match.group("end")
        if not re.fullmatch(address_pattern, start_address, re.IGNORECASE):
            raise ValueError(f"Memory-map row {source_req_id} has an invalid start address on page {page}.")
        if not re.fullmatch(address_pattern, end_address, re.IGNORECASE):
            raise ValueError(f"Memory-map row {source_req_id} has an invalid end address on page {page}.")
        last_content_index = max(
            (index for index, line in enumerate(segment_lines) if line.strip()),
            default=0,
        )
        content_lines = segment_lines[:last_content_index + 1]
        block_values: list[str] = []
        access_values: list[str] = []
        for line_index, line in enumerate(content_lines):
            clean_line = line.rstrip("\r\n")
            row_id_match = next(
                (match for match in req_id_pattern.finditer(clean_line)
                 if match.group("reqid").upper() == source_req_id),
                None,
            )
            access_end = row_id_match.start() if row_id_match else len(clean_line)
            if row_id_match and row_id_match.start() and clean_line[row_id_match.start() - 1] == "[":
                access_end -= 1
            body_start = address_match.end() if line_index == 0 else 0
            payload = clean_line[body_start:access_end]
            trimmed = payload.strip()
            if not trimmed:
                continue
            gap = re.search(r"\s{3,}", trimmed)
            if gap:
                block_value = trimmed[:gap.start()].strip()
                access_value = trimmed[gap.end():].strip()
            else:
                first_value_offset = len(payload) - len(payload.lstrip())
                if body_start + first_value_offset >= block_access_boundary:
                    block_value = ""
                    access_value = trimmed
                else:
                    block_value = trimmed
                    access_value = ""
            if block_value.strip():
                block_values.append(block_value.strip())
            if access_value.strip():
                access_values.append(access_value.strip())
        block = " ".join(block_values)
        access = " ".join(access_values)
        id_start, id_end = id_matches[0].span()
        if id_start and segment_text[id_start - 1] == "[" and id_end < len(segment_text) and segment_text[id_end] == "]":
            id_start -= 1
            id_end += 1
        source_id_cell = segment_text[id_start:id_end]
        if not block or not source_id_cell:
            raise ValueError(f"Memory-map row {source_req_id} is missing its address block or native Req_ID cell.")
        native_fields = {
            headers[0]: start_address,
            headers[1]: end_address,
            headers[2]: re.sub(r"\s+", " ", block).strip(),
            headers[3]: re.sub(r"\s+", " ", access).strip(),
            headers[4]: re.sub(r"\s+", " ", source_id_cell).strip(),
        }
        source_span_start = offsets[start_index]
        source_span_end = offsets[start_index + last_content_index] + len(content_lines[-1])
        span_text = page_text[source_span_start:source_span_end]
        fields = {
            "start_address": start_address,
            "end_address": end_address,
            "address_block": native_fields[headers[2]],
            "access": native_fields[headers[3]],
        }
        metadata: dict[str, object] = {
            "schema_version": SOURCE_TABLE_METADATA_VERSION,
            "kind": INTERCONNECT_MEMORY_MAP_KIND,
            "native_title": title,
            "source_section": source_section,
            "table_caption": caption,
            "source_file": source_file,
            "source_req_id": source_req_id,
            "source_headers": headers,
            "native_fields": native_fields,
            "fields": fields,
            "provenance": {
                "source_revision_sha256": source_revision_sha256,
                "source_page": page,
                "span_start_char": source_span_start,
                "span_end_char": source_span_end,
                "span_sha256": hashlib.sha256(span_text.encode("utf-8")).hexdigest(),
                "line_start": start_index + 1,
                "line_end": start_index + last_content_index + 1,
            },
        }
        validate_interconnect_memory_map_metadata(metadata)
        metadata["table_identity"] = memory_map_table_identity(metadata)
        records.append(metadata)
    return records
