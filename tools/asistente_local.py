#!/usr/bin/env python3
"""Asistente Local Offline (0 MB en reposo, Win + A)."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import asistente_core  # noqa: E402
import ui_theme  # noqa: E402


BG_DARK = ui_theme.BG_DARK
BG_CARD = ui_theme.BG_CARD
BG_PAGE = ui_theme.BG_APP
ACCENT_BLUE = ui_theme.BG_PRIMARY
ACCENT_VIOLET = "#8B5CF6"
TEXT_MAIN = ui_theme.FG_TITLE
TEXT_MUTED = ui_theme.FG_MUTED


def draw_gemini_spark(canvas: tk.Canvas, size: int = 34) -> None:
    """Dibuja un ícono vectorial estilo estrella de 4 puntas en un Canvas."""
    canvas.delete("all")
    c = size / 2.0
    r_out = size * 0.44
    r_in = size * 0.13
    pts_outer = [
        c, c - r_out,
        c + r_in, c - r_in,
        c + r_out, c,
        c + r_in, c + r_in,
        c, c + r_out,
        c - r_in, c + r_in,
        c - r_out, c,
        c - r_in, c - r_in,
    ]
    canvas.create_polygon(pts_outer, fill="#60A5FA", outline="#A78BFA", width=1.5, smooth=True)

    r_out2 = size * 0.28
    r_in2 = size * 0.08
    pts_inner = [
        c, c - r_out2,
        c + r_in2, c - r_in2,
        c + r_out2, c,
        c + r_in2, c + r_in2,
        c, c + r_out2,
        c - r_in2, c + r_in2,
        c - r_out2, c,
        c - r_in2, c - r_in2,
    ]
    canvas.create_polygon(pts_inner, fill="#C084FC", outline="", smooth=True)

    # Pequeño destello lateral
    sx = size * 0.80
    sy = size * 0.22
    sr = size * 0.09
    canvas.create_polygon(
        [sx, sy - sr, sx + sr * 0.3, sy - sr * 0.3, sx + sr, sy, sx + sr * 0.3, sy + sr * 0.3,
         sx, sy + sr, sx - sr * 0.3, sy + sr * 0.3, sx - sr, sy, sx - sr * 0.3, sy - sr * 0.3],
        fill="#F472B6",
        outline="",
        smooth=True,
    )


def _copy_clipboard(text: str, root: tk.Tk) -> None:
    try:
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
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


def _open_with_desktop(path_str: str) -> None:
    target = str(Path(path_str).expanduser())
    if shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif shutil.which("thunar"):
        subprocess.Popen(["thunar", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _run_safe_command(cmd: list[str], alts: list[list[str]] | None = None) -> tuple[bool, str]:
    candidates = [cmd, *(alts or [])]
    for cand in candidates:
        if not cand:
            continue
        if cand[0] == "pkexec" and len(cand) > 1:
            pkexec_bin = shutil.which("pkexec")
            target_ok = Path(cand[1]).exists() or bool(shutil.which(cand[1]))
            if pkexec_bin and target_ok:
                subprocess.Popen([pkexec_bin, *cand[1:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return True, f"Abriendo {Path(cand[1]).name} (pide clave root)..."
            continue
        exe = shutil.which(cand[0])
        if exe:
            subprocess.Popen([exe, *cand[1:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return True, f"Abriendo {cand[0]}..."
    first_name = cmd[0] if cmd else "aplicación"
    return False, f"No se encontró '{first_name}' en este entorno."


class AssistantWindow:
    def __init__(self, initial_query: str = "") -> None:
        self.assistant = asistente_core.LocalAssistant()
        self.current_result: asistente_core.AssistantResult | None = None
        self._busy = False
        self._closed = False

        self.root = tk.Tk()
        self.root.title("Asistente Local Offline (Win + A)")
        ui_theme.fit_window(self.root, 760, 540, min_w=620, min_h=470)
        self.root.configure(bg=BG_PAGE)

        # Cargar ícono de ventana si existe SVG/PNG compatible o fallback silencioso
        svg_path = Path("/usr/share/icons/hicolor/scalable/apps/asistente-local.svg")
        if not svg_path.exists():
            svg_path = TOOLS_DIR / "asistente-local.svg"
        if svg_path.exists():
            try:
                img = tk.PhotoImage(file=str(svg_path))
                self.root.iconphoto(True, img)
                self._icon_ref = img
            except tk.TclError:
                self._icon_ref = None

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self._build_ui()
        self.root.bind("<Escape>", lambda _e: self.close())
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        if initial_query:
            self.query_var.set(initial_query)
            self.run_query()
        else:
            self._render_result(self.assistant.handle(""))

        self.entry.focus_set()

    def _build_ui(self) -> None:
        # Cabecera oscura con logo estilo Gemini
        header = tk.Frame(self.root, bg=BG_DARK, padx=14, pady=10)
        header.pack(fill=tk.X)

        logo = tk.Canvas(header, width=34, height=34, bg=BG_DARK, highlightthickness=0)
        logo.pack(side=tk.LEFT, padx=(0, 10))
        draw_gemini_spark(logo, 34)

        title_box = tk.Frame(header, bg=BG_DARK)
        title_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            title_box,
            text="Asistente Local Offline",
            fg="#F8FAFC",
            bg=BG_DARK,
            font=("Sans", 13, "bold"),
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            title_box,
            text="0 MB en reposo • Busca archivos, ordena Descargas y ayuda offline",
            fg="#94A3B8",
            bg=BG_DARK,
            font=("Sans", 8),
            anchor="w",
        ).pack(fill=tk.X)

        ui_theme.make_button(
            header,
            "🧰 Utilidades",
            lambda: _run_safe_command(["centro-utilidades"]),
            variant="secondary",
            padx=10,
            pady=5,
            font_size=8,
        ).pack(side=tk.RIGHT, padx=(8, 0))

        # Barra de consulta
        search_frame = tk.Frame(self.root, bg=BG_PAGE, padx=14, pady=8)
        search_frame.pack(fill=tk.X)

        self.query_var = tk.StringVar()
        self.entry = ttk.Entry(search_frame, textvariable=self.query_var, font=("Sans", 10))
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4)
        self.entry.bind("<Return>", lambda _e: self.run_query())

        self.ask_btn = ui_theme.make_button(search_frame, "Consultar", self.run_query, variant="primary", padx=12, pady=5, font_size=9)
        self.ask_btn.pack(side=tk.LEFT, padx=(8, 0))

        # Chips rápidos de 1 clic (2 filas de 4 para evitar recortes en fuentes grandes)
        chips_frame = tk.Frame(self.root, bg=BG_PAGE, padx=14)
        chips_frame.pack(fill=tk.X, pady=(0, 6))
        quick_chips = [
            ("Ordenar Descargas", "ordenar descargas"),
            ("Archivos pesados", "archivos mas pesados"),
            ("Modo Oscuro", "modo oscuro"),
            ("Modo Claro", "modo claro"),
            ("¿Por qué está lenta?", "por que esta lenta la pc"),
            ("Limpiar caché", "limpiar temporales"),
            ("Atajos Windows", "ver atajos"),
            ("Resumir archivo", "resumir"),
        ]
        for c_idx in range(4):
            chips_frame.columnconfigure(c_idx, weight=1, uniform="chip")
        for idx, (label, q_txt) in enumerate(quick_chips):
            row_i, col_i = divmod(idx, 4)
            btn = tk.Button(
                chips_frame,
                text=label,
                command=lambda q=q_txt: self._trigger_chip(q),
                bg="#E2E8F0",
                fg=TEXT_MAIN,
                activebackground="#CBD5E1",
                relief=tk.FLAT,
                padx=6,
                pady=4,
                font=("Sans", 8),
                cursor="hand2",
            )
            btn.grid(row=row_i, column=col_i, sticky="ew", padx=2, pady=2)

        # Tarjeta principal de respuesta
        card = tk.Frame(self.root, bg=BG_CARD, bd=1, relief=tk.SOLID, padx=14, pady=10)
        card.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 6))

        self.res_title_var = tk.StringVar()
        tk.Label(
            card,
            textvariable=self.res_title_var,
            bg=BG_CARD,
            fg=TEXT_MAIN,
            font=("Sans", 11, "bold"),
            anchor="w",
        ).pack(fill=tk.X)

        self.res_summary = tk.Label(
            card,
            text="",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=("Sans", 9),
            justify=tk.LEFT,
            anchor="w",
            wraplength=560,
        )
        self.res_summary.pack(fill=tk.X, pady=(4, 6))
        card.bind(
            "<Configure>",
            lambda e: self.res_summary.configure(wraplength=max(320, e.width - 34)),
            add="+",
        )

        # Lista de ítems / vista previa
        list_wrap = tk.Frame(card, bg=BG_CARD)
        list_wrap.pack(fill=tk.BOTH, expand=True)

        self.listbox = tk.Listbox(
            list_wrap,
            font=("Sans", 9),
            activestyle="none",
            bg="#F8FAFC",
            fg=TEXT_MAIN,
            selectbackground="#DBEAFE",
            selectforeground=TEXT_MAIN,
            highlightbackground=ui_theme.BORDER_CARD,
            highlightthickness=1,
            bd=0,
            relief=tk.FLAT,
        )
        scrollbar = ttk.Scrollbar(list_wrap, orient=tk.VERTICAL, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.bind("<Double-Button-1>", self._on_item_double_click)
        self.listbox.bind("<Return>", self._on_item_double_click)

        # Barra dinámica de botones de acción
        self.actions_frame = tk.Frame(card, bg=BG_CARD)
        self.actions_frame.pack(fill=tk.X, pady=(10, 0))

        # Pie de estado
        footer = tk.Frame(self.root, bg=BG_PAGE, padx=14, pady=6)
        footer.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Listo. Escribí una pregunta o elegí una acción rápida (Esc para salir).")
        tk.Label(
            footer,
            textvariable=self.status_var,
            bg=BG_PAGE,
            fg=TEXT_MUTED,
            font=("Sans", 8),
            anchor="w",
        ).pack(side=tk.LEFT)

    def _trigger_chip(self, query: str) -> None:
        self.query_var.set(query)
        self.run_query()

    def run_query(self) -> None:
        if self._busy:
            return
        query = self.query_var.get().strip()
        self._busy = True
        self.status_var.set("Procesando localmente...")
        self.ask_btn.configure(state=tk.DISABLED)

        def worker() -> None:
            try:
                res = self.assistant.handle(query, execute_side_effects=False)
            except Exception as exc:  # pragma: no cover - defensa UI
                res = asistente_core.AssistantResult(
                    title="Error inesperado",
                    summary=str(exc),
                    intent="error",
                )
            if not self._closed:
                try:
                    self.root.after(0, lambda: self._finish_query(res))
                except (tk.TclError, RuntimeError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def close(self) -> None:
        self._closed = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _finish_query(self, res: asistente_core.AssistantResult) -> None:
        if self._closed:
            return
        self._busy = False
        self.ask_btn.configure(state=tk.NORMAL)
        self._render_result(res)
        self.status_var.set("Listo • Doble clic en un ítem para abrirlo (Esc para cerrar).")

    def _render_result(self, res: asistente_core.AssistantResult) -> None:
        self.current_result = res
        self.res_title_var.set(res.title)
        self.res_summary.configure(text=res.summary)

        self.listbox.delete(0, tk.END)
        for item in res.items:
            line = item.get("title", "")
            sub = item.get("subtitle", "")
            self.listbox.insert(tk.END, f"{line}   —   {sub}" if sub else line)

        for w in self.actions_frame.winfo_children():
            w.destroy()

        if res.actions:
            row_frame = tk.Frame(self.actions_frame, bg=BG_CARD)
            row_frame.pack(fill=tk.X)
            for idx, act in enumerate(res.actions):
                if idx > 0 and idx % 3 == 0:
                    row_frame = tk.Frame(self.actions_frame, bg=BG_CARD)
                    row_frame.pack(fill=tk.X, pady=(6, 0))
                variant = "primary" if idx == 0 else "secondary"
                btn = ui_theme.make_button(
                    row_frame,
                    act.label,
                    lambda a=act: self._execute_action(a),
                    variant=variant,
                    padx=12,
                    pady=5,
                    font_size=8,
                )
                btn.pack(side=tk.LEFT, padx=(0, 6))

    def _on_item_double_click(self, _event: Any = None) -> None:
        if not self.current_result:
            return
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx >= len(self.current_result.items):
            return
        item = self.current_result.items[idx]
        kind = item.get("action_kind", "")
        payload = item.get("action_payload", {})
        if kind:
            self._execute_action(asistente_core.ActionButton(item.get("title", ""), kind, payload))
        elif item.get("path"):
            _open_with_desktop(str(item["path"]))

    def _execute_action(self, act: asistente_core.ActionButton) -> None:
        kind = act.kind
        payload = act.payload

        if kind == "prefill_query":
            self._trigger_chip(str(payload.get("query", "")))
            return

        if kind == "copy_text":
            txt = str(payload.get("text", ""))
            _copy_clipboard(txt, self.root)
            self.status_var.set(f"Copiado al portapapeles: {txt}")
            return

        if kind in ("open_path", "open_folder"):
            p = str(payload.get("path", "~"))
            _open_with_desktop(p)
            self.status_var.set(f"Abriendo {p}...")
            return

        if kind == "run_cmd":
            ok, msg = _run_safe_command(list(payload.get("cmd", [])), payload.get("alts"))
            self.status_var.set(msg)
            if not ok:
                messagebox.showwarning("Asistente Local", msg, parent=self.root)
            return

        if kind == "apply_plan":
            plan = self.current_result.organize_plan if self.current_result else None
            if not plan or not plan.moves:
                return
            if not messagebox.askyesno(
                "Confirmar ordenamiento",
                f"¿Mover {len(plan.moves)} archivo(s) dentro de {plan.folder}?\n"
                "Después podés revertirlo con 'deshacer'.",
                parent=self.root,
            ):
                return
            moved, errs = asistente_core.apply_organize_plan(plan)
            msg = f"Se ordenaron {moved} archivo(s)." + (f" Errores: {'; '.join(errs)}" if errs else "")
            self.status_var.set(msg)
            self._render_result(
                asistente_core.AssistantResult(
                    title="Ordenamiento aplicado",
                    summary=msg,
                    intent="organize_done",
                    actions=[
                        asistente_core.ActionButton("Deshacer ordenamiento", "undo_organize", {}),
                        asistente_core.ActionButton("Abrir carpeta en Thunar", "open_folder", {"path": plan.folder}),
                    ],
                )
            )
            return

        if kind == "undo_organize":
            restored, errs = asistente_core.undo_last_organize()
            msg = f"Se restauraron {restored} archivo(s) a su ubicación anterior." + (
                f" Observaciones: {'; '.join(errs)}" if errs else ""
            )
            self.status_var.set(msg)
            self._render_result(asistente_core.AssistantResult(title="Ordenamiento revertido", summary=msg, intent="undo"))
            return

        if kind == "clean_user_cache":
            total_b, total_f, _ = asistente_core.inspect_user_cleanable()
            if total_f == 0:
                self.status_var.set("No hay miniaturas ni archivos en papelera para limpiar.")
                return
            if not messagebox.askyesno(
                "Confirmar limpieza segura",
                f"Se eliminarán miniaturas en caché y papelera ({asistente_core.format_size(total_b)}, {total_f} archivos).\n"
                "Tus documentos y descargas no se tocan. ¿Continuar?",
                parent=self.root,
            ):
                return
            freed = asistente_core.clean_user_caches_safe()
            msg = f"Espacio liberado: {asistente_core.format_size(freed)}."
            self.status_var.set(msg)
            self._render_result(asistente_core.AssistantResult(title="Limpieza completada", summary=msg, intent="clean_done"))
            return

        if kind == "set_theme":
            _ok, msg = asistente_core.apply_xfce_theme(bool(payload.get("dark", True)))
            self.status_var.set(msg)
            self.res_summary.configure(text=f"✓ {msg}")
            return

        if kind == "set_text_scale":
            _ok, msg = asistente_core.apply_xfce_text_scale(str(payload.get("mode", "normal")))
            self.status_var.set(msg)
            self.res_summary.configure(text=f"✓ {msg}")
            return

        if kind == "set_panel_autohide":
            _ok, msg = asistente_core.apply_panel_autohide(bool(payload.get("enable", False)))
            self.status_var.set(msg)
            self.res_summary.configure(text=f"✓ {msg}")
            return

        if kind == "toggle_night_light":
            _ok, msg = asistente_core.apply_night_light(bool(payload.get("enable", True)))
            self.status_var.set(msg)
            self.res_summary.configure(text=f"✓ {msg}")
            return

        if kind == "hardware_action":
            _ok, msg = asistente_core.apply_hardware_action(
                str(payload.get("action", "")),
                payload.get("value"),
            )
            self.status_var.set(msg)
            self.res_summary.configure(text=f"✓ {msg}")
            return

        if kind == "summarize_file":
            chosen = filedialog.askopenfilename(
                title="Elegir documento para resumir (TXT, MD, Word/ODT o PDF)",
                initialdir=str(Path.home()),
                filetypes=[("Documentos", "*.pdf *.docx *.odt *.epub *.txt *.md *.csv *.log"), ("Todos", "*.*")],
                parent=self.root,
            )
            if chosen:
                res = asistente_core.summarize_document_file(Path(chosen))
                self._render_result(res)
                self.status_var.set("Resumen extractivo generado sin internet.")

    def run(self) -> int:
        self.root.mainloop()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Asistente Local Offline (0 MB en reposo)")
    parser.add_argument("--query", default="", help="Consulta directa en modo texto sin abrir ventana")
    parser.add_argument("--initial", default="", help="Abre la ventana con una consulta precargada")
    args = parser.parse_args(argv)

    if args.query:
        assistant = asistente_core.LocalAssistant()
        res = assistant.handle(args.query, execute_side_effects=False)
        print(f"== {res.title} ==")
        print(res.summary)
        for item in res.items:
            sub = item.get("subtitle", "")
            print(f"  - {item.get('title', '')}" + (f" ({sub})" if sub else ""))
        return 0

    app = AssistantWindow(initial_query=args.initial)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
