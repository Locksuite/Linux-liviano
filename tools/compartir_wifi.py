#!/usr/bin/env python3
"""Centro Wi-Fi y QR Offline: compartir en LAN, generar y leer códigos QR (0 MB en reposo)."""

from __future__ import annotations

import argparse
from functools import partial
import http.server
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


def detect_lan_ip() -> str:
    if shutil.which("ip"):
        try:
            proc = subprocess.run(
                ["ip", "-4", "-o", "addr", "show", "scope", "global"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            for line in proc.stdout.splitlines():
                parts = line.split()
                if "inet" in parts:
                    idx = parts.index("inet")
                    if idx + 1 < len(parts):
                        return parts[idx + 1].split("/", 1)[0]
        except (OSError, subprocess.SubprocessError):
            pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("192.168.1.1", 80))
            return str(sock.getsockname()[0])
    except OSError:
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


class QuietReadOnlyHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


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
    root.geometry("560x620")
    root.minsize(480, 540)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Centro Wi-Fi y Códigos QR",
        "Pasá archivos sin cables al celular, creá o leé códigos QR 100% offline",
        icon="📶",
    )

    status_var = tk.StringVar(value="Listo.")

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=14, pady=(12, 8))

    tab_wifi = tk.Frame(nb, bg=ui_theme.BG_APP, padx=10, pady=10)
    tab_qr = tk.Frame(nb, bg=ui_theme.BG_APP, padx=10, pady=10)
    tab_read = tk.Frame(nb, bg=ui_theme.BG_APP, padx=10, pady=10)
    nb.add(tab_wifi, text="📡 Compartir por Wi-Fi")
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
    url_row.pack(fill=tk.X, pady=(0, 10))
    ttk.Entry(url_row, textvariable=url_var, state="readonly", font=(ui_theme.FONT_MONO, 9)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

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
        serve_dir, _ = build_share_target(target, lan_ip, preferred_port)
        handler = partial(QuietReadOnlyHandler, directory=str(serve_dir))

        bound_port = preferred_port
        try:
            srv = ReusableTCPServer(("0.0.0.0", preferred_port), handler)
        except OSError:
            srv = ReusableTCPServer(("0.0.0.0", 0), handler)
            bound_port = srv.server_address[1]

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
    ui_theme.make_button(btn_row, "📁 Elegir Carpeta...", pick_folder, variant="secondary").pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(btn_row, "📄 Elegir Archivo...", pick_file, variant="secondary").pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(btn_row, "▶ Iniciar / Reiniciar", start_sharing, variant="success").pack(side=tk.RIGHT)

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
    ui_theme.make_button(qr_btns, "Generar QR", make_text_qr, variant="primary").pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(qr_btns, "📶 QR de Red Wi-Fi...", fill_wifi_qr, variant="secondary").pack(side=tk.LEFT)
    ui_theme.make_button(qr_btns, "💾 Guardar PNG...", save_text_qr, variant="success").pack(side=tk.RIGHT)

    # --- Pestaña 3: Leer QR desde pantalla, imagen o cámara ---
    card3, in3 = ui_theme.make_card(tab_read, padx=14, pady=12)
    card3.pack(fill=tk.BOTH, expand=True)

    tk.Label(in3, text="Decodificar QR o código de barras sin internet:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    tk.Label(in3, text="Podés capturar un QR de la pantalla, abrir una imagen o usar la cámara web.", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w", pady=(2, 10))

    read_btns = tk.Frame(in3, bg=ui_theme.BG_CARD)
    read_btns.pack(fill=tk.X, pady=(0, 10))

    decoded_txt = tk.Text(in3, height=9, font=(ui_theme.FONT_UI, 10), bg=ui_theme.BG_PAGE, fg=ui_theme.FG_TITLE, wrap=tk.WORD, bd=1, relief=tk.SOLID)
    decoded_txt.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

    read_actions = tk.Frame(in3, bg=ui_theme.BG_CARD)
    read_actions.pack(fill=tk.X)
    open_url_btn = ui_theme.make_button(read_actions, "🌐 Abrir enlace en navegador", lambda: open_decoded_url(), variant="primary")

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
        status_var.set("Abriendo cámara QR (cerrá la ventana de cámara al terminar)...")
        root.update_idletasks()
        try:
            proc = subprocess.run(["zbarcam", "--raw", "-1"], capture_output=True, text=True, check=False, timeout=45)
            out = (proc.stdout or "").strip()
            if out:
                set_decoded_result(True, out)
            else:
                set_decoded_result(False, "No se capturó ningún QR desde la cámara.")
        except (OSError, subprocess.SubprocessError) as exc:
            set_decoded_result(False, f"No se pudo abrir la cámara: {exc}")

    ui_theme.make_button(read_btns, "📷 Capturar de pantalla", read_from_screen, variant="primary").pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(read_btns, "🖼️ Abrir imagen...", lambda: read_from_image(None), variant="secondary").pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(read_btns, "🎥 Cámara", read_from_camera, variant="secondary").pack(side=tk.LEFT)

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
    bottom.pack(fill=tk.X)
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
