#!/usr/bin/env python3
"""Monitor bajo demanda del estado del sistema (0 MB RAM cuando no se usa)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import getpass
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

SERVICES = [
    ("squid", "Proxy Lista Blanca"),
    ("nftables", "Firewall"),
    ("ssh", "Transferencia SSH/SFTP"),
    ("earlyoom", "Protección anti-cuelgue"),
    ("tlp", "Ahorro de energía"),
    ("cups", "Impresoras"),
    ("avahi-daemon", "Descubrimiento mDNS"),
    ("bluetooth", "Bluetooth"),
    ("unattended-upgrades", "Parches de seguridad"),
]


@dataclass(frozen=True)
class SystemSnapshot:
    ram_used_mb: int
    ram_available_mb: int
    ram_total_mb: int
    zram_orig_mb: float | None
    zram_compr_mb: float | None
    zram_ratio: float | None
    disk_free_gb: float
    disk_total_gb: float
    cpu_temps_c: list[tuple[str, float]]
    batteries: list[tuple[str, str, str]]
    lan_ip: str
    sftp_user: str
    sftp_cmd: str
    services: list[tuple[str, str, str]]


def read_meminfo() -> tuple[int, int, int]:
    info: dict[str, int] = {}
    meminfo_path = Path("/proc/meminfo")
    if meminfo_path.exists():
        for line in meminfo_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" not in line:
                continue
            key, rest = line.split(":", 1)
            val_parts = rest.strip().split()
            if val_parts and val_parts[0].isdigit():
                info[key] = int(val_parts[0])
    total_kb = info.get("MemTotal", 0)
    avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
    used_kb = max(0, total_kb - avail_kb)
    return used_kb // 1024, avail_kb // 1024, total_kb // 1024


def read_zram_stats() -> tuple[float | None, float | None, float | None]:
    mm_stat = Path("/sys/block/zram0/mm_stat")
    if mm_stat.exists():
        try:
            parts = mm_stat.read_text(encoding="utf-8", errors="replace").split()
            if len(parts) >= 2:
                orig_bytes = int(parts[0])
                compr_bytes = int(parts[1])
                orig_mb = orig_bytes / (1024 * 1024)
                compr_mb = compr_bytes / (1024 * 1024)
                ratio = (orig_bytes / compr_bytes) if compr_bytes > 0 else None
                return orig_mb, compr_mb, ratio
        except (OSError, ValueError):
            pass

    if shutil.which("zramctl"):
        try:
            proc = subprocess.run(
                ["zramctl", "--bytes", "--noheadings", "--output", "DATA,COMPR"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parts = proc.stdout.strip().splitlines()[0].split()
                if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                    orig_b, compr_b = int(parts[0]), int(parts[1])
                    ratio = (orig_b / compr_b) if compr_b > 0 else None
                    return orig_b / (1024 * 1024), compr_b / (1024 * 1024), ratio
        except (OSError, subprocess.SubprocessError):
            pass

    return None, None, None


def read_cpu_temps() -> list[tuple[str, float]]:
    temps: list[tuple[str, float]] = []
    thermal_dir = Path("/sys/class/thermal")
    if not thermal_dir.exists():
        return temps
    for zone in sorted(thermal_dir.glob("thermal_zone*")):
        temp_file = zone / "temp"
        type_file = zone / "type"
        if not temp_file.exists():
            continue
        try:
            raw = int(temp_file.read_text(encoding="utf-8").strip())
            label = type_file.read_text(encoding="utf-8").strip() if type_file.exists() else zone.name
            temps.append((label, raw / 1000.0))
        except (OSError, ValueError):
            continue
    return temps


def read_batteries() -> list[tuple[str, str, str]]:
    bats: list[tuple[str, str, str]] = []
    ps_dir = Path("/sys/class/power_supply")
    if not ps_dir.exists():
        return bats
    for bat in sorted(ps_dir.glob("BAT*")):
        cap_file = bat / "capacity"
        status_file = bat / "status"
        cap = cap_file.read_text(encoding="utf-8").strip() + "%" if cap_file.exists() else "?"
        status = status_file.read_text(encoding="utf-8").strip() if status_file.exists() else "Desconocido"
        bats.append((bat.name, cap, status))
    return bats


def detect_lan_ip() -> str:
    if shutil.which("ip"):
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
                if src_ip and not src_ip.startswith("127."):
                    return src_ip
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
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
                if "inet" in parts and len(parts) >= 2:
                    iface = parts[1]
                    idx = parts.index("inet")
                    if idx + 1 < len(parts):
                        cand = parts[idx + 1].split("/", 1)[0]
                        if not cand.startswith("127.") and not iface.startswith(("docker", "virbr", "veth", "tun", "tap", "br-")):
                            return cand
        except (OSError, subprocess.SubprocessError):
            pass

    for probe in ("192.168.1.1", "10.0.0.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(0.2)
                sock.connect((probe, 80))
                cand = str(sock.getsockname()[0])
                if cand and not cand.startswith("127."):
                    return cand
        except OSError:
            continue
    return "127.0.0.1"


def check_services() -> list[tuple[str, str, str]]:
    has_systemd = Path("/run/systemd/system").exists() and shutil.which("systemctl") is not None
    results: list[tuple[str, str, str]] = []
    for unit, desc in SERVICES:
        if not has_systemd:
            results.append((unit, desc, "sin-systemd"))
            continue
        try:
            proc = subprocess.run(
                ["systemctl", "is-active", unit],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            state = proc.stdout.strip() or ("active" if proc.returncode == 0 else "inactive")
        except (OSError, subprocess.SubprocessError):
            state = "desconocido"
        results.append((unit, desc, state))
    return results


def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file() and not entry.is_symlink():
                try:
                    total += entry.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def clean_user_caches(home_dir: Path | None = None) -> int:
    base = home_dir or Path.home()
    freed = 0
    targets = [
        base / ".cache" / "thumbnails",
        base / ".local" / "share" / "Trash" / "files",
        base / ".local" / "share" / "Trash" / "info",
    ]
    for folder in targets:
        if not folder.exists():
            continue
        freed += dir_size_bytes(folder)
        for child in list(folder.iterdir()):
            try:
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
            except OSError:
                pass
    return freed


def run_smart_check() -> str:
    maint = "/usr/local/bin/linux-liviano-maint"
    if os.name == "nt":
        return "Consulta S.M.A.R.T. disponible únicamente en Debian Linux."
    if os.geteuid() == 0 and Path(maint).is_file():
        cmd = [maint, "smart"]
    elif shutil.which("pkexec") and Path(maint).is_file():
        cmd = ["pkexec", maint, "smart"]
    elif shutil.which("smartctl"):
        cmd = ["smartctl", "--scan"]
    else:
        return "No se encontró smartmontools / linux-liviano-maint."

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=20)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0 and not out:
            return err or "Operación cancelada o sin permisos."
        return out or err or "Sin salida de S.M.A.R.T."
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Error al consultar S.M.A.R.T.: {exc}"


def collect_snapshot() -> SystemSnapshot:
    used_mb, avail_mb, total_mb = read_meminfo()
    z_orig, z_compr, z_ratio = read_zram_stats()
    du = shutil.disk_usage("/")
    free_gb = du.free / (1024**3)
    total_gb = du.total / (1024**3)
    temps = read_cpu_temps()
    bats = read_batteries()
    lan_ip = detect_lan_ip()
    user = os.environ.get("SUDO_USER") or getpass.getuser()
    sftp_cmd = f"sftp {user}@{lan_ip}"
    services = check_services()

    return SystemSnapshot(
        ram_used_mb=used_mb,
        ram_available_mb=avail_mb,
        ram_total_mb=total_mb,
        zram_orig_mb=z_orig,
        zram_compr_mb=z_compr,
        zram_ratio=z_ratio,
        disk_free_gb=free_gb,
        disk_total_gb=total_gb,
        cpu_temps_c=temps,
        batteries=bats,
        lan_ip=lan_ip,
        sftp_user=user,
        sftp_cmd=sftp_cmd,
        services=services,
    )


def format_cli(snap: SystemSnapshot) -> str:
    lines = [
        "=== Estado del Sistema (Linux-liviano) ===",
        f"RAM real     : {snap.ram_used_mb} MB usados / {snap.ram_available_mb} MB disponibles / {snap.ram_total_mb} MB totales",
    ]
    if snap.zram_orig_mb is not None and snap.zram_compr_mb is not None:
        ratio_txt = f"{snap.zram_ratio:.2f}x" if snap.zram_ratio else "-"
        lines.append(
            f"zRAM (zstd)  : {snap.zram_orig_mb:.1f} MB datos -> {snap.zram_compr_mb:.1f} MB en RAM (compresión {ratio_txt})"
        )
    else:
        lines.append("zRAM (zstd)  : no detectado en este kernel")

    lines.append(f"Disco (/)    : {snap.disk_free_gb:.1f} GB libres de {snap.disk_total_gb:.1f} GB")

    if snap.cpu_temps_c:
        temp_str = ", ".join(f"{name}: {val:.1f}°C" for name, val in snap.cpu_temps_c)
        lines.append(f"Temperaturas : {temp_str}")
    else:
        lines.append("Temperaturas : no expuestas por el hardware/VM")

    if snap.batteries:
        bat_str = ", ".join(f"{name}: {cap} ({st})" for name, cap, st in snap.batteries)
        lines.append(f"Batería      : {bat_str}")
    else:
        lines.append("Batería      : conectado a corriente / sin batería detectada")

    lines.append(f"IP LAN       : {snap.lan_ip}")
    lines.append(f"Comando SFTP : {snap.sftp_cmd}")
    lines.append("")
    lines.append("Servicios:")
    for unit, desc, state in snap.services:
        lines.append(f"  - {unit:<22} ({desc}): {state}")
    return "\n".join(lines)


def _draw_bar(canvas: object, pct: float) -> None:
    import tkinter as tk

    assert isinstance(canvas, tk.Canvas)
    canvas.delete("all")
    w = max(120, canvas.winfo_width() or 180)
    h = 8
    canvas.create_rectangle(0, 0, w, h, fill="#E2E8F0", outline="")
    clamped = max(0.0, min(100.0, pct))
    fill_w = int((w * clamped) / 100.0)
    color = "#10B981" if clamped < 70 else ("#F59E0B" if clamped < 88 else "#DC2626")
    if fill_w > 0:
        canvas.create_rectangle(0, 0, fill_w, h, fill=color, outline="")


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import messagebox, ttk
    import ui_theme

    root = tk.Tk()
    root.title("Estado del Sistema — Linux Liviano")
    ui_theme.fit_window(root, 780, 560, min_w=620, min_h=510)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    status_var = tk.StringVar(value="Listo • 0 MB de consumo cuando esta ventana está cerrada.")

    def _open_salud_pc() -> None:
        if shutil.which("chequeo-salud"):
            subprocess.Popen(["chequeo-salud"], start_new_session=True)
            status_var.set("Abriendo Salud de la PC...")
        elif (TOOLS_DIR / "chequeo_salud.py").is_file():
            subprocess.Popen([sys.executable, str(TOOLS_DIR / "chequeo_salud.py")], start_new_session=True)
            status_var.set("Abriendo Salud de la PC...")
        else:
            messagebox.showinfo("Herramienta no instalada", "Ejecutá Fase 5 del instalador para instalar chequeo-salud.", parent=root)

    def _header_right(box: tk.Frame) -> None:
        ui_theme.make_button(
            box,
            "🩺 Salud PC",
            _open_salud_pc,
            variant="primary",
            padx=9,
            pady=4,
            font_size=8,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ui_theme.make_button(
            box,
            "🔄 Actualizar",
            lambda: refresh(),
            variant="secondary",
            padx=9,
            pady=4,
            font_size=8,
        ).pack(side=tk.LEFT)

    ui_theme.make_header(
        root,
        "Estado del Sistema",
        "RAM, disco, temperatura, red LAN y mantenimiento",
        icon="📊",
        right_widget_factory=_header_right,
    )

    body = tk.Frame(root, bg=ui_theme.BG_APP, padx=14, pady=6)
    body.pack(fill=tk.BOTH, expand=True)

    # Fila 1: 3 tarjetas visuales con barra de progreso
    kpi_row = tk.Frame(body, bg=ui_theme.BG_APP)
    kpi_row.pack(fill=tk.X, pady=(0, 6))
    for c in range(3):
        kpi_row.columnconfigure(c, weight=1, uniform="kpi")

    ram_val_var = tk.StringVar()
    ram_sub_var = tk.StringVar()
    zram_val_var = tk.StringVar()
    zram_sub_var = tk.StringVar()
    disk_val_var = tk.StringVar()
    disk_sub_var = tk.StringVar()

    ram_card, ram_in = ui_theme.make_card(kpi_row, padx=12, pady=7)
    ram_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    tk.Label(ram_in, text="Memoria RAM", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
    tk.Label(ram_in, textvariable=ram_val_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 12, "bold")).pack(anchor="w", pady=(1, 1))
    ram_bar = tk.Canvas(ram_in, width=120, height=7, bg=ui_theme.BG_CARD, highlightthickness=0)
    ram_bar.pack(fill=tk.X, pady=(3, 3))
    tk.Label(ram_in, textvariable=ram_sub_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=165, justify=tk.LEFT).pack(anchor="w")

    zram_card, zram_in = ui_theme.make_card(kpi_row, padx=12, pady=7)
    zram_card.grid(row=0, column=1, sticky="nsew", padx=3)
    tk.Label(zram_in, text="Compresión zRAM", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
    tk.Label(zram_in, textvariable=zram_val_var, bg=ui_theme.BG_CARD, fg=ui_theme.BG_PRIMARY, font=(ui_theme.FONT_UI, 12, "bold")).pack(anchor="w", pady=(1, 1))
    tk.Label(zram_in, textvariable=zram_sub_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=165, justify=tk.LEFT).pack(anchor="w", pady=(3, 0))

    disk_card, disk_in = ui_theme.make_card(kpi_row, padx=12, pady=7)
    disk_card.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
    tk.Label(disk_in, text="Disco Principal (/)", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
    tk.Label(disk_in, textvariable=disk_val_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 12, "bold")).pack(anchor="w", pady=(1, 1))
    disk_bar = tk.Canvas(disk_in, width=120, height=7, bg=ui_theme.BG_CARD, highlightthickness=0)
    disk_bar.pack(fill=tk.X, pady=(3, 3))
    tk.Label(disk_in, textvariable=disk_sub_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=165, justify=tk.LEFT).pack(anchor="w")

    # Fila 2: Hardware y Transferencia LAN
    info_card, info_in = ui_theme.make_card(body, padx=14, pady=6)
    info_card.pack(fill=tk.X, pady=(0, 6))

    temp_var = tk.StringVar()
    bat_var = tk.StringVar()
    sftp_var = tk.StringVar()

    meta_row = tk.Frame(info_in, bg=ui_theme.BG_CARD)
    meta_row.pack(fill=tk.X, pady=(0, 4))
    tk.Label(meta_row, text="🌡️ Temperatura:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT)
    tk.Label(meta_row, textvariable=temp_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9)).pack(side=tk.LEFT, padx=(6, 18))
    tk.Label(meta_row, text="🔋 Batería:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT)
    tk.Label(meta_row, textvariable=bat_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9)).pack(side=tk.LEFT, padx=(6, 0))

    sftp_row = tk.Frame(info_in, bg=ui_theme.BG_CARD)
    sftp_row.pack(fill=tk.X)
    tk.Label(sftp_row, text="📡 Transferencia SFTP LAN:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
    sftp_entry = ttk.Entry(sftp_row, textvariable=sftp_var, state="readonly", font=(ui_theme.FONT_MONO, 9))
    sftp_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

    def copy_sftp() -> None:
        ui_theme.copy_clipboard(sftp_var.get(), root)
        status_var.set(f"✓ Copiado al portapapeles: {sftp_var.get()}")

    ui_theme.make_button(sftp_row, "📋 Copiar", copy_sftp, variant="primary", padx=10, pady=3, font_size=8).pack(side=tk.LEFT, padx=(0, 6))
    ui_theme.make_button(
        sftp_row,
        "📶 Wi-Fi QR",
        lambda: subprocess.Popen(["compartir-wifi"], start_new_session=True) if shutil.which("compartir-wifi") else None,
        variant="secondary",
        padx=10,
        pady=3,
        font_size=8,
    ).pack(side=tk.LEFT)

    # Fila 3: Servicios del Sistema
    svc_card, svc_in = ui_theme.make_card(body, padx=14, pady=6)
    svc_card.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
    tk.Label(svc_in, text="Servicios Activos de Seguridad y Hardware", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 3))

    tree = ttk.Treeview(svc_in, columns=("unit", "desc", "state"), show="headings", height=3)
    tree.heading("unit", text="Servicio")
    tree.heading("desc", text="Función")
    tree.heading("state", text="Estado")
    tree.column("unit", width=150)
    tree.column("desc", width=260)
    tree.column("state", width=110, anchor=tk.CENTER)
    ui_theme.attach_scrollbars(svc_in, tree).pack(fill=tk.BOTH, expand=True)

    tree.tag_configure("ok", foreground=ui_theme.FG_OK)
    tree.tag_configure("bad", foreground=ui_theme.FG_ERR)
    tree.tag_configure("neutral", foreground=ui_theme.FG_MUTED)

    # Fila 4: Acciones bajo demanda en grilla 2x3 (nunca se recortan en 1024x600 ni ventanas angostas)
    actions_row = tk.Frame(body, bg=ui_theme.BG_APP)
    actions_row.pack(fill=tk.X)
    for col in range(3):
        actions_row.columnconfigure(col, weight=1, uniform="act")

    action_buttons: dict[str, tk.Button] = {}

    def _open_smart_dialog(report: str) -> None:
        if "smart" in action_buttons:
            action_buttons["smart"].configure(state=tk.NORMAL)
        dlg = tk.Toplevel(root)
        dlg.title("Salud S.M.A.R.T. del Disco")
        ui_theme.fit_window(dlg, 600, 390, min_w=460, min_h=300)
        dlg.configure(bg=ui_theme.BG_APP)
        dlg.transient(root)
        ui_theme.make_header(dlg, "Salud S.M.A.R.T. del Disco", "Diagnóstico físico sin demonios residentes", icon="🩺")
        box = tk.Frame(dlg, bg=ui_theme.BG_APP, padx=14, pady=12)
        box.pack(fill=tk.BOTH, expand=True)
        txt = tk.Text(box, font=(ui_theme.FONT_MONO, 9), bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, wrap=tk.WORD, bd=1, relief=tk.SOLID)
        txt.insert("1.0", report)
        txt.configure(state=tk.DISABLED)
        ui_theme.attach_scrollbars(box, txt).pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        btns = tk.Frame(box, bg=ui_theme.BG_APP)
        btns.pack(fill=tk.X)
        ui_theme.make_button(btns, "📋 Copiar reporte", lambda: ui_theme.copy_clipboard(report, dlg), variant="primary", padx=12, pady=5).pack(side=tk.LEFT)
        ui_theme.make_button(btns, "Cerrar", dlg.destroy, variant="secondary", padx=14, pady=5).pack(side=tk.RIGHT)
        status_var.set("Listo.")

    def show_smart() -> None:
        if "smart" in action_buttons:
            action_buttons["smart"].configure(state=tk.DISABLED)
        status_var.set("Consultando S.M.A.R.T. del disco...")

        def worker() -> None:
            try:
                report = run_smart_check()
            except Exception as exc:  # pragma: no cover
                report = f"Error consultando S.M.A.R.T.: {exc}"
            try:
                root.after(0, lambda: _open_smart_dialog(report))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def launch_tool(cmds: list[str], missing_msg: str) -> None:
        for c in cmds:
            if shutil.which(c):
                if c == "ncdu" and shutil.which("xfce4-terminal"):
                    subprocess.Popen(["xfce4-terminal", "-x", "ncdu", str(Path.home())], start_new_session=True)
                else:
                    subprocess.Popen([c], start_new_session=True)
                status_var.set(f"Abriendo {c}...")
                return
        messagebox.showinfo("Herramienta no instalada", missing_msg, parent=root)

    def _finish_clean(freed_mb: float, extra_msg: str) -> None:
        if "clean" in action_buttons:
            action_buttons["clean"].configure(state=tk.NORMAL)
        refresh()
        messagebox.showinfo("Limpieza completada", f"Se liberaron {freed_mb:.1f} MB del usuario.{extra_msg}", parent=root)

    def clean_space() -> None:
        home_dir = Path.home()
        est_bytes = (
            dir_size_bytes(home_dir / ".cache" / "thumbnails")
            + dir_size_bytes(home_dir / ".local" / "share" / "Trash")
        )
        est_mb = est_bytes / (1024 * 1024)
        also_apt = messagebox.askyesnocancel(
            "Liberar Espacio",
            f"Miniaturas y Papelera ocupan ~{est_mb:.1f} MB.\n"
            "Atención: tanto 'Sí' como 'No' vacían PERMANENTEMENTE la Papelera y miniaturas.\n\n"
            "¿Querés limpiar también la caché de paquetes APT (pedirá clave root)?\n"
            "• Sí: vaciar Papelera/miniaturas + caché APT\n"
            "• No: vaciar solo Papelera y miniaturas\n"
            "• Cancelar: no borrar nada",
            parent=root,
        )
        if also_apt is None:
            return
        freed_mb = clean_user_caches(home_dir) / (1024 * 1024)
        if not also_apt:
            _finish_clean(freed_mb, "")
            return
        maint = "/usr/local/bin/linux-liviano-maint"
        if not (shutil.which("pkexec") and Path(maint).is_file()):
            _finish_clean(freed_mb, "\n(Limpieza APT no disponible en este entorno.)")
            return
        if "clean" in action_buttons:
            action_buttons["clean"].configure(state=tk.DISABLED)
        status_var.set("Limpiando caché APT (ingresá clave root si se solicita)...")

        def worker() -> None:
            try:
                proc = subprocess.run(["pkexec", maint, "clean-apt"], capture_output=True, text=True, check=False)
                extra_msg = "\n+ Caché APT y logs limpiados." if proc.returncode == 0 else "\n(Limpieza APT cancelada o fallida.)"
            except OSError as exc:
                extra_msg = f"\n(No se pudo ejecutar limpieza APT: {exc})"
            try:
                root.after(0, lambda: _finish_clean(freed_mb, extra_msg))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    act_defs = [
        ("smart", "🩺 Salud SMART", show_smart, "secondary"),
        ("disks", "💿 Discos / USB", lambda: launch_tool(["gnome-disks"], "Instalá gnome-disk-utility (Fase 5)."), "secondary"),
        ("hw", "🧩 Hardware", lambda: launch_tool(["hardinfo2", "hardinfo"], "Instalá hardinfo2 (Fase 5)."), "secondary"),
        ("baobab", "📁 Analizar Disco", lambda: launch_tool(["baobab", "ncdu"], "Instalá baobab o ncdu."), "secondary"),
        ("tasks", "⚙️ Tareas", lambda: launch_tool(["xfce4-taskmanager"], "Instalá xfce4-taskmanager."), "secondary"),
        ("clean", "🧹 Liberar Espacio", clean_space, "success"),
    ]
    for idx, (key, lbl, fn, var) in enumerate(act_defs):
        r, c = divmod(idx, 3)
        btn = ui_theme.make_button(actions_row, lbl, fn, variant=var, padx=8, pady=5, font_size=8)
        btn.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
        action_buttons[key] = btn

    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=5)
    footer.pack(fill=tk.X)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w").pack(fill=tk.X)

    last_ram_pct = [0.0]
    last_disk_pct = [0.0]

    def refresh() -> None:
        snap = collect_snapshot()
        ram_pct = (snap.ram_used_mb / snap.ram_total_mb * 100.0) if snap.ram_total_mb > 0 else 0.0
        last_ram_pct[0] = ram_pct
        ram_val_var.set(f"{snap.ram_used_mb} / {snap.ram_total_mb} MB")
        ram_sub_var.set(f"{snap.ram_available_mb} MB disponibles ({ram_pct:.0f}% en uso)")
        _draw_bar(ram_bar, ram_pct)

        if snap.zram_orig_mb is not None and snap.zram_compr_mb is not None:
            ratio = f"{snap.zram_ratio:.2f}x" if snap.zram_ratio else "-"
            zram_val_var.set(f"{snap.zram_orig_mb:.1f} MB ({ratio})")
            zram_sub_var.set(f"Ocupa {snap.zram_compr_mb:.1f} MB reales en RAM (zstd)")
        else:
            zram_val_var.set("Inactivo")
            zram_sub_var.set("zRAM se activa en Debian Linux")

        disk_used_gb = max(0.0, snap.disk_total_gb - snap.disk_free_gb)
        disk_pct = (disk_used_gb / snap.disk_total_gb * 100.0) if snap.disk_total_gb > 0 else 0.0
        last_disk_pct[0] = disk_pct
        disk_val_var.set(f"{snap.disk_free_gb:.1f} GB libres")
        disk_sub_var.set(f"Total: {snap.disk_total_gb:.1f} GB ({disk_pct:.0f}% ocupado)")
        _draw_bar(disk_bar, disk_pct)

        temp_var.set(", ".join(f"{n}: {v:.1f}°C" for n, v in snap.cpu_temps_c) if snap.cpu_temps_c else "No disponible")
        bat_var.set(", ".join(f"{n}: {c} ({s})" for n, c, s in snap.batteries) if snap.batteries else "Corriente AC / sin batería")
        sftp_var.set(snap.sftp_cmd)

        for item in tree.get_children():
            tree.delete(item)
        for unit, desc, state in snap.services:
            if state == "active":
                tag, label = "ok", "● Activo"
            elif state == "sin-systemd":
                tag, label = "neutral", "○ Sin systemd"
            else:
                tag, label = "bad", f"● {state}"
            tree.insert("", tk.END, values=(unit, desc, label), tags=(tag,))
        status_var.set("Actualizado.")

    ram_bar.bind("<Configure>", lambda _e: _draw_bar(ram_bar, last_ram_pct[0]))
    disk_bar.bind("<Configure>", lambda _e: _draw_bar(disk_bar, last_disk_pct[0]))
    root.bind("<Escape>", lambda _e: root.destroy())
    refresh()
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico liviano de RAM, zRAM, servicios e IP LAN.")
    parser.add_argument("--cli", action="store_true", help="Mostrar salida en texto por terminal")
    args = parser.parse_args(argv)

    if args.cli:
        print(format_cli(collect_snapshot()))
        return 0
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
