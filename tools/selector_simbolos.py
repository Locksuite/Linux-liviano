#!/usr/bin/env python3
"""Selector instantáneo de emojis y símbolos útiles (Win + .), 0 MB en reposo."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

CATALOG: list[tuple[str, str, str, str]] = [
    # (símbolo, nombre, categoría, palabras clave)
    ("✓", "Check / Tilde", "Símbolos", "check ok correcto visto aprobar"),
    ("✗", "Cruz / Error", "Símbolos", "cruz error mal cancelar x"),
    ("•", "Viñeta", "Símbolos", "punto bullet lista vineta"),
    ("—", "Raya larga", "Símbolos", "guion raya dialogo emdash"),
    ("–", "Semirraya", "Símbolos", "guion rango endash"),
    ("…", "Puntos suspensivos", "Símbolos", "puntos suspensivos etc"),
    ("°", "Grado", "Símbolos", "grado temperatura angulo"),
    ("→", "Flecha derecha", "Flechas/Mate", "flecha derecha sigue"),
    ("←", "Flecha izquierda", "Flechas/Mate", "flecha izquierda atras"),
    ("↑", "Flecha arriba", "Flechas/Mate", "flecha arriba subir"),
    ("↓", "Flecha abajo", "Flechas/Mate", "flecha abajo bajar"),
    ("↔", "Flecha doble", "Flechas/Mate", "flecha bidireccional"),
    ("±", "Más menos", "Flechas/Mate", "mas menos aproximado"),
    ("×", "Multiplicar", "Flechas/Mate", "por multiplicar"),
    ("÷", "Dividir", "Flechas/Mate", "dividir division"),
    ("≈", "Aproximado", "Flechas/Mate", "aproximado casi igual"),
    ("≠", "Distinto", "Flechas/Mate", "distinto diferente"),
    ("≤", "Menor o igual", "Flechas/Mate", "menor igual"),
    ("≥", "Mayor o igual", "Flechas/Mate", "mayor igual"),
    ("€", "Euro", "Monedas/Texto", "euro moneda dinero"),
    ("₪", "Shekel (NIS)", "Monedas/Texto", "shekel israel nis moneda"),
    ("£", "Libra", "Monedas/Texto", "libra esterlina moneda"),
    ("©", "Copyright", "Monedas/Texto", "copyright derechos autor"),
    ("®", "Marca registrada", "Monedas/Texto", "marca registrada"),
    ("™", "Trademark", "Monedas/Texto", "trademark marca"),
    ("§", "Sección", "Monedas/Texto", "seccion articulo ley"),
    ("¿", "Abrir pregunta", "Monedas/Texto", "pregunta interrogacion"),
    ("¡", "Abrir exclamación", "Monedas/Texto", "exclamacion admiracion"),
    ("👍", "Pulgar arriba", "Emojis", "ok bien like aprobar"),
    ("🙏", "Gracias", "Emojis", "gracias por favor"),
    ("😊", "Sonrisa", "Emojis", "feliz sonrisa alegre"),
    ("😂", "Risa", "Emojis", "risa gracioso"),
    ("🤔", "Pensando", "Emojis", "pensar duda"),
    ("❤️", "Corazón", "Emojis", "amor corazon"),
    ("🔥", "Fuego", "Emojis", "fuego genial"),
    ("⭐", "Estrella", "Emojis", "estrella favorito"),
    ("⚠️", "Advertencia", "Emojis", "alerta cuidado atencion"),
    ("📌", "Fijar", "Emojis", "pin fijar importante"),
    ("📁", "Carpeta", "Emojis", "carpeta archivo"),
    ("📄", "Documento", "Emojis", "documento pagina texto"),
    ("🔒", "Candado", "Emojis", "seguro candado clave"),
    ("📅", "Calendario", "Emojis", "fecha calendario agenda"),
    ("⏰", "Reloj", "Emojis", "hora reloj alarma"),
    ("📞", "Teléfono", "Emojis", "telefono llamada"),
]

CATEGORIES = ["Todos", "Símbolos", "Flechas/Mate", "Monedas/Texto", "Emojis"]


def filter_catalog(query: str, category: str = "Todos") -> list[tuple[str, str, str, str]]:
    q = query.strip().lower()
    results: list[tuple[str, str, str, str]] = []
    for item in CATALOG:
        sym, name, cat, kw = item
        if category != "Todos" and cat != category:
            continue
        if q and q not in f"{sym} {name} {cat} {kw}".lower():
            continue
        results.append(item)
    return results


def copy_to_clipboard(text: str, tk_root: tk.Tk | None = None) -> None:
    if tk_root is not None:
        try:
            tk_root.clipboard_clear()
            tk_root.clipboard_append(text)
            tk_root.update()
        except tk.TclError:
            pass
    if shutil.which("xclip"):
        try:
            subprocess.run(
                ["xclip", "-i", "-selection", "clipboard"],
                input=text.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=1.5,
            )
        except (OSError, subprocess.SubprocessError):
            pass


def launch_picker() -> int:
    root = tk.Tk()
    root.title("Emojis y Símbolos (Win + .)")
    root.geometry("460x380")
    root.resizable(False, False)
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    main_frame = ttk.Frame(root, padding=10)
    main_frame.pack(fill=tk.BOTH, expand=True)

    search_var = tk.StringVar()
    cat_var = tk.StringVar(value="Todos")
    status_var = tk.StringVar(value="Clic o Enter para copiar al portapapeles (Ctrl+V para pegar)")

    top = ttk.Frame(main_frame)
    top.pack(fill=tk.X, pady=(0, 8))
    search_entry = ttk.Entry(top, textvariable=search_var)
    search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    cat_combo = ttk.Combobox(top, textvariable=cat_var, values=CATEGORIES, state="readonly", width=14)
    cat_combo.pack(side=tk.RIGHT)

    canvas = tk.Canvas(main_frame, highlightthickness=0)
    scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
    grid_frame = ttk.Frame(canvas)
    grid_frame.bind(
        "<Configure>",
        lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.create_window((0, 0), window=grid_frame, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    current_items: list[tuple[str, str, str, str]] = []

    def select_symbol(sym: str) -> None:
        copy_to_clipboard(sym, root)
        root.after(40, root.destroy)

    def render_grid(*_args: object) -> None:
        nonlocal current_items
        for child in grid_frame.winfo_children():
            child.destroy()
        current_items = filter_catalog(search_var.get(), cat_var.get())
        cols = 6
        for idx, (sym, name, _cat, _kw) in enumerate(current_items):
            r, c = divmod(idx, cols)
            btn = tk.Button(
                grid_frame,
                text=sym,
                font=("Sans", 15),
                width=4,
                relief=tk.GROOVE,
                command=lambda s=sym: select_symbol(s),
            )
            btn.grid(row=r, column=c, padx=3, pady=3)
            btn.bind("<Enter>", lambda _e, n=name, s=sym: status_var.set(f"{s}  {n}"))

    search_var.trace_add("write", render_grid)
    cat_var.trace_add("write", render_grid)

    bottom = ttk.Label(root, textvariable=status_var, padding=(10, 4))
    bottom.pack(fill=tk.X, side=tk.BOTTOM)

    root.bind("<Escape>", lambda _e: root.destroy())
    search_entry.bind(
        "<Return>",
        lambda _e: select_symbol(current_items[0][0]) if current_items else None,
    )

    render_grid()
    search_entry.focus_set()
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Selector liviano de emojis y símbolos.")
    parser.add_argument("--list", action="store_true", help="Listar catálogo por consola")
    args = parser.parse_args(argv)
    if args.list:
        for sym, name, cat, _kw in CATALOG:
            print(f"{sym}\t{cat}\t{name}")
        return 0
    return launch_picker()


if __name__ == "__main__":
    raise SystemExit(main())
