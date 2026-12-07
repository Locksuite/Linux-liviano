#!/usr/bin/env python3
"""Compartir archivos/carpetas por Wi-Fi (solo lectura) y generar QR offline (0 MB en reposo)."""

from __future__ import annotations

import argparse
from functools import partial
import http.server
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


def launch_gui(initial_path: str | None = None, preferred_port: int = 8088) -> int:
    root = tk.Tk()
    root.title("Compartir por Wi-Fi y QR Offline")
    root.geometry("460x520")
    root.minsize(420, 480)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    nb = ttk.Notebook(root)
    nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    tab_wifi = ttk.Frame(nb, padding=10)
    tab_qr = ttk.Frame(nb, padding=10)
    nb.add(tab_wifi, text="Compartir en Wi-Fi")
    nb.add(tab_qr, text="Generar QR de Texto")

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

    ttk.Label(tab_wifi, text="Carpeta o archivo a compartir (solo lectura):", font=("Sans", 9, "bold")).pack(
        anchor=tk.W
    )
    path_row = ttk.Frame(tab_wifi)
    path_row.pack(fill=tk.X, pady=(4, 8))
    ttk.Entry(path_row, textvariable=path_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    wifi_qr_label = ttk.Label(tab_wifi, text="Elegí una carpeta o archivo y tocá Iniciar.", anchor=tk.CENTER)
    wifi_qr_label.pack(pady=10, expand=True)

    url_row = ttk.Frame(tab_wifi)
    url_row.pack(fill=tk.X, pady=(0, 8))
    ttk.Entry(url_row, textvariable=url_var, state="readonly").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    def copy_url() -> None:
        val = url_var.get()
        if val.startswith("http"):
            root.clipboard_clear()
            root.clipboard_append(val)

    ttk.Button(url_row, text="Copiar link", command=copy_url).pack(side=tk.RIGHT)

    def start_sharing() -> None:
        nonlocal active_server, wifi_qr_photo
        target = Path(path_var.get().strip())
        if not target.exists():
            messagebox.showerror("Ruta inválida", f"No existe: {target}")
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

        png_path = tmp_dir / "wifi-qr.png"
        if render_qr_png(url, png_path):
            wifi_qr_photo = tk.PhotoImage(file=str(png_path))
            wifi_qr_label.configure(image=wifi_qr_photo, text="")
        else:
            wifi_qr_label.configure(image="", text=f"Escaneá o abrí esta dirección en tu celular:\n\n{url}")

    def pick_folder() -> None:
        d = filedialog.askdirectory(initialdir=path_var.get() or str(Path.home()))
        if d:
            path_var.set(d)
            start_sharing()

    def pick_file() -> None:
        f = filedialog.askopenfilename(initialdir=str(Path.home()))
        if f:
            path_var.set(f)
            start_sharing()

    btn_row = ttk.Frame(tab_wifi)
    btn_row.pack(fill=tk.X)
    ttk.Button(btn_row, text="Carpeta...", command=pick_folder).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Button(btn_row, text="Archivo...", command=pick_file).pack(side=tk.LEFT, padx=(0, 4))
    ttk.Button(btn_row, text="Iniciar / Reiniciar", command=start_sharing).pack(side=tk.RIGHT)

    # --- Pestaña 2: Generar QR offline ---
    qr_text_var = tk.StringVar()
    ttk.Label(tab_qr, text="Texto, enlace o clave para convertir a QR:", font=("Sans", 9, "bold")).pack(anchor=tk.W)
    ttk.Entry(tab_qr, textvariable=qr_text_var).pack(fill=tk.X, pady=(4, 8))
    text_qr_label = ttk.Label(tab_qr, text="Escribí arriba y tocá Generar QR.", anchor=tk.CENTER)
    text_qr_label.pack(pady=10, expand=True)

    def make_text_qr() -> None:
        nonlocal text_qr_photo
        payload = qr_text_var.get().strip()
        if not payload:
            return
        png_path = tmp_dir / "text-qr.png"
        if render_qr_png(payload, png_path):
            text_qr_photo = tk.PhotoImage(file=str(png_path))
            text_qr_label.configure(image=text_qr_photo, text="")
        else:
            messagebox.showwarning("Falta qrencode", "Instalá el paquete 'qrencode' para ver el QR.")

    def save_text_qr() -> None:
        png_path = tmp_dir / "text-qr.png"
        if not png_path.is_file():
            make_text_qr()
        if not png_path.is_file():
            return
        dst = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if dst:
            shutil.copy2(png_path, dst)

    qr_btns = ttk.Frame(tab_qr)
    qr_btns.pack(fill=tk.X)
    ttk.Button(qr_btns, text="Generar QR", command=make_text_qr).pack(side=tk.LEFT)
    ttk.Button(qr_btns, text="Guardar PNG...", command=save_text_qr).pack(side=tk.RIGHT)

    def on_close() -> None:
        stop_server()
        shutil.rmtree(tmp_dir, ignore_errors=True)
        root.destroy()

    ttk.Button(root, text="Detener y cerrar", command=on_close).pack(pady=(0, 10))
    root.protocol("WM_DELETE_WINDOW", on_close)

    if initial_path and Path(initial_path).exists():
        start_sharing()

    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compartir carpeta/archivo en Wi-Fi con QR offline.")
    parser.add_argument("target", nargs="?", help="Archivo o carpeta a compartir")
    parser.add_argument("--port", type=int, default=8088, help="Puerto LAN preferido (default: 8088)")
    args = parser.parse_args(argv)
    return launch_gui(args.target, preferred_port=args.port)


if __name__ == "__main__":
    raise SystemExit(main())
