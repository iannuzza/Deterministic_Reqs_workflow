"""Local OCR and conservative raster topology; never accepts authored interpretations."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import shutil
import subprocess
from process_launch import run_background
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import networkx as nx
import numpy as np
from PIL import Image

RULE_ID = "local-pixel-topology-v1"
MAX_NODES = 160
OCR_SCALE = 3


class TopologyRecognitionLimit(ValueError):
    """Keep OCR evidence while explicitly declining unbounded topology."""


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def fingerprint(value: object) -> str:
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


def implementation_identity() -> dict:
    return {
        "rule_id": RULE_ID, "python_sha256": digest(Path(__file__).read_bytes()),
        "ocr_adapter_sha256": digest(Path(__file__).with_name("local_windows_ocr.ps1").read_bytes()),
        "opencv": cv2.__version__, "numpy": np.__version__, "ocr_scale": OCR_SCALE,
    }


def windows_ocr(image: Image.Image | None = None, *, language: str = "en-US") -> dict:
    executable = shutil.which("powershell")
    if not executable:
        raise RuntimeError("Local Windows OCR requires PowerShell and an installed Windows OCR language.")
    command = [executable, "-NoProfile", "-NonInteractive", "-File",
               str(Path(__file__).with_name("local_windows_ocr.ps1")), "-Language", language]
    with TemporaryDirectory(prefix="local-figure-ocr-") as directory:
        if image is None:
            command.append("-Info")
        else:
            path = Path(directory) / "cached-pixels.png"
            image.save(path)
            command.extend(["-ImagePath", str(path)])
        result = run_background(command, capture_output=True, encoding="utf-8-sig", timeout=90,
                               )
    if result.returncode:
        raise RuntimeError("Local OCR failed: " + result.stderr.strip())
    return json.loads(result.stdout)


def _contains(outer, inner, margin=0) -> bool:
    return (outer[0] - margin <= inner[0] and outer[1] - margin <= inner[1]
            and inner[2] <= outer[2] + margin and inner[3] <= outer[3] + margin)


def _area(box) -> float:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _overlap(first, second) -> float:
    return _area([max(first[0], second[0]), max(first[1], second[1]),
                  min(first[2], second[2]), min(first[3], second[3])])


def _shapes(rgb: np.ndarray) -> list[dict]:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    masks = [(gray < 140).astype(np.uint8) * 255]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    masks.append(cv2.morphologyEx(
        ((hsv[:, :, 1] > 35) & (hsv[:, :, 2] > 80) & (gray > 70)).astype(np.uint8) * 255,
        cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8),
    ))
    quantized = (rgb // 32).astype(np.int32)
    keys = quantized[:, :, 0] * 64 + quantized[:, :, 1] * 8 + quantized[:, :, 2]
    values, counts = np.unique(keys, return_counts=True)
    for key, count in zip(values, counts):
        red, green, blue = int(key // 64), int(key // 8 % 8), int(key % 8)
        if count < 150 or max(red, green, blue) - min(red, green, blue) < 1:
            continue
        mask = (keys == key).astype(np.uint8) * 255
        masks.append(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)))
    result = []
    image_area = rgb.shape[0] * rgb.shape[1]
    for mask in masks:
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            if width < 35 or height < 20 or area < 350 or area > image_area * .98:
                continue
            perimeter = cv2.arcLength(contour, True)
            polygon = cv2.approxPolyDP(contour, .025 * perimeter, True)
            extent = area / (width * height)
            if len(polygon) == 4 and extent >= .4:
                kind = "decision" if extent < .68 else "process"
            elif 5 <= len(polygon) <= 12 and extent > .55 and 4 * np.pi * area / max(1, perimeter**2) > .45:
                kind = "state"
            else:
                continue
            box = [int(x), int(y), int(x + width), int(y + height)]
            if any(_overlap(box, item["bbox"]) / max(_area(box), _area(item["bbox"])) > .85 for item in result):
                continue
            result.append({"bbox": box, "shape": kind})
    return sorted(result, key=lambda item: (item["bbox"][1], item["bbox"][0], _area(item["bbox"])))


def _bind_labels(shapes: list[dict], lines: list[dict]) -> tuple[list[dict], list[dict]]:
    owned = [[] for _ in shapes]
    unbound = []
    for line_index, line in enumerate(lines):
        for word_index, word in enumerate(line.get("words", [])):
            text = str(word.get("text", "")).strip()
            if not text:
                continue
            choices = [index for index, shape in enumerate(shapes)
                       if _contains(shape["bbox"], word["bbox"], margin=2)]
            item = {**word, "line_index": line_index, "word_index": word_index}
            if choices:
                owner = min(choices, key=lambda index: _area(shapes[index]["bbox"]))
                owned[owner].append(item)
            else:
                unbound.append(item)
    nodes = []
    for shape, words in zip(shapes, owned):
        if not words:
            continue
        label = " ".join(word["text"] for word in sorted(words, key=lambda word: (word["line_index"], word["word_index"])))
        if not re.search(r"[A-Za-z0-9]", label):
            continue
        nodes.append({**shape, "label": label, "ocr_words": words})
    if len(nodes) > MAX_NODES:
        raise TopologyRecognitionLimit("Too many candidate nodes for bounded deterministic topology analysis.")
    for index, node in enumerate(nodes):
        node["node_id"] = "node-" + str(index + 1)
    for node in nodes:
        parents = [parent for parent in nodes if parent is not node
                   and _area(parent["bbox"]) > _area(node["bbox"]) * 1.15
                   and _contains(parent["bbox"], node["bbox"], margin=2)]
        node["parent"] = min(parents, key=lambda parent: _area(parent["bbox"]))["node_id"] if parents else ""
    for node in nodes:
        if any(child["parent"] == node["node_id"] for child in nodes):
            node["shape"] = "container"
    return nodes, unbound


def _arrow_at_box(component: np.ndarray, box, word_height: float) -> bool:
    ys, xs = np.nonzero(component)
    if not len(xs):
        return False
    x0, y0, x1, y1 = box
    distances = [
        np.abs(xs - x0) + np.maximum(y0 - ys, 0) + np.maximum(ys - y1, 0),
        np.abs(xs - x1) + np.maximum(y0 - ys, 0) + np.maximum(ys - y1, 0),
        np.abs(ys - y0) + np.maximum(x0 - xs, 0) + np.maximum(xs - x1, 0),
        np.abs(ys - y1) + np.maximum(x0 - xs, 0) + np.maximum(xs - x1, 0),
    ]
    side = min(range(4), key=lambda index: int(distances[index].min()))
    nearest = np.argmin(distances[side])
    px, py = int(xs[nearest]), int(ys[nearest])
    span = max(12, min(40, round(word_height * 1.8)))
    widths = []
    for offset in range(1, span):
        if side < 2:
            x = x0 - offset if side == 0 else x1 + offset
            sample = component[max(0, py - span):py + span + 1, x] if 0 <= x < component.shape[1] else []
        else:
            y = y0 - offset if side == 2 else y1 + offset
            sample = component[y, max(0, px - span):px + span + 1] if 0 <= y < component.shape[0] else []
        widths.append(int(np.count_nonzero(sample)))
    peak = int(np.argmax(widths)) if widths else 0
    return (2 <= peak < len(widths) - 3 and widths[peak] >= 5
            and min(widths[:peak]) <= widths[peak] * .55
            and min(widths[peak + 2:]) <= widths[peak] * .45)


def _connections(rgb: np.ndarray, nodes: list[dict], lines: list[dict], unbound: list[dict]) -> tuple[list[dict], list[dict]]:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    channel_max, channel_min = rgb.max(axis=2), rgb.min(axis=2)
    ink = ((gray < 120) | ((channel_max.astype(int) - channel_min.astype(int) > 140) & (channel_min < 110))).astype(np.uint8)
    for line in lines:
        for word in line.get("words", []):
            x0, y0, x1, y1 = [round(value) for value in word["bbox"]]
            cv2.rectangle(ink, (max(0, x0 - 2), max(0, y0 - 2)), (x1 + 2, y1 + 2), 0, -1)
    leaves = [node for node in nodes if node["shape"] != "container"]
    for node in nodes:
        x0, y0, x1, y1 = node["bbox"]
        if node["shape"] == "container":
            border = np.zeros_like(ink)
            cv2.rectangle(border, (x0, y0), (x1, y1), 1, 2)
            if np.count_nonzero(ink & border) > np.count_nonzero(border) * .3:
                cv2.rectangle(ink, (x0, y0), (x1, y1), 0, 3)
        else:
            cv2.rectangle(ink, (max(0, x0 - 3), max(0, y0 - 3)), (x1 + 3, y1 + 3), 0, -1)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    heights = [word["bbox"][3] - word["bbox"][1] for line in lines for word in line.get("words", [])]
    word_height = float(np.median(heights)) if heights else 10
    tolerance = max(5, min(18, round(word_height * .7)))
    edges, unresolved = [], []
    for index in range(1, count):
        if stats[index, cv2.CC_STAT_AREA] < 12:
            continue
        left, top, width, height = (int(value) for value in stats[index, :4])
        local = labels[top:top + height, left:left + width] == index
        ys, xs = np.nonzero(local)
        ys, xs = ys + top, xs + left
        attachments = []
        for node in leaves:
            x0, y0, x1, y1 = node["bbox"]
            if left > x1 + tolerance or left + width < x0 - tolerance or top > y1 + tolerance or top + height < y0 - tolerance:
                continue
            dx = np.maximum(np.maximum(x0 - xs, xs - x1), 0)
            dy = np.maximum(np.maximum(y0 - ys, ys - y1), 0)
            if np.min(dx + dy) <= tolerance:
                attachments.append(node)
        if len(attachments) < 2:
            continue
        if len(attachments) != 2:
            unresolved.append({"node_ids": [node["node_id"] for node in attachments],
                               "reason": "Crossing/junction has more than two possible endpoints."})
            continue
        component = np.zeros(ink.shape, dtype=bool)
        component[top:top + height, left:left + width] = local
        arrowheads = [_arrow_at_box(component, node["bbox"], word_height) for node in attachments]
        if not any(arrowheads):
            unresolved.append({"node_ids": [node["node_id"] for node in attachments],
                               "reason": "Connector direction is not verified by an arrowhead."})
            continue
        nearby = []
        for word in unbound:
            x0, y0, x1, y1 = [round(value) for value in word["bbox"]]
            neighborhood = component[max(0, y0 - tolerance):y1 + tolerance, max(0, x0 - tolerance):x1 + tolerance]
            if neighborhood.any():
                nearby.append(word)
        condition = " ".join(word["text"] for word in sorted(nearby, key=lambda word: (word["line_index"], word["word_index"])))
        for target in range(2):
            if arrowheads[target]:
                edges.append({
                    "source": attachments[1 - target]["node_id"], "target": attachments[target]["node_id"],
                    "condition_label": condition,
                    "basis": "connected_pixel_component_and_arrowhead_profile",
                })
    unique = {fingerprint(edge): edge for edge in edges}
    return sorted(unique.values(), key=lambda edge: (edge["source"], edge["target"], edge["condition_label"])), unresolved


def analyze_pixels(image: Image.Image, ocr: dict) -> dict:
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    rgb = np.asarray(image.convert("RGB"))
    recognition_gaps = []
    try:
        nodes, unbound = _bind_labels(_shapes(rgb), ocr.get("lines", []))
    except TopologyRecognitionLimit as error:
        nodes, unbound = [], []
        recognition_gaps.append(str(error) + " Shape topology remains NOT_CHECKED; raw OCR is retained.")
    edges, unresolved = _connections(rgb, nodes, ocr.get("lines", []), unbound)
    graph = nx.DiGraph()
    graph.add_nodes_from(node["node_id"] for node in nodes)
    graph.add_edges_from((edge["source"], edge["target"]) for edge in edges)
    cycles = []
    for cycle in itertools.islice(nx.simple_cycles(graph, length_bound=20), 201):
        first = min(range(len(cycle)), key=lambda index: cycle[index])
        cycles.append(cycle[first:] + cycle[:first])
    cycles.sort()
    gaps = [
        "OCR labels are machine readings, not human-verified source transcription.",
        "Functional roles, data/control/status classification and unlabelled guards are not inferred from names.",
        "Raster recognition does not certify exhaustive diagram or behavioral coverage.",
    ] + recognition_gaps
    if len(cycles) > 200:
        cycles = cycles[:200]
        gaps.append("Cycle enumeration reached its bounded limit; additional cycles remain NOT_CHECKED.")
    if unresolved:
        gaps.append(str(len(unresolved)) + " connector groups have ambiguous direction or junctions.")
    if not nodes:
        gaps.append("No labelled graphical nodes could be bound to recognized shapes.")
    if not edges:
        gaps.append("No directed connector could be verified.")
    return {
        "status": "PARTIAL" if nodes and edges else "NOT_CHECKED", "nodes": nodes,
        "edges": edges, "cycles": cycles, "unresolved_connectors": unresolved, "gaps": gaps,
        "recognized_text_lines": [{"text": line["text"], "words": line.get("words", [])}
                                  for line in ocr.get("lines", []) if str(line.get("text", "")).strip()],
        "confidence_available": ocr.get("confidence_available", False),
        "text_angle": ocr.get("text_angle"), "complete_semantic_interpretation": False,
    }


def render_analysis(analysis: dict) -> str:
    lines = ["Deterministic local image analysis: " + analysis["status"] + "."]
    nodes = {node["node_id"]: node for node in analysis["nodes"]}
    for node in analysis["nodes"]:
        parent = nodes.get(node["parent"])
        text = f'{node["shape"].capitalize()} "{node["label"]}"'
        if parent:
            text += f' is inside "{parent["label"]}"'
        lines.append(text + ".")
        children = [child["label"] for child in analysis["nodes"] if child["parent"] == node["node_id"]]
        if children:
            lines.append('Container "' + node["label"] + '" groups these recognized internal elements: '
                         + "; ".join('"' + label + '"' for label in children) + ".")
    for edge in analysis["edges"]:
        text = f'Observed directed path: "{nodes[edge["source"]]["label"]}" to "{nodes[edge["target"]]["label"]}"'
        text += ('; nearby connector label: "' + edge["condition_label"] + '"'
                 if edge["condition_label"] else "; no readable guard/action label was bound")
        lines.append(text + ".")
    for cycle in analysis["cycles"]:
        lines.append("Detected directed cycle: " + " -> ".join('"' + nodes[key]["label"] + '"' for key in cycle + cycle[:1]) + ".")
    for group in analysis["unresolved_connectors"]:
        lines.append("Unresolved connector group near " + ", ".join('"' + nodes[key]["label"] + '"' for key in group["node_ids"])
                     + ": " + group["reason"] + " Directed behavior remains NOT_CHECKED.")
    if analysis.get("recognized_text_lines"):
        lines.append("Machine OCR transcription, including labels not bound to a recognized shape "
                     "(not a verified logical or temporal sequence):\n"
                     + "\n".join(line["text"] for line in analysis["recognized_text_lines"]))
    if analysis.get("source_phases"):
        lines.append(analysis["source_phases"]["text"])
    for support in analysis.get("source_support", []):
        lines.append(f'Associated cached source text (page {support["page"]}, not an inferred graph edge): ' + support["text"])
    lines.extend("NOT_CHECKED: " + gap for gap in analysis["gaps"])
    return "\n\n".join(lines)


def analyze_local_image(image: Image.Image, cache_directory: Path, *, language: str = "en-US") -> dict:
    identity = windows_ocr(language=language)
    implementation = implementation_identity()
    pixels = image.convert("RGB")
    input_sha = digest(pixels.tobytes())
    scale = min(OCR_SCALE, min(4500, identity["max_image_dimension"]) / max(pixels.size),
                math.sqrt(9_000_000 / (pixels.width * pixels.height)))
    scaled = pixels.resize((round(pixels.width * scale), round(pixels.height * scale)), Image.Resampling.LANCZOS)
    key = fingerprint({"pixels": input_sha, "size": pixels.size, "implementation": implementation, "engine": identity})
    cache_directory.mkdir(parents=True, exist_ok=True)
    cache = cache_directory / (key + ".json")
    if cache.exists():
        payload = json.loads(cache.read_text(encoding="utf-8"))
        if payload.get("cache_key") != key or payload.get("payload_sha256") != fingerprint(payload.get("analysis")):
            raise ValueError("Local OCR/topology cache binding changed.")
        ocr = payload.get("ocr", {})
        existing = payload["analysis"]
        if (ocr.get("identity") != identity
            or fingerprint(ocr) != existing.get("machine_provenance", {}).get("ocr_result_sha256")
            or {key: value for key, value in existing.items() if key != "machine_provenance"} != analyze_pixels(scaled, ocr)):
            raise ValueError("Local OCR/topology cache cannot be reproduced from its raw machine evidence.")
        return payload["analysis"]
    if max(scaled.size) > identity["max_image_dimension"]:
        raise ValueError("Cached figure exceeds the installed local OCR image limit after scaling.")
    ocr = windows_ocr(scaled, language=language)
    if ocr["identity"] != identity:
        raise ValueError("The local OCR implementation changed during analysis.")
    analysis = analyze_pixels(scaled, ocr)
    analysis["machine_provenance"] = {
        "rule_id": RULE_ID, "origin": "local_cached_pixels", "input_pixels_sha256": input_sha,
        "input_size": list(pixels.size), "implementation": implementation, "ocr_engine": identity,
        "analysis_size": list(scaled.size),
        "ocr_result_sha256": fingerprint(ocr), "llm_used": False, "copilot_observations_used": False,
    }
    cache.write_text(json.dumps({
        "cache_key": key, "analysis": analysis, "payload_sha256": fingerprint(analysis), "ocr": ocr,
    }, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
    return analysis
