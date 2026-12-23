#!/usr/bin/env python3
"""Actualizador gráfico de Linux-liviano (sin volver a instalar ni perder datos).

Permite actualizar en 1 clic desde GitHub (Locksuite/Linux-liviano) o desde un paquete
USB offline (.tar.gz / .zip), conservando archivos, lista blanca y contraseñas.
Consume 0 MB de RAM cuando está cerrado.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import actualizar_sistema_core as core  # noqa: E402
import ui_theme  # noqa: E402

INSTALLED_BACKEND = Path("/usr/local/sbin/linux-liviano-update.sh")
REPO_BACKEND = TOOLS_DIR / "linux_liviano_update.sh"


def resolve_backend_path() -> Path:
    if INSTALLED_BACKEND.is_file():
        return INSTALLED_BACKEND
    return REPO_BACKEND


class UpdaterApp:
    def __init__(self, root: tk.Tk, dry_run: bool = False) -> None:
        self.root = root
        self.dry_run = dry_run
        self.busy = False
        self.last_check: core.UpdateCheckResult | None = None
        self.installed = core.read_installed_version()

        self.root.title("Actualizar Linux-liviano")
        self.root.configure(bg=ui_theme.BG_APP)
        ui_theme.apply_base_style(self.root)
        ui_theme.fit_window(self.root, 740, 550, min_w=640, min_h=470)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.current_ver_var = tk.StringVar()
        self.remote_status_var = tk.StringVar(
            value="Pulsá «Buscar actualizaciones» para comprobar si hay mejoras disponibles."
        )
        self.with_apt_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(
            value="Tus archivos, lista blanca y contraseñas se conservan intactos."
        )
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self._refresh_installed_label()
        self._check_privileges_banner()

    def _build_ui(self) -> None:
        subtitle = (
            "Actualización segura sin reinstalar (GitHub o pendrive USB)"
            if not self.dry_run
            else "MODO SIMULACIÓN (--dry-run) — no modifica el sistema"
        )
        ui_theme.make_header(
            self.root,
            "Actualizar Linux-liviano",
            subtitle,
            icon="🔄",
        )

        # Barra fija inferior con progreso y botones
        footer = tk.Frame(
            self.root,
            bg=ui_theme.BG_CARD,
            highlightbackground=ui_theme.BORDER_CARD,
            highlightthickness=1,
            padx=16,
            pady=10,
        )
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            footer,
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100,
            variable=self.progress_var,
        )
        self.progress_bar.pack(fill=tk.X, pady=(0, 6))

        self.status_lbl = tk.Label(
            footer,
            textvariable=self.status_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            font=(ui_theme.FONT_UI, 9),
            anchor="w",
            justify=tk.LEFT,
            wraplength=680,
        )
        self.status_lbl.pack(fill=tk.X, pady=(0, 8))

        btn_row = tk.Frame(footer, bg=ui_theme.BG_CARD)
        btn_row.pack(fill=tk.X)

        self.close_btn = ui_theme.make_button(
            btn_row,
            "Cerrar",
            self._on_close,
            variant="secondary",
        )
        self.close_btn.pack(side=tk.LEFT)

        self.apply_btn = ui_theme.make_button(
            btn_row,
            "⬇ Actualizar ahora",
            self._start_online_update,
            variant="primary",
            padx=16,
            pady=7,
        )
        self.apply_btn.pack(side=tk.RIGHT)

        # Cuerpo scrollable apto para 1024x600
        self.scroll = ui_theme.ScrollableFrame(self.root, bg=ui_theme.BG_APP)
        self.scroll.pack(fill=tk.BOTH, expand=True)
        body = tk.Frame(self.scroll.inner, bg=ui_theme.BG_APP, padx=14, pady=10)
        body.pack(fill=tk.BOTH, expand=True)

        # Tarjeta 1: Estado de versión y novedades desde GitHub
        c1_outer, c1 = ui_theme.make_card(body, padx=14, pady=10)
        c1_outer.pack(fill=tk.X, pady=(0, 8))

        top_row = tk.Frame(c1, bg=ui_theme.BG_CARD)
        top_row.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            top_row,
            text="1. Versión instalada y actualizaciones en línea",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 10, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.check_btn = ui_theme.make_button(
            top_row,
            "🔍 Buscar actualizaciones",
            self._start_check,
            variant="secondary",
            padx=10,
            pady=4,
            font_size=8,
        )
        self.check_btn.pack(side=tk.RIGHT)

        tk.Label(
            c1,
            textvariable=self.current_ver_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 9, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 3))

        self.remote_lbl = tk.Label(
            c1,
            textvariable=self.remote_status_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 9),
            anchor="w",
            justify=tk.LEFT,
            wraplength=650,
        )
        self.remote_lbl.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            c1,
            text="Últimas novedades / cambios:",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            font=(ui_theme.FONT_UI, 8, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 2))

        self.changelog_txt = tk.Text(
            c1,
            height=5,
            wrap=tk.WORD,
            bg=ui_theme.BG_PAGE,
            fg=ui_theme.FG_TEXT,
            font=(ui_theme.FONT_MONO, 8),
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=6,
            state=tk.DISABLED,
        )
        txt_wrap = ui_theme.attach_scrollbars(c1, self.changelog_txt)
        txt_wrap.pack(fill=tk.X)

        # Tarjeta 2: Opciones adicionales y paquete offline USB
        c2_outer, c2 = ui_theme.make_card(body, padx=14, pady=10)
        c2_outer.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            c2,
            text="2. Opciones adicionales y actualización por pendrive USB",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))

        self.apt_chk = tk.Checkbutton(
            c2,
            text="Actualizar también paquetes de seguridad de Debian (APT)",
            variable=self.with_apt_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            activebackground=ui_theme.BG_CARD,
            selectcolor=ui_theme.BG_CARD,
            font=(ui_theme.FONT_UI, 9),
            highlightthickness=0,
            anchor="w",
        )
        self.apt_chk.pack(fill=tk.X, pady=(0, 6))

        usb_row = tk.Frame(c2, bg=ui_theme.BG_CARD)
        usb_row.pack(fill=tk.X)

        tk.Label(
            usb_row,
            text="¿Sin internet en esta PC? Instalá un paquete .tar.gz o .zip guardado en tu pendrive:",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
            justify=tk.LEFT,
            wraplength=420,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        self.usb_btn = ui_theme.make_button(
            usb_row,
            "📦 Instalar desde USB (.tar.gz / .zip)",
            self._start_archive_update,
            variant="secondary",
            padx=10,
            pady=5,
            font_size=8,
        )
        self.usb_btn.pack(side=tk.RIGHT)

    def _refresh_installed_label(self) -> None:
        self.installed = core.read_installed_version()
        commit_txt = f"  •  commit {self.installed.commit[:7]}" if self.installed.commit else ""
        date_txt = f"  •  {self.installed.updated_at}" if self.installed.updated_at else ""
        ver_display = self.installed.version
        if ver_display == "0.0.0":
            ver_display = f"{core.read_repo_version(TOOLS_DIR.parent)} (sin registro previo)"
        self.current_ver_var.set(f"Versión instalada: {ver_display}{commit_txt}{date_txt}")

    def _check_privileges_banner(self) -> None:
        if not self.dry_run and hasattr(os, "geteuid") and os.geteuid() != 0:
            self.status_lbl.configure(fg=ui_theme.FG_ERR)
            self.status_var.set(
                "Para instalar actualizaciones abrí esta app desde Menú Inicio (pedirá clave root vía pkexec)."
            )
            self.apply_btn.configure(state=tk.DISABLED)
            self.usb_btn.configure(state=tk.DISABLED)

    def _set_changelog(self, text: str) -> None:
        self.changelog_txt.configure(state=tk.NORMAL)
        self.changelog_txt.delete("1.0", tk.END)
        self.changelog_txt.insert(tk.END, text)
        self.changelog_txt.configure(state=tk.DISABLED)

    def _ui_call(self, fn: object, *args: object) -> None:
        try:
            self.root.after(0, fn, *args)  # type: ignore[arg-type]
        except tk.TclError:
            pass

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state_btn = tk.DISABLED if busy else tk.NORMAL
        self.check_btn.configure(state=state_btn)
        self.close_btn.configure(state=state_btn)
        self.apt_chk.configure(state=state_btn)
        if not self.dry_run and hasattr(os, "geteuid") and os.geteuid() != 0:
            self.apply_btn.configure(state=tk.DISABLED)
            self.usb_btn.configure(state=tk.DISABLED)
        else:
            self.apply_btn.configure(state=state_btn)
            self.usb_btn.configure(state=state_btn)

    def _start_check(self) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.progress_var.set(15)
        self.remote_lbl.configure(fg=ui_theme.FG_INFO)
        self.remote_status_var.set("Consultando GitHub (Locksuite/Linux-liviano)...")
        self.status_lbl.configure(fg=ui_theme.FG_INFO)
        self.status_var.set("Buscando actualizaciones disponibles...")

        def worker() -> None:
            res = core.check_github_update()
            self._ui_call(self._on_check_done, res)

        threading.Thread(target=worker, daemon=True).start()

    def _on_check_done(self, res: core.UpdateCheckResult) -> None:
        self.last_check = res
        self._set_busy(False)
        if not res.ok:
            self.progress_var.set(0)
            self.remote_lbl.configure(fg=ui_theme.FG_ERR)
            self.remote_status_var.set(res.error)
            self.status_lbl.configure(fg=ui_theme.FG_MUTED)
            self.status_var.set("Podés reintentar más tarde o instalar un paquete offline desde pendrive.")
            return

        self.progress_var.set(100 if not res.has_update else 30)
        if res.has_update:
            self.remote_lbl.configure(fg=ui_theme.FG_OK)
            self.remote_status_var.set(res.reason)
            self.status_lbl.configure(fg=ui_theme.FG_OK)
            self.status_var.set("Hay una actualización lista. Pulsá «Actualizar ahora» para instalarla.")
        else:
            self.remote_lbl.configure(fg=ui_theme.FG_TEXT)
            self.remote_status_var.set(res.reason)
            self.status_lbl.configure(fg=ui_theme.FG_TEXT)
            self.status_var.set("No hace falta actualizar, aunque podés reaplicar si querés reparar archivos.")

        commits = res.remote.commits if res.remote else []
        self._set_changelog("\n".join(commits) if commits else "Sin notas de cambios recientes.")

    def _start_online_update(self) -> None:
        if self.busy:
            return
        if not self.dry_run and not messagebox.askyesno(
            "Confirmar actualización",
            "Se descargará e instalará la última versión de Linux-liviano desde GitHub.\n\n"
            "• Tus archivos personales, lista blanca, contraseñas y apps en ~/mis-apps/ NO se borran.\n"
            "• Se crea un respaldo previo automático en /var/backups/linux-liviano/.\n\n"
            "¿Querés continuar?",
            parent=self.root,
        ):
            return

        backend = resolve_backend_path()
        if not backend.is_file():
            messagebox.showerror("Archivo faltante", f"No se encontró el script actualizador: {backend}", parent=self.root)
            return

        cmd = [str(backend), "--apply"]
        if self.with_apt_var.get():
            cmd.append("--with-apt")
        if self.dry_run:
            cmd.append("--dry-run")
        self._run_backend(cmd, "Descargando y aplicando actualización desde GitHub...")

    def _start_archive_update(self) -> None:
        if self.busy:
            return
        archive_path = filedialog.askopenfilename(
            parent=self.root,
            title="Elegir paquete de actualización offline",
            filetypes=[
                ("Paquete de actualización", "*.tar.gz *.tgz *.tar *.zip"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not archive_path:
            return

        backend = resolve_backend_path()
        if not backend.is_file():
            messagebox.showerror("Archivo faltante", f"No se encontró el script actualizador: {backend}", parent=self.root)
            return

        cmd = [str(backend), "--from-archive", archive_path]
        if self.with_apt_var.get():
            cmd.append("--with-apt")
        if self.dry_run:
            cmd.append("--dry-run")
        self._run_backend(cmd, f"Instalando actualización offline desde {Path(archive_path).name}...")

    def _run_backend(self, cmd: list[str], start_msg: str) -> None:
        self._set_busy(True)
        self.progress_var.set(4)
        self.status_lbl.configure(fg=ui_theme.FG_INFO)
        self.status_var.set(start_msg)

        def worker() -> None:
            explicit_error = ""
            last_line = ""
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )
                assert proc.stdout is not None
                for raw_line in proc.stdout:
                    line = raw_line.strip()
                    if not line:
                        continue
                    if line.startswith("PROGRESS:"):
                        parts = line.split(":", 2)
                        if len(parts) == 3:
                            try:
                                pct = max(0, min(100, int(parts[1])))
                            except ValueError:
                                pct = 0
                            self._ui_call(self._update_progress, pct, parts[2].strip())
                    elif line.startswith("ERROR:"):
                        explicit_error = line[6:].strip()
                    else:
                        last_line = line
                rc = proc.wait()
                if rc == 0:
                    self._ui_call(self._on_update_success)
                else:
                    self._ui_call(
                        self._on_update_error,
                        explicit_error or last_line or f"El actualizador terminó con código {rc}.",
                    )
            except OSError as exc:
                self._ui_call(self._on_update_error, f"No se pudo ejecutar el actualizador: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _update_progress(self, pct: int, msg: str) -> None:
        self.progress_var.set(pct)
        self.status_var.set(msg)

    def _on_update_success(self) -> None:
        self._set_busy(False)
        self.progress_var.set(100)
        self.status_lbl.configure(fg=ui_theme.FG_OK)
        self._refresh_installed_label()
        if self.dry_run:
            self.status_var.set("Simulación completada correctamente. No se modificó el sistema.")
        else:
            self.status_var.set("¡Actualización aplicada! Tus datos, lista blanca y claves siguen intactos.")
            messagebox.showinfo(
                "Actualización completada",
                "Linux-liviano se actualizó correctamente.\n\n"
                "Si estabas usando el Gestor de Lista Blanca u otra herramienta, cerrala y volvé a abrirla.",
                parent=self.root,
            )

    def _on_update_error(self, msg: str) -> None:
        self._set_busy(False)
        self.status_lbl.configure(fg=ui_theme.FG_ERR)
        self.status_var.set(f"Error: {msg}")
        messagebox.showerror(
            "No se pudo completar la actualización",
            f"{msg}\n\nSi hubo cambios parciales críticos, se restauró el respaldo automático.",
            parent=self.root,
        )

    def _on_close(self) -> None:
        if self.busy:
            messagebox.showwarning(
                "Actualización en curso",
                "Esperá a que termine el proceso antes de cerrar esta ventana.",
                parent=self.root,
            )
            return
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Actualizador gráfico in-place de Linux-liviano")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Ejecutar en modo simulación sin modificar el sistema",
    )
    args = parser.parse_args(argv)

    root = tk.Tk()
    UpdaterApp(root, dry_run=args.dry_run)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
