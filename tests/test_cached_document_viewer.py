import sys
import tkinter as tk
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cached_document_viewer import CachedDocumentViewer


class CachedDocumentViewerTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("1x1+0+0")
        self.callback_errors = []
        self.root.report_callback_exception = lambda kind, value, traceback: self.callback_errors.append(str(value))
        self.calls = []
        self.on_error = Mock()
        self.viewer = None

    def tearDown(self):
        if self.viewer is not None and self.viewer.winfo_exists():
            self.viewer.destroy()
        self.root.destroy()
        self.assertEqual(self.callback_errors, [])

    def source(self, page):
        self.calls.append(page)
        stream = BytesIO()
        with Image.new("RGB", (240, 320), (page % 255, 80, 120)) as image:
            image.save(stream, format="PNG")
        return stream.getvalue()

    def open(self, count=104, loader=None):
        self.viewer = CachedDocumentViewer(
            self.root, title="Cached test reference", page_sizes=[(240, 320)] * count,
            load_page=loader or self.source, on_error=self.on_error,
        )
        self.viewer.geometry("700x500+20+20")
        self.pump()
        return self.viewer

    def pump(self):
        self.root.update_idletasks()
        self.root.update()

    def test_continuous_document_lazily_loads_visible_pages_and_reaches_last_page(self):
        with patch("pymupdf.open", side_effect=AssertionError("Viewer must not open a PDF")):
            view = self.open()
            self.assertLess(len(self.calls), 10)
            self.assertGreater(float(view.canvas.cget("scrollregion").split()[3]), 10000)
            view.go_to_page(104)
            self.pump()
        self.assertEqual(view.current_page, 104)
        self.assertIn(104, self.calls)
        self.assertLessEqual(len(view._sources), 6)
        self.assertLessEqual(len(view._photos), 4)
        self.assertTrue(view.next_button.instate(["disabled"]))
        self.on_error.assert_not_called()

    def test_scrolling_zoom_and_fit_width_preserve_the_document_position(self):
        view = self.open()
        view.go_to_page(40)
        self.pump()
        self.assertEqual(view.current_page, 40)
        view.set_zoom(view.zoom / 1.2)
        self.pump()
        self.assertEqual(view.current_page, 40)
        view.fit_width()
        self.pump()
        self.assertEqual(view.current_page, 40)
        self.assertLessEqual(240 * view.zoom, view.canvas.winfo_width() - 34)
        before = view.canvas.canvasy(0)
        view.scroll_document("scroll", 1, "pages")
        self.pump()
        self.assertGreater(view.canvas.canvasy(0), before)
        self.assertLess(len(set(self.calls)), 20)
        self.on_error.assert_not_called()

    def test_invalid_page_is_reported_without_silent_navigation(self):
        view = self.open(count=5)
        with self.assertRaisesRegex(ValueError, "between 1 and 5"):
            view.go_to_page(6)
        view.page_var.set("not-a-page")
        view.jump_from_entry()
        self.on_error.assert_called_once()
        self.assertEqual(view.current_page, 1)

    def test_failed_page_has_explicit_error_and_no_fabricated_image(self):
        def loader(page):
            if page == 3:
                raise ValueError("Revision-bound cache page is missing")
            return self.source(page)

        view = self.open(count=5, loader=loader)
        view.go_to_page(3)
        self.pump()
        self.assertNotIn(2, view._photos)
        self.assertIn(2, view._error_items)
        self.assertIn("cache page is missing", view._errors[2])
        self.on_error.assert_called_once()
        view._request_render()
        self.pump()
        self.on_error.assert_called_once()

    def test_close_cancels_render_work_and_releases_page_images(self):
        view = self.open()
        view._request_render()
        view.destroy()
        self.pump()
        self.assertEqual(len(view._sources), 0)
        self.assertEqual(len(view._photos), 0)


if __name__ == "__main__":
    unittest.main()
