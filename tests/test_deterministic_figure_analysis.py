import copy
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from io import BytesIO
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import deterministic_figure_analysis as analysis
import graphical_evidence_pilot as owner


def synthetic_diagram(*, arrow=True):
    image = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 580, 380), fill=(200, 220, 250))
    draw.rectangle((80, 100, 220, 180), fill="white", outline="black", width=2)
    draw.rectangle((360, 100, 500, 180), fill="white", outline="black", width=2)
    draw.line((220, 140, 359, 140), fill="black", width=2)
    if arrow:
        draw.polygon(((359, 140), (346, 132), (346, 148)), fill="black")
    words = [
        {"text": "SESSION", "bbox": [35, 35, 130, 55]},
        {"text": "WAIT", "bbox": [105, 120, 160, 140]},
        {"text": "RUN", "bbox": [385, 120, 435, 140]},
    ]
    return image, {
        "confidence_available": False, "text_angle": None,
        "lines": [{"text": word["text"], "words": [word]} for word in words],
    }


class DeterministicFigureAnalysisTests(unittest.TestCase):
    def test_separate_raster_mask_preserves_foreground_and_removes_black_transparency(self):
        from retrieval.source_evidence import decode_cached_raster

        def encoded(image):
            stream = BytesIO()
            image.save(stream, format="PNG")
            return {"encoding": "base64", "data": base64.b64encode(stream.getvalue()).decode("ascii")}

        color = Image.new("RGBA", (40, 20), (0, 0, 0, 255))
        mask = Image.new("L", color.size, 0)
        ImageDraw.Draw(mask).rectangle((10, 5, 25, 12), fill=255)
        with decode_cached_raster({"image": encoded(color), "mask": encoded(mask)}) as corrected:
            self.assertEqual(corrected.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(corrected.getpixel((15, 8)), (0, 0, 0))
        with decode_cached_raster({"image": encoded(color)}) as opaque:
            self.assertEqual(opaque.getpixel((0, 0)), (0, 0, 0))
        with self.assertRaisesRegex(ValueError, "dimensions differ"):
            decode_cached_raster({"image": encoded(color), "mask": encoded(Image.new("L", (1, 1)))})

    def test_pixels_produce_containment_and_directed_edge_without_authored_facts(self):
        image, ocr = synthetic_diagram()
        result = analysis.analyze_pixels(image, ocr)
        nodes = {node["label"]: node for node in result["nodes"]}
        self.assertIn("SESSION", nodes)
        self.assertIn("WAIT", nodes)
        self.assertIn("RUN", nodes)
        self.assertEqual(nodes["WAIT"]["parent"], nodes["SESSION"]["node_id"])
        self.assertEqual(nodes["SESSION"]["shape"], "container")
        self.assertEqual(
            {(edge["source"], edge["target"]) for edge in result["edges"]},
            {(nodes["WAIT"]["node_id"], nodes["RUN"]["node_id"])},
        )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["complete_semantic_interpretation"])
        self.assertEqual(result, analysis.analyze_pixels(image, copy.deepcopy(ocr)))

    def test_undirected_connector_is_not_promoted_to_a_transition(self):
        image, ocr = synthetic_diagram(arrow=False)
        result = analysis.analyze_pixels(image, ocr)
        self.assertEqual(result["edges"], [])
        self.assertEqual(result["status"], "NOT_CHECKED")
        self.assertTrue(result["unresolved_connectors"])

    def test_empty_ocr_cannot_close_interpretation(self):
        image, _ = synthetic_diagram()
        result = analysis.analyze_pixels(image, {"lines": [], "confidence_available": False})
        self.assertEqual(result["nodes"], [])
        self.assertEqual(result["edges"], [])
        self.assertEqual(result["status"], "NOT_CHECKED")

    def test_gradient_filled_states_are_detected_as_whole_shapes(self):
        image = Image.new("RGB", (500, 220), "white")
        draw = ImageDraw.Draw(image)
        for center in (130, 370):
            for y in range(60, 141):
                half = round(80 * max(0, 1 - ((y - 100) / 40) ** 2) ** .5)
                draw.line((center - half, y, center + half, y), fill=(100 + y // 2, 210, 80 + y // 2))
        words = [
            {"text": "STATE_A", "bbox": [100, 90, 160, 110]},
            {"text": "STATE_B", "bbox": [340, 90, 400, 110]},
        ]
        result = analysis.analyze_pixels(image, {"lines": [{"text": word["text"], "words": [word]} for word in words]})
        self.assertEqual({node["label"] for node in result["nodes"]}, {"STATE_A", "STATE_B"})

    def test_cache_binds_pixels_implementation_and_raw_ocr(self):
        image, ocr = synthetic_diagram()
        identity = {"engine": "synthetic-test", "language": "en-US", "max_image_dimension": 10000}
        scaled_ocr = copy.deepcopy(ocr)
        for line in scaled_ocr["lines"]:
            for word in line["words"]:
                word["bbox"] = [value * analysis.OCR_SCALE for value in word["bbox"]]
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            with patch.object(analysis, "windows_ocr", side_effect=[identity, dict(scaled_ocr, identity=identity), identity]):
                first = analysis.analyze_local_image(image, cache)
                second = analysis.analyze_local_image(image, cache)
            self.assertEqual(first, second)
            provenance = first["machine_provenance"]
            self.assertFalse(provenance["llm_used"])
            self.assertFalse(provenance["copilot_observations_used"])
            file = next(cache.glob("*.json"))
            payload = json.loads(file.read_text(encoding="utf-8"))
            payload["analysis"]["status"] = "COMPLETE"
            file.write_text(json.dumps(payload), encoding="utf-8")
            with patch.object(analysis, "windows_ocr", return_value=identity), self.assertRaisesRegex(ValueError, "cache binding"):
                analysis.analyze_local_image(image, cache)

    def test_external_observation_execution_route_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Externally authored figure observations are forbidden"):
            owner.apply_behavioral_figure_reviews(Path("unused"), Path("unused.xlsx"), {"any": {"observations": []}}, "actor")

    @unittest.skipUnless(sys.platform == "win32", "Installed Windows OCR integration")
    def test_real_local_ocr_reads_synthetic_pixels(self):
        image = Image.new("RGB", (600, 160), "white")
        ImageDraw.Draw(image).text((40, 40), "WAIT RUN", fill="black", font=ImageFont.load_default(size=48))
        result = analysis.windows_ocr(image)
        words = " ".join(line["text"] for line in result["lines"])
        self.assertIn("WAIT", words.upper())
        self.assertIn("RUN", words.upper())
        self.assertEqual(result["identity"]["engine"], "Windows.Media.Ocr")

    def test_shared_owner_ignores_authored_observations_and_preserves_other_rows(self):
        from tests.test_figure_draft_compile import FigureDraftCompileTests

        fixture = FigureDraftCompileTests("runTest")
        fixture.setUp()
        try:
            rows = fixture.cached_description_candidates()
            owner._write_review_sheet(fixture.book, rows)
            (fixture.root / "config" / "validation_mode.json").write_text("{}", encoding="utf-8")
            before = {row["candidate_id"]: row for row in owner._read_review_rows(fixture.book)}
            with patch("pymupdf.open", side_effect=AssertionError("No source PDF reopening")), patch.object(
                owner, "_compose_bound_figure_description", side_effect=AssertionError("No authored observations"),
            ):
                result = owner.compile_deterministic_figure_review(
                    fixture.root, fixture.book, "test-actor", candidate_ids=(rows[0]["candidate_id"],),
                )
            after = {row["candidate_id"]: row for row in owner._read_review_rows(fixture.book)}
            self.assertEqual(after[rows[1]["candidate_id"]], before[rows[1]["candidate_id"]])
            changed = after[rows[0]["candidate_id"]]
            self.assertTrue(changed["machine_proposal_statement"].startswith("Deterministic local image analysis:"))
            self.assertEqual(changed["machine_proposal_statement"], changed["candidate_statement"])
            self.assertFalse(result["llm_used"])
            self.assertEqual(result["updated_candidates"], [rows[0]["candidate_id"]])
        finally:
            fixture.tearDown()

    def test_existing_draft_entry_point_uses_pixels_not_the_observation_json(self):
        from tests.test_figure_draft_compile import FigureDraftCompileTests

        fixture = FigureDraftCompileTests("runTest")
        fixture.setUp()
        try:
            rows = fixture.cached_description_candidates()
            owner._write_review_sheet(fixture.book, rows)
            with patch("pymupdf.open", side_effect=AssertionError("No PDF fallback")), patch.object(
                owner, "_load_bound_figure_interpretations", side_effect=AssertionError("No observation JSON"),
            ), patch.object(
                owner, "_compose_bound_figure_description", side_effect=AssertionError("No authored description"),
            ):
                owner.compile_first_figure_draft(fixture.root, fixture.book, "local-test")
            for row in owner._read_review_rows(fixture.book):
                synthesis = json.loads(row["evidence_text"])["descriptive_synthesis"]
                self.assertEqual(synthesis["method"], analysis.RULE_ID)
                self.assertTrue(row["machine_proposal_statement"].startswith("Deterministic local image analysis:"))
        finally:
            fixture.tearDown()

    def test_full_regeneration_includes_approved_timing_math_and_rejects_all_legacy_inputs(self):
        from tests.test_figure_draft_compile import FigureDraftCompileTests

        fixture = FigureDraftCompileTests("runTest")
        fixture.setUp()
        try:
            rows = fixture.cached_description_candidates()
            rows[0].update(machine_proposal_statement="LEGACY TIMING MUST NOT SURVIVE.",
                           candidate_statement="LEGACY TIMING MUST NOT SURVIVE.",
                           translation_review_decision="approved", translation_reviewer="original-reviewer",
                           translation_reviewed_at="2026-01-01", translation_approval_fingerprint="prior-approval")
            first = json.loads(rows[0]["evidence_text"])
            first["descriptive_synthesis"] = {"method": "old-producer", "interpretation": {"figure_type": "timing", "aspects": {}}}
            rows[0]["evidence_text"] = json.dumps(first)
            rows[1].update(machine_proposal_statement="LEGACY MATH MUST NOT SURVIVE.",
                           candidate_statement="LEGACY MATH MUST NOT SURVIVE.")
            second = json.loads(rows[1]["evidence_text"])
            second["descriptive_synthesis"] = {
                "method": "old-producer", "math_algorithm": {"equations": ["invented"]},
                "interpretation": {"figure_type": "diagram", "aspects": {}},
            }
            rows[1]["evidence_text"] = json.dumps(second)
            requirement = fixture.candidate("8", content_class="Requirement")
            owner._write_review_sheet(fixture.book, rows + [requirement])
            (fixture.root / "config" / "validation_mode.json").write_text("{}", encoding="utf-8")
            before = {row["candidate_id"]: row for row in owner._read_review_rows(fixture.book)}
            fixture.book.with_name("figure_bound_interpretations.json").write_text("NOT VALID JSON", encoding="utf-8")
            fixture.book.with_name("figure_description_proposals.json").write_text("NOT VALID JSON", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "explicit reviewed-update"):
                owner.compile_deterministic_figure_review(fixture.root, fixture.book, "actor", regenerate_all_descriptions=True)
            with patch("pymupdf.open", side_effect=AssertionError("No PDF")), patch.object(
                owner, "_load_bound_figure_interpretations", side_effect=AssertionError("No authored observations"),
            ), patch.object(
                owner, "_compose_bound_figure_description", side_effect=AssertionError("No legacy composer"),
            ):
                result = owner.compile_deterministic_figure_review(
                    fixture.root, fixture.book, "actor", regenerate_all_descriptions=True, authorize_reviewed_updates=True,
                )
            after = {row["candidate_id"]: row for row in owner._read_review_rows(fixture.book)}
            self.assertTrue(result["regenerated_all_active_descriptions"])
            self.assertEqual(result["active_descriptions_analyzed"], 2)
            self.assertEqual(result["legacy_producers_remaining"], 0)
            self.assertEqual(after[requirement["candidate_id"]], before[requirement["candidate_id"]])
            for identity in (rows[0]["candidate_id"], rows[1]["candidate_id"]):
                row = after[identity]
                self.assertNotIn("LEGACY", row["machine_proposal_statement"])
                self.assertEqual(row["machine_proposal_statement"], row["candidate_statement"])
                evidence = json.loads(row["evidence_text"])
                self.assertFalse(evidence["descriptive_synthesis"]["legacy_description_used"])
                self.assertNotIn("math_algorithm", evidence["descriptive_synthesis"])
            self.assertEqual(after[rows[0]["candidate_id"]]["translation_review_decision"], "pending_review")
            self.assertEqual(after[rows[0]["candidate_id"]]["translation_reviewer"], "original-reviewer")
            history = fixture.book.with_name("approval_history.jsonl").read_text(encoding="utf-8")
            self.assertIn("LEGACY TIMING MUST NOT SURVIVE", history)
        finally:
            fixture.tearDown()

    def test_fresh_phase_generation_binds_all_measurements_to_only_the_active_phase(self):
        from phase_inventory_review import describe_source_phases

        records = [{"record_id": "test-definition", "text": (
            "Definitions:\n o Acquire: where all user configured measures are executed and DSP runs algorithms.\n"
            " o Standby: where measures are finished, only DSP finishes processing.\n"
            "The Frame Slot is the interval for a single operation. Division parameters define its rate.\n"
            "With x = red,green,blue and infrared.\n"
        )}]
        result = describe_source_phases(records)
        phases = {item["name"]: item for item in result["phases"]}
        self.assertEqual(phases["Acquire"]["measurements"], ["RED", "GREEN", "BLUE", "INFRARED"])
        self.assertEqual(phases["Standby"]["measurements"], [])
        self.assertFalse(result["legacy_description_used"])
        self.assertNotIn("ECG", result["text"])


if __name__ == "__main__":
    unittest.main()
