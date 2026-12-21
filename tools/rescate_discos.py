#!/usr/bin/env python3
"""Centro visual de Rescate, Discos y Respaldo de Carpetas (0 MB en reposo)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


def _run_tool(cmd: list[str], title: str, root: tk.Misc, warn_msg: str = "", required_bin: str | None = None) -> None:
    check_bin = required_bin or cmd[0]
    if not shutil.which(check_bin):
        messagebox.showinfo(title, f"No se encontró '{check_bin}'. Ejecutá Fase 5 para instalarlo.", parent=root)
        return
    if not shutil.which(cmd[0]):
        messagebox.showinfo(title, f"No se encontró '{cmd[0]}'. Ejecutá Fase 5 para instalarlo.", parent=root)
        return
    if warn_msg and not messagebox.askokcancel(title, warn_msg, parent=root):
        return
    subprocess.Popen(cmd, start_new_session=True)


def launch_gui() -> int:
    root = tk.Tk()
    root.title("Rescate de Archivos, Discos y Respaldos — Linux Liviano")
    ui_theme.fit_window(root, 740, 530, min_w=600, min_h=440)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Rescate de Archivos, Discos y Respaldos",
        "Herramientas seguras para USBs, copias y recuperación (0 MB en reposo)",
        icon="🛟",
    )

    sv = ui_theme.ScrollableFrame(root, bg=ui_theme.BG_APP)
    sv.pack(fill=tk.BOTH, expand=True, padx=14, pady=10)
    body = sv.inner

    tools_spec = [
        (
            "💿 Discos y USB (GNOME Disks)",
            "Formatear pendrives, grabar imágenes ISO, montar cifrados (LUKS) y ver estado del disco.",
            "Abrir Discos",
            "primary",
            lambda: _run_tool(["gnome-disks"], "Discos", root),
        ),
        (
            "📦 Respaldo Incremental (Grsync)",
            "Copia solo archivos nuevos o modificados hacia un pendrive o disco externo.",
            "Abrir Grsync",
            "primary",
            lambda: _run_tool(["grsync"], "Respaldo Grsync", root),
        ),
        (
            "⏪ Puntos de Restauración (Timeshift)",
            "Crea o restaura una foto manual del sistema Linux (requiere clave root).",
            "Abrir Timeshift",
            "secondary",
            lambda: _run_tool(["pkexec", "timeshift-gtk"], "Timeshift", root, required_bin="timeshift-gtk"),
        ),
        (
            "🧩 Información de Hardware (Hardinfo2)",
            "Muestra procesador, memoria, placa madre, USB conectados y sensores.",
            "Abrir Hardware",
            "secondary",
            lambda: _run_tool(["hardinfo2"] if shutil.which("hardinfo2") else ["hardinfo"], "Hardware", root),
        ),
        (
            "🔎 Recuperar Archivos Borrados (PhotoRec)",
            "Rescata fotos y documentos borrados de pendrive, SD o disco (requiere root).",
            "Iniciar PhotoRec",
            "danger",
            lambda: _run_tool(
                [
                    "xfce4-terminal",
                    "--title=PhotoRec (Recuperar Archivos)",
                    "-x",
                    "bash",
                    "-c",
                    'pkexec env TERM="${TERM:-xterm-256color}" photorec; echo; read -r -p "Enter para cerrar..."',
                ],
                "Recuperación con PhotoRec",
                root,
                "IMPORTANTE antes de empezar:\n\n"
                "1. Guardá los archivos recuperados en OTRO disco o carpeta distinta a la dañada para no sobrescribir datos.\n"
                "2. Navegá con las flechas del teclado y Enter.\n\n¿Continuar y pedir clave root?",
                required_bin="photorec",
            ),
        ),
        (
            "🧱 Reparar Particiones (TestDisk)",
            "Recupera tablas de particiones dañadas en discos o USBs (requiere clave root).",
            "Iniciar TestDisk",
            "danger",
            lambda: _run_tool(
                [
                    "xfce4-terminal",
                    "--title=TestDisk (Particiones)",
                    "-x",
                    "bash",
                    "-c",
                    'pkexec env TERM="${TERM:-xterm-256color}" testdisk; echo; read -r -p "Enter para cerrar..."',
                ],
                "TestDisk",
                root,
                "TestDisk modificará tablas de partición solo si confirmás escribir cambios.\n¿Continuar y pedir clave root?",
                required_bin="testdisk",
            ),
        ),
    ]

    for title, desc, btn_txt, variant, cmd_fn in tools_spec:
        card, inner = ui_theme.make_card(body, padx=10, pady=9)
        card.pack(fill=tk.X, pady=(0, 8))
        left = tk.Frame(inner, bg=ui_theme.BG_CARD)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(left, text=title, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(left, text=desc, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=340, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(2, 0))
        ui_theme.make_button(inner, btn_txt, cmd_fn, variant=variant, padx=9, pady=5, font_size=8).pack(side=tk.RIGHT)

    info_card, info_in = ui_theme.make_card(body, bg=ui_theme.BG_PAGE, padx=10, pady=8)
    info_card.pack(fill=tk.X)
    tk.Label(
        info_in,
        text="ℹ️ Terminal: también disponibles ddrescue (clonar disco con sectores dañados), partclone y htop.",
        bg=ui_theme.BG_PAGE,
        fg=ui_theme.FG_TEXT,
        font=(ui_theme.FONT_UI, 8),
        wraplength=460,
        justify=tk.LEFT,
    ).pack(anchor="w")

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=6)
    footer.pack(fill=tk.X, side=tk.BOTTOM, before=sv)
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=4, font_size=8).pack(side=tk.RIGHT)

    root.bind("<Escape>", lambda _e: root.destroy())
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_gui())
