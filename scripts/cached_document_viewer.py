"""Continuous, lazy-loaded viewer for immutable cached document page images."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import OrderedDict
from io import BytesIO
import sqlite3
import tkinter as tk
from tkinter import ttk
from typing import Callable, Sequence

from PIL import Image, ImageTk


class CachedDocumentViewer(tk.Toplevel):
    def __init__(
        self, parent, *, title: str, page_sizes: Sequence[tuple[int, int]],
        load_page: Callable[[int], bytes], on_error: Callable[[str], None], initial_page: int = 1,
    ):
        if not page_sizes or any(width <= 0 or height <= 0 for width, height in page_sizes):
            raise ValueError("The cached document needs valid page-image dimensions.")
        if type(initial_page) is not int or not 1 <= initial_page <= len(page_sizes):
            raise ValueError("Enter a page between 1 and " + str(len(page_sizes)) + ".")
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.geometry("1100x850")
        self.minsize(650, 420)
        self.page_sizes = tuple(page_sizes)
        self.load_page = load_page
        self.on_error = on_error
        self.current_page = initial_page
        self.zoom = 1.0
        self.fit_mode = True
        self._initial_page = initial_page
        self._initialized = False
        self._render_job = None
        self._resize_job = None
        self._initial_job = None
        self._sources: OrderedDict[int, Image.Image] = OrderedDict()
        self._photos: dict[int, tuple[ImageTk.PhotoImage, int]] = {}
        self._errors: dict[int, str] = {}
        self._error_items: dict[int, int] = {}
        self._tops, self._bottoms, self._lefts = [], [], []
        self._document_height = 1
        self._cache_limit = 6

        controls = ttk.Frame(self, padding=6)
        controls.pack(fill=tk.X)
        self.previous_button = ttk.Button(controls, text="Previous", command=lambda: self.step_page(-1))
        self.previous_button.pack(side=tk.LEFT)
        self.next_button = ttk.Button(controls, text="Next", command=lambda: self.step_page(1))
        self.next_button.pack(side=tk.LEFT, padx=6)
        self.page_var = tk.StringVar(value=str(initial_page))
        self.page_entry = ttk.Entry(controls, textvariable=self.page_var, width=6)
        self.page_entry.pack(side=tk.LEFT)
        self.page_entry.bind("<Return>", self.jump_from_entry)
        ttk.Button(controls, text="Go", command=self.jump_from_entry).pack(side=tk.LEFT, padx=4)
        self.position_var = tk.StringVar()
        ttk.Label(controls, textvariable=self.position_var).pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text="Fit Width", command=self.fit_width).pack(side=tk.RIGHT)
        ttk.Button(controls, text="100%", command=lambda: self.set_zoom(1.0)).pack(side=tk.RIGHT, padx=4)
        ttk.Button(controls, text="+", width=3, command=lambda: self.set_zoom(self.zoom * 1.2)).pack(side=tk.RIGHT)
        ttk.Button(controls, text="-", width=3, command=lambda: self.set_zoom(self.zoom / 1.2)).pack(side=tk.RIGHT, padx=4)

        frame = ttk.Frame(self)
        frame.pack(fill=tk.BOTH, expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(frame, background="#4b5563", highlightthickness=0, yscrollincrement=40)
        self.scroll_y = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.scroll_document)
        self.scroll_x = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self._yview_changed, xscrollcommand=self.scroll_x.set)
        self.canvas.grid(row=0, column=0, sticky=tk.NSEW)
        self.scroll_y.grid(row=0, column=1, sticky=tk.NS)
        self.scroll_x.grid(row=1, column=0, sticky=tk.EW)
        self.status_var = tk.StringVar(value="Cached source images only; mouse wheel scrolls, Ctrl+wheel zooms.")
        ttk.Label(self, textvariable=self.status_var, padding=6).pack(fill=tk.X)
        self.canvas.bind("<Configure>", self._schedule_resize)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda event: self.scroll_document("scroll", -3, "units"))
        self.canvas.bind("<Button-5>", lambda event: self.scroll_document("scroll", 3, "units"))
        self.canvas.bind("<Button-1>", lambda event: self.canvas.focus_set())
        self.canvas.bind("<Prior>", lambda event: self.scroll_document("scroll", -1, "pages"))
        self.canvas.bind("<Next>", lambda event: self.scroll_document("scroll", 1, "pages"))
        self.canvas.bind("<Home>", lambda event: self.go_to_page(1))
        self.canvas.bind("<End>", lambda event: self.go_to_page(len(self.page_sizes)))
        self.canvas.bind("<Up>", lambda event: self.scroll_document("scroll", -1, "units"))
        self.canvas.bind("<Down>", lambda event: self.scroll_document("scroll", 1, "units"))
        self.bind("<Control-Home>", lambda event: self.go_to_page(1))
        self.bind("<Control-End>", lambda event: self.go_to_page(len(self.page_sizes)))
        self.bind("<Destroy>", self._destroyed, add="+")
        self._initial_job = self.after_idle(self._initial_view)

    def _fit_zoom(self) -> float:
        width = max(100, self.canvas.winfo_width() - 36)
        return min(3.0, max(0.25, width / max(size[0] for size in self.page_sizes)))

    def _initial_view(self):
        self._initial_job = None
        if self._initialized:
            return
        self._initialized = True
        self.zoom = self._fit_zoom()
        self._layout((self._initial_page - 1, 0.0))
        self.canvas.focus_set()

    def _anchor(self) -> tuple[int, float]:
        if not self._tops:
            return self.current_page - 1, 0.0
        y = self.canvas.canvasy(0)
        index = min(len(self.page_sizes) - 1, bisect_right(self._bottoms, y))
        height = max(1, self._bottoms[index] - self._tops[index])
        return index, min(1.0, max(0.0, (y - self._tops[index]) / height))

    def _layout(self, anchor):
        self.canvas.delete("all")
        self._photos.clear()
        self._error_items.clear()
        self._tops, self._bottoms, self._lefts = [], [], []
        max_width = max(max(1, round(width * self.zoom)) for width, height in self.page_sizes)
        document_width = max(self.canvas.winfo_width(), max_width + 36)
        top = 36
        for index, (width, height) in enumerate(self.page_sizes):
            scaled_width, scaled_height = max(1, round(width * self.zoom)), max(1, round(height * self.zoom))
            left = (document_width - scaled_width) / 2
            self._tops.append(top)
            self._bottoms.append(top + scaled_height)
            self._lefts.append(left)
            self.canvas.create_text(left, top - 15, anchor=tk.W, text=f"Page {index + 1}", fill="white")
            self.canvas.create_rectangle(left, top, left + scaled_width, top + scaled_height,
                                         fill="white", outline="#9ca3af")
            top += scaled_height + 36
        self._document_height = top
        self.canvas.configure(scrollregion=(0, 0, document_width, top))
        index, fraction = anchor
        target = self._tops[index] + fraction * (self._bottoms[index] - self._tops[index])
        self.canvas.yview_moveto(target / top)
        self._request_render()

    def _schedule_resize(self, _event=None):
        if not self._initialized:
            return
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after_idle(self._resize_view)

    def _resize_view(self):
        self._resize_job = None
        anchor = self._anchor()
        if self.fit_mode:
            self.zoom = self._fit_zoom()
        self._layout(anchor)

    def _yview_changed(self, first, last):
        self.scroll_y.set(first, last)
        if self._initialized:
            self._request_render()

    def _request_render(self):
        if self._render_job is None:
            self._render_job = self.after_idle(self._render_visible)

    def _load_source(self, index):
        if index in self._sources:
            self._sources.move_to_end(index)
            return self._sources[index]
        data = self.load_page(index + 1)
        if not isinstance(data, bytes):
            raise ValueError("The cached page loader did not return source-image bytes.")
        with Image.open(BytesIO(data)) as original:
            image = original.convert("RGB")
        if image.size != self.page_sizes[index]:
            image.close()
            raise ValueError("The cached page image differs from its revision-bound page dimensions.")
        self._sources[index] = image
        while len(self._sources) > self._cache_limit:
            oldest, removed = self._sources.popitem(last=False)
            removed.close()
        return image

    def _render_visible(self):
        self._render_job = None
        if not self._tops:
            return
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        first = min(len(self.page_sizes) - 1, bisect_right(self._bottoms, top))
        last = min(len(self.page_sizes), max(first + 1, bisect_left(self._tops, bottom)))
        needed = set(range(max(0, first - 1), min(len(self.page_sizes), last + 1)))
        self._cache_limit = max(6, len(needed))
        for index in set(self._photos) - needed:
            photo, item = self._photos.pop(index)
            self.canvas.delete(item)
        for index in needed:
            if index in self._photos:
                continue
            if index not in self._errors:
                try:
                    image = self._load_source(index)
                    size = (max(1, round(image.width * self.zoom)), max(1, round(image.height * self.zoom)))
                    with image.resize(size, Image.Resampling.LANCZOS) as scaled:
                        photo = ImageTk.PhotoImage(scaled, master=self.canvas)
                    item = self.canvas.create_image(self._lefts[index], self._tops[index], anchor=tk.NW, image=photo)
                    self._photos[index] = (photo, item)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    message = f"Cached page {index + 1} could not be displayed: {exc}"
                    self._errors[index] = message
                    self.status_var.set(message)
                    self.on_error(message)
            if index in self._errors and index not in self._error_items:
                self._error_items[index] = self.canvas.create_text(
                    self._lefts[index] + 12, self._tops[index] + 30,
                    anchor=tk.NW, width=450, fill="#b91c1c", text=self._errors[index],
                )
        self.current_page = first + 1
        if self.focus_get() != self.page_entry:
            self.page_var.set(str(self.current_page))
        self.position_var.set(f"Page {self.current_page} / {len(self.page_sizes)}   {round(self.zoom * 100)}%")
        self.previous_button.configure(state=tk.NORMAL if self.current_page > 1 else tk.DISABLED)
        self.next_button.configure(state=tk.NORMAL if self.current_page < len(self.page_sizes) else tk.DISABLED)

    def go_to_page(self, page: int):
        if type(page) is not int or not 1 <= page <= len(self.page_sizes):
            raise ValueError("Enter a page between 1 and " + str(len(self.page_sizes)) + ".")
        if not self._initialized:
            self._initial_view()
        self.canvas.yview_moveto(max(0, self._tops[page - 1] - 22) / self._document_height)
        self._request_render()
        return "break"

    def step_page(self, offset):
        return self.go_to_page(min(len(self.page_sizes), max(1, self.current_page + offset)))

    def jump_from_entry(self, _event=None):
        try:
            self.go_to_page(int(self.page_var.get()))
        except ValueError as exc:
            self.on_error(str(exc))
        return "break"

    def scroll_document(self, *args):
        self.canvas.yview(*args)
        self._request_render()
        return "break"

    def set_zoom(self, zoom):
        anchor = self._anchor()
        self.fit_mode = False
        self.zoom = min(3.0, max(0.25, zoom))
        self._layout(anchor)
        return "break"

    def fit_width(self):
        anchor = self._anchor()
        self.fit_mode = True
        self.zoom = self._fit_zoom()
        self._layout(anchor)
        return "break"

    def _wheel(self, event):
        if event.state & 0x4:
            return self.set_zoom(self.zoom * (1.2 if event.delta > 0 else 1 / 1.2))
        units = -int(event.delta / 40) if abs(event.delta) >= 40 else (-1 if event.delta > 0 else 1)
        if event.state & 0x1:
            self.canvas.xview_scroll(units, "units")
            return "break"
        return self.scroll_document("scroll", units, "units")

    def _destroyed(self, event):
        if event.widget is not self:
            return
        for job in (self._initial_job, self._resize_job, self._render_job):
            if job is not None:
                self.after_cancel(job)
        for image in self._sources.values():
            image.close()
        self._sources.clear()
        self._photos.clear()
