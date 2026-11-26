import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from retrieval.source_evidence import (
    cached_caption_image_point, cached_figure_image, resolve_cached_figure_regions, verify_cached_figure,
)


class FigureImageBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / "rag.sqlite"
        with closing(sqlite3.connect(self.db)) as connection:
            connection.execute("CREATE TABLE source_evidence_pages("
                               "source_file,sha256,page,text,layout_json,vector_json,page_png,geometry_json)")

    def tearDown(self):
        self.temp.cleanup()

    def page(self, number, *, caption=True, graphic=True, prose=False):
        image = Image.new("RGB", (100, 100), "white")
        if graphic:
            ImageDraw.Draw(image).rectangle((20, 10, 79, 79), fill="blue")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        blocks = []
        if graphic:
            blocks.append({"type": 1, "bbox": [20, 30, 80, 80]})
        if caption:
            blocks.append({"type": 0, "lines": [{"bbox": [20, 85, 80, 95],
                                               "spans": [{"text": "Figure 1: Example"}]}]})
        if prose:
            blocks.append({"type": 0, "lines": [{"bbox": [5, 1, 90, 8],
                                               "spans": [{"text": "Another figure or source paragraph"}]}]})
        text = ("Figure 1: Example\n" if caption else "") + "1"
        with closing(sqlite3.connect(self.db)) as connection:
            connection.execute("INSERT INTO source_evidence_pages VALUES(?,?,?,?,?,?,?,?)",
                               ("source.pdf", "revision", number, text, json.dumps({"blocks": blocks}), "[]",
                                buffer.getvalue(), json.dumps({"rect": [0, 0, 100, 100], "render_scale": 1})))
            connection.commit()
        image.close()

    def test_rendered_upper_diagram_is_not_limited_to_native_raster_bounds(self):
        self.page(1)
        result = resolve_cached_figure_regions(self.db, "source.pdf", "revision", 1,
                                              "Figure 1: Example", [20, 30, 80, 95])
        self.assertEqual(result["status"], "repair_needed")
        self.assertEqual(result["missed_graphical_pixels"], 1200)
        self.assertEqual(result["regions"], [{"page": 1, "region": [0, 0, 100, 95]}])

    def test_previous_page_diagram_and_current_caption_preserve_exact_cached_pixels(self):
        self.page(1, caption=False)
        self.page(2, graphic=False)
        result = resolve_cached_figure_regions(self.db, "source.pdf", "revision", 2,
                                              "Figure 1: Example", [20, 85, 80, 95])
        self.assertEqual(result["status"], "repair_needed")
        regions = result["regions"]
        with cached_figure_image(self.db, "source.pdf", "revision", 2, [20, 85, 80, 95],
                                 regions=regions) as composite:
            self.assertEqual(composite.size, (100, 110))
            with cached_figure_image(self.db, "source.pdf", "revision", 1, [0, 0, 100, 100]) as original:
                self.assertEqual(composite.crop((0, 0, 100, 100)).tobytes(), original.tobytes())
            path = self.root / "figure.png"
            composite.save(path)
        verify_cached_figure(self.db, "source.pdf", "revision", 2, [20, 85, 80, 95], path, regions=regions)
        point = cached_caption_image_point(self.db, "source.pdf", "revision", 2, [20, 85, 80, 95], regions)
        self.assertAlmostEqual(point[0], .5)
        self.assertAlmostEqual(point[1], 105 / 110)
        with Image.open(path) as image:
            image.putpixel((20, 10), (255, 0, 0))
            image.save(path)
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_cached_figure(self.db, "source.pdf", "revision", 2, [20, 85, 80, 95], path, regions=regions)

    def test_prose_and_other_panels_are_not_silently_assigned_to_a_caption(self):
        self.page(1, prose=True)
        result = resolve_cached_figure_regions(self.db, "source.pdf", "revision", 1,
                                              "Figure 1: Example", [20, 30, 80, 95])
        self.assertEqual(result["status"], "not_applicable")

    def test_wrong_revision_and_invalid_region_spec_fail_explicitly(self):
        self.page(1)
        with self.assertRaisesRegex(ValueError, "not in"):
            cached_figure_image(self.db, "source.pdf", "other-revision", 1, [0, 0, 100, 100])
        with self.assertRaisesRegex(ValueError, "exact source page"):
            cached_figure_image(self.db, "source.pdf", "revision", 1, [0, 0, 100, 100],
                                regions=[{"page": True, "region": [0, 0, 100, 100]}])

    def test_legacy_single_page_crop_remains_unchanged(self):
        self.page(1)
        with cached_figure_image(self.db, "source.pdf", "revision", 1, [20, 30, 80, 80]) as image:
            self.assertEqual(image.size, (60, 50))
            self.assertEqual(image.tobytes(), bytes((0, 0, 255)) * 60 * 50)

    def test_repair_cannot_write_outside_the_selected_validation_root(self):
        from graphical_evidence_pilot import repair_caption_bound_figure_reviews

        with self.assertRaisesRegex(ValueError, "inside the selected"):
            repair_caption_bound_figure_reviews(self.root, self.root.parent / "other-review.xlsx", {}, "reviewer")

    def test_repair_preserves_unsynchronized_human_text_without_any_mutation(self):
        from graphical_evidence_pilot import REVIEW_FIELDS, repair_caption_bound_figure_reviews
        from openpyxl import Workbook

        (self.root / "config").mkdir()
        (self.root / "config" / "validation_mode.json").write_text("{}", encoding="utf-8")
        book = self.root / "review.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Figure Requirements Review"
        sheet.append(REVIEW_FIELDS)
        values = {field: "" for field in REVIEW_FIELDS}
        values.update(candidate_id="example", record_state="active", machine_proposal_statement="Human edit.",
                      candidate_statement="Previous text.", evidence_text="{}")
        sheet.append([values[field] for field in REVIEW_FIELDS])
        workbook.save(book)
        workbook.close()
        before = book.read_bytes()
        with self.assertRaisesRegex(ValueError, "Synchronize saved U/V"):
            repair_caption_bound_figure_reviews(self.root, book, {"example": {}}, "reviewer")
        self.assertEqual(book.read_bytes(), before)
