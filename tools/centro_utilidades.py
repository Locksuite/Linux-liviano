#!/usr/bin/env python3
"""Centro de Utilidades estilo Panel de Control Windows (0 MB en reposo, Win + U)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


@dataclass(frozen=True)
class ToolItem:
    id: str
    category: str
    icon: str
    title: str
    description: str
    cmd: tuple[str, ...]
    shortcut: str = ""
    keywords: str = ""


TOOL_CATALOG: list[ToolItem] = [
    # Buscar y Ordenar
    ToolItem("buscador-contenido", "Buscar y Ordenar", "🔎", "Buscar dentro de PDFs / Word y Duplicados", "Busca texto adentro de documentos y limpia copias repetidas a Papelera.", ("buscador-contenido",), "Win + S", "rg pdfgrep fdupes docx odt texto"),
    ToolItem("fsearch", "Buscar y Ordenar", "⚡", "Buscador Instantáneo por Nombre (FSearch)", "Encuentra cualquier archivo por nombre al instante (estilo Everything).", ("fsearch",), "Win + F", "archivos rapido fsearch"),
    ToolItem("asistente-local", "Buscar y Ordenar", "✨", "Asistente Local Offline", "Ordena Descargas con Deshacer, ajusta modo oscuro, resume y diagnostica.", ("asistente-local",), "Win + A", "ia ordenar descargas oscuro ayuda"),
    ToolItem("catfish", "Buscar y Ordenar", "📂", "Buscador de Archivos (Catfish)", "Explora carpetas por fecha, tipo o contenido básico.", ("catfish",), "", "buscar carpetas"),
    ToolItem("thunar-bulk", "Buscar y Ordenar", "🏷️", "Renombrar Varios Archivos a la Vez", "Cambia nombres en lote con numeración, reemplazos o fechas.", ("thunar", "--bulk-rename"), "", "renombrar lote masa"),

    # PDF y Documentos
    ToolItem("herramientas-archivos", "PDF y Documentos", "🔄", "Conversor de Documentos y Herramientas PDF", "Convierte Word/ODT/EPUB/HTML, hace PDFs buscables (OCR) y protege con clave.", ("herramientas-archivos",), "", "pandoc docx odt epub ocrmypdf qpdf"),
    ToolItem("pdfarranger", "PDF y Documentos", "📑", "Reordenar, Dividir y Rotar PDFs", "Mueve, borra o combina páginas de archivos PDF visualmente.", ("pdfarranger",), "", "pdfarranger unir dividir"),
    ToolItem("xournalpp", "PDF y Documentos", "✍️", "Anotar, Dibujar y Firmar PDFs (Xournal++)", "Escribí encima de formularios PDF o firmá documentos offline.", ("xournalpp",), "", "firmar anotar lapiz pdf"),
    ToolItem("meld", "PDF y Documentos", "⚖️", "Comparar Archivos o Carpetas (Meld)", "Muestra diferencias lado a lado entre dos textos o carpetas.", ("meld",), "", "diff comparar diferencias"),
    ToolItem("gnumeric", "PDF y Documentos", "📊", "Planilla Ligera (Gnumeric)", "Abre hojas CSV y Excel muy rápido consumiendo mínima memoria.", ("gnumeric",), "", "excel csv planilla calc"),
    ToolItem("sqlitebrowser", "PDF y Documentos", "🗄️", "Visor de Bases SQLite", "Abre y edita bases de datos .sqlite/.db de forma visual.", ("sqlitebrowser",), "", "sql base datos db"),

    # Imagen, Video y QR
    ToolItem("compartir-wifi", "Imagen, Video y QR", "📶", "Compartir por Wi-Fi y Centro QR", "Pasa carpetas al celular sin cables, crea QRs o lee códigos QR.", ("compartir-wifi",), "", "wifi qr zbar celular pasar archivos"),
    ToolItem("ocr-captura", "Imagen, Video y QR", "📝", "Extraer Texto de Pantalla (OCR)", "Recorta una zona y copia el texto al portapapeles sin internet.", ("ocr-captura", "--region"), "Win + Shift + T", "ocr imagen captura texto"),
    ToolItem("simplescreenrecorder", "Imagen, Video y QR", "🎥", "Grabar Pantalla en Video", "Graba la pantalla o una ventana con audio en MP4 sin internet.", ("simplescreenrecorder",), "", "grabar pantalla video tutorial"),
    ToolItem("mtpaint", "Imagen, Video y QR", "🎨", "Editor de Imágenes (mtPaint)", "Recorta, dibuja y edita imágenes estilo Paint liviano.", ("mtpaint",), "", "paint dibujo foto"),
    ToolItem("img-tools", "Imagen, Video y QR", "🖼️", "Reducir y Optimizar Fotos", "Achica peso para enviar o optimiza JPG/PNG sin perder calidad.", ("herramientas-archivos", "--tab", "2"), "", "comprimir foto jpg png jpegoptim optipng"),
    ToolItem("gcolor3", "Imagen, Video y QR", "💧", "Cuentagotas de Color", "Toma el código HEX/RGB de cualquier píxel en pantalla.", ("gcolor3",), "", "color picker hex"),
    ToolItem("probar-camara", "Imagen, Video y QR", "📷", "Probar Cámara Web", "Verifica tu cámara antes de una videollamada.", ("probar-camara",), "", "webcam video zoom meet"),

    # Calendario, Notas y Finanzas
    ToolItem("calendario-hebreo", "Calendario y Notas", "✡️", "Calendario Hebreo y Zmanim Offline", "Fecha hebrea, Parashá, festividades y horarios solares sin internet.", ("calendario-hebreo",), "", "hebcal hdate zmanim shabat velas"),
    ToolItem("zim", "Calendario y Notas", "📓", "Cuaderno de Notas Wiki (Zim)", "Organizá notas, apuntes y tareas en páginas enlazadas (estilo OneNote).", ("zim",), "", "notas apuntes wiki onenote"),
    ToolItem("qalculate-gtk", "Calendario y Notas", "🧮", "Calculadora Científica y Unidades (Qalculate!)", "Resuelve ecuaciones y convierte unidades físicas offline.", ("qalculate-gtk",), "", "calculadora convertir unidades"),
    ToolItem("keepassxc", "Calendario y Notas", "🔑", "Contraseñas y Códigos 2FA (KeePassXC)", "Bóveda cifrada offline con generador de códigos TOTP de 6 dígitos.", ("keepassxc",), "", "claves 2fa totp password"),
    ToolItem("selector-simbolos", "Calendario y Notas", "😊", "Selector de Emojis y Símbolos", "Inserta emojis, flechas, checks (✓) y monedas (₪ €).", ("selector-simbolos",), "Win + .", "emojis simbolos shekel"),

    # Rescate, Discos y Sistema
    ToolItem("chequeo-salud", "Rescate y Sistema", "🩺", "Salud de la PC (CrystalDisk y Carga)", "Horas de uso, salud S.M.A.R.T., batería, carga segura y temperaturas.", ("chequeo-salud",), "", "salud diagnostico crystaldisk smart horas uso bateria carga recalienta temperatura ventilador"),
    ToolItem("config-mouse", "Rescate y Sistema", "🖱️", "Configurar Mouse y Touchpad", "Ajustá rapidez, sensibilidad, rueda, cursor y doble clic fácilmente.", ("config-mouse",), "", "mouse raton touchpad sensibilidad velocidad puntero cursor"),
    ToolItem("estado-sistema", "Rescate y Sistema", "📊", "Estado del Sistema y Limpieza", "RAM, zRAM, temperatura, batería, S.M.A.R.T., SFTP LAN y liberar espacio.", ("estado-sistema",), "", "ram disco smart limpiar sftp"),
    ToolItem("rescate-discos", "Rescate y Sistema", "🛟", "Rescate de Archivos, Discos y Respaldos", "Discos USB, Grsync, Timeshift manual y recuperación PhotoRec/TestDisk.", ("rescate-discos",), "", "discos usb photorec testdisk grsync timeshift"),
    ToolItem("whitelist-manager", "Rescate y Sistema", "🛡️", "LockSuite — Gestor de Lista Blanca", "Habilita servicios, aprueba CDNs bloqueados y revisa reglas (pide clave root).", ("pkexec", "/usr/local/bin/whitelist-manager"), "", "internet lista blanca squid bloqueo"),
    ToolItem("privacidad-mat2", "Rescate y Sistema", "🧹", "Limpiar Metadatos y Corregir Texto", "Borra ubicación/autor oculto (MAT2) y pasa texto Windows-1255 a UTF-8.", ("herramientas-archivos", "--tab", "3"), "", "mat2 exif privacidad hebreo utf8"),
    ToolItem("sha256-check", "Rescate y Sistema", "🔐", "Verificar Huella SHA-256", "Comprueba que un archivo descargado coincida con su firma oficial.", ("sha256-check",), "", "hash sha256 integridad"),
    ToolItem("actualizar-sistema", "Rescate y Sistema", "🔄", "Actualizar Linux-liviano", "Actualiza herramientas, lista blanca y configuraciones sin reinstalar (GitHub o USB).", ("pkexec", "/usr/local/bin/actualizar-sistema"), "", "actualizar update github usb parches version mejoras"),
    ToolItem("paquetes-offline", "Rescate y Sistema", "📦", "Paquetes Sin Internet (.deb)", "Instala .deb locales o genera pedidos USB con apt-offline.", ("paquetes-offline",), "", "deb apt-offline instalar"),
    ToolItem("hardinfo2", "Rescate y Sistema", "🧩", "Información de Hardware (Hardinfo2)", "Detalles completos del procesador, RAM, placa y sensores.", ("hardinfo2",), "", "cpu hardware placa sensores"),
    ToolItem("arandr", "Rescate y Sistema", "🖥️", "Proyector y Segundo Monitor (ARandR)", "Configura pantallas externas o HDMI de forma visual.", ("arandr",), "", "monitor proyector hdmi pantalla"),
]

CATEGORIES = ["Todas", "Buscar y Ordenar", "PDF y Documentos", "Imagen, Video y QR", "Calendario y Notas", "Rescate y Sistema"]


def filter_tools(query: str, category: str = "Todas") -> list[ToolItem]:
    q = query.strip().lower()
    out: list[ToolItem] = []
    for item in TOOL_CATALOG:
        if category != "Todas" and item.category != category:
            continue
        if q:
            blob = f"{item.title} {item.description} {item.category} {item.shortcut} {item.keywords}".lower()
            if q not in blob:
                continue
        out.append(item)
    return out


def _resolve_command(cmd: tuple[str, ...]) -> list[str] | None:
    if not cmd:
        return None
    if cmd[0] == "pkexec" and len(cmd) > 1:
        if shutil.which("pkexec") and (Path(cmd[1]).exists() or shutil.which(cmd[1])):
            return list(cmd)
        return None
    if shutil.which(cmd[0]):
        return list(cmd)
    if cmd[0] == "hardinfo2" and shutil.which("hardinfo"):
        return ["hardinfo", *cmd[1:]]
    if cmd[0] == "gcolor3" and shutil.which("xcolor"):
        return ["xcolor"]
    if cmd[0] == "mtpaint" and shutil.which("drawing"):
        return ["drawing"]
    # Fallback local en repo durante pruebas antes de install.sh
    py_map = {
        "chequeo-salud": TOOLS_DIR / "chequeo_salud.py",
        "config-mouse": TOOLS_DIR / "config_mouse.py",
        "buscador-contenido": TOOLS_DIR / "buscador_contenido.py",
        "herramientas-archivos": TOOLS_DIR / "herramientas_archivos.py",
        "calendario-hebreo": TOOLS_DIR / "calendario_hebreo.py",
        "rescate-discos": TOOLS_DIR / "rescate_discos.py",
        "paquetes-offline": TOOLS_DIR / "paquetes_offline.py",
        "estado-sistema": TOOLS_DIR / "estado_sistema.py",
        "compartir-wifi": TOOLS_DIR / "compartir_wifi.py",
        "selector-simbolos": TOOLS_DIR / "selector_simbolos.py",
        "asistente-local": TOOLS_DIR / "asistente_local.py",
        "sha256-check": TOOLS_DIR / "sha256_check.py",
    }
    if cmd[0] in py_map and py_map[cmd[0]].is_file():
        return [sys.executable, str(py_map[cmd[0]]), *cmd[1:]]
    return None


def launch_gui() -> int:
    root = tk.Tk()
    root.title("Centro de Utilidades — Linux Liviano")
    ui_theme.fit_window(root, 920, 550, min_w=740, min_h=460)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    container = tk.Frame(root, bg=ui_theme.BG_APP)
    container.pack(fill=tk.BOTH, expand=True)

    # Barra lateral oscura estilo LockSuite / Windows 11 Settings
    sidebar = tk.Frame(container, bg=ui_theme.BG_DARK, width=190)
    sidebar.pack(side=tk.LEFT, fill=tk.Y)
    sidebar.pack_propagate(False)

    brand = tk.Frame(sidebar, bg=ui_theme.BG_DARK, padx=14, pady=16)
    brand.pack(fill=tk.X)
    tk.Label(brand, text="🧰 Utilidades", bg=ui_theme.BG_DARK, fg=ui_theme.FG_WHITE, font=(ui_theme.FONT_UI, 13, "bold"), anchor="w").pack(fill=tk.X)
    tk.Label(brand, text="0 MB RAM al cerrar", bg=ui_theme.BG_DARK, fg=ui_theme.FG_SUBTLE, font=(ui_theme.FONT_UI, 8), anchor="w").pack(fill=tk.X, pady=(2, 0))

    current_cat = ["Todas"]
    search_var = tk.StringVar()
    status_var = tk.StringVar(value="Elegí cualquier herramienta para abrirla al instante.")
    nav_btns: dict[str, tk.Button] = {}

    nav_box = tk.Frame(sidebar, bg=ui_theme.BG_DARK, padx=8)
    nav_box.pack(fill=tk.X)

    def select_category(cat: str) -> None:
        current_cat[0] = cat
        for name, btn in nav_btns.items():
            if name == cat:
                btn.configure(bg=ui_theme.BG_PRIMARY, fg=ui_theme.FG_WHITE, font=(ui_theme.FONT_UI, 9, "bold"))
            else:
                btn.configure(bg=ui_theme.BG_DARK, fg=ui_theme.FG_SUBTLE, font=(ui_theme.FONT_UI, 9, "normal"))
        render_cards()

    for cat in CATEGORIES:
        btn = tk.Button(
            nav_box,
            text=cat,
            anchor="w",
            padx=10,
            pady=7,
            bd=0,
            relief=tk.FLAT,
            bg=ui_theme.BG_PRIMARY if cat == "Todas" else ui_theme.BG_DARK,
            fg=ui_theme.FG_WHITE if cat == "Todas" else ui_theme.FG_SUBTLE,
            activebackground=ui_theme.BG_SIDEBAR_CARD,
            activeforeground=ui_theme.FG_WHITE,
            font=(ui_theme.FONT_UI, 9, "bold" if cat == "Todas" else "normal"),
            cursor="hand2",
            command=lambda c=cat: select_category(c),
        )
        btn.pack(fill=tk.X, pady=2)
        nav_btns[cat] = btn

    # Área derecha
    right = tk.Frame(container, bg=ui_theme.BG_APP)
    right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    top_bar = tk.Frame(right, bg=ui_theme.BG_CARD, highlightbackground=ui_theme.BORDER_CARD, highlightthickness=1)
    top_bar.pack(fill=tk.X)
    top_in = tk.Frame(top_bar, bg=ui_theme.BG_CARD, padx=14, pady=10)
    top_in.pack(fill=tk.X)
    tk.Label(top_in, text="🔍", bg=ui_theme.BG_CARD, fg=ui_theme.FG_SUBTLE, font=(ui_theme.FONT_UI, 11)).pack(side=tk.LEFT, padx=(0, 8))
    search_entry = ttk.Entry(top_in, textvariable=search_var, font=(ui_theme.FONT_UI, 10))
    search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=2)

    sv = ui_theme.ScrollableFrame(right, bg=ui_theme.BG_APP)
    sv.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
    grid_host = sv.inner
    current_cols = [2]

    def open_item(item: ToolItem) -> None:
        resolved = _resolve_command(item.cmd)
        if not resolved:
            messagebox.showinfo(
                "Herramienta no disponible aún",
                f"«{item.title}» requiere correr la fase correspondiente del instalador en Debian ({item.cmd[0]}).",
                parent=root,
            )
            return
        subprocess.Popen(resolved, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        status_var.set(f"Abriendo {item.title}...")

    def _compute_cols_and_wrap() -> tuple[int, int, int]:
        cw = sv.canvas.winfo_width()
        if cw <= 1:
            cw = max(root.winfo_width() - 220, 480)
        cols = 2 if cw >= 620 else 1
        card_w = max(210, (cw - (28 if cols == 2 else 24)) // cols)
        title_wrap = max(110, card_w - 150)
        desc_wrap = max(140, card_w - 56)
        return cols, title_wrap, desc_wrap

    def render_cards(*_args: object) -> None:
        cols, title_wrap, desc_wrap = _compute_cols_and_wrap()
        current_cols[0] = cols
        for child in grid_host.winfo_children():
            child.destroy()
        for c_idx in range(2):
            grid_host.columnconfigure(c_idx, weight=1 if c_idx < cols else 0, uniform="col" if c_idx < cols else "")
        items = filter_tools(search_var.get(), current_cat[0])
        if not items:
            tk.Label(grid_host, text="No se encontraron herramientas para esa búsqueda.", bg=ui_theme.BG_APP, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 10)).grid(row=0, column=0, columnspan=cols, pady=30)
            return
        for idx, item in enumerate(items):
            r, c = divmod(idx, cols)
            card, inner = ui_theme.make_card(grid_host, padx=12, pady=10)
            pad_x = ((0, 6) if c == 0 else (6, 0)) if cols == 2 else (0, 2)
            card.grid(row=r, column=c, sticky="nsew", padx=pad_x, pady=(0, 8))

            top = tk.Frame(inner, bg=ui_theme.BG_CARD)
            top.pack(fill=tk.X)
            tk.Label(top, text=item.icon, bg=ui_theme.BG_CARD, font=(ui_theme.FONT_UI, 12)).pack(side=tk.LEFT, padx=(0, 6))
            tk.Label(top, text=item.title, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w", wraplength=title_wrap, justify=tk.LEFT).pack(side=tk.LEFT, fill=tk.X, expand=True)
            if item.shortcut:
                tk.Label(top, text=item.shortcut, bg=ui_theme.BG_INFO_SOFT, fg=ui_theme.FG_INFO, font=(ui_theme.FONT_MONO, 7, "bold"), padx=5, pady=2).pack(side=tk.RIGHT)

            tk.Label(inner, text=item.description, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=desc_wrap, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(5, 8))
            tk.Frame(inner, bg=ui_theme.BG_CARD).pack(fill=tk.BOTH, expand=True)
            bot = tk.Frame(inner, bg=ui_theme.BG_CARD)
            bot.pack(fill=tk.X)
            tk.Label(bot, text=item.category, bg=ui_theme.BG_CARD, fg=ui_theme.FG_SUBTLE, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
            ui_theme.make_button(bot, "Abrir", lambda it=item: open_item(it), variant="primary", padx=10, pady=3, font_size=8).pack(side=tk.RIGHT)

    search_after = [None]
    resize_after = [None]

    def schedule_render(*_args: object) -> None:
        if search_after[0] is not None:
            try:
                root.after_cancel(search_after[0])
            except tk.TclError:
                pass
        search_after[0] = root.after(100, render_cards)

    def _on_canvas_resize(event: tk.Event) -> None:
        new_cols = 2 if event.width >= 620 else 1
        if new_cols != current_cols[0]:
            if resize_after[0] is not None:
                try:
                    root.after_cancel(resize_after[0])
                except tk.TclError:
                    pass
            resize_after[0] = root.after(80, render_cards)

    sv.canvas.bind("<Configure>", _on_canvas_resize, add="+")
    search_var.trace_add("write", schedule_render)

    footer = tk.Frame(right, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    root.update_idletasks()
    render_cards()
    search_entry.focus_set()
    root.bind("<Escape>", lambda _e: root.destroy())
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Centro de Utilidades estilo Windows.")
    parser.add_argument("--list", action="store_true", help="Listar catálogo por consola")
    args = parser.parse_args(argv)
    if args.list:
        for t in TOOL_CATALOG:
            print(f"{t.category}\t{t.title}\t{' '.join(t.cmd)}")
        return 0
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
