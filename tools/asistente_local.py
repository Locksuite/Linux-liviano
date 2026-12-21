#!/usr/bin/env python3
"""Asistente Local Offline (0 MB en reposo, Win + A)."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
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
import asistente_kb  # noqa: E402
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


def _truncate_summary(text: str, max_lines: int = 5, max_chars: int = 380) -> str:
    """Limita la altura visual de resúmenes largos para preservar espacio del Listbox en 1024x600."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    if len(lines) > max_lines:
        lines = [*lines[:max_lines], "…"]
    joined = "\n".join(lines)
    if len(joined) > max_chars:
        joined = joined[: max_chars - 1].rstrip() + "…"
    return joined


class AssistantWindow:
    def __init__(self, initial_query: str = "") -> None:
        self.assistant = asistente_core.LocalAssistant()
        self.current_result: asistente_core.AssistantResult | None = None
        self._busy = False
        self._closed = False
        self._hist_pos: int | None = None
        self._hist_draft = ""
        self._current_suggestion = ""
        self._suppress_trace = False

        self.root = tk.Tk()
        self.root.title("Asistente Local Offline (Win + A)")
        ui_theme.fit_window(self.root, 760, 540, min_w=620, min_h=470)
        self.root.configure(bg=BG_PAGE)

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
        self.root.bind("<Control-l>", self._focus_select_entry)
        self.root.bind("<Control-L>", self._focus_select_entry)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        if initial_query:
            self._set_entry_text(initial_query)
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
            text="0 MB en reposo • Busca, ordena, calcula, consulta LockSuite y Zmanim offline",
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
        self.entry.bind("<Up>", self._on_history_up)
        self.entry.bind("<Down>", self._on_history_down)
        self.entry.bind("<Tab>", self._on_accept_suggestion)
        self.query_var.trace_add("write", self._on_query_changed)

        self.ask_btn = ui_theme.make_button(search_frame, "Consultar", self.run_query, variant="primary", padx=12, pady=5, font_size=9)
        self.ask_btn.pack(side=tk.LEFT, padx=(8, 0))

        # Chips rápidos de 1 clic (2 filas de 4 para evitar recortes en fuentes grandes)
        chips_frame = tk.Frame(self.root, bg=BG_PAGE, padx=14)
        chips_frame.pack(fill=tk.X, pady=(0, 6))
        quick_chips = [
            ("Ordenar Descargas", "ordenar descargas"),
            ("Archivos pesados", "archivos mas pesados"),
            ("Modo Oscuro", "modo oscuro"),
            ("Fecha Hebrea / Zmanim", "que fecha hebrea es hoy"),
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
        self.listbox.bind("<Button-3>", self._on_item_right_click)

        self._ctx_menu = tk.Menu(self.root, tearoff=0)

        # Barra dinámica de botones de acción (máx 6 botones = 2 filas de 3)
        self.actions_frame = tk.Frame(card, bg=BG_CARD)
        self.actions_frame.pack(fill=tk.X, pady=(8, 0))

        # Pie de estado
        footer = tk.Frame(self.root, bg=BG_PAGE, padx=14, pady=6)
        footer.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Listo • Tab autocompleta, ↑/↓ historial, Ctrl+L escribir, Esc salir.")
        tk.Label(
            footer,
            textvariable=self.status_var,
            bg=BG_PAGE,
            fg=TEXT_MUTED,
            font=("Sans", 8),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _set_entry_text(self, text: str) -> None:
        self._suppress_trace = True
        try:
            self.query_var.set(text)
            self.entry.icursor(tk.END)
        finally:
            self._suppress_trace = False

    def _focus_select_entry(self, _event: Any = None) -> str:
        self.entry.focus_set()
        self.entry.selection_range(0, tk.END)
        return "break"

    def _on_query_changed(self, *_args: Any) -> None:
        if self._suppress_trace or self._busy:
            return
        typed = asistente_core.normalize_text(self.query_var.get())
        if len(typed) < 2:
            self._current_suggestion = ""
            return
        history: list[str] = self.assistant.context.get("history") or []
        pool = [*reversed(history), *asistente_kb.SUGGESTED_COMMANDS]
        best = ""
        for cand in pool:
            cn = asistente_core.normalize_text(cand)
            if cn != typed and cn.startswith(typed):
                best = cand
                break
        if not best:
            for cand in pool:
                cn = asistente_core.normalize_text(cand)
                if cn != typed and typed in cn:
                    best = cand
                    break
        self._current_suggestion = best
        if best:
            self.status_var.set(f"Sugerencia (Tab): {best}")

    def _on_accept_suggestion(self, _event: Any = None) -> str | None:
        if self._current_suggestion:
            self._set_entry_text(self._current_suggestion)
            self.status_var.set(f"Autocompletado: {self._current_suggestion} (Enter para consultar).")
            self._current_suggestion = ""
            return "break"
        return None

    def _on_history_up(self, _event: Any = None) -> str:
        hist: list[str] = self.assistant.context.get("history") or []
        if not hist:
            return "break"
        if self._hist_pos is None:
            self._hist_draft = self.query_var.get()
            self._hist_pos = len(hist) - 1
        elif self._hist_pos > 0:
            self._hist_pos -= 1
        self._set_entry_text(hist[self._hist_pos])
        return "break"

    def _on_history_down(self, _event: Any = None) -> str:
        hist: list[str] = self.assistant.context.get("history") or []
        if self._hist_pos is None:
            return "break"
        if self._hist_pos < len(hist) - 1:
            self._hist_pos += 1
            self._set_entry_text(hist[self._hist_pos])
        else:
            self._hist_pos = None
            self._set_entry_text(self._hist_draft)
        return "break"

    def _trigger_chip(self, query: str) -> None:
        self._hist_pos = None
        self._current_suggestion = ""
        self._set_entry_text(query)
        self.run_query()

    def run_query(self) -> None:
        if self._busy:
            return
        query = self.query_var.get().strip()
        self._hist_pos = None
        self._current_suggestion = ""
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
        self.status_var.set("Listo • Doble clic abre/copia • Clic derecho más opciones (Esc cerrar).")

    def _render_result(self, res: asistente_core.AssistantResult) -> None:
        self.current_result = res
        self.res_title_var.set(res.title)
        self.res_summary.configure(text=_truncate_summary(res.summary))

        self.listbox.delete(0, tk.END)
        for item in res.items:
            line = item.get("title", "")
            sub = item.get("subtitle", "")
            self.listbox.insert(tk.END, f"{line}   —   {sub}" if sub else line)

        for w in self.actions_frame.winfo_children():
            w.destroy()

        visible_actions = list(res.actions[:6])
        if visible_actions:
            row_frame = tk.Frame(self.actions_frame, bg=BG_CARD)
            row_frame.pack(fill=tk.X)
            for idx, act in enumerate(visible_actions):
                if idx > 0 and idx % 3 == 0:
                    row_frame = tk.Frame(self.actions_frame, bg=BG_CARD)
                    row_frame.pack(fill=tk.X, pady=(6, 0))
                variant = "primary" if idx == 0 else "secondary"
                btn = ui_theme.make_button(
                    row_frame,
                    act.label,
                    lambda a=act: self._execute_action(a),
                    variant=variant,
                    padx=8,
                    pady=5,
                    font_size=8,
                )
                btn.pack(side=tk.LEFT, padx=(0, 6))

    def _selected_item(self) -> dict[str, Any] | None:
        if not self.current_result:
            return None
        sel = self.listbox.curselection()
        if not sel:
            return None
        idx = sel[0]
        if idx >= len(self.current_result.items):
            return None
        return self.current_result.items[idx]

    def _on_item_double_click(self, _event: Any = None) -> None:
        item = self._selected_item()
        if not item:
            return
        kind = item.get("action_kind", "")
        payload = item.get("action_payload", {})
        if kind:
            self._execute_action(asistente_core.ActionButton(item.get("title", ""), kind, payload))
        elif item.get("path"):
            _open_with_desktop(str(item["path"]))
        else:
            txt = str(item.get("title", ""))
            sub = str(item.get("subtitle", ""))
            copy_val = f"{txt} — {sub}" if sub else txt
            _copy_clipboard(copy_val, self.root)
            self.status_var.set("Texto copiado al portapapeles.")

    def _on_item_right_click(self, event: tk.Event) -> None:
        if not self.current_result or not self.current_result.items:
            return
        idx = self.listbox.nearest(event.y)
        if idx < 0 or idx >= len(self.current_result.items):
            return
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        item = self.current_result.items[idx]

        self._ctx_menu.delete(0, tk.END)
        kind = item.get("action_kind", "")
        path_s = str(item.get("path", ""))
        if kind or path_s:
            self._ctx_menu.add_command(label="Abrir / Ejecutar", command=self._on_item_double_click)
        copy_val = str(item.get("title", "")) + (f" — {item.get('subtitle')}" if item.get("subtitle") else "")
        self._ctx_menu.add_command(
            label="Copiar texto",
            command=lambda t=copy_val: (_copy_clipboard(t, self.root), self.status_var.set("Texto copiado.")),
        )
        if path_s:
            self._ctx_menu.add_command(
                label="Copiar ruta",
                command=lambda p=path_s: (_copy_clipboard(p, self.root), self.status_var.set(f"Ruta copiada: {p}")),
            )
            if Path(path_s).suffix.lower() in asistente_core.SUMMARIZABLE_EXTS:
                self._ctx_menu.add_command(
                    label="Resumir archivo",
                    command=lambda p=path_s: self._execute_action(
                        asistente_core.ActionButton("Resumir", "summarize_path", {"path": p})
                    ),
                )
        try:
            self._ctx_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._ctx_menu.grab_release()

    def _summarize_path_async(self, path_obj: Path) -> None:
        if self._busy:
            return
        self._busy = True
        self.status_var.set(f"Resumiendo {path_obj.name}...")
        self.ask_btn.configure(state=tk.DISABLED)

        def worker() -> None:
            res = asistente_core.summarize_document_file(path_obj)
            if not self._closed:
                try:
                    self.root.after(0, lambda: self._finish_query(res))
                except (tk.TclError, RuntimeError):
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _execute_action(self, act: asistente_core.ActionButton) -> None:
        kind = act.kind
        payload = act.payload

        if kind == "prefill_query":
            self._trigger_chip(str(payload.get("query", "")))
            return

        if kind == "copy_text":
            txt = str(payload.get("text", ""))
            _copy_clipboard(txt, self.root)
            self.status_var.set(f"Copiado al portapapeles: {txt[:80]}")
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

        if kind == "delete_note":
            idx = int(payload.get("index", 0))
            if idx < 1:
                return
            if not messagebox.askyesno(
                "Confirmar borrado de nota",
                f"¿Eliminar la nota rápida #{idx}?",
                parent=self.root,
            ):
                return
            _ok, msg = asistente_core.delete_quick_note(idx)
            self.status_var.set(msg)
            self._trigger_chip("ver mis notas")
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

        if kind == "set_keyboard_layout":
            _ok, msg = asistente_core.apply_keyboard_layout(str(payload.get("layout", "latam")))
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

        if kind == "session_action":
            action = str(payload.get("action", ""))
            labels = {
                "lock": ("Bloquear pantalla", ["light-locker-command", "-l"]),
                "suspend": ("Suspender la PC", ["xfce4-session-logout", "--suspend"]),
                "logout_dialog": ("Abrir menú Apagar / Reiniciar", ["xfce4-session-logout"]),
                "xkill": ("Cerrar una ventana trabada (clic en la ventana)", ["xkill"]),
            }
            if action not in labels:
                return
            desc, cmd = labels[action]
            if not messagebox.askyesno("Confirmar acción", f"¿{desc} ahora?", parent=self.root):
                return
            ok, msg = _run_safe_command(cmd)
            self.status_var.set(msg if ok else f"No disponible: {cmd[0]}")
            if not ok:
                messagebox.showwarning("Asistente Local", msg, parent=self.root)
            return

        if kind == "start_timer":
            try:
                secs = int(payload.get("seconds", 0))
            except (TypeError, ValueError):
                return
            if secs < 5 or secs > 86400:
                self.status_var.set("Duración fuera de rango (5 seg a 24 h).")
                return
            label = str(payload.get("label", "Tiempo cumplido"))[:80]
            if not shutil.which("sh"):
                self.status_var.set("Shell 'sh' no disponible.")
                return
            subprocess.Popen(
                [
                    "sh",
                    "-c",
                    'sleep "$1" && if command -v notify-send >/dev/null 2>&1; then notify-send -u critical "Temporizador" "$2"; fi',
                    "_",
                    str(secs),
                    label,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            self.status_var.set(f"Temporizador iniciado ({secs} s): {label}")
            self.res_summary.configure(text=f"✓ Temporizador en marcha ({secs} s). Podés cerrar esta ventana.")
            return

        if kind == "summarize_path":
            p_str = str(payload.get("path", ""))
            if p_str:
                self._summarize_path_async(Path(p_str))
            return

        if kind == "summarize_file":
            chosen = filedialog.askopenfilename(
                title="Elegir documento para resumir (TXT, MD, Word/Excel/PPT/ODT o PDF)",
                initialdir=str(Path.home()),
                filetypes=[("Documentos", "*.pdf *.docx *.odt *.epub *.xlsx *.pptx *.txt *.md *.csv *.log"), ("Todos", "*.*")],
                parent=self.root,
            )
            if chosen:
                self._summarize_path_async(Path(chosen))
            return

        if kind == "open_file_for_tool":
            tool = str(payload.get("tool", ""))
            tab = str(payload.get("tab", ""))
            chosen = filedialog.askopenfilename(
                title="Elegir archivo",
                initialdir=str(Path.home()),
                filetypes=[("PDF y Documentos", "*.pdf *.docx *.odt *.epub *.jpg *.jpeg *.png"), ("Todos", "*.*")],
                parent=self.root,
            )
            if not chosen:
                return
            cmd = [tool]
            if tab:
                cmd.extend(["--tab", tab])
            cmd.append(chosen)
            ok, msg = _run_safe_command(cmd)
            self.status_var.set(msg)
            if not ok:
                messagebox.showwarning("Asistente Local", msg, parent=self.root)

    def run(self) -> int:
        self.root.mainloop()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Asistente Local Offline (0 MB en reposo)")
    parser.add_argument("--query", default="", help="Consulta directa en modo texto sin abrir ventana")
    parser.add_argument("--json", action="store_true", help="Devuelve la respuesta de --query en JSON")
    parser.add_argument("--initial", default="", help="Abre la ventana con una consulta precargada")
    args = parser.parse_args(argv)

    if args.query:
        assistant = asistente_core.LocalAssistant()
        res = assistant.handle(args.query, execute_side_effects=False)
        if args.json:
            payload = {
                "title": res.title,
                "summary": res.summary,
                "intent": res.intent,
                "items": res.items,
                "actions": [asdict(a) for a in res.actions],
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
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
