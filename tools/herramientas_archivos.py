#!/usr/bin/env python3
"""Conversor y Herramientas de Archivos (Pandoc, PDF, Imágenes, Metadatos MAT2/EXIF, Codificación, Meld)."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


def unique_out_path(desired: Path) -> Path:
    if not desired.exists():
        return desired
    n = 2
    while True:
        cand = desired.with_name(f"{desired.stem}-{n}{desired.suffix}")
        if not cand.exists():
            return cand
        n += 1


def convert_document_pandoc(src: Path, target_ext: str) -> tuple[bool, str, Path | None]:
    """Convierte documentos entre docx, odt, epub, html, rtf, md y txt con pandoc."""
    if not src.is_file():
        return False, f"No se encontró: {src}", None
    if not shutil.which("pandoc"):
        return False, "Falta el paquete 'pandoc'.", None
    ext = target_ext.lower().lstrip(".")
    if ext not in ("docx", "odt", "epub", "html", "rtf", "md", "txt"):
        return False, f"Formato no soportado: {ext}", None
    out = unique_out_path(src.with_suffix(f".{ext}"))
    fmt_map = {"md": "markdown", "txt": "plain"}
    to_fmt = fmt_map.get(ext, ext)
    proc = subprocess.run(
        ["pandoc", str(src), "-t", to_fmt, "-o", str(out)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    if proc.returncode == 0 and out.is_file():
        return True, f"Convertido correctamente a {out.name}", out
    return False, (proc.stderr or proc.stdout or "Error en pandoc").strip(), None


def convert_text_encoding(src: Path, mode: str) -> tuple[bool, str, Path | None]:
    """Convierte finales de línea o codificación de archivo de texto (Windows-1255/1252 -> UTF-8)."""
    if not src.is_file():
        return False, f"No se encontró: {src}", None

    if mode == "dos2unix":
        out = unique_out_path(src.with_name(f"{src.stem}_linux{src.suffix}"))
        raw = src.read_bytes().replace(b"\r\n", b"\n")
        out.write_bytes(raw)
        return True, f"Finales de línea corregidos (LF) en {out.name}", out

    if mode == "unix2dos":
        out = unique_out_path(src.with_name(f"{src.stem}_windows{src.suffix}"))
        raw = src.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        out.write_bytes(raw)
        return True, f"Finales de línea Windows (CRLF) guardados en {out.name}", out

    enc_map = {"cp1255_utf8": "cp1255", "cp1252_utf8": "cp1252", "latin1_utf8": "latin-1"}
    src_enc = enc_map.get(mode)
    if not src_enc:
        return False, f"Modo desconocido: {mode}", None
    raw_bytes = src.read_bytes()
    decoded = raw_bytes.decode(src_enc, errors="replace")
    out = unique_out_path(src.with_name(f"{src.stem}_utf8{src.suffix}"))
    out.write_text(decoded, encoding="utf-8")
    return True, f"Convertido de {src_enc.upper()} a UTF-8 en {out.name}", out


def detect_ocr_langs() -> str:
    if not shutil.which("tesseract"):
        return "spa+eng"
    try:
        proc = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
        avail = {ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()}
        chosen = [lang for lang in ("spa", "eng", "heb") if lang in avail]
        return "+".join(chosen) if chosen else "eng"
    except (OSError, subprocess.SubprocessError):
        return "spa+eng"


def run_pdf_ocr(src: Path, langs: str | None = None) -> tuple[bool, str, Path | None]:
    if not src.is_file():
        return False, f"No se encontró: {src}", None
    if not shutil.which("ocrmypdf"):
        return False, "Falta instalar 'ocrmypdf'.", None
    chosen_langs = langs or detect_ocr_langs()
    out = unique_out_path(src.with_name(f"{src.stem}_buscable.pdf"))
    proc = subprocess.run(
        ["ocrmypdf", "-l", chosen_langs, "--skip-text", str(src), str(out)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=180,
    )
    if proc.returncode == 0 and out.is_file():
        return True, f"PDF buscable creado ({chosen_langs}): {out.name}", out
    return False, (proc.stderr or proc.stdout or "Error en ocrmypdf").strip(), None


def compress_pdf_gs(src: Path) -> tuple[bool, str, Path | None]:
    if not src.is_file():
        return False, f"No se encontró: {src}", None
    if shutil.which("accion-archivo"):
        out_expected = unique_out_path(src.with_name(f"{src.stem}_liviano.pdf"))
        proc = subprocess.run(
            ["accion-archivo", "pdf-comprimir", str(src)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=90,
        )
        if proc.returncode == 0:
            return True, f"PDF comprimido guardado en la misma carpeta.", out_expected if out_expected.is_file() else None
        return False, (proc.stderr or proc.stdout or "Error al comprimir PDF.").strip(), None
    if not shutil.which("gs"):
        return False, "Falta instalar 'ghostscript' (gs).", None
    out = unique_out_path(src.with_name(f"{src.stem}_liviano.pdf"))
    proc = subprocess.run(
        [
            "gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.4", "-dPDFSETTINGS=/ebook",
            "-dNOPAUSE", "-dQUIET", "-dBATCH", f"-sOutputFile={out}", str(src),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=90,
    )
    if proc.returncode == 0 and out.is_file():
        return True, f"PDF comprimido guardado: {out.name}", out
    return False, (proc.stderr or proc.stdout or "Error en ghostscript").strip(), None


def run_pdf_qpdf(src: Path, action: str, password: str = "") -> tuple[bool, str, Path | None]:
    if not src.is_file():
        return False, f"No se encontró: {src}", None
    if not shutil.which("qpdf"):
        return False, "Falta instalar 'qpdf'.", None

    if action == "encrypt":
        if not password:
            return False, "Ingresá una contraseña para proteger el PDF.", None
        out = unique_out_path(src.with_name(f"{src.stem}_protegido.pdf"))
        cmd = ["qpdf", "--encrypt", password, password, "256", "--", str(src), str(out)]
    elif action == "decrypt":
        out = unique_out_path(src.with_name(f"{src.stem}_sinclave.pdf"))
        cmd = ["qpdf", f"--password={password}", "--decrypt", str(src), str(out)]
    else:
        out = unique_out_path(src.with_name(f"{src.stem}_reparado.pdf"))
        cmd = ["qpdf", str(src), str(out)]

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=45)
    if proc.returncode in (0, 3) and out.is_file():
        return True, f"Archivo guardado: {out.name}", out
    return False, (proc.stderr or proc.stdout or "Error en qpdf").strip(), None


def clean_metadata_mat2(src: Path) -> tuple[bool, str, Path | None]:
    if not src.is_file():
        return False, f"No se encontró: {src}", None
    if not shutil.which("mat2"):
        return False, "Falta instalar 'mat2'.", None
    proc = subprocess.run(
        ["mat2", str(src)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=45,
    )
    cleaned = src.with_name(f"{src.stem}.cleaned{src.suffix}")
    if proc.returncode == 0 and cleaned.is_file():
        return True, f"Copia sin metadatos guardada como: {cleaned.name}", cleaned
    return False, (proc.stderr or proc.stdout or "Error en mat2").strip(), None


def read_exif_metadata(src: Path) -> tuple[bool, str]:
    if not src.is_file():
        return False, f"No se encontró: {src}"
    if not shutil.which("exiftool"):
        return False, "Falta instalar 'libimage-exiftool-perl' (exiftool)."
    proc = subprocess.run(
        ["exiftool", str(src)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=15,
    )
    out = (proc.stdout or proc.stderr or "").strip()
    return proc.returncode == 0, out or "Sin metadatos detectados."


def launch_meld(files: list[str], parent: tk.Misc | None = None) -> None:
    if not shutil.which("meld"):
        messagebox.showwarning("Falta Meld", "Instalá el paquete 'meld' para comparar archivos.", parent=parent)
        return
    if len(files) >= 2:
        subprocess.Popen(["meld", files[0], files[1]], start_new_session=True)
        return
    if len(files) == 1:
        second = filedialog.askopenfilename(
            title=f"Elegí el 2° archivo para comparar con {Path(files[0]).name}",
            initialdir=str(Path(files[0]).parent),
            parent=parent,
        )
        if second:
            subprocess.Popen(["meld", files[0], second], start_new_session=True)
        return
    subprocess.Popen(["meld"], start_new_session=True)


def launch_gui(initial_files: list[str] | None = None, initial_tab: int = 0) -> int:
    root = tk.Tk()
    root.title("Conversor y Herramientas de Archivos — Linux Liviano")
    ui_theme.fit_window(root, 740, 540, min_w=600, min_h=460)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Conversor y Herramientas de Archivos",
        "Documentos, PDFs, fotos, metadatos y comparación sin internet",
        icon="🛠️",
    )

    files = [f for f in (initial_files or []) if Path(f).exists()]
    first_file = files[0] if files else ""
    status_var = tk.StringVar(value="Listo.")

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=12, pady=(10, 6))

    tab_doc = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    tab_pdf = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    tab_img = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    tab_priv = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    nb.add(tab_doc, text="📄 Documentos")
    nb.add(tab_pdf, text="📑 PDF")
    nb.add(tab_img, text="🖼️ Imágenes")
    nb.add(tab_priv, text="🧹 Privacidad y Texto")

    def run_bg(fn, on_done) -> None:
        def worker() -> None:
            try:
                res = fn()
            except Exception as exc:  # pragma: no cover
                res = (False, str(exc), None)
            try:
                root.after(0, lambda: on_done(res))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    # ---------------- TAB 1: CONVERTIR DOCUMENTOS (PANDOC + MELD) ----------------
    c1, in1 = ui_theme.make_card(tab_doc, padx=12, pady=10)
    c1.pack(fill=tk.BOTH, expand=True)

    doc_var = tk.StringVar(value=first_file)
    fmt_var = tk.StringVar(value="docx")

    tk.Label(in1, text="Documento origen (.docx, .odt, .md, .html, .epub, .rtf, .txt):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    r_doc = tk.Frame(in1, bg=ui_theme.BG_CARD)
    r_doc.pack(fill=tk.X, pady=(4, 10))
    ttk.Entry(r_doc, textvariable=doc_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    ui_theme.make_button(
        r_doc,
        "Elegir...",
        lambda: doc_var.set(filedialog.askopenfilename(initialdir=str(Path.home()), parent=root) or doc_var.get()),
        variant="secondary",
        font_size=8,
    ).pack(side=tk.RIGHT)

    tk.Label(in1, text="Convertir al formato:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w", pady=(0, 4))
    fmt_frame = tk.Frame(in1, bg=ui_theme.BG_CARD)
    fmt_frame.pack(fill=tk.X, pady=(0, 10))
    for col in range(4):
        fmt_frame.columnconfigure(col, weight=1)
    for idx, (label, ext) in enumerate(
        (
            ("Word (.docx)", "docx"),
            ("LibreOffice (.odt)", "odt"),
            ("Libro (.epub)", "epub"),
            ("Web (.html)", "html"),
            ("Texto (.txt)", "txt"),
            ("Markdown (.md)", "md"),
            ("RTF (.rtf)", "rtf"),
        )
    ):
        r_i, c_i = divmod(idx, 4)
        ttk.Radiobutton(fmt_frame, text=label, value=ext, variable=fmt_var).grid(row=r_i, column=c_i, sticky="w", padx=(0, 6), pady=2)

    doc_msg = tk.StringVar(value="El archivo convertido se guarda en la misma carpeta sin sobrescribir el original.")
    tk.Label(in1, textvariable=doc_msg, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=540, justify=tk.LEFT).pack(anchor="w", pady=(4, 12))

    def do_convert_doc() -> None:
        src = Path(doc_var.get().strip())
        if not src.is_file():
            messagebox.showwarning("Falta archivo", "Elegí un archivo de documento válido.", parent=root)
            return
        status_var.set("Convirtiendo documento con Pandoc...")
        run_bg(
            lambda: convert_document_pandoc(src, fmt_var.get()),
            lambda res: (
                status_var.set(res[1]),
                doc_msg.set(("✓ " if res[0] else "✗ ") + res[1]),
                messagebox.showinfo("Conversión", res[1], parent=root) if res[0] else messagebox.showerror("Error", res[1], parent=root),
            ),
        )

    b_doc = tk.Frame(in1, bg=ui_theme.BG_CARD)
    b_doc.pack(fill=tk.X)
    ui_theme.make_button(b_doc, "🔄 Convertir Documento", do_convert_doc, variant="primary", padx=11, pady=5, font_size=8).pack(side=tk.LEFT)
    ui_theme.make_button(b_doc, "⚖️ Comparar (Meld)", lambda: launch_meld(files, root), variant="secondary", padx=11, pady=5, font_size=8).pack(side=tk.RIGHT)

    # ---------------- TAB 2: PDF (OCR + CLAVE + REPARAR + UNIR/COMPRIMIR) ----------------
    c2, in2 = ui_theme.make_card(tab_pdf, padx=12, pady=10)
    c2.pack(fill=tk.BOTH, expand=True)

    pdf_var = tk.StringVar(value=first_file if first_file.lower().endswith(".pdf") else "")
    pdf_pass_var = tk.StringVar()

    tk.Label(in2, text="Archivo PDF:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    r_pdf = tk.Frame(in2, bg=ui_theme.BG_CARD)
    r_pdf.pack(fill=tk.X, pady=(4, 8))
    ttk.Entry(r_pdf, textvariable=pdf_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    ui_theme.make_button(
        r_pdf,
        "Elegir PDF...",
        lambda: pdf_var.set(filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")], initialdir=str(Path.home()), parent=root) or pdf_var.get()),
        variant="secondary",
        font_size=8,
    ).pack(side=tk.RIGHT)

    pass_row = tk.Frame(in2, bg=ui_theme.BG_CARD)
    pass_row.pack(fill=tk.X, pady=(0, 8))
    tk.Label(pass_row, text="Contraseña (solo proteger/desbloquear):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Entry(pass_row, textvariable=pdf_pass_var, show="*", width=22).pack(side=tk.LEFT)

    ocr_lang_map = {
        "Automático (spa + eng + heb)": "",
        "Español + Inglés (spa+eng)": "spa+eng",
        "Español + Inglés + Hebreo (spa+eng+heb)": "spa+eng+heb",
        "Solo Hebreo (heb)": "heb",
    }
    ocr_lang_var = tk.StringVar(value="Automático (spa + eng + heb)")
    lang_row = tk.Frame(in2, bg=ui_theme.BG_CARD)
    lang_row.pack(fill=tk.X, pady=(0, 10))
    tk.Label(lang_row, text="Idiomas OCR:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Combobox(lang_row, textvariable=ocr_lang_var, values=list(ocr_lang_map.keys()), state="readonly", width=34).pack(side=tk.LEFT)

    def do_pdf_action(action: str) -> None:
        src = Path(pdf_var.get().strip())
        if not src.is_file():
            messagebox.showwarning("Falta PDF", "Elegí un archivo PDF primero.", parent=root)
            return
        status_var.set("Procesando PDF...")
        if action == "ocr":
            chosen_lang = ocr_lang_map.get(ocr_lang_var.get(), "") or None
            fn = lambda: run_pdf_ocr(src, langs=chosen_lang)
        elif action == "compress":
            fn = lambda: compress_pdf_gs(src)
        else:
            fn = lambda: run_pdf_qpdf(src, action, pdf_pass_var.get())
        run_bg(
            fn,
            lambda res: (
                status_var.set(res[1]),
                messagebox.showinfo("PDF", res[1], parent=root) if res[0] else messagebox.showerror("Error PDF", res[1], parent=root),
            ),
        )

    grid_pdf = tk.Frame(in2, bg=ui_theme.BG_CARD)
    grid_pdf.pack(fill=tk.X, pady=(4, 10))
    for col in range(3):
        grid_pdf.columnconfigure(col, weight=1, uniform="pdfb")
    for idx, (lbl, act, var) in enumerate(
        (
            ("🔍 Hacer PDF Buscable", "ocr", "primary"),
            ("🗜️ Comprimir PDF", "compress", "secondary"),
            ("🔒 Proteger con Clave", "encrypt", "secondary"),
            ("🔓 Quitar Clave", "decrypt", "secondary"),
            ("🩹 Reparar PDF", "repair", "secondary"),
        )
    ):
        r_i, c_i = divmod(idx, 3)
        ui_theme.make_button(grid_pdf, lbl, lambda a=act: do_pdf_action(a), variant=var, padx=8, pady=5, font_size=8).grid(
            row=r_i, column=c_i, sticky="ew", padx=3, pady=3
        )

    extra_pdf = tk.Frame(in2, bg=ui_theme.BG_CARD)
    extra_pdf.pack(fill=tk.X, pady=(8, 0))
    ui_theme.make_button(
        extra_pdf,
        "✍️ Anotar / Firmar (Xournal++)",
        lambda: subprocess.Popen(["xournalpp", *([pdf_var.get()] if pdf_var.get() else [])], start_new_session=True) if shutil.which("xournalpp") else messagebox.showinfo("Falta Xournal++", "Instalá xournalpp.", parent=root),
        variant="ghost",
        font_size=8,
    ).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(
        extra_pdf,
        "📑 Reordenar (PDF Arranger)",
        lambda: subprocess.Popen(["pdfarranger", *([pdf_var.get()] if pdf_var.get() else [])], start_new_session=True) if shutil.which("pdfarranger") else messagebox.showinfo("Falta PDF Arranger", "Instalá pdfarranger.", parent=root),
        variant="ghost",
        font_size=8,
    ).pack(side=tk.LEFT)

    # ---------------- TAB 3: IMÁGENES ----------------
    c3, in3 = ui_theme.make_card(tab_img, padx=14, pady=12)
    c3.pack(fill=tk.BOTH, expand=True)

    img_var = tk.StringVar(value=first_file)
    img_mode = tk.StringVar(value="resize1280")

    tk.Label(in3, text="Imagen a procesar:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    r_img = tk.Frame(in3, bg=ui_theme.BG_CARD)
    r_img.pack(fill=tk.X, pady=(4, 10))
    ttk.Entry(r_img, textvariable=img_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    ui_theme.make_button(
        r_img,
        "Elegir Imagen...",
        lambda: img_var.set(filedialog.askopenfilename(filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.webp *.bmp")], initialdir=str(Path.home()), parent=root) or img_var.get()),
        variant="secondary",
        font_size=8,
    ).pack(side=tk.RIGHT)

    for label, val in (
        ("Máx. 1280 px (JPG 85% liviano)", "resize1280"),
        ("Máx. 800 px (JPG 80% web/email)", "resize800"),
        ("Convertir a JPG (90%)", "jpg90"),
        ("Convertir a PNG optimizado", "png"),
        ("Optimizar peso sin perder calidad (JPG/PNG)", "optimize"),
    ):
        ttk.Radiobutton(in3, text=label, value=val, variable=img_mode).pack(anchor="w", pady=2)

    def do_img_action() -> None:
        targets = files if (files and img_var.get() == first_file) else [img_var.get().strip()]
        targets = [t for t in targets if t and Path(t).is_file()]
        if not targets:
            messagebox.showwarning("Falta imagen", "Elegí al menos una imagen válida.", parent=root)
            return
        mode = img_mode.get()
        status_var.set("Procesando imagen(es)...")

        def run_img() -> tuple[bool, str, None]:
            if mode == "optimize":
                done = 0
                skipped = 0
                for raw in targets:
                    p = Path(raw)
                    ext = p.suffix.lower()
                    if ext in (".jpg", ".jpeg") and shutil.which("jpegoptim"):
                        out = unique_out_path(p.with_name(f"{p.stem}_opt{p.suffix}"))
                        shutil.copy2(p, out)
                        proc = subprocess.run(["jpegoptim", "--strip-all", "-q", str(out)], capture_output=True, check=False)
                        if proc.returncode == 0:
                            done += 1
                        else:
                            out.unlink(missing_ok=True)
                    elif ext == ".png" and shutil.which("optipng"):
                        out = unique_out_path(p.with_name(f"{p.stem}_opt{p.suffix}"))
                        shutil.copy2(p, out)
                        proc = subprocess.run(["optipng", "-quiet", "-o2", str(out)], capture_output=True, check=False)
                        if proc.returncode == 0:
                            done += 1
                        else:
                            out.unlink(missing_ok=True)
                    else:
                        skipped += 1
                if done == 0:
                    return False, "No se pudo optimizar (solo JPG/PNG con jpegoptim/optipng instalados).", None
                extra = f" ({skipped} omitida(s) por formato)" if skipped else ""
                return True, f"Se optimizaron {done} imagen(es) en copia nueva (_opt){extra}.", None

            if shutil.which("accion-archivo"):
                proc = subprocess.run(["accion-archivo", "img-convertir", "--preset", mode, *targets], capture_output=True, text=True, check=False)
                return proc.returncode == 0, "Imágenes convertidas en la misma carpeta.", None
            return False, "No se encontró /usr/local/bin/accion-archivo.", None

        run_bg(
            run_img,
            lambda res: (
                status_var.set(res[1]),
                messagebox.showinfo("Imágenes", res[1], parent=root) if res[0] else messagebox.showerror("Error", res[1], parent=root),
            ),
        )

    ui_theme.make_button(in3, "🖼️ Aplicar a Imagen(es)", do_img_action, variant="primary").pack(anchor="w", pady=(12, 0))

    # ---------------- TAB 4: PRIVACIDAD (MAT2 / EXIF) Y CODIFICACIÓN ----------------
    c4, in4 = ui_theme.make_card(tab_priv, padx=14, pady=12)
    c4.pack(fill=tk.BOTH, expand=True)

    priv_var = tk.StringVar(value=first_file)
    tk.Label(in4, text="Archivo (foto, PDF, Word o texto):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    r_priv = tk.Frame(in4, bg=ui_theme.BG_CARD)
    r_priv.pack(fill=tk.X, pady=(4, 10))
    ttk.Entry(r_priv, textvariable=priv_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    ui_theme.make_button(
        r_priv,
        "Elegir...",
        lambda: priv_var.set(filedialog.askopenfilename(initialdir=str(Path.home()), parent=root) or priv_var.get()),
        variant="secondary",
        font_size=8,
    ).pack(side=tk.RIGHT)

    priv_btns = tk.Frame(in4, bg=ui_theme.BG_CARD)
    priv_btns.pack(fill=tk.X, pady=(0, 10))

    priv_txt = tk.Text(in4, width=44, height=6, font=(ui_theme.FONT_MONO, 8), bg=ui_theme.BG_PAGE, fg=ui_theme.FG_TITLE, wrap=tk.WORD, bd=1, relief=tk.SOLID)
    ui_theme.attach_scrollbars(in4, priv_txt).pack(fill=tk.BOTH, expand=True, pady=(0, 8))

    def show_exif() -> None:
        src = Path(priv_var.get().strip())
        ok, out = read_exif_metadata(src)
        priv_txt.delete("1.0", tk.END)
        priv_txt.insert("1.0", out)
        status_var.set("Metadatos leídos." if ok else out)

    def do_clean_mat2() -> None:
        src = Path(priv_var.get().strip())
        status_var.set("Limpiando metadatos ocultos con MAT2...")
        run_bg(
            lambda: clean_metadata_mat2(src),
            lambda res: (
                status_var.set(res[1]),
                priv_txt.delete("1.0", tk.END),
                priv_txt.insert("1.0", res[1]),
                messagebox.showinfo("Privacidad MAT2", res[1], parent=root) if res[0] else messagebox.showerror("Error MAT2", res[1], parent=root),
            ),
        )

    def do_fix_encoding(enc_mode: str) -> None:
        src = Path(priv_var.get().strip())
        ok, msg, _ = convert_text_encoding(src, enc_mode)
        status_var.set(msg)
        priv_txt.delete("1.0", tk.END)
        priv_txt.insert("1.0", msg)
        if not ok:
            messagebox.showerror("Error de codificación", msg, parent=root)

    ui_theme.make_button(priv_btns, "🧹 Limpiar Metadatos (MAT2)", do_clean_mat2, variant="success", padx=9, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(priv_btns, "🔎 Ver Metadatos (EXIF)", show_exif, variant="secondary", padx=9, pady=4, font_size=8).pack(side=tk.LEFT)

    tk.Label(in4, text="Corregir codificación de texto:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 3))
    enc_row = tk.Frame(in4, bg=ui_theme.BG_CARD)
    enc_row.pack(fill=tk.X)
    for col in range(3):
        enc_row.columnconfigure(col, weight=1, uniform="enc")
    ui_theme.make_button(enc_row, "Hebreo 1255 → UTF-8", lambda: do_fix_encoding("cp1255_utf8"), variant="secondary", padx=6, pady=4, font_size=8).grid(row=0, column=0, sticky="ew", padx=(0, 4))
    ui_theme.make_button(enc_row, "Latino 1252 → UTF-8", lambda: do_fix_encoding("cp1252_utf8"), variant="secondary", padx=6, pady=4, font_size=8).grid(row=0, column=1, sticky="ew", padx=2)
    ui_theme.make_button(enc_row, "Saltos Win → Linux", lambda: do_fix_encoding("dos2unix"), variant="secondary", padx=6, pady=4, font_size=8).grid(row=0, column=2, sticky="ew", padx=(4, 0))

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X, side=tk.BOTTOM, before=nb)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    if 0 <= initial_tab <= 3:
        nb.select(initial_tab)
    root.bind("<Escape>", lambda _e: root.destroy())
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Conversor y herramientas de archivos offline.")
    parser.add_argument("files", nargs="*", help="Archivo(s) seleccionado(s)")
    parser.add_argument("--tab", type=int, default=0, help="Pestaña inicial (0=Docs, 1=PDF, 2=Imagen, 3=Privacidad/Texto)")
    parser.add_argument("--meld", action="store_true", help="Abrir comparación directa en Meld")
    args = parser.parse_args(argv)

    if args.meld:
        root = tk.Tk()
        root.withdraw()
        launch_meld(args.files, root)
        root.destroy()
        return 0
    return launch_gui(initial_files=args.files, initial_tab=args.tab)


if __name__ == "__main__":
    raise SystemExit(main())
