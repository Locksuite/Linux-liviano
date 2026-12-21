#!/usr/bin/env python3
"""Buscador Avanzado de Archivos, Contenido (rg/pdfgrep/DOCX) y Duplicados (fdupes), 0 MB en reposo."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import unicodedata
import zipfile

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402

SKIP_DIRS = frozenset(
    {".cache", ".local", ".config", ".mozilla", ".git", ".venv", "venv", "__pycache__", "node_modules", ".thumbnails"}
)
TEXT_EXTS = frozenset(
    {".txt", ".md", ".csv", ".log", ".json", ".py", ".sh", ".xml", ".html", ".htm", ".ini", ".conf", ".yaml", ".yml"}
)
OFFICE_EXTS = frozenset({".docx", ".odt", ".epub"})


@dataclass(frozen=True)
class ContentMatch:
    path: Path
    line_no: int
    snippet: str


@dataclass(frozen=True)
class DuplicateGroup:
    size_bytes: int
    paths: list[Path]


def _norm(s: str) -> str:
    d = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in d if unicodedata.category(c) != "Mn")


def format_size(num: int) -> str:
    if num < 1024:
        return f"{num} B"
    val = float(num)
    for unit in ("KB", "MB", "GB"):
        val /= 1024.0
        if val < 1024.0 or unit == "GB":
            return f"{val:.1f} {unit}"
    return f"{num} B"


def iter_files_safe(root: Path, max_files: int = 40000):
    count = 0
    stack = [root]
    while stack:
        curr = stack.pop()
        try:
            with os.scandir(curr) as it:
                for entry in it:
                    count += 1
                    if count > max_files:
                        return
                    if entry.name.startswith(".") or entry.name in SKIP_DIRS:
                        continue
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            yield Path(entry.path), entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
        except OSError:
            continue


def _extract_office_text(path: Path) -> str:
    chunks: list[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        for name in zf.namelist():
            low = name.lower()
            if low == "word/document.xml" or low == "content.xml" or low.endswith((".xhtml", ".html", ".htm", ".xml")):
                if low.startswith("[content_types]") or low.startswith("_rels"):
                    continue
                try:
                    raw = zf.read(name).decode("utf-8", errors="replace")
                    chunks.append(re.sub(r"<[^>]+>", " ", raw))
                except OSError:
                    continue
    return "\n".join(chunks)


def search_content(
    folder: Path,
    phrase: str,
    scope: str = "all",
    ignore_case: bool = True,
    limit: int = 120,
    stop_event: threading.Event | None = None,
) -> list[ContentMatch]:
    """Busca texto dentro de archivos usando rg/pdfgrep cuando existen, o fallback Python."""
    q = phrase.strip()
    if not q or not folder.is_dir():
        return []

    results: list[ContentMatch] = []
    seen: set[tuple[str, int]] = set()
    q_norm = _norm(q) if ignore_case else q

    def add_match(path: Path, line_no: int, snippet: str) -> None:
        key = (str(path), line_no)
        if key in seen or len(results) >= limit:
            return
        seen.add(key)
        clean = re.sub(r"\s+", " ", snippet).strip()
        if len(clean) > 140:
            clean = clean[:140] + "…"
        results.append(ContentMatch(path=path, line_no=line_no, snippet=clean))

    # 1. Texto plano y código con ripgrep si está disponible
    if scope in ("all", "text") and shutil.which("rg"):
        cmd = ["rg", "--no-heading", "--line-number", "--max-count", "3", "--max-filesize", "10M"]
        if ignore_case:
            cmd.append("-i")
        cmd.extend(["-F", q, str(folder)])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=20)
            for ln in proc.stdout.splitlines():
                if stop_event and stop_event.is_set():
                    return results
                parts = ln.split(":", 2)
                if len(parts) == 3 and parts[1].isdigit():
                    add_match(Path(parts[0]), int(parts[1]), parts[2])
                    if len(results) >= limit:
                        return results
        except (OSError, subprocess.SubprocessError):
            pass

    # 2. PDFs con pdfgrep si está disponible
    if scope in ("all", "pdf") and shutil.which("pdfgrep") and len(results) < limit:
        cmd = ["pdfgrep", "-n", "-r", "-m", "3", "-F"]
        if ignore_case:
            cmd.append("-i")
        cmd.extend([q, str(folder)])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=25)
            for ln in proc.stdout.splitlines():
                if stop_event and stop_event.is_set():
                    return results
                parts = ln.split(":", 2)
                if len(parts) == 3 and parts[1].isdigit():
                    add_match(Path(parts[0]), int(parts[1]), parts[2])
                    if len(results) >= limit:
                        return results
        except (OSError, subprocess.SubprocessError):
            pass

    # 3. Fallback texto plano (si no hay rg) + DOCX/ODT/EPUB + PDFs con pdftotext (si no hay pdfgrep)
    need_text_fallback = scope in ("all", "text") and not shutil.which("rg")
    need_pdf_fallback = scope in ("all", "pdf") and not shutil.which("pdfgrep") and shutil.which("pdftotext")
    need_office = scope in ("all", "office")

    if need_text_fallback or need_pdf_fallback or need_office:
        for fpath, st in iter_files_safe(folder, max_files=15000):
            if stop_event and stop_event.is_set():
                break
            if len(results) >= limit:
                break
            if st.st_size == 0 or st.st_size > 20 * 1024 * 1024:
                continue
            ext = fpath.suffix.lower()
            text = ""
            if need_text_fallback and ext in TEXT_EXTS:
                try:
                    text = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
            elif need_office and ext in OFFICE_EXTS:
                try:
                    text = _extract_office_text(fpath)
                except (OSError, zipfile.BadZipFile):
                    continue
            elif need_pdf_fallback and ext == ".pdf":
                try:
                    proc = subprocess.run(
                        ["pdftotext", "-q", str(fpath), "-"],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        check=False,
                        timeout=4,
                    )
                    if proc.returncode == 0:
                        text = proc.stdout
                except (OSError, subprocess.SubprocessError):
                    continue
            else:
                continue

            for idx, line in enumerate(text.splitlines(), start=1):
                hay = _norm(line) if ignore_case else line
                if q_norm in hay:
                    add_match(fpath, idx, line)
                    break

    return results


def search_by_name(
    folder: Path,
    name_query: str = "",
    ext_filter: str = "",
    min_mb: float = 0.0,
    limit: int = 200,
) -> list[tuple[Path, int, float]]:
    """Busca archivos por nombre/extensión/tamaño mínimo usando fdfind o escaneo directo."""
    min_bytes = int(min_mb * 1024 * 1024)
    q_norm = _norm(name_query.strip())
    exts = [e.strip().lower() for e in ext_filter.split(",") if e.strip()]
    exts = [e if e.startswith(".") else f".{e}" for e in exts]

    found: list[tuple[Path, int, float]] = []
    for fpath, st in iter_files_safe(folder):
        if st.st_size < min_bytes:
            continue
        if exts and fpath.suffix.lower() not in exts:
            continue
        if q_norm and q_norm not in _norm(fpath.name):
            continue
        found.append((fpath, st.st_size, st.st_mtime))

    found.sort(key=lambda x: x[2], reverse=True)
    return found[:limit]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(folder: Path, min_kb: int = 1, max_groups: int = 100) -> list[DuplicateGroup]:
    """Encuentra grupos de archivos idénticos (usando fdupes si existe, o tamaño + SHA-256)."""
    if shutil.which("fdupes") and min_kb <= 1:
        try:
            proc = subprocess.run(
                ["fdupes", "-r", "-n", "-S", str(folder)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=30,
            )
            if proc.returncode == 0:
                groups: list[DuplicateGroup] = []
                cur_size = 0
                cur_paths: list[Path] = []
                for line in proc.stdout.splitlines() + [""]:
                    s = line.strip()
                    if not s:
                        if len(cur_paths) >= 2 and cur_size >= min_kb * 1024:
                            groups.append(DuplicateGroup(cur_size, cur_paths))
                        cur_size = 0
                        cur_paths = []
                    elif "bytes each:" in s:
                        m = re.match(r"(\d+)\s+bytes", s)
                        cur_size = int(m.group(1)) if m else 0
                    else:
                        p = Path(s)
                        if p.is_file():
                            cur_paths.append(p)
                groups.sort(key=lambda g: g.size_bytes * (len(g.paths) - 1), reverse=True)
                return groups[:max_groups]
        except (OSError, subprocess.SubprocessError):
            pass

    by_size: dict[int, list[Path]] = {}
    for fpath, st in iter_files_safe(folder):
        if st.st_size < min_kb * 1024:
            continue
        by_size.setdefault(st.st_size, []).append(fpath)

    groups_out: list[DuplicateGroup] = []
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = {}
        for p in paths:
            try:
                by_hash.setdefault(_sha256_file(p), []).append(p)
            except OSError:
                continue
        for grp in by_hash.values():
            if len(grp) >= 2:
                groups_out.append(DuplicateGroup(sz, sorted(grp)))
    groups_out.sort(key=lambda g: g.size_bytes * (len(g.paths) - 1), reverse=True)
    return groups_out[:max_groups]


def move_to_trash_safe(path: Path) -> bool:
    """Mueve un archivo a la Papelera del escritorio (nunca borra definitivamente)."""
    if not path.exists():
        return False
    for cmd in (["gio", "trash", str(path)], ["trash-put", str(path)]):
        if shutil.which(cmd[0]):
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            if proc.returncode == 0 or not path.exists():
                return True
    # Fallback compatible con FreeDesktop Trash
    trash_files = Path.home() / ".local" / "share" / "Trash" / "files"
    trash_info = Path.home() / ".local" / "share" / "Trash" / "info"
    trash_files.mkdir(parents=True, exist_ok=True)
    trash_info.mkdir(parents=True, exist_ok=True)
    dst_name = path.name
    idx = 1
    while (trash_files / dst_name).exists():
        dst_name = f"{path.stem}_{idx}{path.suffix}"
        idx += 1
    shutil.move(str(path), str(trash_files / dst_name))
    info_txt = f"[Trash Info]\nPath={path.resolve()}\nDeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n"
    (trash_info / f"{dst_name}.trashinfo").write_text(info_txt, encoding="utf-8")
    return True


def launch_gui(initial_folder: str | None = None, initial_query: str = "", initial_tab: int = 0) -> int:
    root = tk.Tk()
    root.title("Buscador Avanzado y Duplicados — Linux Liviano")
    ui_theme.fit_window(root, 880, 550, min_w=710, min_h=510)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Buscador Avanzado de Archivos y Duplicados",
        "Buscá texto en PDFs/Word/código, filtrá por tamaño o limpiá copias repetidas",
        icon="🔎",
    )

    default_dir = str(Path(initial_folder).expanduser()) if initial_folder and Path(initial_folder).expanduser().is_dir() else str(Path.home())
    folder_var = tk.StringVar(value=default_dir)
    status_var = tk.StringVar(value="Listo • Doble clic en cualquier resultado para abrir el archivo.")

    # Barra superior común de carpeta
    dir_card, dir_in = ui_theme.make_card(root, padx=12, pady=7)
    dir_card.pack(fill=tk.X, padx=12, pady=(8, 4))
    tk.Label(dir_in, text="📁 Carpeta:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Entry(dir_in, textvariable=folder_var, font=(ui_theme.FONT_UI, 9)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    def choose_folder() -> None:
        chosen = filedialog.askdirectory(initialdir=folder_var.get() or str(Path.home()), parent=root)
        if chosen:
            folder_var.set(chosen)

    ui_theme.make_button(dir_in, "Examinar...", choose_folder, variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT)
    for lbl, sub in (("Descargas", "Descargas"), ("Documentos", "Documentos"), ("Inicio", "")):
        p = (Path.home() / sub) if sub else Path.home()
        if p.is_dir():
            ui_theme.make_button(
                dir_in,
                lbl,
                lambda target=str(p): folder_var.set(target),
                variant="ghost",
                padx=6,
                pady=4,
                font_size=8,
            ).pack(side=tk.LEFT, padx=(3, 0))

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

    tab_txt = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=6)
    tab_name = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=6)
    tab_dup = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=6)
    nb.add(tab_txt, text="📝 Texto en archivos")
    nb.add(tab_name, text="📂 Nombre y tamaño")
    nb.add(tab_dup, text="♻️ Duplicados")

    stop_ev = threading.Event()

    # ---------------- TAB 1: TEXTO DENTRO DE ARCHIVOS ----------------
    c1, in1 = ui_theme.make_card(tab_txt, padx=12, pady=8)
    c1.pack(fill=tk.BOTH, expand=True)

    q_row = tk.Frame(in1, bg=ui_theme.BG_CARD)
    q_row.pack(fill=tk.X, pady=(0, 8))
    q_var = tk.StringVar(value=initial_query)
    scope_var = tk.StringVar(value="Todos (Texto, PDF, Word/ODT)")
    scope_map = {
        "Todos (Texto, PDF, Word/ODT)": "all",
        "Solo PDFs": "pdf",
        "Solo Word / ODT / EPUB": "office",
        "Solo Texto y Código": "text",
    }

    q_entry = ttk.Entry(q_row, textvariable=q_var, font=(ui_theme.FONT_UI, 9))
    q_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=2, padx=(0, 6))
    ttk.Combobox(q_row, textvariable=scope_var, values=list(scope_map.keys()), state="readonly", width=22).pack(side=tk.LEFT, padx=(0, 6))

    tree_txt = ttk.Treeview(in1, columns=("file", "line", "snippet", "folder"), show="headings", height=5)
    tree_txt.heading("file", text="Archivo")
    tree_txt.heading("line", text="Línea")
    tree_txt.heading("snippet", text="Coincidencia encontrada")
    tree_txt.heading("folder", text="Carpeta")
    tree_txt.column("file", width=155)
    tree_txt.column("line", width=48, anchor=tk.CENTER)
    tree_txt.column("snippet", width=235)
    tree_txt.column("folder", width=145)
    ui_theme.attach_scrollbars(in1, tree_txt).pack(fill=tk.BOTH, expand=True, pady=(0, 8))

    txt_paths: dict[str, Path] = {}

    def run_text_search() -> None:
        phrase = q_var.get().strip()
        folder = Path(folder_var.get().strip()).expanduser()
        if not phrase:
            return
        if not folder.is_dir():
            messagebox.showerror("Carpeta inválida", f"No existe: {folder}", parent=root)
            return
        stop_ev.clear()
        for item in tree_txt.get_children():
            tree_txt.delete(item)
        txt_paths.clear()
        status_var.set(f"Buscando '{phrase}' dentro de los archivos...")
        sc = scope_map.get(scope_var.get(), "all")

        def worker() -> None:
            hits = search_content(folder, phrase, scope=sc, stop_event=stop_ev)
            try:
                root.after(0, lambda: _show_text_hits(hits))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_text_hits(hits: list[ContentMatch]) -> None:
        for h in hits:
            iid = tree_txt.insert("", tk.END, values=(h.path.name, h.line_no, h.snippet, str(h.path.parent)))
            txt_paths[iid] = h.path
        status_var.set(f"{len(hits)} coincidencia(s) encontrada(s). Doble clic para abrir.")

    ui_theme.make_button(q_row, "🔍 Buscar", run_text_search, variant="primary", padx=14, pady=5).pack(side=tk.RIGHT)
    q_entry.bind("<Return>", lambda _e: run_text_search())

    def open_selected_txt(open_dir: bool = False) -> None:
        sel = tree_txt.selection()
        if not sel:
            return
        p = txt_paths.get(sel[0])
        if p:
            ui_theme.open_with_desktop(str(p.parent if open_dir else p))

    tree_txt.bind("<Double-Button-1>", lambda _e: open_selected_txt(False))
    b1_row = tk.Frame(in1, bg=ui_theme.BG_CARD)
    b1_row.pack(fill=tk.X)
    ui_theme.make_button(b1_row, "Abrir archivo", lambda: open_selected_txt(False), variant="secondary", font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(b1_row, "Abrir carpeta contenedora", lambda: open_selected_txt(True), variant="secondary", font_size=8).pack(side=tk.LEFT)

    # ---------------- TAB 2: POR NOMBRE / TAMAÑO ----------------
    c2, in2 = ui_theme.make_card(tab_name, padx=12, pady=8)
    c2.pack(fill=tk.BOTH, expand=True)

    n_row = tk.Frame(in2, bg=ui_theme.BG_CARD)
    n_row.pack(fill=tk.X, pady=(0, 6))
    n_var = tk.StringVar()
    ext_var = tk.StringVar()
    min_mb_var = tk.StringVar(value="0")

    tk.Label(n_row, text="Nombre:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8, "bold")).pack(side=tk.LEFT)
    n_entry = ttk.Entry(n_row, textvariable=n_var, width=16)
    n_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 6))
    tk.Label(n_row, text="Ext:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8, "bold")).pack(side=tk.LEFT)
    ttk.Entry(n_row, textvariable=ext_var, width=9).pack(side=tk.LEFT, padx=(3, 6))
    tk.Label(n_row, text="Mín MB:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8, "bold")).pack(side=tk.LEFT)
    ttk.Combobox(n_row, textvariable=min_mb_var, values=["0", "1", "10", "50", "100", "500"], width=5).pack(side=tk.LEFT, padx=(3, 6))

    tree_name = ttk.Treeview(in2, columns=("file", "size", "date", "folder"), show="headings", height=5)
    tree_name.heading("file", text="Archivo")
    tree_name.heading("size", text="Tamaño")
    tree_name.heading("date", text="Modificado")
    tree_name.heading("folder", text="Carpeta")
    tree_name.column("file", width=180)
    tree_name.column("size", width=75, anchor=tk.E)
    tree_name.column("date", width=115, anchor=tk.CENTER)
    tree_name.column("folder", width=220)
    ui_theme.attach_scrollbars(in2, tree_name).pack(fill=tk.BOTH, expand=True, pady=(0, 8))
    name_paths: dict[str, Path] = {}

    def run_name_search() -> None:
        folder = Path(folder_var.get().strip()).expanduser()
        if not folder.is_dir():
            return
        try:
            min_mb = float(min_mb_var.get().replace(",", ".") or "0")
        except ValueError:
            min_mb = 0.0
        for item in tree_name.get_children():
            tree_name.delete(item)
        name_paths.clear()
        status_var.set("Buscando archivos...")

        def worker() -> None:
            hits = search_by_name(folder, n_var.get(), ext_var.get(), min_mb)
            try:
                root.after(0, lambda: _show_name_hits(hits))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_name_hits(hits: list[tuple[Path, int, float]]) -> None:
        for p, sz, mt in hits:
            dt = datetime.fromtimestamp(mt).strftime("%d/%m/%Y %H:%M")
            iid = tree_name.insert("", tk.END, values=(p.name, format_size(sz), dt, str(p.parent)))
            name_paths[iid] = p
        status_var.set(f"{len(hits)} archivo(s) encontrado(s).")

    ui_theme.make_button(n_row, "🔍 Filtrar", run_name_search, variant="primary", padx=10, pady=4, font_size=8).pack(side=tk.RIGHT)
    n_entry.bind("<Return>", lambda _e: run_name_search())
    tree_name.bind("<Double-Button-1>", lambda _e: ui_theme.open_with_desktop(str(name_paths[tree_name.selection()[0]])) if tree_name.selection() else None)

    b2_row = tk.Frame(in2, bg=ui_theme.BG_CARD)
    b2_row.pack(fill=tk.X)
    ui_theme.make_button(
        b2_row,
        "Abrir archivo",
        lambda: ui_theme.open_with_desktop(str(name_paths[tree_name.selection()[0]])) if tree_name.selection() else None,
        variant="secondary",
        font_size=8,
    ).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(
        b2_row,
        "Abrir carpeta",
        lambda: ui_theme.open_with_desktop(str(name_paths[tree_name.selection()[0]].parent)) if tree_name.selection() else None,
        variant="secondary",
        font_size=8,
    ).pack(side=tk.LEFT)

    # ---------------- TAB 3: ARCHIVOS DUPLICADOS ----------------
    c3, in3 = ui_theme.make_card(tab_dup, padx=12, pady=8)
    c3.pack(fill=tk.BOTH, expand=True)

    d_top = tk.Frame(in3, bg=ui_theme.BG_CARD)
    d_top.pack(fill=tk.X, pady=(0, 6))
    tk.Label(d_top, text="Detecta archivos idénticos (SHA-256). Siempre se conserva al menos 1 copia.", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=440, justify=tk.LEFT, anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

    dup_summary_var = tk.StringVar(value="Tocá 'Buscar duplicados' para escanear la carpeta elegida.")
    tk.Label(in3, textvariable=dup_summary_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 5))

    tree_dup = ttk.Treeview(in3, columns=("mark", "name", "size", "path"), show="headings", height=5)
    tree_dup.heading("mark", text="Acción")
    tree_dup.heading("name", text="Archivo")
    tree_dup.heading("size", text="Tamaño")
    tree_dup.heading("path", text="Ubicación completa")
    tree_dup.column("mark", width=100, anchor=tk.CENTER)
    tree_dup.column("name", width=165)
    tree_dup.column("size", width=75, anchor=tk.E)
    tree_dup.column("path", width=260)
    ui_theme.attach_scrollbars(in3, tree_dup).pack(fill=tk.BOTH, expand=True, pady=(0, 8))
    tree_dup.tag_configure("keep", foreground=ui_theme.FG_OK)
    tree_dup.tag_configure("trash", foreground=ui_theme.FG_ERR)

    dup_rows: dict[str, tuple[int, Path, bool]] = {}  # iid -> (group_idx, path, marked_for_trash)

    def scan_dups() -> None:
        folder = Path(folder_var.get().strip()).expanduser()
        if not folder.is_dir():
            return
        status_var.set("Analizando archivos duplicados (por tamaño y huella SHA-256)...")
        for item in tree_dup.get_children():
            tree_dup.delete(item)
        dup_rows.clear()

        def worker() -> None:
            groups = find_duplicates(folder)
            try:
                root.after(0, lambda: _show_dups(groups))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_dups(groups: list[DuplicateGroup]) -> None:
        reclaim = sum(g.size_bytes * (len(g.paths) - 1) for g in groups)
        for g_idx, grp in enumerate(groups):
            for p_idx, p in enumerate(grp.paths):
                mark_trash = p_idx > 0  # Por defecto conserva la primera copia y marca las extra
                label = "🗑️ A Papelera" if mark_trash else "✓ Conservar"
                tag = "trash" if mark_trash else "keep"
                iid = tree_dup.insert("", tk.END, values=(label, p.name, format_size(grp.size_bytes), str(p)), tags=(tag,))
                dup_rows[iid] = (g_idx, p, mark_trash)
        dup_summary_var.set(
            f"{len(groups)} grupo(s) repetidos · Espacio recuperable estimado: {format_size(reclaim)}"
            if groups
            else "No se encontraron archivos duplicados en esta carpeta."
        )
        status_var.set("Hacé doble clic en una fila para alternar entre Conservar y A Papelera.")

    def toggle_dup_row(_event: object = None) -> None:
        sel = tree_dup.selection()
        if not sel:
            return
        iid = sel[0]
        g_idx, p, marked = dup_rows[iid]
        if not marked:
            # Verificar que quede al menos 1 copia conservada en el grupo
            others_kept = sum(1 for k, (gi, _op, mk) in dup_rows.items() if gi == g_idx and k != iid and not mk)
            if others_kept == 0:
                messagebox.showinfo("Protección", "Debe quedar al menos una copia conservada en cada grupo.", parent=root)
                return
        new_mark = not marked
        dup_rows[iid] = (g_idx, p, new_mark)
        vals = list(tree_dup.item(iid, "values"))
        vals[0] = "🗑️ A Papelera" if new_mark else "✓ Conservar"
        tree_dup.item(iid, values=vals, tags=("trash" if new_mark else "keep",))

    tree_dup.bind("<Double-Button-1>", toggle_dup_row)

    def trash_marked_dups() -> None:
        targets = [p for _gi, p, mk in dup_rows.values() if mk]
        if not targets:
            messagebox.showinfo("Sin selección", "No hay copias marcadas para enviar a la Papelera.", parent=root)
            return
        if not messagebox.askyesno(
            "Mover copias a la Papelera",
            f"¿Enviar {len(targets)} copia(s) duplicada(s) a la Papelera?\nSiempre podés restaurarlas desde la Papelera.",
            parent=root,
        ):
            return
        moved = 0
        for p in targets:
            if move_to_trash_safe(p):
                moved += 1
        messagebox.showinfo("Listo", f"Se movieron {moved} archivo(s) a la Papelera.", parent=root)
        scan_dups()

    ui_theme.make_button(d_top, "🔍 Buscar duplicados", scan_dups, variant="primary").pack(side=tk.RIGHT)
    d_bot = tk.Frame(in3, bg=ui_theme.BG_CARD)
    d_bot.pack(fill=tk.X)
    ui_theme.make_button(d_bot, "Alternar Conservar / Papelera", toggle_dup_row, variant="secondary", font_size=8).pack(side=tk.LEFT)
    ui_theme.make_button(d_bot, "🗑️ Mover marcados a Papelera", trash_marked_dups, variant="danger", font_size=8).pack(side=tk.RIGHT)

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X, side=tk.BOTTOM, before=nb)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    if 0 <= initial_tab <= 2:
        nb.select(initial_tab)
    if initial_query:
        run_text_search()

    root.bind("<Escape>", lambda _e: root.destroy())
    q_entry.focus_set()
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Buscador avanzado de archivos, contenido y duplicados.")
    parser.add_argument("folder", nargs="?", help="Carpeta inicial")
    parser.add_argument("query", nargs="?", default="", help="Texto inicial a buscar")
    parser.add_argument("--tab", type=int, default=0, help="Pestaña inicial (0=Contenido, 1=Nombre, 2=Duplicados)")
    args = parser.parse_args(argv)
    return launch_gui(initial_folder=args.folder, initial_query=args.query, initial_tab=args.tab)


if __name__ == "__main__":
    raise SystemExit(main())
