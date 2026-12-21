#!/usr/bin/env python3
"""Selector instantáneo de emojis y símbolos útiles (Win + .), 0 MB en reposo."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402

CATALOG: list[tuple[str, str, str, str]] = [
    # (símbolo, nombre, categoría, palabras clave)
    ("✓", "Check / Tilde", "Símbolos", "check ok correcto visto aprobar"),
    ("✗", "Cruz / Error", "Símbolos", "cruz error mal cancelar x"),
    ("•", "Viñeta", "Símbolos", "punto bullet lista vineta"),
    ("—", "Raya larga", "Símbolos", "guion raya dialogo emdash"),
    ("–", "Semirraya", "Símbolos", "guion rango endash"),
    ("…", "Puntos suspensivos", "Símbolos", "puntos suspensivos etc"),
    ("°", "Grado", "Símbolos", "grado temperatura angulo"),
    ("★", "Estrella rellena", "Símbolos", "estrella favorito"),
    ("☆", "Estrella vacía", "Símbolos", "estrella favorito"),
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
    ("²", "Al cuadrado", "Flechas/Mate", "potencia cuadrado metro"),
    ("³", "Al cubo", "Flechas/Mate", "potencia cubo volumen"),
    ("½", "Un medio", "Flechas/Mate", "fraccion mitad medio"),
    ("¼", "Un cuarto", "Flechas/Mate", "fraccion cuarto"),
    ("¾", "Tres cuartos", "Flechas/Mate", "fraccion tres cuartos"),
    ("€", "Euro", "Monedas/Texto", "euro moneda dinero"),
    ("₪", "Shekel (NIS)", "Monedas/Texto", "shekel israel nis moneda"),
    ("£", "Libra", "Monedas/Texto", "libra esterlina moneda"),
    ("$", "Dólar / Peso", "Monedas/Texto", "dolar peso moneda dinero"),
    ("©", "Copyright", "Monedas/Texto", "copyright derechos autor"),
    ("®", "Marca registrada", "Monedas/Texto", "marca registrada"),
    ("™", "Trademark", "Monedas/Texto", "trademark marca"),
    ("§", "Sección", "Monedas/Texto", "seccion articulo ley"),
    ("¿", "Abrir pregunta", "Monedas/Texto", "pregunta interrogacion"),
    ("¡", "Abrir exclamación", "Monedas/Texto", "exclamacion admiracion"),
    ("׳", "Geresh (hebreo)", "Monedas/Texto", "geresh apostrofe hebreo"),
    ("״", "Gershayim (hebreo)", "Monedas/Texto", "gershayim comillas hebreo siglas"),
    ("־", "Maqaf (guion hebreo)", "Monedas/Texto", "maqaf guion hebreo"),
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
    ("✅", "Listo / Hecho", "Emojis", "listo hecho verde check"),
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
    ui_theme.copy_clipboard(text, tk_root)


def launch_picker() -> int:
    root = tk.Tk()
    root.title("Emojis y Símbolos (Win + .)")
    ui_theme.fit_window(root, 500, 490, min_w=440, min_h=410)
    root.resizable(True, True)
    root.configure(bg=ui_theme.BG_APP)
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Emojis y Símbolos",
        "Hacé clic o presioná Enter para copiar y pegar (Ctrl+V)",
        icon="😊",
    )

    main_frame = tk.Frame(root, bg=ui_theme.BG_APP, padx=12, pady=10)
    main_frame.pack(fill=tk.BOTH, expand=True)

    search_var = tk.StringVar()
    cat_var = tk.StringVar(value="Todos")
    status_var = tk.StringVar(value="Pasá el mouse para ver el nombre • Esc para cerrar")

    top = tk.Frame(main_frame, bg=ui_theme.BG_APP)
    top.pack(fill=tk.X, pady=(0, 8))
    search_entry = ttk.Entry(top, textvariable=search_var, font=(ui_theme.FONT_UI, 10))
    search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3, padx=(0, 8))

    cat_pills = tk.Frame(main_frame, bg=ui_theme.BG_APP)
    cat_pills.pack(fill=tk.X, pady=(0, 8))
    pill_buttons: dict[str, tk.Button] = {}

    sv = ui_theme.ScrollableFrame(main_frame, bg=ui_theme.BG_CARD)
    sv.canvas.configure(width=320, height=180)
    sv.pack(fill=tk.BOTH, expand=True)
    sv.configure(highlightbackground=ui_theme.BORDER_CARD, highlightthickness=1)
    grid_frame = sv.inner
    grid_frame.configure(padx=6, pady=6)

    current_items: list[tuple[str, str, str, str]] = []

    def select_symbol(sym: str) -> None:
        copy_to_clipboard(sym, root)
        status_var.set(f"✓ Copiado '{sym}' — ya podés pegar con Ctrl+V")
        root.after(120, root.destroy)

    def set_category(cat: str) -> None:
        cat_var.set(cat)
        for name, b in pill_buttons.items():
            if name == cat:
                b.configure(bg=ui_theme.BG_PRIMARY, fg=ui_theme.FG_WHITE)
            else:
                b.configure(bg=ui_theme.BG_MUTED_BTN, fg=ui_theme.FG_TITLE)
        render_grid()

    for cat in CATEGORIES:
        b = tk.Button(
            cat_pills,
            text=cat,
            bd=0,
            relief=tk.FLAT,
            padx=6,
            pady=4,
            font=(ui_theme.FONT_UI, 8, "bold" if cat == "Todos" else "normal"),
            bg=ui_theme.BG_PRIMARY if cat == "Todos" else ui_theme.BG_MUTED_BTN,
            fg=ui_theme.FG_WHITE if cat == "Todos" else ui_theme.FG_TITLE,
            cursor="hand2",
            command=lambda c=cat: set_category(c),
        )
        b.pack(side=tk.LEFT, padx=(0, 3))
        pill_buttons[cat] = b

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
                font=(ui_theme.FONT_UI, 13),
                width=2,
                bg=ui_theme.BG_PAGE,
                fg=ui_theme.FG_TITLE,
                activebackground=ui_theme.BG_INFO_SOFT,
                highlightbackground=ui_theme.BORDER_CARD,
                highlightthickness=1,
                relief=tk.FLAT,
                bd=0,
                pady=4,
                cursor="hand2",
                command=lambda s=sym: select_symbol(s),
            )
            btn.grid(row=r, column=c, padx=3, pady=3)
            btn.bind("<Enter>", lambda _e, b=btn, n=name, s=sym: (b.configure(bg=ui_theme.BG_INFO_SOFT), status_var.set(f"{s}  —  {n}")))
            btn.bind("<Leave>", lambda _e, b=btn: b.configure(bg=ui_theme.BG_PAGE))

    search_var.trace_add("write", render_grid)

    bottom = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=12, pady=6)
    bottom.pack(fill=tk.X, side=tk.BOTTOM)
    tk.Label(bottom, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w").pack(fill=tk.X)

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
