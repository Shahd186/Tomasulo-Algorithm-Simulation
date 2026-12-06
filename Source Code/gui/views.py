"""Scrollable snapshot tables."""

import tkinter as tk
from tkinter import ttk


def display(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


class SnapshotTable(ttk.Frame):
    def __init__(self, parent, columns, height=8):
        super().__init__(parent)
        self.columns = [key for key, _, _ in columns]
        self.previous = {}
        self.changed_fields = {}
        self.cell_labels = []
        self.repaint = None
        self.tree = ttk.Treeview(self, columns=self.columns, show="headings", height=height)
        for key, label, width in columns:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=width, stretch=key == self.columns[-1])
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(
            yscrollcommand=lambda first, last: self._scroll(vertical, first, last),
            xscrollcommand=lambda first, last: self._scroll(horizontal, first, last),
        )
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.tree.tag_configure("idle", foreground="#52646a", background="#f0f4f3")
        self.tree.tag_configure("flushed", foreground="#a12733", background="#fff0f0")
        self.tree.bind("<<TreeviewSelect>>", self._show_changes)
        self.tree.bind("<Configure>", self._schedule_cells)
        self.tree.bind("<ButtonRelease-1>", self._schedule_cells)
        self.detail = tk.StringVar()
        ttk.Label(self, textvariable=self.detail).grid(row=2, column=0, sticky="w", pady=(3, 0))

    def _scroll(self, scrollbar, first, last):
        scrollbar.set(first, last)
        self._schedule_cells()

    def _schedule_cells(self, _event=None):
        if self.repaint is None:
            self.repaint = self.after_idle(self._paint_cells)

    def _paint_cells(self):
        self.repaint = None
        for label in self.cell_labels:
            label.destroy()
        self.cell_labels.clear()
        for item, fields in self.changed_fields.items():
            values = self.previous[item]
            color = "#a12733" if "flushed" in self.tree.item(item, "tags") else "#283b49"
            for column in fields:
                bounds = self.tree.bbox(item, column)
                if not bounds:
                    continue
                x, y, width, height = bounds
                if x + width <= 0 or x >= self.tree.winfo_width():
                    continue
                label = tk.Label(self.tree, text=values[self.columns.index(column)], anchor="w",
                                 bg="#fff0b1", fg=color, padx=2, pady=0, borderwidth=0)
                label.place(x=x + 1, y=y + 1, width=width - 2, height=height - 2)
                label.bind("<Button-1>", lambda _, row=item: self.tree.selection_set(row))
                label.bind("<MouseWheel>", lambda event: self.tree.yview_scroll(
                    -1 if event.delta > 0 else 1, "units"))
                self.cell_labels.append(label)

    def _show_changes(self, _event=None):
        selected = self.tree.selection()
        fields = [self.tree.heading(column, "text") for column in
                  self.changed_fields.get(selected[0], [])] if selected else []
        self.detail.set("Changed: " + ", ".join(fields) if fields else "")

    def update_rows(self, rows, key, highlight):
        visible = {}
        self.changed_fields.clear()
        for index, row in enumerate(rows):
            item = str(row[key])
            values = tuple(display(row.get(column)) for column in self.columns)
            visible[item] = values
            if highlight:
                old = self.previous.get(item)
                fields = [column for pos, column in enumerate(self.columns)
                          if old is None or old[pos] != values[pos]]
                if fields:
                    self.changed_fields[item] = fields
            if row.get("flushed"):
                tag = "flushed"
            else:
                tag = "idle" if row.get("busy") is False else ""
            if self.tree.exists(item):
                self.tree.move(item, "", index)
                self.tree.item(item, values=values, tags=(tag,))
            else:
                self.tree.insert("", index, iid=item, values=values, tags=(tag,))
        stale = self.previous.keys() - visible.keys()
        if stale:
            self.tree.delete(*stale)
        self.previous = visible
        self._show_changes()
        self._schedule_cells()
