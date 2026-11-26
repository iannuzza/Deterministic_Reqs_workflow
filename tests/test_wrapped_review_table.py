import sys
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from wrapped_review_table import WrappedReviewTable


class WrappedReviewTableTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.attributes("-alpha", 0)
        self.root.geometry("1020x500")
        self.on_open = Mock()
        self.table = WrappedReviewTable(
            self.root, (
                ("source", "Source PDF", 170), ("page", "Page", 45),
                ("caption", "Reviewed Caption", 250), ("class", "Content Class", 100),
                ("statement", "Candidate Text", 400),
            ), on_open=self.on_open,
        )
        self.table.pack(fill=tk.BOTH, expand=True)
        self.long_text = "A complete source-supported candidate with meaningful qualifiers. " * 60
        self.table.add_row("long", ("spec.pdf", "1", "Figure 1", "Description", self.long_text))
        self.table.add_row("short", ("spec.pdf", "2", "Figure 2", "Description", "Short text."))
        self.root.deiconify()
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_full_candidate_wraps_and_row_height_adapts_to_content_and_resize(self):
        long_cell = self.table._cells["long"][-1]
        short_cell = self.table._cells["short"][-1]
        self.assertEqual(long_cell.cget("text"), self.long_text)
        self.assertGreater(long_cell.winfo_height(), short_cell.winfo_height() * 5)
        height = long_cell.winfo_height()
        self.root.geometry("1600x500")
        self.root.update()
        self.assertLess(long_cell.winfo_height(), height)
        self.assertEqual(long_cell.cget("text"), self.long_text)
        self.assertGreater(self.table.body.winfo_height(), self.table.canvas.winfo_height())
        self.assertLess(self.table.canvas.yview()[1], 1)
        for index, header in enumerate(self.table._headers):
            self.assertEqual(header.winfo_x(), self.table._cells["long"][index].winfo_x())

    def test_selection_keyboard_navigation_and_image_open_keep_row_identity(self):
        self.assertEqual(self.table.selection(), ())
        self.table._move(1)
        self.assertEqual(self.table.selection(), ("long",))
        self.table._move(1)
        self.assertEqual(self.table.selection(), ("short",))
        self.table._open_selected()
        self.on_open.assert_called_once_with("short")
        self.table._activate("long")
        self.on_open.assert_called_with("long")
        self.assertEqual(self.table.selection(), ("long",))
        self.table._edge(True)
        self.assertEqual(self.table.selection(), ("short",))
        self.assertGreater(self.table.canvas.yview()[0], 0)


if __name__ == "__main__":
    unittest.main()
