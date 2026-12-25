#!/usr/bin/env python3
"""Instalador gráfico 100% offline de Linux-liviano (desde pendrive USB al disco interno).

Una sola pantalla simple en español: región/idioma, disco interno, contraseña de
administrador (Lista Blanca y GRUB) y opción de Modo Video Seguro para PCs viejas.
Consume 0 MB de RAM cuando está cerrado.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import instalar_en_disco_core as core  # noqa: E402
import ui_theme  # noqa: E402

INSTALLED_BACKEND = Path("/usr/local/sbin/linux-liviano-install-disk.sh")
REPO_BACKEND = TOOLS_DIR / "linux_liviano_install_disk.sh"


def resolve_backend_path() -> Path:
    if INSTALLED_BACKEND.is_file():
        return INSTALLED_BACKEND
    return REPO_BACKEND


class InstallerApp:
    def __init__(self, root: tk.Tk, dry_run: bool = False) -> None:
        self.root = root
        self.dry_run = dry_run
        self.target_user = core.detect_autologin_user()
        self.disks: list[core.DiskInfo] = []
        self.boot_disk: str = ""
        self.safe_video_param: str = core.SAFE_VIDEO_PARAM_LEGACY_NVIDIA
        self.installing = False
        self.install_done = False

        self.root.title("Instalar Linux-liviano en esta PC")
        self.root.configure(bg=ui_theme.BG_APP)
        ui_theme.apply_base_style(self.root)
        ui_theme.fit_window(self.root, 720, 560, min_w=640, min_h=480)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.region_var = tk.StringVar()
        self.region_detail_var = tk.StringVar()
        self.disk_var = tk.StringVar()
        self.disk_note_var = tk.StringVar()
        self.pw1_var = tk.StringVar()
        self.pw2_var = tk.StringVar()
        self.show_pw_var = tk.BooleanVar(value=False)
        self.safe_video_var = tk.BooleanVar(value=False)
        self.safe_video_note_var = tk.StringVar()
        self.status_var = tk.StringVar(
            value="Listo para instalar. Todo se copia desde el pendrive sin necesitar internet."
        )
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self._init_defaults()

    def _build_ui(self) -> None:
        subtitle = (
            "Instalación offline en 1 paso — sin consola ni internet"
            if not self.dry_run
            else "MODO SIMULACIÓN (--dry-run) — no modifica ningún disco"
        )
        ui_theme.make_header(
            self.root,
            "Instalar Linux-liviano en esta PC",
            subtitle,
            icon="💿",
        )

        # Barra fija inferior con progreso y botones principales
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
            wraplength=660,
        )
        self.status_lbl.pack(fill=tk.X, pady=(0, 8))

        btn_row = tk.Frame(footer, bg=ui_theme.BG_CARD)
        btn_row.pack(fill=tk.X)

        self.cancel_btn = ui_theme.make_button(
            btn_row,
            "Cerrar",
            self._on_close,
            variant="secondary",
        )
        self.cancel_btn.pack(side=tk.LEFT)

        self.reboot_btn = ui_theme.make_button(
            btn_row,
            "Reiniciar ahora",
            self._reboot_now,
            variant="success",
            padx=16,
            pady=7,
        )
        # Se muestra únicamente cuando la instalación finaliza con éxito.

        self.install_btn = ui_theme.make_button(
            btn_row,
            "Instalar en esta PC",
            self._start_install,
            variant="primary",
            padx=18,
            pady=7,
        )
        self.install_btn.pack(side=tk.RIGHT)

        # Cuerpo desplazable para asegurar compatibilidad en 1024x600
        self.scroll = ui_theme.ScrollableFrame(self.root, bg=ui_theme.BG_APP)
        self.scroll.pack(fill=tk.BOTH, expand=True)
        body = tk.Frame(self.scroll.inner, bg=ui_theme.BG_APP, padx=14, pady=10)
        body.pack(fill=tk.BOTH, expand=True)

        # 1. Idioma, región y teclado
        c1_outer, c1 = ui_theme.make_card(body, padx=14, pady=9)
        c1_outer.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            c1,
            text="1. Idioma, región y teclado",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))

        self.region_combo = ttk.Combobox(
            c1,
            textvariable=self.region_var,
            state="readonly",
            values=[p.label for p in core.REGION_PRESETS],
            font=(ui_theme.FONT_UI, 9),
        )
        self.region_combo.pack(fill=tk.X)
        self.region_combo.bind("<<ComboboxSelected>>", self._on_region_changed)

        tk.Label(
            c1,
            textvariable=self.region_detail_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 0))

        # 2. Disco interno destino
        c2_outer, c2 = ui_theme.make_card(body, padx=14, pady=9)
        c2_outer.pack(fill=tk.X, pady=(0, 8))
        head2 = tk.Frame(c2, bg=ui_theme.BG_CARD)
        head2.pack(fill=tk.X, pady=(0, 4))
        tk.Label(
            head2,
            text="2. Disco interno donde se instalará el sistema",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 10, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.refresh_btn = ui_theme.make_button(
            head2,
            "🔄 Actualizar",
            self._refresh_disks,
            variant="secondary",
            padx=9,
            pady=3,
            font_size=8,
        )
        self.refresh_btn.pack(side=tk.RIGHT)

        self.disk_combo = ttk.Combobox(
            c2,
            textvariable=self.disk_var,
            state="readonly",
            font=(ui_theme.FONT_UI, 9),
        )
        self.disk_combo.pack(fill=tk.X)

        tk.Label(
            c2,
            textvariable=self.disk_note_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
            justify=tk.LEFT,
            wraplength=640,
        ).pack(fill=tk.X, pady=(4, 0))

        # 3. Contraseña de administrador
        c3_outer, c3 = ui_theme.make_card(body, padx=14, pady=9)
        c3_outer.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            c3,
            text="3. Contraseña secreta de administrador (Lista Blanca y GRUB)",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            font=(ui_theme.FONT_UI, 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))

        pw_grid = tk.Frame(c3, bg=ui_theme.BG_CARD)
        pw_grid.pack(fill=tk.X)
        pw_grid.columnconfigure(0, weight=1)
        pw_grid.columnconfigure(1, weight=1)

        tk.Label(
            pw_grid,
            text="Contraseña (mínimo 6 caracteres):",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, 6))
        tk.Label(
            pw_grid,
            text="Repetí la contraseña:",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
        ).grid(row=0, column=1, sticky="w", padx=(6, 0))

        self.pw1_entry = ttk.Entry(pw_grid, textvariable=self.pw1_var, show="•")
        self.pw1_entry.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(2, 0))
        self.pw2_entry = ttk.Entry(pw_grid, textvariable=self.pw2_var, show="•")
        self.pw2_entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(2, 0))

        pw_opts = tk.Frame(c3, bg=ui_theme.BG_CARD)
        pw_opts.pack(fill=tk.X, pady=(4, 0))
        self.show_pw_chk = tk.Checkbutton(
            pw_opts,
            text="Mostrar contraseña",
            variable=self.show_pw_var,
            command=self._toggle_pw_visibility,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TEXT,
            activebackground=ui_theme.BG_CARD,
            selectcolor=ui_theme.BG_CARD,
            font=(ui_theme.FONT_UI, 8),
            highlightthickness=0,
        )
        self.show_pw_chk.pack(side=tk.LEFT)

        tk.Label(
            pw_opts,
            text=f"Usuario cotidiano con auto-login: {self.target_user}",
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 8),
        ).pack(side=tk.RIGHT)

        # 4. Compatibilidad de pantalla (PCs viejas)
        c4_outer, c4 = ui_theme.make_card(body, padx=14, pady=9)
        c4_outer.pack(fill=tk.X, pady=(0, 4))
        self.safe_video_chk = tk.Checkbutton(
            c4,
            text="Activar Modo Video Seguro (nomodeset nouveau.modeset=0) — ideal para PCs viejas / NVIDIA",
            variable=self.safe_video_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_TITLE,
            activebackground=ui_theme.BG_CARD,
            selectcolor=ui_theme.BG_CARD,
            font=(ui_theme.FONT_UI, 9, "bold"),
            highlightthickness=0,
            anchor="w",
        )
        self.safe_video_chk.pack(fill=tk.X)

        tk.Label(
            c4,
            textvariable=self.safe_video_note_var,
            bg=ui_theme.BG_CARD,
            fg=ui_theme.FG_MUTED,
            font=(ui_theme.FONT_UI, 8),
            anchor="w",
            justify=tk.LEFT,
            wraplength=640,
        ).pack(fill=tk.X, pady=(2, 0))

    def _init_defaults(self) -> None:
        default_preset = core.get_region_preset(core.DEFAULT_REGION_KEY)
        self.region_var.set(default_preset.label)
        self._on_region_changed()
        self._refresh_disks()

        legacy, safe_param, reason = core.detect_safe_video_recommendation()
        self.safe_video_param = safe_param
        self.safe_video_var.set(legacy)
        if reason:
            self.safe_video_note_var.set(reason)
        else:
            self.safe_video_note_var.set(
                "Si la pantalla se vio con rayas o se congeló al arrancar sin esta opción, marcala."
            )

        if not self.dry_run and hasattr(os, "geteuid") and os.geteuid() != 0:
            self.status_lbl.configure(fg=ui_theme.FG_ERR)
            self.status_var.set(
                "Permisos insuficientes: abrí el instalador desde el ícono del Escritorio o con pkexec /usr/local/bin/instalar-en-disco."
            )
            self.install_btn.configure(state=tk.DISABLED)

    def _selected_preset(self) -> core.RegionPreset:
        label = self.region_var.get()
        for preset in core.REGION_PRESETS:
            if preset.label == label:
                return preset
        return core.REGION_PRESETS[0]

    def _on_region_changed(self, _event: object = None) -> None:
        preset = self._selected_preset()
        self.region_detail_var.set(
            f"Idioma: {preset.locale}  •  Hora: {preset.timezone}  •  Teclado: {preset.kbd_layout}  •  Luz nocturna: {preset.redshift_lat}, {preset.redshift_lon}"
        )

    def _toggle_pw_visibility(self) -> None:
        mask = "" if self.show_pw_var.get() else "•"
        self.pw1_entry.configure(show=mask)
        self.pw2_entry.configure(show=mask)

    def _refresh_disks(self) -> None:
        self.disks, self.boot_disk = core.list_target_disks(include_removable=False)
        labels = [d.display_label for d in self.disks]
        self.disk_combo.configure(values=labels)
        if self.disks:
            self.disk_var.set(labels[0])
            boot_msg = f" (el pendrive de arranque {self.boot_disk} está oculto y protegido)" if self.boot_disk else ""
            self.disk_note_var.set(
                f"Se borrará únicamente el disco elegido{boot_msg}."
            )
        else:
            self.disk_var.set("")
            self.disk_note_var.set(
                "No se detectó ningún disco interno de al menos 10 GB. Verificá que el disco esté conectado y pulsá Actualizar."
            )

    def _selected_disk(self) -> core.DiskInfo | None:
        label = self.disk_var.get()
        for disk in self.disks:
            if disk.display_label == label:
                return disk
        return None

    def _set_controls_enabled(self, enabled: bool) -> None:
        state_combo = "readonly" if enabled else "disabled"
        state_btn = tk.NORMAL if enabled else tk.DISABLED
        self.region_combo.configure(state=state_combo)
        self.disk_combo.configure(state=state_combo)
        self.refresh_btn.configure(state=state_btn)
        self.pw1_entry.configure(state=state_btn)
        self.pw2_entry.configure(state=state_btn)
        self.show_pw_chk.configure(state=state_btn)
        self.safe_video_chk.configure(state=state_btn)
        self.install_btn.configure(state=state_btn)
        self.cancel_btn.configure(state=state_btn)

    def _start_install(self) -> None:
        if self.installing:
            return

        disk = self._selected_disk()
        if disk is None:
            messagebox.showwarning("Falta elegir disco", "Seleccioná un disco interno de destino.", parent=self.root)
            return

        ok_disk, err_disk = core.validate_target_disk(disk.path, self.boot_disk, self.disks)
        if not ok_disk:
            messagebox.showerror("Disco no válido", err_disk, parent=self.root)
            return

        pw1 = self.pw1_var.get()
        pw2 = self.pw2_var.get()
        ok_pw, err_pw = core.validate_admin_password(pw1, pw2)
        if not ok_pw:
            messagebox.showwarning("Revisá la contraseña", err_pw, parent=self.root)
            return

        preset = self._selected_preset()
        if self.dry_run:
            confirm_msg = (
                f"Se ejecutará una SIMULACIÓN (sin borrar datos):\n\n"
                f"• Disco: {disk.display_label}\n"
                f"• Región: {preset.label}\n"
                f"• Modo Video Seguro: {'Sí' if self.safe_video_var.get() else 'No'}\n\n"
                f"¿Continuar?"
            )
        else:
            confirm_msg = (
                f"Se borrarán TODOS los datos del siguiente disco interno:\n\n"
                f"• {disk.display_label}\n\n"
                f"El pendrive USB NO será modificado.\n"
                f"Región: {preset.label}\n"
                f"Modo Video Seguro: {'Sí' if self.safe_video_var.get() else 'No'}\n\n"
                f"¿Confirmás que querés instalar Linux-liviano ahora?"
            )

        if not messagebox.askyesno("Confirmar instalación", confirm_msg, icon="warning", parent=self.root):
            return

        backend = resolve_backend_path()
        if not backend.is_file():
            messagebox.showerror(
                "Archivo faltante",
                f"No se encontró el script instalador: {backend}",
                parent=self.root,
            )
            return

        cmd = core.build_install_command(
            str(backend),
            disk.path,
            preset,
            self.target_user,
            bool(self.safe_video_var.get()),
            dry_run=self.dry_run,
            safe_video_param=self.safe_video_param,
        )

        self.installing = True
        self.install_done = False
        self.progress_var.set(2)
        self.status_lbl.configure(fg=ui_theme.FG_INFO)
        self.status_var.set("Iniciando instalación offline...")
        self._set_controls_enabled(False)

        thread = threading.Thread(
            target=self._run_backend_thread,
            args=(cmd, pw1),
            daemon=True,
        )
        thread.start()

    def _ui_call(self, fn: object, *args: object) -> None:
        try:
            self.root.after(0, fn, *args)  # type: ignore[arg-type]
        except tk.TclError:
            pass

    def _run_backend_thread(self, cmd: list[str], admin_password: str) -> None:
        explicit_error = ""
        last_line = ""
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert proc.stdin is not None
            try:
                proc.stdin.write(admin_password + "\n")
                proc.stdin.flush()
            except BrokenPipeError:
                pass
            finally:
                proc.stdin.close()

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
                        msg = parts[2].strip()
                        self._ui_call(self._update_progress, pct, msg)
                elif line.startswith("ERROR:"):
                    explicit_error = line[6:].strip()
                else:
                    last_line = line

            rc = proc.wait()
            if rc == 0:
                self._ui_call(self._on_install_success)
            else:
                self._ui_call(
                    self._on_install_error,
                    explicit_error or last_line or f"El instalador terminó con código de error {rc}.",
                )
        except OSError as exc:
            self._ui_call(self._on_install_error, f"No se pudo ejecutar el instalador: {exc}")

    def _update_progress(self, pct: int, msg: str) -> None:
        self.progress_var.set(pct)
        self.status_var.set(msg)

    def _on_install_success(self) -> None:
        self.installing = False
        self.install_done = True
        self.pw1_var.set("")
        self.pw2_var.set("")
        self.progress_var.set(100)
        self.status_lbl.configure(fg=ui_theme.FG_OK)
        if self.dry_run:
            self.status_var.set("Simulación completada correctamente. No se modificó ningún disco.")
            self._set_controls_enabled(True)
        else:
            self.status_var.set(
                "¡Listo! Hacé clic en «Reiniciar ahora» y retirá el pendrive cuando se apague la pantalla."
            )
            self.cancel_btn.configure(state=tk.NORMAL)
            self.install_btn.pack_forget()
            self.reboot_btn.pack(side=tk.RIGHT)
            messagebox.showinfo(
                "Instalación completada",
                "Linux-liviano se instaló correctamente en el disco interno.\n\n"
                "Hacé clic en «Reiniciar ahora» y retirá el pendrive cuando la pantalla se apague.",
                parent=self.root,
            )

    def _on_install_error(self, msg: str) -> None:
        self.installing = False
        self.pw1_var.set("")
        self.pw2_var.set("")
        self.status_lbl.configure(fg=ui_theme.FG_ERR)
        self.status_var.set(f"Error: {msg}")
        self._set_controls_enabled(True)
        messagebox.showerror(
            "No se pudo completar la instalación",
            f"{msg}\n\nEl pendrive USB sigue intacto. Podés revisar las opciones y volver a intentar.",
            parent=self.root,
        )

    def _reboot_now(self) -> None:
        if self.dry_run:
            return
        if shutil.which("systemctl"):
            subprocess.Popen(["systemctl", "reboot"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.root.destroy()

    def _on_close(self) -> None:
        if self.installing:
            messagebox.showwarning(
                "Instalación en curso",
                "Esperá a que termine la copia al disco interno antes de cerrar o apagar la PC.",
                parent=self.root,
            )
            return
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Instalador gráfico 100% offline de Linux-liviano")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Ejecutar en modo simulación sin modificar discos ni reiniciar",
    )
    args = parser.parse_args(argv)

    root = tk.Tk()
    InstallerApp(root, dry_run=args.dry_run)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
