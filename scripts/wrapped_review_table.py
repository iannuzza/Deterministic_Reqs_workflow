"""Read-only, selectable review table with independently wrapped row heights."""

from collections.abc import Callable, Sequence
import tkinter as tk
from tkinter import ttk


class WrappedReviewTable(ttk.Frame):
    def __init__(
        self, master: tk.Misc, columns: Sequence[tuple[str, str, int]], *,
        on_open: Callable[[str], None],
    ) -> None:
        super().__init__(master)
        self._columns = columns
        self._on_open = on_open
        self._cells: dict[str, list[ttk.Label]] = {}
        self._selected: str | None = None
        self._widths = [width for _, _, width in columns]
        style = ttk.Style(self)
        style.configure("ReviewCell.TLabel", background=style.lookup("Treeview", "background"))
        style.configure(
            "Selected.ReviewCell.TLabel",
            background=style.lookup("Treeview", "background", ("selected",)),
            foreground=style.lookup("Treeview", "foreground", ("selected",)),
        )
        self.header = ttk.Frame(self)
        self.header.grid(row=0, column=0, sticky="ew")
        self._headers = []
        for index, (_, title, width) in enumerate(columns):
            label = ttk.Label(self.header, text=title, padding=(6, 5), anchor="w", wraplength=max(1, width - 12))
            label.grid(row=0, column=index, sticky="nsew")
            self._headers.append(label)
        self.canvas = tk.Canvas(self, highlightthickness=0, takefocus=True)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.body = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<MouseWheel>", self._wheel)
        for key, offset in (("<Up>", -1), ("<Down>", 1)):
            self.canvas.bind(key, lambda _event, step=offset: self._move(step))
        self.canvas.bind("<Home>", lambda _event: self._edge(False))
        self.canvas.bind("<End>", lambda _event: self._edge(True))
        self.canvas.bind("<Return>", lambda _event: self._open_selected())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

    def add_row(self, identity: str, values: Sequence[str]) -> None:
        if identity in self._cells or len(values) != len(self._columns):
            raise ValueError("Review rows require a unique identity and one value per column.")
        cells = []
        for index, value in enumerate(values):
            cell = ttk.Label(
                self.body, text=value, anchor="nw", justify=tk.LEFT,
                wraplength=max(1, self._widths[index] - 12), padding=(6, 5), style="ReviewCell.TLabel",
            )
            cell.grid(row=len(self._cells), column=index, sticky="nsew", pady=(0, 1))
            cell.bind("<Button-1>", lambda _event, key=identity: self.select(key))
            cell.bind("<Double-1>", lambda _event, key=identity: self._activate(key))
            cell.bind("<MouseWheel>", self._wheel)
            cells.append(cell)
        self._cells[identity] = cells

    def _resize(self, event: tk.Event) -> None:
        total = sum(width for _, _, width in self._columns)
        self._widths = [max(1, int(event.width * width / total)) for _, _, width in self._columns]
        self.canvas.itemconfigure(self._window, width=event.width)
        for index, width in enumerate(self._widths):
            self.header.columnconfigure(index, minsize=width)
            self.body.columnconfigure(index, minsize=width)
            self._headers[index].configure(wraplength=max(1, width - 12))
            for cells in self._cells.values():
                cells[index].configure(wraplength=max(1, width - 12))

    def selection(self) -> tuple[str, ...]:
        return (self._selected,) if self._selected is not None else ()

    def clear(self) -> None:
        for cells in self._cells.values():
            for cell in cells:
                cell.destroy()
        self._cells.clear()
        self._selected = None
        self.canvas.yview_moveto(0)

    def select(self, identity: str) -> None:
        if self._selected is not None:
            for cell in self._cells[self._selected]:
                cell.configure(style="ReviewCell.TLabel")
        self._selected = identity
        for cell in self._cells[identity]:
            cell.configure(style="Selected.ReviewCell.TLabel")
        self.canvas.focus_set()

    def _activate(self, identity: str) -> None:
        self.select(identity)
        self._on_open(identity)

    def _open_selected(self) -> None:
        if self._selected is not None:
            self._on_open(self._selected)

    def _move(self, offset: int) -> str:
        identities = list(self._cells)
        if identities:
            index = identities.index(self._selected) if self._selected is not None else (-1 if offset > 0 else len(identities))
            self._show(identities[max(0, min(len(identities) - 1, index + offset))])
        return "break"

    def _edge(self, last: bool) -> str:
        if self._cells:
            self._show(list(self._cells)[-1 if last else 0])
        return "break"

    def _show(self, identity: str) -> None:
        self.select(identity)
        cell = self._cells[identity][0]
        first, last = self.canvas.yview()
        height = max(1, self.body.winfo_height())
        top, bottom = cell.winfo_y() / height, (cell.winfo_y() + cell.winfo_height()) / height
        if top < first or bottom > last:
            self.canvas.yview_moveto(top)

    def _wheel(self, event: tk.Event) -> str:
        if event.delta:
            self.canvas.yview_scroll(-max(1, abs(event.delta) // 120) * (1 if event.delta > 0 else -1), "units")
        return "break"
