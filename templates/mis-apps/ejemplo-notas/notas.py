#!/usr/bin/env python3
"""Ejemplo mínimo de app Tkinter (~20 MB RAM en uso) con guardado local automático."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk

NOTES_FILE = Path.home() / ".local" / "share" / "notas-rapidas.txt"


class NotasApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Notas Rápidas (Ejemplo Tkinter)")
        self.root.geometry("520x380")
        self._after_id: str | None = None

        frame = ttk.Frame(root, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        self.text = tk.Text(frame, wrap=tk.WORD, font=("Sans", 10), undo=True)
        sb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.status_var = tk.StringVar(value=f"Archivo: {NOTES_FILE}")
        ttk.Label(root, textvariable=self.status_var, padding=(10, 4)).pack(anchor=tk.W)

        if NOTES_FILE.exists():
            self.text.insert("1.0", NOTES_FILE.read_text(encoding="utf-8", errors="replace"))

        self.text.bind("<KeyRelease>", self._schedule_save)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _schedule_save(self, _event: object = None) -> None:
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
        self._after_id = self.root.after(400, self.save_now)

    def save_now(self) -> None:
        self._after_id = None
        NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
        NOTES_FILE.write_text(self.text.get("1.0", "end-1c"), encoding="utf-8")
        self.status_var.set(f"Guardado en {NOTES_FILE}")

    def _on_close(self) -> None:
        self.save_now()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    NotasApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
