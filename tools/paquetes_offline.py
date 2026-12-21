#!/usr/bin/env python3
"""Gestor visual de Paquetes Sin Internet (.deb y apt-offline), 0 MB en reposo."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


def default_offline_dir(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()) / "paquetes-offline"


def list_deb_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".deb")


def launch_gui() -> int:
    root = tk.Tk()
    root.title("Paquetes Sin Internet (.deb) — Linux Liviano")
    ui_theme.fit_window(root, 720, 520, min_w=605, min_h=475)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Paquetes Sin Internet",
        "Instalá .deb locales o usá apt-offline desde un pendrive",
        icon="📦",
    )

    off_dir = default_offline_dir()
    off_dir.mkdir(parents=True, exist_ok=True)
    folder_var = tk.StringVar(value=str(off_dir))
    status_var = tk.StringVar(value="Listo.")

    body = tk.Frame(root, bg=ui_theme.BG_APP, padx=14, pady=10)
    body.pack(fill=tk.BOTH, expand=True)

    c1, in1 = ui_theme.make_card(body, padx=12, pady=10)
    c1.pack(fill=tk.X, pady=(0, 8))
    tk.Label(in1, text="1. Carpeta con paquetes .deb locales:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    r1 = tk.Frame(in1, bg=ui_theme.BG_CARD)
    r1.pack(fill=tk.X, pady=(4, 6))
    ttk.Entry(r1, textvariable=folder_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    def pick_off_dir() -> None:
        chosen = filedialog.askdirectory(initialdir=folder_var.get(), parent=root)
        if chosen:
            folder_var.set(chosen)
            refresh_debs()

    ui_theme.make_button(
        r1,
        "Cambiar...",
        pick_off_dir,
        variant="secondary",
        font_size=8,
    ).pack(side=tk.RIGHT)

    debs_list = tk.Listbox(in1, height=6, font=(ui_theme.FONT_MONO, 9), bg=ui_theme.BG_PAGE, fg=ui_theme.FG_TITLE, bd=1, relief=tk.SOLID)
    ui_theme.attach_scrollbars(in1, debs_list).pack(fill=tk.X, pady=(0, 8))

    def refresh_debs() -> None:
        debs_list.delete(0, tk.END)
        debs = list_deb_files(Path(folder_var.get()))
        if not debs:
            debs_list.insert(tk.END, "(No hay archivos .deb todavía en esta carpeta)")
        else:
            for d in debs:
                try:
                    kb = d.stat().st_size // 1024
                except OSError:
                    kb = 0
                debs_list.insert(tk.END, f"{d.name}  ({kb} KB)")
        status_var.set(f"{len(debs)} paquete(s) .deb detectados.")

    def install_debs() -> None:
        folder = Path(folder_var.get())
        debs = list_deb_files(folder)
        if not debs:
            messagebox.showinfo("Sin paquetes", "Copiá archivos .deb a esta carpeta primero.", parent=root)
            return
        if not shutil.which("pkexec"):
            messagebox.showwarning("Sin pkexec", "Ejecutá como root: apt-get install ./*.deb", parent=root)
            return
        cmd = [
            "xfce4-terminal",
            "--title=Instalar paquetes .deb",
            "-x",
            "bash",
            "-c",
            'pkexec apt-get install -y "$@"; echo; read -r -p "Presioná Enter para cerrar..."',
            "_",
            *(str(p) for p in debs),
        ]
        subprocess.Popen(cmd, start_new_session=True)

    def build_local_index() -> None:
        folder = Path(folder_var.get().strip())
        if not folder.is_dir():
            messagebox.showerror("Carpeta inválida", f"No existe la carpeta: {folder}", parent=root)
            return
        if not shutil.which("dpkg-scanpackages"):
            messagebox.showinfo("Falta dpkg-dev", "Instalá dpkg-dev (Fase 5).", parent=root)
            return
        try:
            proc = subprocess.run(
                ["dpkg-scanpackages", ".", "/dev/null"],
                cwd=str(folder),
                capture_output=True,
                check=False,
            )
            if proc.returncode == 0:
                (folder / "Packages").write_bytes(proc.stdout)
                messagebox.showinfo("Índice creado", f"Se generó {folder / 'Packages'} correctamente.", parent=root)
            else:
                err = proc.stderr.decode("utf-8", errors="replace").strip() or "Error ejecutando dpkg-scanpackages."
                messagebox.showerror("Error al generar índice", err, parent=root)
        except OSError as exc:
            messagebox.showerror("Error al generar índice", f"No se pudo generar el índice: {exc}", parent=root)

    b1 = tk.Frame(in1, bg=ui_theme.BG_CARD)
    b1.pack(fill=tk.X)
    ui_theme.make_button(b1, "🔄 Actualizar", refresh_debs, variant="secondary", padx=9, pady=5, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(b1, "🗂️ Índice Packages", build_local_index, variant="secondary", padx=9, pady=5, font_size=8).pack(side=tk.LEFT)
    ui_theme.make_button(b1, "📥 Instalar .deb (root)", install_debs, variant="success", padx=10, pady=5, font_size=8).pack(side=tk.RIGHT)

    # Tarjeta 2: apt-offline
    c2, in2 = ui_theme.make_card(body, padx=12, pady=10)
    c2.pack(fill=tk.X)
    tk.Label(in2, text="2. Actualizar desde otra PC con internet (apt-offline):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(anchor="w")
    tk.Label(
        in2,
        text="Generá un pedido .sig para llevar en pendrive, descargá el .zip con 'apt-offline get' e instalalo acá.",
        bg=ui_theme.BG_CARD,
        fg=ui_theme.FG_MUTED,
        font=(ui_theme.FONT_UI, 8),
        wraplength=540,
        justify=tk.LEFT,
    ).pack(anchor="w", pady=(3, 8))

    def make_sig() -> None:
        if not shutil.which("apt-offline"):
            messagebox.showinfo("Falta apt-offline", "Instalá apt-offline (Fase 5).", parent=root)
            return
        sig_file = Path(folder_var.get()) / "pedido-actualizaciones.sig"
        subprocess.Popen(
            [
                "xfce4-terminal",
                "--title=Generar pedido apt-offline",
                "-x",
                "bash",
                "-c",
                'pkexec apt-offline set "$1"; echo; read -r -p "Listo. Enter para cerrar..."',
                "_",
                str(sig_file),
            ],
            start_new_session=True,
        )

    def apply_bundle() -> None:
        if not shutil.which("apt-offline"):
            messagebox.showinfo("Falta apt-offline", "Instalá apt-offline (Fase 5).", parent=root)
            return
        bundle = filedialog.askopenfilename(title="Elegir archivo .zip descargado con apt-offline", filetypes=[("ZIP", "*.zip"), ("Todos", "*.*")], parent=root)
        if bundle:
            subprocess.Popen(
                [
                    "xfce4-terminal",
                    "--title=Instalar paquete apt-offline",
                    "-x",
                    "bash",
                    "-c",
                    'pkexec apt-offline install "$1"; echo; read -r -p "Listo. Enter para cerrar..."',
                    "_",
                    str(bundle),
                ],
                start_new_session=True,
            )

    b2 = tk.Frame(in2, bg=ui_theme.BG_CARD)
    b2.pack(fill=tk.X)
    ui_theme.make_button(b2, "📝 Generar pedido (.sig)", make_sig, variant="primary", padx=10, pady=5, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(b2, "📦 Instalar paquete (.zip)", apply_bundle, variant="secondary", padx=10, pady=5, font_size=8).pack(side=tk.LEFT)

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X, side=tk.BOTTOM, before=body)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    refresh_debs()
    root.bind("<Escape>", lambda _e: root.destroy())
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gestor offline de paquetes .deb y apt-offline.")
    parser.add_argument("--list", action="store_true", help="Listar .deb en ~/paquetes-offline")
    args = parser.parse_args(argv)
    if args.list:
        for p in list_deb_files(default_offline_dir()):
            print(p)
        return 0
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
