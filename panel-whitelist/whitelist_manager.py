#!/usr/bin/env python3
"""Gestor gráfico de Lista Blanca estilo LockSuite Windows (Tkinter + pkexec, 0 MB en reposo)."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from whitelist_core import (  # noqa: E402
    DEFAULT_AUDIT_LOG_PATH,
    DEFAULT_ACCESS_LOG_PATH,
    DEFAULT_CONFIG_PATH,
    DEFAULT_DOMAINS_PATH,
    DEFAULT_SQUID_BIN,
    DEFAULT_SQUID_CONF_PATH,
    DEFAULT_WHITELIST_DIR,
    WhitelistConfig,
    WhitelistError,
    add_domain_to_pack,
    apply_config_atomically,
    compile_squid_files,
    custom_pack_names,
    get_squid_service_status,
    is_root,
    load_config,
    normalize_user_input,
    open_url_as_desktop_user,
    parse_squid_denied_log,
    preset_sync,
    remove_domain_from_config,
    reset_factory_presets,
    test_domain_against_config,
    toggle_pack,
)
from whitelist_presets import (  # noqa: E402
    CATALOG_BY_ID,
    CUSTOM_PACK_NAME,
    ID_KOSHER_BLOCK,
    SERVICE_PRESETS,
    covers_kosher_blocked_sites,
    explain_blocked,
)

# Paleta fiel a LockSuite Windows (MainWindow.xaml)
BG_APP = "#F8FAFC"
BG_SIDEBAR = "#0F172A"
BG_SIDEBAR_CARD = "#1E293B"
BG_SIDEBAR_BTN = "#334155"
BG_NAV_ACTIVE = "#2563EB"
BG_NAV_HOVER = "#1E293B"
FG_NAV_IDLE = "#94A3B8"
FG_WHITE = "#FFFFFF"

BG_CARD = "#FFFFFF"
BORDER_CARD = "#E2E8F0"
BG_CARD_ENABLED = "#F0FDF4"
BORDER_CARD_ENABLED = "#86EFAC"
BG_CARD_BLOCK = "#FEF2F2"
BORDER_CARD_BLOCK = "#FECACA"

BG_BADGE_IDLE = "#F1F5F9"
FG_BADGE_IDLE = "#64748B"
BG_BADGE_OK = "#DCFCE7"
FG_BADGE_OK = "#166534"

BG_GREEN = "#10B981"
BG_HERO_OK = "#059669"
BG_HERO_ERR = "#DC2626"
BG_BLUE = "#2563EB"
BG_SLATE = "#475569"
BG_BTN_MUTED = "#E2E8F0"
FG_BTN_MUTED = "#334155"
FG_OPEN_LINK = "#1D4ED8"
BORDER_OPEN_LINK = "#BFDBFE"

BG_WARN = "#FEF3C7"
BORDER_WARN = "#F59E0B"
FG_WARN = "#92400E"
BG_ERR = "#FEE2E2"
BORDER_ERR = "#EF4444"
FG_ERR = "#991B1B"

FG_TITLE = "#0F172A"
FG_TEXT = "#334155"
FG_SLATE = "#475569"
FG_MUTED = "#64748B"
FG_SUBTLE = "#94A3B8"

FONT_FAMILY = "Sans"
MONO_FAMILY = "Monospace"


def _make_card(parent: tk.Widget, bg: str = BG_CARD, border: str = BORDER_CARD, padx: int = 14, pady: int = 14) -> tuple[tk.Frame, tk.Frame]:
    outer = tk.Frame(parent, bg=bg, highlightbackground=border, highlightcolor=border, highlightthickness=1, bd=0)
    inner = tk.Frame(outer, bg=bg, padx=padx, pady=pady)
    inner.pack(fill=tk.BOTH, expand=True)
    return outer, inner


class _ScrollableView(tk.Frame):
    """Contenedor desplazable liviano compatible con rueda en X11 y Windows."""

    def __init__(self, parent: tk.Widget, bg: str = BG_APP) -> None:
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
        top = self.winfo_toplevel()
        top.bind("<MouseWheel>", self._on_mousewheel, add="+")
        top.bind("<Button-4>", self._on_mousewheel, add="+")
        top.bind("<Button-5>", self._on_mousewheel, add="+")

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window_id, width=event.width)

    def _on_mousewheel(self, event: tk.Event) -> None:
        if not self.winfo_ismapped():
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


class _AddDomainDialog(tk.Toplevel):
    """Diálogo modal estilo AddDomainDialog.xaml de LockSuite Windows."""

    def __init__(self, parent: tk.Misc, pack_names: list[str], initial_domain: str = "") -> None:
        super().__init__(parent)
        self.title("Agregar Dominio a Lista Blanca — LockSuite")
        self.geometry("470x320")
        self.resizable(False, False)
        self.configure(bg="#F3F3F3")
        self.transient(parent)
        self.grab_set()

        self.result: tuple[str, str] | None = None

        body = tk.Frame(self, bg="#F3F3F3", padx=20, pady=18)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            body,
            text="Agregar Dominio a la Lista Blanca",
            bg="#F3F3F3",
            fg="#111827",
            font=(FONT_FAMILY, 13, "bold"),
            anchor="w",
        ).pack(fill=tk.X)

        tk.Label(
            body,
            text="Escribí un dominio, URL o patrón (ej. ejemplo.com, *.ejemplo.com, =www.ejemplo.com)",
            bg="#F3F3F3",
            fg="#6B7280",
            font=(FONT_FAMILY, 9),
            wraplength=425,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 12))

        tk.Label(body, text="Dominio o URL:", bg="#F3F3F3", fg="#111827", font=(FONT_FAMILY, 9, "bold"), anchor="w").pack(
            fill=tk.X, pady=(0, 4)
        )
        self.domain_var = tk.StringVar(value=initial_domain)
        self.entry = ttk.Entry(body, textvariable=self.domain_var, font=(FONT_FAMILY, 10))
        self.entry.pack(fill=tk.X, ipady=3, pady=(0, 8))
        self.entry.bind("<Return>", lambda _e: self._on_ok())

        self.exact_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            body,
            text="Solo host exacto (=dominio.com, sin subdominios)",
            variable=self.exact_var,
        ).pack(anchor="w", pady=(0, 10))

        tk.Label(
            body, text="Paquete de destino:", bg="#F3F3F3", fg="#111827", font=(FONT_FAMILY, 9, "bold"), anchor="w"
        ).pack(fill=tk.X, pady=(0, 4))
        self.pack_var = tk.StringVar(value=pack_names[0] if pack_names else CUSTOM_PACK_NAME)
        self.pack_combo = ttk.Combobox(body, textvariable=self.pack_var, values=pack_names, font=(FONT_FAMILY, 10))
        self.pack_combo.pack(fill=tk.X, ipady=2)

        btns = tk.Frame(body, bg="#F3F3F3")
        btns.pack(fill=tk.X, pady=(18, 0))
        tk.Button(
            btns,
            text="Agregar",
            bg=BG_GREEN,
            fg=FG_WHITE,
            activebackground="#059669",
            activeforeground=FG_WHITE,
            font=(FONT_FAMILY, 9, "bold"),
            bd=0,
            padx=18,
            pady=6,
            cursor="hand2",
            command=self._on_ok,
        ).pack(side=tk.RIGHT)
        tk.Button(
            btns,
            text="Cancelar",
            bg="#E5E7EB",
            fg="#1F2937",
            font=(FONT_FAMILY, 9),
            bd=0,
            padx=16,
            pady=6,
            cursor="hand2",
            command=self.destroy,
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.entry.focus_set()

    def _on_ok(self) -> None:
        raw = self.domain_var.get()
        try:
            pattern = normalize_user_input(raw, exact=self.exact_var.get())
        except ValueError as exc:
            messagebox.showwarning("Dominio inválido", str(exc), parent=self)
            return

        if covers_kosher_blocked_sites(pattern):
            proceed = messagebox.askyesno(
                "Dominio muy amplio",
                f"«{pattern}» abarca el buscador de Google y/o Gemini.\n\n"
                "Esas partes seguirán bloqueadas por el «Bloqueo fijo» mientras esté activo, "
                "pero habilitaría muchos otros servicios de Google (Play, Noticias, Mapas, etc.).\n\n"
                "Para Gmail, Chat, Drive o Fotos conviene usar sus botones de un clic. ¿Agregar igual?",
                parent=self,
                icon=messagebox.WARNING,
            )
            if not proceed:
                return

        pack_name = self.pack_var.get().strip() or CUSTOM_PACK_NAME
        self.result = (pattern, pack_name)
        self.destroy()


class WhitelistManagerApp:
    """Interfaz gráfica principal estilo LockSuite Windows."""

    def __init__(
        self,
        root: tk.Tk,
        config_path: Path = DEFAULT_CONFIG_PATH,
        whitelist_dir: Path | None = None,
        squid_conf_path: Path = DEFAULT_SQUID_CONF_PATH,
        access_log_path: Path = DEFAULT_ACCESS_LOG_PATH,
        audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH,
        squid_bin: str = DEFAULT_SQUID_BIN,
        demo_mode: bool = False,
        legacy_domains_path: Path | None = DEFAULT_DOMAINS_PATH,
    ) -> None:
        self.root = root
        self.config_path = Path(config_path)
        self.whitelist_dir = Path(whitelist_dir) if whitelist_dir is not None else self.config_path.parent
        self.squid_conf_path = Path(squid_conf_path)
        self.access_log_path = Path(access_log_path)
        self.audit_log_path = Path(audit_log_path)
        self.squid_bin = squid_bin
        self.demo_mode = demo_mode
        self.legacy_domains_path = Path(legacy_domains_path) if legacy_domains_path is not None else None

        self.config: WhitelistConfig = WhitelistConfig()
        self.current_view = "Estado"
        self.expanded_packs: set[str] = set()
        self.cleared_before_ts: float = 0.0
        self._denied_raw_entries = []
        self.denied_entries_cache = []
        self._pack_search_after: str | None = None
        self._denied_filter_after: str | None = None

        self.nav_buttons: dict[str, tk.Button] = {}
        self.views: dict[str, tk.Widget] = {}

        self.root.title("LockSuite Linux — Filtro por Lista Blanca")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        max_w = max(640, sw - 24)
        max_h = max(460, sh - 76)
        w = min(960, max_w)
        h = min(560, max_h)
        min_w = min(800, max_w)
        min_h = min(500, max_h)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - 38 - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min_w, min_h)
        self.root.configure(bg=BG_APP)

        self._setup_ttk_style()
        self._build_shell()
        self.refresh_all(initial=True)

    def _setup_ttk_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

    def _build_shell(self) -> None:
        container = tk.Frame(self.root, bg=BG_APP)
        container.pack(fill=tk.BOTH, expand=True)

        # Barra lateral izquierda (205px, fondo #0F172A)
        sidebar = tk.Frame(container, bg=BG_SIDEBAR, width=205)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        brand = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=16, pady=18)
        brand.pack(fill=tk.X)
        title_row = tk.Frame(brand, bg=BG_SIDEBAR)
        title_row.pack(fill=tk.X)
        tk.Label(title_row, text="🛡️", bg=BG_SIDEBAR, fg=FG_WHITE, font=(FONT_FAMILY, 16)).pack(side=tk.LEFT, padx=(0, 6))
        tk.Label(title_row, text="LockSuite", bg=BG_SIDEBAR, fg=FG_WHITE, font=(FONT_FAMILY, 15, "bold")).pack(side=tk.LEFT)
        tk.Label(brand, text="Filtro Local Kosher · Linux", bg=BG_SIDEBAR, fg=FG_NAV_IDLE, font=(FONT_FAMILY, 8), anchor="w").pack(
            fill=tk.X, padx=(28, 0), pady=(2, 0)
        )

        nav_frame = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=8)
        nav_frame.pack(fill=tk.X, expand=False)

        nav_items = [
            ("Estado", "🛡️  Estado"),
            ("ListaBlanca", "📋  Lista Blanca"),
            ("Recientes", "🔍  Bloqueados"),
            ("Configuracion", "⚙️  Configuración"),
            ("Ayuda", "❓  Ayuda / FAQ"),
        ]
        for key, label in nav_items:
            btn = tk.Button(
                nav_frame,
                text=label,
                anchor="w",
                padx=12,
                pady=8,
                bd=0,
                relief=tk.FLAT,
                font=(FONT_FAMILY, 9, "bold" if key == "Estado" else "normal"),
                bg=BG_NAV_ACTIVE if key == "Estado" else BG_SIDEBAR,
                fg=FG_WHITE if key == "Estado" else FG_NAV_IDLE,
                activebackground=BG_NAV_HOVER,
                activeforeground=FG_WHITE,
                cursor="hand2",
                command=lambda k=key: self.switch_view(k),
            )
            btn.pack(fill=tk.X, pady=2)
            btn.bind("<Enter>", lambda _e, k=key: self._on_nav_hover(k, True))
            btn.bind("<Leave>", lambda _e, k=key: self._on_nav_hover(k, False))
            self.nav_buttons[key] = btn

        # Footer / Control Administrativo
        footer = tk.Frame(sidebar, bg=BG_SIDEBAR_CARD, padx=12, pady=12)
        footer.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=16)

        tk.Label(footer, text="Control Administrativo", bg=BG_SIDEBAR_CARD, fg=FG_NAV_IDLE, font=(FONT_FAMILY, 8), anchor="w").pack(
            fill=tk.X
        )
        auth_ok = (not self.demo_mode) and is_root()
        auth_text = "✓ Sesión Root (pkexec)" if auth_ok else "🔒 Modo Demo (solo lectura)"
        auth_fg = "#4ADE80" if auth_ok else "#FBBF24"
        tk.Label(footer, text=auth_text, bg=BG_SIDEBAR_CARD, fg=auth_fg, font=(FONT_FAMILY, 9, "bold"), anchor="w").pack(
            fill=tk.X, pady=(2, 8)
        )
        tk.Button(
            footer,
            text="Recargar Squid" if auth_ok else "Ver registro",
            bg=BG_SIDEBAR_BTN,
            fg=FG_WHITE,
            activebackground="#475569",
            activeforeground=FG_WHITE,
            bd=0,
            pady=5,
            font=(FONT_FAMILY, 9),
            cursor="hand2",
            command=self.reload_squid_now if auth_ok else self.show_audit_log,
        ).pack(fill=tk.X)

        # Área derecha (barra superior + contenedor de vistas)
        right = tk.Frame(container, bg=BG_APP)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        topbar = tk.Frame(right, bg=BG_CARD, highlightbackground=BORDER_CARD, highlightthickness=1, bd=0)
        topbar.pack(fill=tk.X)
        topbar_inner = tk.Frame(topbar, bg=BG_CARD, padx=22, pady=11)
        topbar_inner.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="Listo.")
        tk.Label(
            topbar_inner,
            textvariable=self.status_var,
            bg=BG_CARD,
            fg=FG_TEXT,
            font=(FONT_FAMILY, 10),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Button(
            topbar_inner,
            text="🔄 Actualizar",
            bg="#F1F5F9",
            fg=FG_TEXT,
            activebackground="#E2E8F0",
            highlightbackground="#CBD5E1",
            highlightthickness=1,
            bd=0,
            padx=12,
            pady=4,
            font=(FONT_FAMILY, 9),
            cursor="hand2",
            command=self.refresh_all,
        ).pack(side=tk.RIGHT)

        self.view_host = tk.Frame(right, bg=BG_APP, padx=16, pady=14)
        self.view_host.pack(fill=tk.BOTH, expand=True)

        self._build_estado_view()
        self._build_lista_blanca_view()
        self._build_recientes_view()
        self._build_config_view()
        self._build_ayuda_view()

        self.switch_view("Estado")

    def _on_nav_hover(self, key: str, entering: bool) -> None:
        if key == self.current_view:
            return
        btn = self.nav_buttons[key]
        if entering:
            btn.configure(bg=BG_NAV_HOVER, fg=FG_WHITE)
        else:
            btn.configure(bg=BG_SIDEBAR, fg=FG_NAV_IDLE)

    def switch_view(self, key: str) -> None:
        self.current_view = key
        for name, widget in self.views.items():
            if name == key:
                widget.pack(fill=tk.BOTH, expand=True)
            else:
                widget.pack_forget()

        for name, btn in self.nav_buttons.items():
            if name == key:
                btn.configure(bg=BG_NAV_ACTIVE, fg=FG_WHITE, font=(FONT_FAMILY, 9, "bold"))
            else:
                btn.configure(bg=BG_SIDEBAR, fg=FG_NAV_IDLE, font=(FONT_FAMILY, 9, "normal"))

        if key == "ListaBlanca" and hasattr(self, "_lb_scroll"):
            self.root.update_idletasks()
            cw = self._lb_scroll.canvas.winfo_width()
            if cw > 1:
                desired_cols = 3 if cw >= 690 else 2
                if desired_cols != getattr(self, "_svc_cols", 3):
                    self._render_service_cards()

    # ------------------------------------------------------------------
    # 1. VISTA ESTADO
    # ------------------------------------------------------------------
    def _build_estado_view(self) -> None:
        sv = _ScrollableView(self.view_host)
        self.views["Estado"] = sv
        self.estado_body = sv.inner

    def _render_estado_view(self) -> None:
        for child in self.estado_body.winfo_children():
            child.destroy()

        squid_state = "demo" if self.demo_mode else get_squid_service_status()
        active_services = sum(
            1
            for p in self.config.packs
            if p.id and p.id in CATALOG_BY_ID and CATALOG_BY_ID[p.id].is_service and p.enabled
        )
        total_services = len(SERVICE_PRESETS)
        active_rules = len(self.config.active_patterns())
        block_rules = len(self.config.active_block_patterns())
        kosher_pack = next((p for p in self.config.packs if p.id == ID_KOSHER_BLOCK), None)
        kosher_on = bool(kosher_pack and kosher_pack.enabled)
        recent_count = len(self.denied_entries_cache)

        if self.demo_mode:
            b, inner = _make_card(self.estado_body, bg=BG_WARN, border=BORDER_WARN, padx=12, pady=9)
            b.pack(fill=tk.X, pady=(0, 10))
            tk.Label(
                inner,
                text="⚠  Modo Demo / solo lectura: estás probando la interfaz sin permisos root. "
                "Los clics actualizan la vista en memoria sin modificar /etc/whitelist ni recargar Squid.",
                bg=BG_WARN,
                fg=FG_WARN,
                font=(FONT_FAMILY, 9),
                wraplength=490,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X)
        elif squid_state not in ("active", "unknown"):
            b, inner = _make_card(self.estado_body, bg=BG_ERR, border=BORDER_ERR, padx=12, pady=9)
            b.pack(fill=tk.X, pady=(0, 10))
            tk.Label(
                inner,
                text="⛔  El servicio Squid no está activo. La navegación web bloqueada por proxy no responderá hasta iniciarlo.",
                bg=BG_ERR,
                fg=FG_ERR,
                font=(FONT_FAMILY, 9),
                wraplength=490,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X)

        hero_ok = self.demo_mode or squid_state in ("active", "unknown")
        hero_bg = BG_HERO_OK if hero_ok else BG_HERO_ERR
        hero = tk.Frame(self.estado_body, bg=hero_bg, padx=16, pady=14)
        hero.pack(fill=tk.X, pady=(0, 12))
        hero_left = tk.Frame(hero, bg=hero_bg)
        hero_left.pack(side=tk.LEFT, fill=tk.X, expand=True)

        hero_title = (
            "Protección por Lista Blanca Activa"
            if squid_state == "active"
            else ("Vista previa de Lista Blanca (Modo Demo)" if self.demo_mode else "Servicio Squid Detenido")
        )
        hero_sub = (
            "Todo el tráfico web pasa por Squid (127.0.0.1:3128) y nftables bloquea cualquier evasión directa."
            if hero_ok
            else "Revisá el estado del servicio Squid en Configuración o ejecutá systemctl restart squid."
        )
        tk.Label(hero_left, text=hero_title, bg=hero_bg, fg=FG_WHITE, font=(FONT_FAMILY, 13, "bold"), anchor="w").pack(
            fill=tk.X
        )
        tk.Label(
            hero_left,
            text=hero_sub,
            bg=hero_bg,
            fg="#F1F5F9",
            font=(FONT_FAMILY, 9),
            wraplength=430,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 0))
        tk.Label(hero, text="🔒", bg=hero_bg, fg=FG_WHITE, font=(FONT_FAMILY, 24)).pack(side=tk.RIGHT, padx=(10, 0))

        # 3 Tarjetas de estadísticas
        stats_row = tk.Frame(self.estado_body, bg=BG_APP)
        stats_row.pack(fill=tk.X, pady=(0, 12))
        for col in range(3):
            stats_row.columnconfigure(col, weight=1, uniform="stats")

        stats = [
            ("Servicios Activos", f"{active_services} / {total_services}", FG_TITLE, "Habilitados con 1 clic"),
            ("Reglas Permitidas", str(active_rules), BG_BLUE, "Patrones activos en Squid"),
            ("Bloqueo / Recientes", f"{block_rules} / {recent_count}", BG_GREEN, "Bloqueo fijo / intentos"),
        ]
        for idx, (lbl, val, color, hint) in enumerate(stats):
            card, inner = _make_card(stats_row, padx=12, pady=10)
            padx_tuple = (0, 6) if idx == 0 else ((6, 0) if idx == 2 else (3, 3))
            card.grid(row=0, column=idx, sticky="nsew", padx=padx_tuple)
            tk.Label(inner, text=lbl, bg=BG_CARD, fg=FG_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)
            tk.Label(inner, text=val, bg=BG_CARD, fg=color, font=(FONT_FAMILY, 16, "bold"), anchor="w").pack(
                fill=tk.X, pady=(3, 2)
            )
            tk.Label(inner, text=hint, bg=BG_CARD, fg=FG_SUBTLE, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)

        # Detalles del sistema
        details_card, details_inner = _make_card(self.estado_body, padx=14, pady=12)
        details_card.pack(fill=tk.X)
        tk.Label(
            details_inner,
            text="Detalles del Sistema de Filtrado",
            bg=BG_CARD,
            fg=FG_TITLE,
            font=(FONT_FAMILY, 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 8))

        rows = [
            ("Proxy Local Squid:", "127.0.0.1:3128 (bloqueado por políticas de Firefox ESR)"),
            ("Estado de Squid:", "Activo y filtrando" if squid_state == "active" else ("Modo Demo (usuario)" if self.demo_mode else squid_state)),
            ("Cortafuegos (nftables):", "Default-Deny salida externa · Red local LAN libre"),
            ("Bloqueo Fijo Kosher:", "Activo (buscador Google, Gemini, translate.goog, Mercado Play)" if kosher_on else "DESACTIVADO"),
            ("Configuración:", str(self.config_path)),
            ("Archivos ACL Squid:", f"{self.whitelist_dir}/{{domains,domains_regex,blocked_*}}.txt"),
        ]
        for key_txt, val_txt in rows:
            row = tk.Frame(details_inner, bg=BG_CARD)
            row.pack(fill=tk.X, pady=2)
            tk.Label(row, text=key_txt, width=21, bg=BG_CARD, fg=FG_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(
                side=tk.LEFT
            )
            tk.Label(row, text=val_txt, bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 8, "bold"), anchor="w", wraplength=280, justify=tk.LEFT).pack(
                side=tk.LEFT, fill=tk.X, expand=True
            )

    # ------------------------------------------------------------------
    # 2. VISTA LISTA BLANCA
    # ------------------------------------------------------------------
    def _build_lista_blanca_view(self) -> None:
        sv = _ScrollableView(self.view_host)
        self.views["ListaBlanca"] = sv
        self._lb_scroll = sv
        self._svc_cols = 3
        self._svc_resize_after: str | None = None
        body = sv.inner

        # Encabezado: Servicios con un clic + Botón + Dominio
        hdr = tk.Frame(body, bg=BG_APP)
        hdr.pack(fill=tk.X, pady=(0, 10))
        hdr_left = tk.Frame(hdr, bg=BG_APP)
        hdr_left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        tk.Label(hdr_left, text="Servicios con un clic", bg=BG_APP, fg=FG_TITLE, font=(FONT_FAMILY, 13, "bold"), anchor="w").pack(
            fill=tk.X
        )
        tk.Label(
            hdr_left,
            text="Cada botón habilita el servicio completo (login, imágenes, fuentes y adjuntos). "
            "El buscador de Google y Gemini siguen bloqueados.",
            bg=BG_APP,
            fg=FG_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=310,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 0))

        tk.Button(
            hdr,
            text="+ Dominio",
            bg=BG_GREEN,
            fg=FG_WHITE,
            activebackground="#059669",
            activeforeground=FG_WHITE,
            bd=0,
            padx=12,
            pady=6,
            font=(FONT_FAMILY, 8, "bold"),
            cursor="hand2",
            command=self.open_add_domain_dialog,
        ).pack(side=tk.RIGHT, anchor="n")

        # Grilla responsiva de tarjetas (3 cols >= 690px, 2 cols en pantallas más angostas)
        self.services_grid = tk.Frame(body, bg=BG_APP)
        self.services_grid.pack(fill=tk.X, pady=(0, 14))
        sv.canvas.bind("<Configure>", self._on_lb_canvas_resize, add="+")

        # Sección Paquetes y dominios
        tk.Label(body, text="Paquetes y dominios", bg=BG_APP, fg=FG_TITLE, font=(FONT_FAMILY, 12, "bold"), anchor="w").pack(
            fill=tk.X, pady=(4, 2)
        )
        tk.Label(
            body,
            text="«ejemplo.com» habilita el sitio y subdominios; «=ejemplo.com» solo exacto; "
            "«lh*.ejemplo.com» prefijo. Los paquetes de bloqueo (🚫) tienen prioridad.",
            bg=BG_APP,
            fg=FG_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=460,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 8))

        search_card, search_inner = _make_card(body, padx=10, pady=6)
        search_card.pack(fill=tk.X, pady=(0, 10))
        tk.Label(search_inner, text="🔍", bg=BG_CARD, fg=FG_SUBTLE, font=(FONT_FAMILY, 10)).pack(side=tk.LEFT, padx=(0, 6))
        self.pack_search_var = tk.StringVar()
        self.pack_search_var.trace_add("write", lambda *_a: self._schedule_pack_filter())
        search_entry = tk.Entry(
            search_inner,
            textvariable=self.pack_search_var,
            bg=BG_CARD,
            fg=FG_TITLE,
            bd=0,
            highlightthickness=0,
            font=(FONT_FAMILY, 10),
        )
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.packs_container = tk.Frame(body, bg=BG_APP)
        self.packs_container.pack(fill=tk.X)

    def _on_lb_canvas_resize(self, event: tk.Event) -> None:
        new_cols = 3 if event.width >= 690 else 2
        last_w = getattr(self, "_last_lb_cw", 0)
        if new_cols != self._svc_cols or abs(event.width - last_w) >= 40:
            if self._svc_resize_after is not None:
                try:
                    self.root.after_cancel(self._svc_resize_after)
                except tk.TclError:
                    pass
            self._svc_resize_after = self.root.after(80, self._render_service_cards)

    def _render_service_cards(self) -> None:
        for child in self.services_grid.winfo_children():
            child.destroy()

        cw = self._lb_scroll.canvas.winfo_width()
        if cw <= 1:
            cw = max(self.root.winfo_width() - 250, 520)
        self._last_lb_cw = cw
        cols = 3 if cw >= 690 else 2
        self._svc_cols = cols
        for c in range(3):
            self.services_grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="svc" if c < cols else "")
        card_wrap = max(145, (cw - (cols * 28)) // cols - 18)

        packs_by_id = {p.id: p for p in self.config.packs if p.id}
        for idx, preset in enumerate(SERVICE_PRESETS):
            pack = packs_by_id.get(preset.id)
            enabled = bool(pack and pack.enabled)

            bg = BG_CARD_ENABLED if enabled else BG_CARD
            border = BORDER_CARD_ENABLED if enabled else BORDER_CARD
            card, inner = _make_card(self.services_grid, bg=bg, border=border, padx=10, pady=10)

            row = idx // cols
            col = idx % cols
            pad_r = 0 if col == cols - 1 else 8
            card.grid(row=row, column=col, sticky="nsew", padx=(0, pad_r), pady=(0, 8))

            # Fila superior: icono, título y badge
            top = tk.Frame(inner, bg=bg)
            top.pack(fill=tk.X)
            tk.Label(top, text=preset.icon, bg=bg, font=(FONT_FAMILY, 12)).pack(side=tk.LEFT, padx=(0, 5))
            tk.Label(top, text=preset.title or preset.name, bg=bg, fg=FG_TITLE, font=(FONT_FAMILY, 9, "bold"), anchor="w", wraplength=max(85, card_wrap - 80), justify=tk.LEFT).pack(
                side=tk.LEFT, fill=tk.X, expand=True
            )

            badge_bg = BG_BADGE_OK if enabled else BG_BADGE_IDLE
            badge_fg = FG_BADGE_OK if enabled else FG_BADGE_IDLE
            badge_txt = "✓ Activo" if enabled else "Bloq."
            tk.Label(top, text=badge_txt, bg=badge_bg, fg=badge_fg, font=(FONT_FAMILY, 7, "bold"), padx=6, pady=2).pack(
                side=tk.RIGHT
            )

            # Descripción y aviso
            tk.Label(
                inner,
                text=preset.description,
                bg=bg,
                fg=FG_TEXT,
                font=(FONT_FAMILY, 8),
                wraplength=card_wrap,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X, pady=(5, 0))

            if preset.notice:
                tk.Label(
                    inner,
                    text=preset.notice,
                    bg=bg,
                    fg=FG_WARN,
                    font=(FONT_FAMILY, 7),
                    wraplength=card_wrap,
                    justify=tk.LEFT,
                    anchor="w",
                ).pack(fill=tk.X, pady=(4, 0))

            # Espaciador flexible para alinear botones abajo
            tk.Frame(inner, bg=bg).pack(fill=tk.BOTH, expand=True)

            actions = tk.Frame(inner, bg=bg)
            actions.pack(fill=tk.X, pady=(8, 0))

            toggle_txt = "Bloquear" if enabled else "Permitir"
            toggle_bg = BG_BTN_MUTED if enabled else BG_GREEN
            toggle_fg = FG_BTN_MUTED if enabled else FG_WHITE
            tk.Button(
                actions,
                text=toggle_txt,
                bg=toggle_bg,
                fg=toggle_fg,
                bd=0,
                padx=10,
                pady=4,
                font=(FONT_FAMILY, 8, "bold"),
                cursor="hand2",
                command=lambda pid=preset.id: self._on_toggle_pack(pid),
            ).pack(side=tk.LEFT)

            if enabled and preset.open_url:
                tk.Button(
                    actions,
                    text="Abrir ↗",
                    bg=BG_CARD,
                    fg=FG_OPEN_LINK,
                    highlightbackground=BORDER_OPEN_LINK,
                    highlightthickness=1,
                    bd=0,
                    padx=7,
                    pady=3,
                    font=(FONT_FAMILY, 8, "bold"),
                    cursor="hand2",
                    command=lambda u=preset.open_url: self._on_open_url(u),
                ).pack(side=tk.LEFT, padx=(6, 0))

    def _render_packs_list(self) -> None:
        for child in self.packs_container.winfo_children():
            child.destroy()

        query = self.pack_search_var.get().strip().lower()
        for pack in self.config.packs:
            if query:
                name_hit = query in pack.name.lower()
                dom_hit = any(query in d.lower() for d in pack.domains)
                if not name_hit and not dom_hit:
                    continue

            preset = CATALOG_BY_ID.get(pack.id or "")
            icon = preset.icon if preset else ("🚫" if pack.blocks else "📦")
            bg = BG_CARD_BLOCK if pack.blocks else BG_CARD
            border = BORDER_CARD_BLOCK if pack.blocks else BORDER_CARD
            card, inner = _make_card(self.packs_container, bg=bg, border=border, padx=14, pady=12)
            card.pack(fill=tk.X, pady=(0, 10))

            header = tk.Frame(inner, bg=bg)
            header.pack(fill=tk.X)

            left = tk.Frame(header, bg=bg)
            left.pack(side=tk.LEFT, fill=tk.X, expand=True)

            title_line = tk.Frame(left, bg=bg)
            title_line.pack(fill=tk.X)
            tk.Label(title_line, text=icon, bg=bg, font=(FONT_FAMILY, 11)).pack(side=tk.LEFT, padx=(0, 6))
            tk.Label(title_line, text=pack.name, bg=bg, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), anchor="w", wraplength=320, justify=tk.LEFT).pack(
                side=tk.LEFT
            )

            count = len(pack.domains)
            if pack.blocks:
                summary = f"{count} dominio(s) siempre bloqueados"
            else:
                summary = f"{count} dominio(s)"
            tk.Label(left, text=summary, bg=bg, fg=FG_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X, pady=(2, 0))

            if pack.blocks:
                tk.Label(
                    left,
                    text="Bloqueo con prioridad: estos sitios quedan bloqueados aunque otro paquete los permita.",
                    bg=bg,
                    fg=FG_ERR,
                    font=(FONT_FAMILY, 8),
                    wraplength=340,
                    justify=tk.LEFT,
                    anchor="w",
                ).pack(fill=tk.X, pady=(2, 0))

            chk_var = tk.BooleanVar(value=pack.enabled)
            pack_key = pack.id or pack.name
            chk = tk.Checkbutton(
                header,
                text="Activo" if pack.blocks else "Habilitado",
                variable=chk_var,
                bg=bg,
                fg=FG_TITLE,
                activebackground=bg,
                selectcolor=BG_CARD,
                font=(FONT_FAMILY, 9),
                cursor="hand2",
                command=lambda pk=pack_key, var=chk_var: self._on_pack_checkbox(pk, var.get()),
            )
            chk.pack(side=tk.RIGHT)

            # Expander perezoso: solo renderiza filas de dominios si el paquete está expandido
            is_expanded = pack_key in self.expanded_packs
            arrow = "▾" if is_expanded else "▸"
            exp_btn = tk.Button(
                inner,
                text=f"{arrow} Ver dominios incluidos ({count})",
                bg=bg,
                fg=FG_SLATE,
                activebackground=bg,
                bd=0,
                font=(FONT_FAMILY, 9),
                anchor="w",
                cursor="hand2",
                command=lambda pk=pack_key: self._toggle_pack_expand(pk),
            )
            exp_btn.pack(fill=tk.X, pady=(8, 0))

            if is_expanded:
                dom_list = tk.Frame(inner, bg=bg, padx=12)
                dom_list.pack(fill=tk.X, pady=(6, 0))
                if not pack.domains:
                    tk.Label(dom_list, text="(Sin dominios)", bg=bg, fg=FG_SUBTLE, font=(FONT_FAMILY, 8)).pack(anchor="w")
                for dom in pack.domains:
                    if query and query not in dom.lower() and query not in pack.name.lower():
                        continue
                    drow = tk.Frame(dom_list, bg=bg)
                    drow.pack(fill=tk.X, pady=2)
                    tk.Label(drow, text=dom, bg=bg, fg="#1E293B", font=(MONO_FAMILY, 9), anchor="w").pack(
                        side=tk.LEFT, fill=tk.X, expand=True
                    )
                    if not (pack.built_in and pack.blocks):
                        tk.Button(
                            drow,
                            text="✕",
                            bg=BG_ERR,
                            fg="#EF4444",
                            bd=0,
                            width=3,
                            font=(FONT_FAMILY, 8, "bold"),
                            cursor="hand2",
                            command=lambda d=dom, pk=pack_key, b=pack.blocks: self._on_remove_domain(d, pk, b),
                        ).pack(side=tk.RIGHT)

    def _schedule_pack_filter(self) -> None:
        if self._pack_search_after is not None:
            try:
                self.root.after_cancel(self._pack_search_after)
            except tk.TclError:
                pass
        self._pack_search_after = self.root.after(120, self._render_packs_list)

    def _schedule_denied_filter(self) -> None:
        if self._denied_filter_after is not None:
            try:
                self.root.after_cancel(self._denied_filter_after)
            except tk.TclError:
                pass
        self._denied_filter_after = self.root.after(120, self._render_denied_table)

    def _toggle_pack_expand(self, pack_key: str) -> None:
        if pack_key in self.expanded_packs:
            self.expanded_packs.remove(pack_key)
        else:
            self.expanded_packs.add(pack_key)
        self._render_packs_list()

    # ------------------------------------------------------------------
    # 3. VISTA BLOQUEADOS RECIENTES
    # ------------------------------------------------------------------
    def _build_recientes_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=BG_APP)
        self.views["Recientes"] = frame

        hdr = tk.Frame(frame, bg=BG_APP)
        hdr.pack(fill=tk.X, pady=(0, 10))
        tk.Label(
            hdr,
            text="Dominios bloqueados recientemente por Squid:",
            bg=BG_APP,
            fg=FG_SLATE,
            font=(FONT_FAMILY, 10, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)

        tk.Button(
            hdr,
            text="Limpiar vista",
            bg=BG_BTN_MUTED,
            fg=FG_BTN_MUTED,
            bd=0,
            padx=12,
            pady=5,
            font=(FONT_FAMILY, 9),
            cursor="hand2",
            command=self._clear_recent_view,
        ).pack(side=tk.RIGHT)

        bar = tk.Frame(frame, bg=BG_APP)
        bar.pack(fill=tk.X, pady=(0, 12))

        tk.Label(bar, text="Filtrar:", bg=BG_APP, fg=FG_TEXT, font=(FONT_FAMILY, 9)).pack(side=tk.LEFT, padx=(0, 6))
        self.denied_filter_var = tk.StringVar()
        self.denied_filter_var.trace_add("write", lambda *_a: self._schedule_denied_filter())
        ttk.Entry(bar, textvariable=self.denied_filter_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        tk.Label(bar, text="Ventana:", bg=BG_APP, fg=FG_TEXT, font=(FONT_FAMILY, 9)).pack(side=tk.LEFT, padx=(0, 4))
        self.denied_window_map: dict[str, int | None] = {
            "Todo": None,
            "Últimos 30 seg": 30,
            "Últimos 5 min": 300,
            "Última hora": 3600,
        }
        self.denied_window_var = tk.StringVar(value="Todo")
        win_combo = ttk.Combobox(
            bar,
            textvariable=self.denied_window_var,
            values=list(self.denied_window_map.keys()),
            state="readonly",
            width=15,
        )
        win_combo.pack(side=tk.LEFT, padx=(0, 8))
        win_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_denied_logs(reload_disk=True))

        tk.Button(
            bar,
            text="Actualizar",
            bg="#F1F5F9",
            fg=FG_TEXT,
            highlightbackground="#CBD5E1",
            highlightthickness=1,
            bd=0,
            padx=9,
            pady=4,
            font=(FONT_FAMILY, 8),
            cursor="hand2",
            command=lambda: self.refresh_denied_logs(reload_disk=True),
        ).pack(side=tk.RIGHT)

        card, inner = _make_card(frame, padx=0, pady=0)
        card.pack(fill=tk.BOTH, expand=True)
        self.denied_scroll = _ScrollableView(inner, bg=BG_CARD)
        self.denied_scroll.pack(fill=tk.BOTH, expand=True)

    def _clear_recent_view(self) -> None:
        self.cleared_before_ts = datetime.now().timestamp()
        self._render_denied_table()
        self.status_var.set("Vista de bloqueados recientes limpiada. Solo se mostrarán nuevos intentos.")

    def refresh_denied_logs(self, reload_disk: bool = True) -> None:
        if reload_disk or not self._denied_raw_entries:
            since_sec = self.denied_window_map.get(self.denied_window_var.get())
            self._denied_raw_entries = parse_squid_denied_log(self.access_log_path, since_seconds=since_sec)
        self._render_denied_table()

    def _render_denied_table(self) -> None:
        for child in self.denied_scroll.inner.winfo_children():
            child.destroy()

        needle = self.denied_filter_var.get().strip().lower()
        entries = [
            e
            for e in self._denied_raw_entries
            if e.last_timestamp >= self.cleared_before_ts and (not needle or needle in e.domain)
        ]
        self.denied_entries_cache = entries

        if not entries:
            tk.Label(
                self.denied_scroll.inner,
                text="No hay intentos bloqueados en la ventana seleccionada.",
                bg=BG_CARD,
                fg=FG_MUTED,
                font=(FONT_FAMILY, 10),
                pady=30,
            ).pack(fill=tk.X)
            return

        # Cabecera de tabla alineada con grid (mismas columnas y pesos que las filas)
        table = tk.Frame(self.denied_scroll.inner, bg=BG_CARD)
        table.pack(fill=tk.X)
        table.columnconfigure(0, weight=1)
        table.columnconfigure(1, minsize=108)
        table.columnconfigure(2, minsize=58)
        table.columnconfigure(3, minsize=148)

        hdr_bg = "#F8FAFC"
        tk.Label(table, text="Dominio Intentado", bg=hdr_bg, fg=FG_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="w", padx=12, pady=7).grid(row=0, column=0, sticky="ew")
        tk.Label(table, text="Último", bg=hdr_bg, fg=FG_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", pady=7).grid(row=0, column=1, sticky="ew")
        tk.Label(table, text="Veces", bg=hdr_bg, fg=FG_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", pady=7).grid(row=0, column=2, sticky="ew")
        tk.Label(table, text="Acción", bg=hdr_bg, fg=FG_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", padx=8, pady=7).grid(row=0, column=3, sticky="ew")

        grid_row = 1
        for entry in entries[:150]:
            tk.Frame(table, bg=BORDER_CARD, height=1).grid(row=grid_row, column=0, columnspan=4, sticky="ew")
            grid_row += 1

            left = tk.Frame(table, bg=BG_CARD, padx=12, pady=6)
            left.grid(row=grid_row, column=0, sticky="ew")
            tk.Label(left, text=entry.domain, bg=BG_CARD, fg=FG_TITLE, font=(MONO_FAMILY, 9, "bold"), anchor="w").pack(
                fill=tk.X
            )

            note = explain_blocked(entry.domain)
            if note:
                tk.Label(
                    left,
                    text=note,
                    bg=BG_CARD,
                    fg=FG_WARN,
                    font=(FONT_FAMILY, 7),
                    wraplength=260,
                    justify=tk.LEFT,
                    anchor="w",
                ).pack(fill=tk.X, pady=(2, 0))

            tk.Label(table, text=entry.last_seen, bg=BG_CARD, fg=FG_MUTED, font=(FONT_FAMILY, 8), anchor="center").grid(
                row=grid_row, column=1, sticky="ew"
            )
            tk.Label(table, text=str(entry.count), bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 9, "bold"), anchor="center").grid(
                row=grid_row, column=2, sticky="ew"
            )

            btns = tk.Frame(table, bg=BG_CARD, padx=6, pady=6)
            btns.grid(row=grid_row, column=3, sticky="e")
            tk.Button(
                btns,
                text="✓ Permitir",
                bg=BG_BADGE_OK,
                fg=FG_BADGE_OK,
                bd=0,
                padx=7,
                pady=4,
                font=(FONT_FAMILY, 8, "bold"),
                cursor="hand2",
                command=lambda d=entry.domain: self._allow_from_recent(d, exact=False),
            ).pack(side=tk.LEFT, padx=(0, 4))
            tk.Button(
                btns,
                text="Exacto",
                bg=BG_BADGE_IDLE,
                fg=FG_TEXT,
                bd=0,
                padx=6,
                pady=4,
                font=(FONT_FAMILY, 8),
                cursor="hand2",
                command=lambda d=entry.domain: self._allow_from_recent(d, exact=True),
            ).pack(side=tk.LEFT)
            grid_row += 1

    # ------------------------------------------------------------------
    # 4. VISTA CONFIGURACIÓN
    # ------------------------------------------------------------------
    def _build_config_view(self) -> None:
        sv = _ScrollableView(self.view_host)
        self.views["Configuracion"] = sv
        body = sv.inner

        # Card 1: Comprobar URL / dominio
        c1, i1 = _make_card(body, padx=14, pady=12)
        c1.pack(fill=tk.X, pady=(0, 10))
        tk.Label(i1, text="Comprobar si un sitio o URL está permitido", bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(
            fill=tk.X
        )
        tk.Label(
            i1,
            text="Evalúa la URL aplicando el bloqueo fijo Kosher y todos los paquetes activos actuales.",
            bg=BG_CARD,
            fg=FG_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=500,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 8))

        row = tk.Frame(i1, bg=BG_CARD)
        row.pack(fill=tk.X)
        self.test_url_var = tk.StringVar()
        ent = ttk.Entry(row, textvariable=self.test_url_var)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), ipady=2)
        ent.bind("<Return>", lambda _e: self.run_domain_test())
        tk.Button(
            row,
            text="Probar",
            bg=BG_BLUE,
            fg=FG_WHITE,
            bd=0,
            padx=14,
            pady=5,
            font=(FONT_FAMILY, 8, "bold"),
            cursor="hand2",
            command=self.run_domain_test,
        ).pack(side=tk.LEFT)

        self.test_result_var = tk.StringVar(value="Ingresá una URL o dominio (ej. https://mail.google.com).")
        self.test_result_lbl = tk.Label(i1, textvariable=self.test_result_var, bg=BG_CARD, fg=FG_TEXT, font=(FONT_FAMILY, 8), wraplength=500, justify=tk.LEFT, anchor="w")
        self.test_result_lbl.pack(fill=tk.X, pady=(6, 0))

        # Card 2: Respaldo y Restauración
        c2, i2 = _make_card(body, padx=14, pady=12)
        c2.pack(fill=tk.X, pady=(0, 10))
        tk.Label(i2, text="Respaldo, Exportación y Paquetes de Fábrica", bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(
            fill=tk.X
        )
        tk.Label(
            i2,
            text="Guardá una copia de tu configuración completa (.json) o lista simple (.txt), o restaurá los paquetes originales.",
            bg=BG_CARD,
            fg=FG_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=500,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 8))

        b2 = tk.Frame(i2, bg=BG_CARD)
        b2.pack(fill=tk.X)
        for col in range(3):
            b2.columnconfigure(col, weight=1, uniform="cfgb2")
        for idx, (text, cmd, bg, fg) in enumerate([
            ("Exportar (.json)", self.export_json, BG_BLUE, FG_WHITE),
            ("Importar (.json)", self.import_json, BG_BTN_MUTED, FG_BTN_MUTED),
            ("Exportar (.txt)", self.export_txt, BG_BTN_MUTED, FG_BTN_MUTED),
            ("Importar (.txt)", self.import_txt, BG_BTN_MUTED, FG_BTN_MUTED),
            ("Restaurar fábrica", self.restore_factory, BG_ERR, FG_ERR),
        ]):
            r_i, c_i = divmod(idx, 3)
            tk.Button(
                b2,
                text=text,
                bg=bg,
                fg=fg,
                bd=0,
                padx=8,
                pady=6,
                font=(FONT_FAMILY, 8, "bold"),
                cursor="hand2",
                command=cmd,
            ).grid(row=r_i, column=c_i, sticky="ew", padx=3, pady=3)

        # Card 3: Diagnóstico y Auditoría
        c3, i3 = _make_card(body, padx=14, pady=12)
        c3.pack(fill=tk.X, pady=(0, 10))
        tk.Label(i3, text="Diagnóstico de Squid y Registro de Cambios", bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(
            fill=tk.X
        )
        tk.Label(
            i3,
            text="Verificá la sintaxis de Squid, aplicá/recargá los archivos ACL o consultá el historial de auditoría.",
            bg=BG_CARD,
            fg=FG_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=500,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 8))

        b3 = tk.Frame(i3, bg=BG_CARD)
        b3.pack(fill=tk.X)
        for col in range(3):
            b3.columnconfigure(col, weight=1, uniform="cfgb3")
        for idx, (text, cmd, bg) in enumerate([
            ("Recargar Squid", self.reload_squid_now, BG_SLATE),
            ("Validar sintaxis", self.validate_squid_syntax, BG_SLATE),
            ("Ver cambios", self.show_audit_log, BG_BLUE),
        ]):
            tk.Button(
                b3,
                text=text,
                bg=bg,
                fg=FG_WHITE,
                bd=0,
                padx=8,
                pady=6,
                font=(FONT_FAMILY, 8, "bold"),
                cursor="hand2",
                command=cmd,
            ).grid(row=0, column=idx, sticky="ew", padx=3, pady=2)

        # Card 4: Seguridad Linux-liviano
        c4, i4 = _make_card(body, padx=14, pady=12)
        c4.pack(fill=tk.X)
        tk.Label(i4, text="Arquitectura Anti-Evasión (Debian 13)", bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(
            fill=tk.X, pady=(0, 5)
        )
        tk.Label(
            i4,
            text="• El usuario cotidiano no tiene sudo: solo este panel (vía pkexec root) puede editar la lista blanca.\n"
            "• nftables bloquea toda salida externa directa (TCP/UDP, IP directa, DoH, DoT y QUIC UDP/443), dejando libre la LAN.\n"
            "• Firefox ESR fuerza proxy 127.0.0.1:3128 y desactiva DNS-over-HTTPS mediante policies.json.\n"
            "• GRUB exige contraseña PBKDF2 para editar entradas (e/c), manteniendo encendido directo al escritorio.",
            bg=BG_CARD,
            fg=FG_TEXT,
            font=(FONT_FAMILY, 8),
            wraplength=500,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X)

    # ------------------------------------------------------------------
    # 5. VISTA AYUDA / FAQ
    # ------------------------------------------------------------------
    def _build_ayuda_view(self) -> None:
        sv = _ScrollableView(self.view_host)
        self.views["Ayuda"] = sv
        body = sv.inner

        tk.Label(body, text="Ayuda / Preguntas frecuentes", bg=BG_APP, fg=FG_TITLE, font=(FONT_FAMILY, 13, "bold"), anchor="w").pack(
            fill=tk.X, pady=(0, 10)
        )

        faqs = [
            (
                "¿Cómo habilito o bloqueo una página preconfigurada?",
                "Entrá a «Lista Blanca» y hacé un clic en «Permitir» o «Bloquear» en la tarjeta del servicio. "
                "Cada tarjeta ya incluye los dominios auxiliares necesarios (inicio de sesión, imágenes, fuentes y archivos) "
                "y se aplica al instante en Squid.",
            ),
            (
                "¿Cómo entro a Gmail, Drive, Docs, Fotos, Meet, Zoom o Traductor?",
                "Una vez permitido el servicio, podés usar el botón «Abrir ↗» de su tarjeta. Eso abre el enlace directo "
                "(por ejemplo meet.google.com/landing o app.zoom.us/wc) evitando portadas publicitarias o redirecciones a www.google.com.",
            ),
            (
                "¿Por qué siguen bloqueados el buscador de Google y Gemini?",
                "El paquete «Bloqueo fijo: buscador de Google y Gemini» tiene prioridad absoluta sobre la lista blanca "
                "para evitar abrir el buscador web o asistentes de IA al habilitar Gmail, Drive o Docs.",
            ),
            (
                "Falta una imagen o un recurso en un sitio permitido",
                "Abrí la pestaña «Bloqueados», elegí la ventana «Últimos 30 seg» y presioná «Actualizar». "
                "Vas a ver el dominio exacto que falló junto con una nota que explica si conviene habilitarlo con «✓ Permitir».",
            ),
            (
                "¿El usuario común puede evadir el filtro instalando otro navegador o creando apps en ~/mis-apps/?",
                "No. El usuario cotidiano no tiene permisos sudo ni salida directa a internet en nftables: cualquier navegador o "
                "script propio en ~/mis-apps/ queda sujeto exactamente a las mismas reglas de Squid.",
            ),
        ]
        for q, a in faqs:
            card, inner = _make_card(body, padx=14, pady=12)
            card.pack(fill=tk.X, pady=(0, 8))
            tk.Label(inner, text=q, bg=BG_CARD, fg=FG_TITLE, font=(FONT_FAMILY, 10, "bold"), wraplength=500, justify=tk.LEFT, anchor="w").pack(fill=tk.X)
            tk.Label(
                inner,
                text=a,
                bg=BG_CARD,
                fg=FG_TEXT,
                font=(FONT_FAMILY, 8),
                wraplength=500,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X, pady=(5, 0))

    # ------------------------------------------------------------------
    # LÓGICA DE ACCIONES Y PERSISTENCIA ATÓMICA
    # ------------------------------------------------------------------
    def _user_dialog_dir(self) -> str:
        """Devuelve el $HOME del usuario de escritorio cuando el panel corre vía pkexec."""
        pk_uid = os.environ.get("PKEXEC_UID", "").strip()
        if pk_uid.isdigit():
            try:
                import pwd

                return pwd.getpwuid(int(pk_uid)).pw_dir
            except (KeyError, ImportError, OSError):
                pass
        return str(Path.home())

    def _chown_to_pkexec_user(self, file_path: Path) -> None:
        pk_uid = os.environ.get("PKEXEC_UID", "").strip()
        if is_root() and pk_uid.isdigit():
            try:
                import pwd

                pw = pwd.getpwuid(int(pk_uid))
                os.chown(file_path, pw.pw_uid, pw.pw_gid)
            except (KeyError, ImportError, OSError):
                pass

    def refresh_all(self, initial: bool = False) -> None:
        try:
            self.config = load_config(self.config_path, legacy_domains_path=self.legacy_domains_path)
        except Exception as exc:
            if not initial:
                messagebox.showerror("Error al leer configuración", str(exc), parent=self.root)
            self.config = load_config(Path("__nonexistent__"), legacy_domains_path=None)

        self.refresh_denied_logs()
        self._render_service_cards()
        self._render_packs_list()
        self._render_estado_view()

        active_svcs = sum(
            1
            for p in self.config.packs
            if p.id and p.id in CATALOG_BY_ID and CATALOG_BY_ID[p.id].is_service and p.enabled
        )
        mode_note = "Modo Demo" if self.demo_mode else "Sincronizado con Squid"
        self.status_var.set(
            f"{mode_note} · {active_svcs}/{len(SERVICE_PRESETS)} servicios activos · "
            f"{len(self.config.active_patterns())} reglas permitidas"
        )

    def _persist_and_apply(self, summary: str) -> bool:
        if self.demo_mode:
            self._render_service_cards()
            self._render_packs_list()
            self._render_estado_view()
            self.status_var.set(f"[Demo] {summary} (no guardado en /etc/whitelist).")
            return True

        if not is_root():
            messagebox.showerror(
                "Permisos insuficientes",
                "Ejecutá el Gestor desde el menú Inicio (pkexec) para aplicar cambios como root.",
                parent=self.root,
            )
            return False

        try:
            res = apply_config_atomically(
                self.config,
                config_path=self.config_path,
                whitelist_dir=self.whitelist_dir,
                squid_conf_path=self.squid_conf_path,
                squid_cmd=self.squid_bin,
                audit_log_path=self.audit_log_path,
                action_summary=summary,
            )
        except WhitelistError as exc:
            messagebox.showerror("Error al aplicar cambios", str(exc), parent=self.root)
            return False

        self._render_service_cards()
        self._render_packs_list()
        self._render_estado_view()
        self.status_var.set(
            f"Aplicado en Squid · {res['active_services']}/{len(SERVICE_PRESETS)} servicios · "
            f"{res['active_patterns']} reglas permitidas."
        )
        return True

    def _on_toggle_pack(self, pack_id: str) -> None:
        pack = next((p for p in self.config.packs if p.id == pack_id), None)
        if pack is None:
            return
        prev = pack.enabled
        toggle_pack(self.config, pack_id, not prev)
        if not self._persist_and_apply(f"Servicio '{pack.name}' {'permitido' if pack.enabled else 'bloqueado'}"):
            pack.enabled = prev
            self._render_service_cards()
            self._render_packs_list()

    def _on_pack_checkbox(self, pack_key: str, desired: bool) -> None:
        pack = next((p for p in self.config.packs if (p.id or p.name) == pack_key), None)
        if pack is None:
            return
        prev = pack.enabled
        if pack.blocks and not desired:
            ok = messagebox.askyesno(
                "Desactivar bloqueo",
                f"Vas a desactivar «{pack.name}».\n\n"
                "Mientras esté desactivado, el buscador de Google o Gemini podrían quedar accesibles "
                "si otro paquete los permite.\n\n¿Continuar?",
                parent=self.root,
                icon=messagebox.WARNING,
            )
            if not ok:
                pack.enabled = True
                self._render_packs_list()
                return

        toggle_pack(self.config, pack_key, desired)
        if not self._persist_and_apply(f"Paquete '{pack.name}' {'activado' if desired else 'desactivado'}"):
            pack.enabled = prev
            self._render_service_cards()
            self._render_packs_list()

    def _on_open_url(self, url: str) -> None:
        try:
            open_url_as_desktop_user(url)
        except Exception as exc:
            messagebox.showwarning(
                "Abrir servicio",
                f"No se pudo abrir automáticamente el navegador:\n{exc}\n\nDirección: {url}",
                parent=self.root,
            )

    def open_add_domain_dialog(self) -> None:
        dlg = _AddDomainDialog(self.root, custom_pack_names(self.config))
        self.root.wait_window(dlg)
        if dlg.result is None:
            return
        pattern, pack_name = dlg.result
        _pack, added = add_domain_to_pack(self.config, pattern, pack_name=pack_name)
        if not added:
            messagebox.showinfo("Ya existe", f"'{pattern}' ya está en '{pack_name}'.", parent=self.root)
            return
        self._persist_and_apply(f"Agregado '{pattern}' a '{pack_name}'")

    def _on_remove_domain(self, domain: str, pack_key: str, is_block_pack: bool) -> None:
        msg = (
            f"«{domain}» está en un paquete de bloqueo. Si lo quitás, dejará de bloquearse si otro paquete lo permite.\n\n¿Quitar?"
            if is_block_pack
            else f"¿Eliminar '{domain}' de este paquete?"
        )
        if not messagebox.askyesno("Confirmar eliminación", msg, parent=self.root):
            return
        removed = remove_domain_from_config(self.config, domain, pack_key=pack_key)
        if removed:
            self._persist_and_apply(f"Eliminado '{domain}' de '{pack_key}'")

    def _allow_from_recent(self, domain: str, exact: bool) -> None:
        try:
            pattern = normalize_user_input(domain, exact=exact)
        except ValueError as exc:
            messagebox.showwarning("Dominio inválido", str(exc), parent=self.root)
            return

        if covers_kosher_blocked_sites(pattern):
            ok = messagebox.askyesno(
                "Dominio amplio",
                f"«{pattern}» cubre dominios del buscador de Google o Gemini. ¿Agregar igual a '{CUSTOM_PACK_NAME}'?",
                parent=self.root,
                icon=messagebox.WARNING,
            )
            if not ok:
                return

        _pack, added = add_domain_to_pack(self.config, pattern, pack_name=CUSTOM_PACK_NAME)
        if not added:
            messagebox.showinfo("Ya existe", f"'{pattern}' ya estaba permitido en '{CUSTOM_PACK_NAME}'.", parent=self.root)
            return
        self._persist_and_apply(f"Permitido desde Bloqueados Recientes: '{pattern}'")

    def run_domain_test(self) -> None:
        raw = self.test_url_var.get()
        try:
            res = test_domain_against_config(raw, self.config)
        except ValueError as exc:
            self.test_result_lbl.configure(fg=FG_WARN)
            self.test_result_var.set(f"Entrada inválida: {exc}")
            return

        if res["hard_blocked"]:
            self.test_result_lbl.configure(fg=FG_ERR)
            self.test_result_var.set(
                f"BLOQUEADO FIJO — '{res['host']}' coincide con '{res['matched_rule']}' en '{res['matched_pack']}'."
            )
        elif res["allowed"]:
            self.test_result_lbl.configure(fg=FG_BADGE_OK)
            self.test_result_var.set(
                f"PERMITIDO — '{res['host']}' coincide con '{res['matched_rule']}' (paquete: {res['matched_pack']})."
            )
        else:
            self.test_result_lbl.configure(fg=FG_ERR)
            self.test_result_var.set(f"BLOQUEADO — '{res['host']}' no está en ningún paquete habilitado.")

    def export_json(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar configuración LockSuite",
            initialdir=self._user_dialog_dir(),
            defaultextension=".json",
            initialfile="locksuite-whitelist.json",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not target:
            return
        out = Path(target)
        out.write_text(self.config.to_json(), encoding="utf-8")
        self._chown_to_pkexec_user(out)
        messagebox.showinfo("Exportado", f"Configuración guardada en:\n{target}", parent=self.root)

    def import_json(self) -> None:
        src = filedialog.askopenfilename(
            parent=self.root,
            title="Importar configuración LockSuite",
            initialdir=self._user_dialog_dir(),
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not src:
            return
        try:
            imported = WhitelistConfig.from_json(Path(src).read_text(encoding="utf-8", errors="replace"))
            preset_sync(imported)
        except Exception as exc:
            messagebox.showerror("Archivo inválido", f"No se pudo importar el JSON:\n{exc}", parent=self.root)
            return

        self.config = imported
        self._persist_and_apply(f"Configuración importada desde {Path(src).name}")

    def export_txt(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar dominios activos (.txt)",
            initialdir=self._user_dialog_dir(),
            defaultextension=".txt",
            initialfile="whitelist-domains.txt",
            filetypes=[("Texto", "*.txt"), ("Todos", "*.*")],
        )
        if not target:
            return
        out = Path(target)
        out.write_text("\n".join(self.config.active_patterns()) + "\n", encoding="utf-8")
        self._chown_to_pkexec_user(out)
        messagebox.showinfo("Exportado", f"Lista exportada en:\n{target}", parent=self.root)

    def import_txt(self) -> None:
        src = filedialog.askopenfilename(
            parent=self.root,
            title="Importar dominios (.txt) a Personalizados",
            initialdir=self._user_dialog_dir(),
            filetypes=[("Texto", "*.txt"), ("Todos", "*.*")],
        )
        if not src:
            return
        added_count = 0
        invalid: list[str] = []
        for line in Path(src).read_text(encoding="utf-8", errors="replace").splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean:
                continue
            try:
                pat = normalize_user_input(clean)
            except ValueError:
                invalid.append(clean)
                continue
            _, added = add_domain_to_pack(self.config, pat, pack_name=CUSTOM_PACK_NAME)
            if added:
                added_count += 1

        if added_count > 0:
            self._persist_and_apply(f"Importados {added_count} dominios a '{CUSTOM_PACK_NAME}'")
        else:
            messagebox.showinfo("Sin cambios", "No se encontraron dominios nuevos para importar.", parent=self.root)
        if invalid:
            messagebox.showwarning(
                "Líneas omitidas",
                f"Se omitieron {len(invalid)} líneas inválidas:\n" + "\n".join(invalid[:10]),
                parent=self.root,
            )

    def restore_factory(self) -> None:
        ok = messagebox.askyesno(
            "Restaurar paquetes de fábrica",
            "Se restaurarán los paquetes preconfigurados a su estado original (tus paquetes personalizados se conservarán).\n\n¿Continuar?",
            parent=self.root,
        )
        if not ok:
            return
        self.config = reset_factory_presets(self.config, keep_custom=True)
        self._persist_and_apply("Paquetes de fábrica restaurados")

    def reload_squid_now(self) -> None:
        self._persist_and_apply("Recarga manual de Squid")

    def validate_squid_syntax(self) -> None:
        if self.demo_mode:
            compiled = compile_squid_files(self.config)
            messagebox.showinfo(
                "Modo Demo",
                "Compilación en memoria OK:\n"
                + "\n".join(f"• {k}: {len(v.splitlines())} líneas" for k, v in compiled.items()),
                parent=self.root,
            )
            return
        proc = subprocess.run([self.squid_bin, "-k", "parse", "-f", str(self.squid_conf_path)], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            messagebox.showinfo("Squid OK", "La sintaxis de Squid (`squid -k parse`) es válida.", parent=self.root)
        else:
            messagebox.showerror("Error Squid", (proc.stderr or proc.stdout or "Fallo desconocido").strip(), parent=self.root)

    def show_audit_log(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Registro de cambios de Lista Blanca")
        win.geometry("660x380")
        box = tk.Frame(win, bg=BG_CARD)
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        txt = tk.Text(box, width=64, height=18, wrap=tk.WORD, font=(MONO_FAMILY, 9))
        vsb = ttk.Scrollbar(box, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        txt.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        if self.audit_log_path.exists():
            content = self.audit_log_path.read_text(encoding="utf-8", errors="replace")
            txt.insert("1.0", content or "(Sin registros aún)")
        else:
            txt.insert("1.0", f"(No existe {self.audit_log_path} aún)")
        txt.configure(state=tk.DISABLED)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LockSuite Linux — Gestor gráfico de Lista Blanca Squid.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--whitelist-dir", type=Path, default=None)
    parser.add_argument("--domains", type=Path, default=DEFAULT_DOMAINS_PATH)
    parser.add_argument("--squid-conf", type=Path, default=DEFAULT_SQUID_CONF_PATH)
    parser.add_argument("--access-log", type=Path, default=DEFAULT_ACCESS_LOG_PATH)
    parser.add_argument("--audit-log", type=Path, default=DEFAULT_AUDIT_LOG_PATH)
    parser.add_argument("--squid-bin", default=DEFAULT_SQUID_BIN)
    parser.add_argument("--demo", action="store_true", help="Modo de prueba en solo lectura")
    args = parser.parse_args(argv)

    demo_mode = args.demo or (not is_root())

    root = tk.Tk()
    if (not is_root()) and not args.demo:
        root.withdraw()
        messagebox.showwarning(
            "Requiere administrador",
            "El Gestor se abrió sin permisos de administrador.\n"
            "Abrilo desde el menú Inicio (pkexec) para poder guardar y aplicar cambios.",
            parent=root,
        )
        root.deiconify()

    WhitelistManagerApp(
        root=root,
        config_path=args.config,
        whitelist_dir=args.whitelist_dir or args.config.parent,
        squid_conf_path=args.squid_conf,
        access_log_path=args.access_log,
        audit_log_path=args.audit_log,
        squid_bin=args.squid_bin,
        demo_mode=demo_mode,
        legacy_domains_path=args.domains,
    )
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
