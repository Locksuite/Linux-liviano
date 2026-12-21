#!/usr/bin/env python3
"""Verificador visual de huellas SHA-256 estilo Windows (0 MB en reposo)."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    val = float(size)
    for unit in ("KB", "MB", "GB"):
        val /= 1024.0
        if val < 1024.0 or unit == "GB":
            return f"{val:.1f} {unit}"
    return f"{size} B"


def compare_hash(computed_hex: str, expected_raw: str) -> str:
    """Devuelve 'empty', 'match' o 'mismatch' comparando hashes normalizados."""
    cleaned = expected_raw.strip().lower().split()[0] if expected_raw.strip() else ""
    if not cleaned:
        return "empty"
    return "match" if cleaned == computed_hex.lower() else "mismatch"


def launch_gui(initial_files: list[str]) -> int:
    root = tk.Tk()
    root.title("Verificador SHA-256 — Linux Liviano")
    ui_theme.fit_window(root, 720, 460, min_w=540, min_h=435)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Verificador SHA-256",
        "Comprobá integridad de archivos descargados",
        icon="🔐",
    )

    body = tk.Frame(root, bg=ui_theme.BG_APP, padx=14, pady=12)
    body.pack(fill=tk.BOTH, expand=True)

    status_var = tk.StringVar(value="Listo.")
    expected_var = tk.StringVar()
    current_hashes: list[tuple[Path, int, str]] = []

    top_bar = tk.Frame(body, bg=ui_theme.BG_APP)
    top_bar.pack(fill=tk.X, pady=(0, 10))

    list_card, list_in = ui_theme.make_card(body, padx=12, pady=10)
    list_card.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

    txt = tk.Text(
        list_in,
        width=48,
        height=7,
        font=(ui_theme.FONT_MONO, 9),
        bg=ui_theme.BG_PAGE,
        fg=ui_theme.FG_TITLE,
        wrap=tk.NONE,
        bd=1,
        relief=tk.SOLID,
    )
    ui_theme.attach_scrollbars(list_in, txt, horizontal=True).pack(fill=tk.BOTH, expand=True)
    txt.configure(state=tk.DISABLED)

    cmp_card, cmp_in = ui_theme.make_card(body, padx=12, pady=10)
    cmp_card.pack(fill=tk.X, pady=(0, 10))
    tk.Label(
        cmp_in,
        text="Comparar contra huella oficial (pegá el SHA-256 esperado):",
        bg=ui_theme.BG_CARD,
        fg=ui_theme.FG_TITLE,
        font=(ui_theme.FONT_UI, 9, "bold"),
    ).pack(anchor="w", pady=(0, 4))

    cmp_row = tk.Frame(cmp_in, bg=ui_theme.BG_CARD)
    cmp_row.pack(fill=tk.X)
    ttk.Entry(cmp_row, textvariable=expected_var, font=(ui_theme.FONT_MONO, 9)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
    match_lbl = tk.Label(cmp_row, text="Sin comparar", bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9, "bold"), padx=10, pady=4)
    match_lbl.pack(side=tk.RIGHT)

    def refresh_comparison(*_args: object) -> None:
        raw = expected_var.get()
        if not raw.strip():
            match_lbl.configure(text="Sin comparar", bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED)
            return
        if not current_hashes:
            match_lbl.configure(text="Elegí un archivo primero", bg=ui_theme.BG_WARN_SOFT, fg=ui_theme.FG_WARN)
            return
        matched_names = [p.name for p, _sz, h in current_hashes if compare_hash(h, raw) == "match"]
        if matched_names:
            match_lbl.configure(text=f"✓ COINCIDE ({matched_names[0]})", bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_OK)
        else:
            match_lbl.configure(text="✗ NO COINCIDE", bg=ui_theme.BG_DANGER_SOFT, fg=ui_theme.FG_ERR)

    expected_var.trace_add("write", refresh_comparison)

    def load_files(paths: list[str]) -> None:
        nonlocal current_hashes
        valid = [Path(raw) for raw in paths if Path(raw).is_file()]
        if not valid:
            current_hashes = []
            txt.configure(state=tk.NORMAL)
            txt.delete("1.0", tk.END)
            txt.insert("1.0", "Tocá 'Elegir archivo(s)...' para calcular la huella SHA-256.")
            txt.configure(state=tk.DISABLED)
            refresh_comparison()
            status_var.set("Ningún archivo cargado.")
            return

        status_var.set("Calculando huella SHA-256...")
        txt.configure(state=tk.NORMAL)
        txt.delete("1.0", tk.END)
        txt.insert("1.0", "Calculando huella SHA-256, esperá un momento...")
        txt.configure(state=tk.DISABLED)

        def worker() -> None:
            results: list[tuple[Path, int, str]] = []
            for p in valid:
                try:
                    results.append((p, p.stat().st_size, compute_sha256(p)))
                except OSError:
                    continue
            try:
                root.after(0, lambda: _apply_hashes(results))
            except (RuntimeError, tk.TclError):
                pass

        def _apply_hashes(results: list[tuple[Path, int, str]]) -> None:
            nonlocal current_hashes
            current_hashes = results
            txt.configure(state=tk.NORMAL)
            txt.delete("1.0", tk.END)
            if not results:
                txt.insert("1.0", "No se pudieron leer los archivos seleccionados.")
            else:
                for p, sz, digest in results:
                    txt.insert(tk.END, f"{digest}  {p.name} ({format_bytes(sz)})\n")
            txt.configure(state=tk.DISABLED)
            refresh_comparison()
            status_var.set(f"{len(results)} archivo(s) verificado(s)." if results else "Ningún archivo cargado.")

        threading.Thread(target=worker, daemon=True).start()

    def pick_files() -> None:
        chosen = filedialog.askopenfilenames(title="Elegir archivo(s) para calcular SHA-256", initialdir=str(Path.home()), parent=root)
        if chosen:
            load_files(list(chosen))

    def copy_all() -> None:
        out = "\n".join(f"{h}  {p.name}" for p, _sz, h in current_hashes)
        if out:
            ui_theme.copy_clipboard(out, root)
            status_var.set("✓ Huella(s) SHA-256 copiada(s) al portapapeles.")

    ui_theme.make_button(top_bar, "📄 Elegir archivo(s)...", pick_files, variant="primary").pack(side=tk.LEFT)
    ui_theme.make_button(top_bar, "📋 Copiar SHA-256", copy_all, variant="secondary").pack(side=tk.RIGHT)

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    root.bind("<Escape>", lambda _e: root.destroy())
    if initial_files:
        load_files(initial_files)
    else:
        load_files([])
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calcula y compara huellas SHA-256.")
    parser.add_argument("files", nargs="*", help="Archivos a verificar")
    parser.add_argument("--cli", action="store_true", help="Imprimir solo por consola")
    args = parser.parse_args(argv)

    if args.cli:
        if not args.files:
            print("Uso: sha256_check.py --cli <archivo1> [archivo2 ...]", file=sys.stderr)
            return 1
        for raw in args.files:
            p = Path(raw)
            if p.is_file():
                print(f"{compute_sha256(p)}  {p}")
        return 0

    return launch_gui(args.files)


if __name__ == "__main__":
    raise SystemExit(main())
