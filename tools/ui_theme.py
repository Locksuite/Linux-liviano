#!/usr/bin/env python3
"""Tema visual y componentes compartidos estilo Windows 11 / LockSuite (0 MB en reposo)."""

from __future__ import annotations

import shutil
import subprocess
import tkinter as tk
from tkinter import ttk
from typing import Callable

# Paleta consistente con LockSuite (panel-whitelist/whitelist_manager.py) y Asistente Local
BG_APP = "#F8FAFC"
BG_PAGE = "#F1F5F9"
BG_DARK = "#0F172A"
BG_SIDEBAR_CARD = "#1E293B"
BG_CARD = "#FFFFFF"
BORDER_CARD = "#E2E8F0"

BG_PRIMARY = "#2563EB"
BG_PRIMARY_ACTIVE = "#1D4ED8"
BG_SUCCESS = "#10B981"
BG_SUCCESS_ACTIVE = "#059669"
BG_MUTED_BTN = "#E2E8F0"
BG_MUTED_BTN_ACTIVE = "#CBD5E1"
BG_DANGER = "#DC2626"
BG_DANGER_SOFT = "#FEE2E2"
BG_WARN_SOFT = "#FEF3C7"
BG_OK_SOFT = "#DCFCE7"
BG_INFO_SOFT = "#DBEAFE"

FG_WHITE = "#FFFFFF"
FG_TITLE = "#0F172A"
FG_TEXT = "#334155"
FG_MUTED = "#64748B"
FG_SUBTLE = "#94A3B8"
FG_OK = "#166534"
FG_WARN = "#92400E"
FG_ERR = "#991B1B"
FG_INFO = "#1D4ED8"

FONT_UI = "Sans"
FONT_MONO = "Monospace"


def apply_base_style(root: tk.Misc) -> ttk.Style:
    """Configura el estilo ttk 'clam' con colores planos limpios."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background=BG_APP)
    style.configure("Card.TFrame", background=BG_CARD)
    style.configure("TLabel", background=BG_APP, foreground=FG_TEXT, font=(FONT_UI, 9))
    style.configure("TNotebook", background=BG_APP, borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        padding=(14, 7),
        font=(FONT_UI, 9, "bold"),
        background=BG_MUTED_BTN,
        foreground=FG_TEXT,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", BG_CARD)],
        foreground=[("selected", FG_TITLE)],
    )
    style.configure(
        "Treeview",
        background=BG_CARD,
        fieldbackground=BG_CARD,
        foreground=FG_TITLE,
        rowheight=26,
        font=(FONT_UI, 9),
    )
    style.configure(
        "Treeview.Heading",
        background=BG_PAGE,
        foreground=FG_TITLE,
        font=(FONT_UI, 9, "bold"),
        relief="flat",
    )
    return style


def make_header(
    parent: tk.Misc,
    title: str,
    subtitle: str = "",
    icon: str = "",
    right_widget_factory: Callable[[tk.Frame], None] | None = None,
) -> tk.Frame:
    """Crea una cabecera oscura limpia estilo LockSuite / Windows."""
    header = tk.Frame(parent, bg=BG_DARK, padx=18, pady=13)
    header.pack(fill=tk.X)

    if icon:
        tk.Label(
            header,
            text=icon,
            bg=BG_DARK,
            fg=FG_WHITE,
            font=(FONT_UI, 18),
        ).pack(side=tk.LEFT, padx=(0, 12))

    text_box = tk.Frame(header, bg=BG_DARK)
    text_box.pack(side=tk.LEFT, fill=tk.X, expand=True)

    tk.Label(
        text_box,
        text=title,
        bg=BG_DARK,
        fg="#F8FAFC",
        font=(FONT_UI, 13, "bold"),
        anchor="w",
    ).pack(fill=tk.X)

    if subtitle:
        tk.Label(
            text_box,
            text=subtitle,
            bg=BG_DARK,
            fg=FG_SUBTLE,
            font=(FONT_UI, 9),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 0))

    if right_widget_factory is not None:
        right_box = tk.Frame(header, bg=BG_DARK)
        right_box.pack(side=tk.RIGHT, padx=(10, 0))
        right_widget_factory(right_box)

    return header


def make_card(
    parent: tk.Misc,
    bg: str = BG_CARD,
    border: str = BORDER_CARD,
    padx: int = 14,
    pady: int = 12,
) -> tuple[tk.Frame, tk.Frame]:
    """Crea una tarjeta blanca con borde suave de 1 px."""
    outer = tk.Frame(
        parent,
        bg=bg,
        highlightbackground=border,
        highlightcolor=border,
        highlightthickness=1,
        bd=0,
    )
    inner = tk.Frame(outer, bg=bg, padx=padx, pady=pady)
    inner.pack(fill=tk.BOTH, expand=True)
    return outer, inner


def make_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], object],
    variant: str = "secondary",
    padx: int = 12,
    pady: int = 6,
    font_size: int = 9,
) -> tk.Button:
    """Crea un botón plano moderno con variantes primary/success/danger/secondary."""
    palette = {
        "primary": (BG_PRIMARY, FG_WHITE, BG_PRIMARY_ACTIVE, FG_WHITE),
        "success": (BG_SUCCESS, FG_WHITE, BG_SUCCESS_ACTIVE, FG_WHITE),
        "danger": (BG_DANGER, FG_WHITE, "#B91C1C", FG_WHITE),
        "secondary": (BG_MUTED_BTN, FG_TITLE, BG_MUTED_BTN_ACTIVE, FG_TITLE),
        "ghost": (BG_CARD, FG_INFO, BG_INFO_SOFT, FG_INFO),
    }
    bg, fg, active_bg, active_fg = palette.get(variant, palette["secondary"])
    bold = variant in ("primary", "success", "danger")
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=active_bg,
        activeforeground=active_fg,
        relief=tk.FLAT,
        bd=0,
        padx=padx,
        pady=pady,
        font=(FONT_UI, font_size, "bold" if bold else "normal"),
        cursor="hand2",
    )


def fit_window(
    root: tk.Tk | tk.Toplevel,
    desired_w: int,
    desired_h: int,
    min_w: int | None = None,
    min_h: int | None = None,
    center: bool = True,
) -> tuple[int, int]:
    """Ajusta tamaño y posición de la ventana al monitor real (incluidas notebooks 1024x600)."""
    try:
        sw = max(640, int(root.winfo_screenwidth()))
        sh = max(480, int(root.winfo_screenheight()))
    except tk.TclError:
        sw, sh = 1024, 600

    # Reservar margen para barra inferior (38 px) y decoración de ventana (~30 px)
    max_w = max(420, sw - 24)
    max_h = max(360, sh - 76)
    w = min(desired_w, max_w)
    h = min(desired_h, max_h)

    if center:
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - 38 - h) // 2)
        root.geometry(f"{w}x{h}+{x}+{y}")
    else:
        root.geometry(f"{w}x{h}")

    if min_w is not None and min_h is not None:
        root.minsize(min(min_w, w), min(min_h, h))
    return w, h


class ScrollableFrame(tk.Frame):
    """Contenedor con scroll fluido compatible con X11 (Button-4/5) y Windows."""

    def __init__(self, parent: tk.Misc, bg: str = BG_APP) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)

        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self._top = self.winfo_toplevel()
        self._wheel_ids = [
            ("<MouseWheel>", self._top.bind("<MouseWheel>", self._on_mousewheel, add="+")),
            ("<Button-4>", self._top.bind("<Button-4>", self._on_mousewheel, add="+")),
            ("<Button-5>", self._top.bind("<Button-5>", self._on_mousewheel, add="+")),
        ]
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        for seq, funcid in self._wheel_ids:
            if funcid:
                try:
                    self._top.unbind(seq, funcid)
                except tk.TclError:
                    pass
        self._wheel_ids.clear()

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window_id, width=event.width)

    def _on_mousewheel(self, event: tk.Event) -> None:
        if not self.winfo_exists() or not self.winfo_ismapped():
            return
        widget = self.winfo_containing(event.x_root, event.y_root)
        if widget is None or not (widget == self or str(widget).startswith(str(self) + ".")):
            return
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(3, "units")
        elif getattr(event, "delta", 0):
            step = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(step * 3, "units")


def attach_scrollbars(
    parent: tk.Misc,
    widget: tk.Widget,
    horizontal: bool = False,
) -> tk.Frame:
    """Envuelve un Treeview, Text o Listbox con barras de desplazamiento ttk."""
    frame = tk.Frame(parent, bg=parent.cget("bg") if isinstance(parent, tk.Frame) else BG_CARD)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)

    vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=widget.yview)  # type: ignore[attr-defined]
    widget.configure(yscrollcommand=vsb.set)  # type: ignore[call-overload]
    widget.grid(in_=frame, row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")

    if horizontal:
        hsb = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=widget.xview)  # type: ignore[attr-defined]
        widget.configure(xscrollcommand=hsb.set)  # type: ignore[call-overload]
        hsb.grid(row=1, column=0, sticky="ew")

    return frame


def copy_clipboard(text: str, root: tk.Misc | None = None) -> None:
    """Copia texto al portapapeles de Tk y xclip (para persistir tras cerrar la ventana)."""
    if root is not None:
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


def open_with_desktop(path_or_url: str) -> bool:
    """Abre un archivo, carpeta o URL con la aplicación predeterminada del sistema."""
    target = str(path_or_url)
    for exe in ("xdg-open", "thunar"):
        found = shutil.which(exe)
        if found:
            subprocess.Popen([found, target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return True
    return False
