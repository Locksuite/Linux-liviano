#!/usr/bin/env python3
"""Centro Wi-Fi y QR Offline: compartir en LAN, generar y leer códigos QR (0 MB en reposo)."""

from __future__ import annotations

import argparse
from functools import partial
import html
import http.server
import io
import ipaddress
import os
from pathlib import Path
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import urllib.parse

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


def is_lan_ip(ip_str: str) -> bool:
    """Devuelve True únicamente para direcciones IP locales (loopback, privadas RFC1918/ULA o link-local)."""
    clean = ip_str.strip().strip("[]").split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(clean)
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return bool(addr.is_loopback or addr.is_private or addr.is_link_local)


def detect_lan_ip() -> str:
    if shutil.which("ip"):
        # 1. Priorizar la IP origen que Linux usa para salir hacia la red local
        try:
            proc_rt = subprocess.run(
                ["ip", "-4", "route", "get", "192.168.1.1"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            tokens = proc_rt.stdout.split()
            if "src" in tokens:
                src_ip = tokens[tokens.index("src") + 1]
                if is_lan_ip(src_ip) and not src_ip.startswith("127."):
                    return src_ip
        except (OSError, subprocess.SubprocessError, IndexError):
            pass

        # 2. Listar interfaces globales omitiendo puentes virtuales comunes
        try:
            proc = subprocess.run(
                ["ip", "-4", "-o", "addr", "show", "scope", "global"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            fallback_ip = ""
            for line in proc.stdout.splitlines():
                parts = line.split()
                if "inet" not in parts or len(parts) < 2:
                    continue
                iface = parts[1]
                idx = parts.index("inet")
                if idx + 1 >= len(parts):
                    continue
                cand = parts[idx + 1].split("/", 1)[0]
                if not is_lan_ip(cand) or cand.startswith("127."):
                    continue
                if not iface.startswith(("docker", "virbr", "veth", "tun", "tap", "br-")):
                    return cand
                if not fallback_ip:
                    fallback_ip = cand
            if fallback_ip:
                return fallback_ip
        except (OSError, subprocess.SubprocessError):
            pass

    for probe in ("192.168.1.1", "10.0.0.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(0.2)
                sock.connect((probe, 80))
                cand = str(sock.getsockname()[0])
                if is_lan_ip(cand) and not cand.startswith("127."):
                    return cand
        except OSError:
            continue
    return "127.0.0.1"


def build_share_target(target_path: Path, ip_addr: str, port: int) -> tuple[Path, str]:
    resolved = target_path.resolve()
    if resolved.is_file():
        serve_dir = resolved.parent
        url = f"http://{ip_addr}:{port}/{urllib.parse.quote(resolved.name)}"
    else:
        serve_dir = resolved
        url = f"http://{ip_addr}:{port}/"
    return serve_dir, url


class RestrictedShareHandler(http.server.SimpleHTTPRequestHandler):
    """Servidor HTTP de solo lectura restringido a LAN, sin dotfiles ni escapes por symlink."""

    def __init__(
        self,
        *args: object,
        directory: str | None = None,
        single_file: Path | None = None,
        **kwargs: object,
    ) -> None:
        self.single_file = single_file.resolve() if single_file is not None else None
        super().__init__(*args, directory=directory, **kwargs)  # type: ignore[arg-type]

    def log_message(self, format: str, *args: object) -> None:
        return

    def _deny(self, code: int, msg: str) -> None:
        self.send_error(code, msg)

    def _validate_request_access(self) -> bool:
        client_ip = self.client_address[0] if self.client_address else ""
        if not is_lan_ip(client_ip):
            self._deny(403, "Acceso permitido unicamente desde la red local (LAN).")
            return False

        raw_path = urllib.parse.urlsplit(self.path).path
        decoded = urllib.parse.unquote(raw_path)
        parts = [p for p in decoded.split("/") if p]

        if any(p.startswith(".") or p == ".." for p in parts):
            self._deny(403, "Acceso denegado a archivos o carpetas ocultos.")
            return False

        if self.single_file is not None:
            if len(parts) != 1 or parts[0] != self.single_file.name:
                self._deny(403, "Solo se encuentra compartido el archivo seleccionado.")
                return False

        base_dir = Path(self.directory).resolve()
        local_fs = Path(self.translate_path(self.path))
        try:
            resolved = local_fs.resolve()
        except OSError:
            self._deny(403, "Ruta invalida.")
            return False
        if not (resolved == base_dir or resolved.is_relative_to(base_dir)):
            self._deny(403, "Acceso denegado fuera de la carpeta compartida.")
            return False
        return True

    def do_GET(self) -> None:
        if not self._validate_request_access():
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if not self._validate_request_access():
            return
        super().do_HEAD()

    def do_POST(self) -> None:
        self._deny(405, "Solo lectura.")

    def do_PUT(self) -> None:
        self._deny(405, "Solo lectura.")

    def do_DELETE(self) -> None:
        self._deny(405, "Solo lectura.")

    def list_directory(self, path: str | os.PathLike[str]):  # type: ignore[override]
        if self.single_file is not None:
            self._deny(403, "Listado de carpeta deshabilitado.")
            return None
        try:
            entries = sorted(Path(path).iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            self._deny(404, "No se puede listar la carpeta.")
            return None

        base_dir = Path(self.directory).resolve()
        disp = html.escape(urllib.parse.unquote(urllib.parse.urlsplit(self.path).path) or "/")
        rows: list[str] = []
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                if not entry.resolve().is_relative_to(base_dir):
                    continue
            except OSError:
                continue
            name_disp = entry.name + ("/" if entry.is_dir() else "")
            href = urllib.parse.quote(entry.name) + ("/" if entry.is_dir() else "")
            rows.append(f'<li><a href="{href}">{html.escape(name_disp)}</a></li>')

        body = (
            "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
            f"<title>Compartido Wi-Fi: {disp}</title>"
            "<style>body{font-family:system-ui,sans-serif;max-width:720px;margin:24px auto;padding:0 16px;color:#0f172a}"
            "li{margin:6px 0}a{color:#2563eb;text-decoration:none}a:hover{text-decoration:underline}</style></head>"
            f"<body><h2>Archivos compartidos ({disp})</h2><ul>{''.join(rows) or '<li>(Carpeta vacía)</li>'}</ul></body></html>"
        ).encode("utf-8", "surrogateescape")
        buf = io.BytesIO(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return buf


QuietReadOnlyHandler = RestrictedShareHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def render_qr_png(payload: str, out_png: Path) -> bool:
    if not shutil.which("qrencode"):
        return False
    proc = subprocess.run(
        ["qrencode", "-s", "6", "-m", "2", "-o", str(out_png), payload],
        capture_output=True,
        check=False,
        timeout=5,
    )
    return proc.returncode == 0 and out_png.is_file()


def decode_qr_image(image_path: Path) -> tuple[bool, str]:
    """Decodifica códigos QR o barras desde una imagen usando zbarimg."""
    if not image_path.is_file():
        return False, f"No se encontró el archivo: {image_path}"
    if not shutil.which("zbarimg"):
        return False, "Falta instalar 'zbar-tools' (zbarimg)."
    try:
        proc = subprocess.run(
            ["zbarimg", "-q", "--raw", str(image_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=10,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and out:
            return True, out
        return False, "No se detectó ningún código QR ni de barras en la imagen."
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Error leyendo QR: {exc}"


def build_wifi_qr_payload(ssid: str, password: str, security: str = "WPA") -> str:
    """Construye el formato estándar WIFI:T:WPA;S:...;P:...;; para generar QR de Wi-Fi."""
    def _esc(val: str) -> str:
        return val.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace(":", "\\:")

    sec = security if security in ("WPA", "WEP", "nopass") else "WPA"
    if sec == "nopass":
        return f"WIFI:T:nopass;S:{_esc(ssid)};;"
    return f"WIFI:T:{sec};S:{_esc(ssid)};P:{_esc(password)};;"


def launch_gui(
    initial_path: str | None = None,
    preferred_port: int = 8088,
    initial_tab: int = 0,
    initial_qr_image: str | None = None,
) -> int:
    root = tk.Tk()
    root.title("Centro Wi-Fi y Códigos QR — Linux Liviano")
    ui_theme.fit_window(root, 580, 550, min_w=495, min_h=475)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Centro Wi-Fi y Códigos QR",
        "Compartí archivos en LAN, creá o leé QR offline",
        icon="📶",
    )

    status_var = tk.StringVar(value="Listo.")

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=12, pady=(10, 6))

    tab_wifi = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    tab_qr = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    tab_read = tk.Frame(nb, bg=ui_theme.BG_APP, padx=8, pady=8)
    nb.add(tab_wifi, text="📡 Wi-Fi LAN")
    nb.add(tab_qr, text="➕ Crear QR")
    nb.add(tab_read, text="📷 Leer QR")

    server_lock = threading.Lock()
    active_server: ReusableTCPServer | None = None
    tmp_dir = Path(tempfile.mkdtemp(prefix="compartir-wifi-"))
    wifi_qr_photo: tk.PhotoImage | None = None
    text_qr_photo: tk.PhotoImage | None = None

    def stop_server() -> None:
        nonlocal active_server
        with server_lock:
            if active_server is not None:
                try:
                    active_server.shutdown()
                    active_server.server_close()
                except OSError:
                    pass
                active_server = None

    # --- Pestaña 1: Compartir archivo o carpeta ---
    path_var = tk.StringVar(value=initial_path or str(Path.home()))
    url_var = tk.StringVar(value="(Servidor detenido)")
    srv_badge_var = tk.StringVar(value="● Servidor detenido")

    card1, in1 = ui_theme.make_card(tab_wifi, padx=14, pady=12)
    card1.pack(fill=tk.BOTH, expand=True)

    top_row1 = tk.Frame(in1, bg=ui_theme.BG_CARD)
    top_row1.pack(fill=tk.X, pady=(0, 6))
    tk.Label(top_row1, text="Carpeta o archivo (solo lectura):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT)
    srv_badge = tk.Label(top_row1, textvariable=srv_badge_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8, "bold"), padx=8, pady=2)
    srv_badge.pack(side=tk.RIGHT)

    path_row = tk.Frame(in1, bg=ui_theme.BG_CARD)
    path_row.pack(fill=tk.X, pady=(0, 8))
    ttk.Entry(path_row, textvariable=path_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    qr_box1 = tk.Frame(in1, bg=ui_theme.BG_PAGE, highlightbackground=ui_theme.BORDER_CARD, highlightthickness=1)
    qr_box1.pack(fill=tk.BOTH, expand=True, pady=(4, 10))
    wifi_qr_label = tk.Label(qr_box1, text="Elegí una carpeta o archivo para generar el enlace y código QR.", bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9))
    wifi_qr_label.pack(expand=True, pady=10)

    url_row = tk.Frame(in1, bg=ui_theme.BG_CARD)
    url_row.pack(fill=tk.X, pady=(0, 6))
    ttk.Entry(url_row, textvariable=url_var, state="readonly", font=(ui_theme.FONT_MONO, 9)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    tk.Label(
        in1,
        text="🔒 Solo red local Wi-Fi (puertos 8088-8090). Bloqueado en internet por firewall.",
        bg=ui_theme.BG_CARD,
        fg=ui_theme.FG_MUTED,
        font=(ui_theme.FONT_UI, 8),
        anchor="w",
        wraplength=390,
        justify=tk.LEFT,
    ).pack(fill=tk.X, pady=(0, 8))

    def copy_url() -> None:
        val = url_var.get()
        if val.startswith("http"):
            ui_theme.copy_clipboard(val, root)
            status_var.set("✓ Enlace copiado al portapapeles.")

    ui_theme.make_button(url_row, "📋 Copiar link", copy_url, variant="primary", padx=10, pady=4, font_size=8).pack(side=tk.RIGHT)

    def start_sharing() -> None:
        nonlocal active_server, wifi_qr_photo
        target = Path(path_var.get().strip())
        if not target.exists():
            messagebox.showerror("Ruta inválida", f"No existe: {target}", parent=root)
            return
        stop_server()

        lan_ip = detect_lan_ip()
        if lan_ip == "127.0.0.1":
            messagebox.showwarning(
                "Sin red Wi-Fi/LAN activa",
                "No se detectó una dirección IP local (Wi-Fi o cable).\n"
                "Conectate a la misma red Wi-Fi que tu celular e intentá de nuevo.",
                parent=root,
            )
            return

        single_file = target.resolve() if target.is_file() else None
        serve_dir, _ = build_share_target(target, lan_ip, preferred_port)
        handler = partial(RestrictedShareHandler, directory=str(serve_dir), single_file=single_file)

        candidate_ports = (8088, 8089, 8090) if preferred_port == 8088 else (preferred_port,)
        srv: ReusableTCPServer | None = None
        bound_port = preferred_port
        last_exc: OSError | None = None
        for cand_port in candidate_ports:
            try:
                srv = ReusableTCPServer(("0.0.0.0", cand_port), handler)
                bound_port = srv.server_address[1] if cand_port == 0 else cand_port
                break
            except OSError as exc:
                last_exc = exc

        if srv is None:
            ports_desc = "8088-8090" if preferred_port == 8088 else str(preferred_port)
            messagebox.showwarning(
                f"Puerto {ports_desc} ocupado",
                f"El puerto LAN {ports_desc} ya está en uso (por ejemplo, en otra ventana abierta de Compartir Wi-Fi).\n\n"
                f"Cerrá la otra instancia para que el firewall permita la conexión desde el celular.\n({last_exc})",
                parent=root,
            )
            return

        _, url = build_share_target(target, lan_ip, bound_port)
        with server_lock:
            active_server = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url_var.set(url)
        srv_badge_var.set(f"● Activo en puerto {bound_port}")
        srv_badge.configure(bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_OK)

        png_path = tmp_dir / "wifi-qr.png"
        if render_qr_png(url, png_path):
            wifi_qr_photo = tk.PhotoImage(file=str(png_path))
            wifi_qr_label.configure(image=wifi_qr_photo, text="")
        else:
            wifi_qr_label.configure(image="", text=f"Escaneá o abrí esta dirección en tu celular:\n\n{url}")
        status_var.set("Compartiendo en red local (solo lectura). Se detiene al cerrar esta ventana.")

    def pick_folder() -> None:
        d = filedialog.askdirectory(initialdir=path_var.get() or str(Path.home()), parent=root)
        if d:
            path_var.set(d)
            start_sharing()

    def pick_file() -> None:
        f = filedialog.askopenfilename(initialdir=str(Path.home()), parent=root)
        if f:
            path_var.set(f)
            start_sharing()

    btn_row = tk.Frame(in1, bg=ui_theme.BG_CARD)
    btn_row.pack(fill=tk.X)
    ui_theme.make_button(btn_row, "📁 Carpeta...", pick_folder, variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(btn_row, "📄 Archivo...", pick_file, variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(btn_row, "▶ Iniciar", start_sharing, variant="success", padx=10, pady=4, font_size=8).pack(side=tk.RIGHT)

    # --- Pestaña 2: Crear QR offline ---
    card2, in2 = ui_theme.make_card(tab_qr, padx=14, pady=12)
    card2.pack(fill=tk.BOTH, expand=True)

    qr_text_var = tk.StringVar()
    tk.Label(in2, text="Texto, enlace o datos para convertir a código QR:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    ttk.Entry(in2, textvariable=qr_text_var, font=(ui_theme.FONT_UI, 10)).pack(fill=tk.X, pady=(4, 8))

    def fill_wifi_qr() -> None:
        dlg = tk.Toplevel(root)
        dlg.title("QR para conectarse al Wi-Fi")
        dlg.geometry("360x230")
        dlg.resizable(False, False)
        dlg.configure(bg=ui_theme.BG_APP)
        dlg.transient(root)
        dlg.grab_set()
        box = tk.Frame(dlg, bg=ui_theme.BG_APP, padx=16, pady=14)
        box.pack(fill=tk.BOTH, expand=True)
        ssid_v = tk.StringVar()
        pass_v = tk.StringVar()
        tk.Label(box, text="Nombre de la red Wi-Fi (SSID):", bg=ui_theme.BG_APP, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
        ttk.Entry(box, textvariable=ssid_v).pack(fill=tk.X, pady=(3, 10))
        tk.Label(box, text="Contraseña del Wi-Fi:", bg=ui_theme.BG_APP, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
        ttk.Entry(box, textvariable=pass_v).pack(fill=tk.X, pady=(3, 14))

        def apply_w() -> None:
            if not ssid_v.get().strip():
                return
            qr_text_var.set(build_wifi_qr_payload(ssid_v.get().strip(), pass_v.get(), "WPA" if pass_v.get() else "nopass"))
            dlg.destroy()
            make_text_qr()

        btns_w = tk.Frame(box, bg=ui_theme.BG_APP)
        btns_w.pack(fill=tk.X)
        ui_theme.make_button(btns_w, "Cancelar", dlg.destroy, variant="secondary").pack(side=tk.RIGHT)
        ui_theme.make_button(btns_w, "Generar QR Wi-Fi", apply_w, variant="primary").pack(side=tk.RIGHT, padx=(0, 8))

    qr_box2 = tk.Frame(in2, bg=ui_theme.BG_PAGE, highlightbackground=ui_theme.BORDER_CARD, highlightthickness=1)
    qr_box2.pack(fill=tk.BOTH, expand=True, pady=(4, 10))
    text_qr_label = tk.Label(qr_box2, text="Escribí arriba y tocá Generar QR.", bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9))
    text_qr_label.pack(expand=True, pady=10)

    def make_text_qr() -> None:
        nonlocal text_qr_photo
        payload = qr_text_var.get().strip()
        if not payload:
            return
        png_path = tmp_dir / "text-qr.png"
        if render_qr_png(payload, png_path):
            text_qr_photo = tk.PhotoImage(file=str(png_path))
            text_qr_label.configure(image=text_qr_photo, text="")
            status_var.set("✓ Código QR generado offline.")
        else:
            messagebox.showwarning("Falta qrencode", "Instalá el paquete 'qrencode' para ver el QR.", parent=root)

    def save_text_qr() -> None:
        png_path = tmp_dir / "text-qr.png"
        if not png_path.is_file():
            make_text_qr()
        if not png_path.is_file():
            return
        dst = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")], parent=root)
        if dst:
            shutil.copy2(png_path, dst)
            status_var.set(f"✓ QR guardado en {dst}")

    qr_btns = tk.Frame(in2, bg=ui_theme.BG_CARD)
    qr_btns.pack(fill=tk.X)
    ui_theme.make_button(qr_btns, "Generar QR", make_text_qr, variant="primary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(qr_btns, "📶 QR Wi-Fi", fill_wifi_qr, variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT)
    ui_theme.make_button(qr_btns, "💾 Guardar", save_text_qr, variant="success", padx=8, pady=4, font_size=8).pack(side=tk.RIGHT)

    # --- Pestaña 3: Leer QR desde pantalla, imagen o cámara ---
    card3, in3 = ui_theme.make_card(tab_read, padx=12, pady=10)
    card3.pack(fill=tk.BOTH, expand=True)

    tk.Label(in3, text="Decodificar QR o código de barras sin internet:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    tk.Label(in3, text="Podés capturar un QR de la pantalla, abrir una imagen o usar la cámara web.", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=390, justify=tk.LEFT).pack(anchor="w", pady=(2, 8))

    read_btns = tk.Frame(in3, bg=ui_theme.BG_CARD)
    read_btns.pack(fill=tk.X, pady=(0, 8))

    decoded_txt = tk.Text(in3, width=40, height=7, font=(ui_theme.FONT_UI, 10), bg=ui_theme.BG_PAGE, fg=ui_theme.FG_TITLE, wrap=tk.WORD, bd=1, relief=tk.SOLID)
    ui_theme.attach_scrollbars(in3, decoded_txt).pack(fill=tk.BOTH, expand=True, pady=(0, 8))

    read_actions = tk.Frame(in3, bg=ui_theme.BG_CARD)
    read_actions.pack(fill=tk.X)
    open_url_btn = ui_theme.make_button(read_actions, "🌐 Abrir enlace", lambda: open_decoded_url(), variant="primary", padx=8, pady=4, font_size=8)

    def set_decoded_result(ok: bool, text: str) -> None:
        decoded_txt.delete("1.0", tk.END)
        decoded_txt.insert("1.0", text)
        open_url_btn.pack_forget()
        if ok:
            ui_theme.copy_clipboard(text, root)
            status_var.set("✓ Código QR leído y copiado al portapapeles.")
            first_line = text.splitlines()[0].strip()
            if first_line.startswith(("http://", "https://")):
                open_url_btn.pack(side=tk.RIGHT)
        else:
            status_var.set(text)

    def open_decoded_url() -> None:
        first_line = decoded_txt.get("1.0", "end-1c").strip().splitlines()[0].strip()
        if first_line.startswith(("http://", "https://")):
            ui_theme.open_with_desktop(first_line)

    def read_from_image(img_path: Path | None = None) -> None:
        chosen = img_path
        if chosen is None:
            raw = filedialog.askopenfilename(
                title="Elegir imagen con código QR",
                initialdir=str(Path.home()),
                filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Todos", "*.*")],
                parent=root,
            )
            if not raw:
                return
            chosen = Path(raw)
        ok, res = decode_qr_image(chosen)
        set_decoded_result(ok, res)

    def read_from_screen() -> None:
        if not shutil.which("xfce4-screenshooter"):
            messagebox.showwarning("Falta screenshooter", "No se encontró xfce4-screenshooter.", parent=root)
            return
        cap = tmp_dir / "qr-screen.png"
        cap.unlink(missing_ok=True)
        root.withdraw()
        root.update()
        try:
            subprocess.run(["xfce4-screenshooter", "-r", "-s", str(cap)], check=False, timeout=45)
        finally:
            root.deiconify()
        if cap.is_file() and cap.stat().st_size > 0:
            ok, res = decode_qr_image(cap)
            set_decoded_result(ok, res)

    def read_from_camera() -> None:
        if not shutil.which("zbarcam"):
            messagebox.showwarning("Falta zbarcam", "Instalá 'zbar-tools' para leer QR con la cámara.", parent=root)
            return
        if not any(Path("/dev").glob("video*")):
            set_decoded_result(False, "No se detectó ninguna cámara web (/dev/video*).")
            return
        status_var.set("Abriendo cámara QR (cerrá la ventana de cámara al terminar)...")

        def worker() -> None:
            try:
                proc = subprocess.run(
                    ["zbarcam", "--raw", "--oneshot"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    timeout=45,
                )
                out = (proc.stdout or "").strip()
                res_pair = (True, out) if out else (False, "No se capturó ningún QR desde la cámara.")
            except (OSError, subprocess.SubprocessError) as exc:
                res_pair = (False, f"No se pudo abrir la cámara: {exc}")
            try:
                root.after(0, lambda: set_decoded_result(res_pair[0], res_pair[1]))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    ui_theme.make_button(read_btns, "📷 Pantalla", read_from_screen, variant="primary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(read_btns, "🖼️ Imagen...", lambda: read_from_image(None), variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(read_btns, "🎥 Cámara", read_from_camera, variant="secondary", padx=8, pady=4, font_size=8).pack(side=tk.LEFT)

    ui_theme.make_button(
        read_actions,
        "📋 Copiar resultado",
        lambda: ui_theme.copy_clipboard(decoded_txt.get("1.0", "end-1c").strip(), root),
        variant="secondary",
    ).pack(side=tk.LEFT)

    def on_close() -> None:
        stop_server()
        shutil.rmtree(tmp_dir, ignore_errors=True)
        root.destroy()

    bottom = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=8)
    bottom.pack(fill=tk.X, side=tk.BOTTOM, before=nb)
    tk.Label(bottom, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
    ui_theme.make_button(bottom, "Detener y cerrar", on_close, variant="secondary", padx=12, pady=5).pack(side=tk.RIGHT)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.bind("<Escape>", lambda _e: on_close())

    if 0 <= initial_tab <= 2:
        nb.select(initial_tab)
    if initial_qr_image and Path(initial_qr_image).is_file():
        nb.select(2)
        read_from_image(Path(initial_qr_image))
    elif initial_path and Path(initial_path).exists():
        start_sharing()

    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compartir carpeta/archivo en Wi-Fi y centro QR offline.")
    parser.add_argument("target", nargs="?", help="Archivo o carpeta a compartir")
    parser.add_argument("--port", type=int, default=8088, help="Puerto LAN preferido (default: 8088)")
    parser.add_argument("--leer-qr", dest="leer_qr", metavar="IMAGEN", help="Abre directamente la pestaña Leer QR")
    parser.add_argument("--tab", type=int, default=0, help="Pestaña inicial (0=Wi-Fi, 1=Crear QR, 2=Leer QR)")
    args = parser.parse_args(argv)
    return launch_gui(
        initial_path=args.target,
        preferred_port=args.port,
        initial_tab=2 if args.leer_qr else args.tab,
        initial_qr_image=args.leer_qr,
    )


if __name__ == "__main__":
    raise SystemExit(main())
