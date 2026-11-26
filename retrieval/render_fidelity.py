"""Reject lost source strokes and spurious ink in source-blank regions."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageFilter


class RenderFidelityError(ValueError):
    def __init__(self, report: dict):
        self.report = report
        context = (
            f" Figure: {report['caption']}; source: {report.get('source_file', '')}."
            if report.get("caption") else ""
        )
        super().__init__(
            f"Rendering blocked: {report['lost_stroke_count']} source-visible stroke regions "
            f"are missing or faded; {report['spurious_ink_count']} spurious ink regions "
            "appear in source-blank space. No approval or lower-quality fallback is permitted." + context
        )


def _visible_grayscale(image: Image.Image) -> Image.Image:
    with image.convert("RGBA") as rgba, Image.new("RGBA", image.size, "white") as background:
        background.alpha_composite(rgba)
        return background.convert("L")


def _stroke_regions(mask: np.ndarray) -> list[dict]:
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    regions = []
    for index in range(1, count):
        x, y, width, height, area = (int(value) for value in stats[index])
        if area >= 6 and max(width, height) >= 8:
            regions.append({"bbox": [x, y, x + width, y + height], "pixels": area})
    regions.sort(key=lambda item: (-item["pixels"], item["bbox"]))
    return regions


def inspect_render_fidelity(
    reference: Image.Image, candidate: Image.Image, *, comparison_mask: Image.Image | None = None,
) -> dict:
    """Compare diagnostic copies, never resize or modify publication pixels."""
    if reference.width < 1 or reference.height < 1 or candidate.width < 1 or candidate.height < 1:
        raise ValueError("Rendering fidelity needs nonempty source and candidate images.")
    valid = np.ones((reference.height, reference.width), dtype=bool)
    if comparison_mask is not None:
        if comparison_mask.size != reference.size:
            raise ValueError("Rendering fidelity comparison mask has incompatible source geometry.")
        with comparison_mask.convert("L") as allowed:
            valid = np.asarray(allowed) > 0
        if not valid.any():
            raise ValueError("Rendering fidelity needs source pixels fully inside the reviewed crop.")
    # Floor/ceil clipping adds less than two pixels per axis at either resolution.
    aspect_intervals = [
        (max(0, image.width - 2) / image.height,
         image.width / (image.height - 2) if image.height > 2 else float("inf"))
        for image in (reference, candidate)
    ]
    if max(low for low, _high in aspect_intervals) > min(high for _low, high in aspect_intervals):
        raise ValueError(
            "Rendering fidelity comparison has incompatible source geometry "
            f"(reference {reference.width}x{reference.height}, "
            f"candidate {candidate.width}x{candidate.height}; raster-edge tolerance 2 pixels)."
        )
    with _visible_grayscale(reference) as source, _visible_grayscale(candidate) as rendered:
        with rendered.resize(source.size, Image.Resampling.LANCZOS) as comparison:
            with comparison.filter(ImageFilter.MinFilter(3)) as aligned:
                original = np.asarray(source, dtype=np.float32)
                result = np.asarray(aligned, dtype=np.float32)
                missing = ((original <= 220) & (result >= 245)).astype(np.uint8)
            with source.filter(ImageFilter.MinFilter(3)) as source_neighborhood:
                nearby_source = np.asarray(source_neighborhood, dtype=np.float32)
                comparison_pixels = np.asarray(comparison, dtype=np.float32)
                added = ((nearby_source >= 245) & (comparison_pixels <= 220)).astype(np.uint8)
    lost = _stroke_regions(missing & valid.astype(np.uint8))
    spurious = _stroke_regions(added & valid.astype(np.uint8))
    return {
        "rule": "source-visible-strokes-and-background-v3",
        "status": "FAIL" if lost or spurious else "PASS",
        "reference_size": list(reference.size),
        "candidate_size": list(candidate.size),
        "visible_source_maximum_luma": 220,
        "missing_candidate_minimum_luma": 245,
        "excluded_clip_edge_pixels": int(valid.size - valid.sum()),
        "raster_edge_rounding_tolerance_pixels": 2,
        "alignment_tolerance_reference_pixels": 1,
        "minimum_stroke_span_reference_pixels": 8,
        "lost_stroke_count": len(lost),
        "lost_strokes_shown": lost[:20],
        "blank_source_minimum_luma": 245,
        "spurious_ink_maximum_luma": 220,
        "spurious_ink_count": len(spurious),
        "spurious_ink_shown": spurious[:20],
    }


def require_render_fidelity(
    reference: Image.Image, candidate: Image.Image, *, comparison_mask: Image.Image | None = None,
) -> dict:
    report = inspect_render_fidelity(reference, candidate, comparison_mask=comparison_mask)
    if report["status"] != "PASS":
        raise RenderFidelityError(report)
    return report
