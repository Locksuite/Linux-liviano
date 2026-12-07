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
                        ip_cidr = parts[idx + 1]
                        return ip_cidr.split("/", 1)[0]
        except (OSError, subprocess.SubprocessError):
            pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("192.168.1.1", 80))
            return str(sock.getsockname()[0])
    except OSError:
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


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Estado del Sistema — Linux-liviano")
    root.geometry("620x520")
    root.minsize(540, 440)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    main_frame = ttk.Frame(root, padding=12)
    main_frame.pack(fill=tk.BOTH, expand=True)

    hw_frame = ttk.LabelFrame(main_frame, text="Recursos, Red y Transferencia LAN", padding=10)
    hw_frame.pack(fill=tk.X, pady=(0, 10))

    ram_var = tk.StringVar()
    zram_var = tk.StringVar()
    disk_var = tk.StringVar()
    temp_var = tk.StringVar()
    bat_var = tk.StringVar()
    sftp_var = tk.StringVar()

    for label, var in (
        ("RAM real:", ram_var),
        ("zRAM (zstd):", zram_var),
        ("Disco (/):", disk_var),
        ("Temperatura:", temp_var),
        ("Batería:", bat_var),
    ):
        row = ttk.Frame(hw_frame)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text=label, width=14, font=("Sans", 9, "bold")).pack(side=tk.LEFT)
        ttk.Label(row, textvariable=var).pack(side=tk.LEFT)

    sftp_row = ttk.Frame(hw_frame)
    sftp_row.pack(fill=tk.X, pady=(6, 0))
    ttk.Label(sftp_row, text="SFTP LAN:", width=14, font=("Sans", 9, "bold")).pack(side=tk.LEFT)
    sftp_entry = ttk.Entry(sftp_row, textvariable=sftp_var, state="readonly")
    sftp_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

    def copy_sftp() -> None:
        root.clipboard_clear()
        root.clipboard_append(sftp_var.get())
        status_var.set(f"Copiado al portapapeles: {sftp_var.get()}")

    ttk.Button(sftp_row, text="Copiar comando SFTP", command=copy_sftp).pack(side=tk.RIGHT)

    svc_frame = ttk.LabelFrame(main_frame, text="Servicios del Sistema", padding=8)
    svc_frame.pack(fill=tk.BOTH, expand=True)

    tree = ttk.Treeview(svc_frame, columns=("unit", "desc", "state"), show="headings", height=9)
    tree.heading("unit", text="Servicio")
    tree.heading("desc", text="Función")
    tree.heading("state", text="Estado")
    tree.column("unit", width=165)
    tree.column("desc", width=250)
    tree.column("state", width=110, anchor=tk.CENTER)
    tree.pack(fill=tk.BOTH, expand=True)

    tree.tag_configure("ok", foreground="#166534")
    tree.tag_configure("bad", foreground="#991b1b")
    tree.tag_configure("neutral", foreground="#4b5563")

    bottom = ttk.Frame(main_frame, padding=(0, 8, 0, 0))
    bottom.pack(fill=tk.X)
    status_var = tk.StringVar(value="Listo.")
    ttk.Label(bottom, textvariable=status_var).pack(side=tk.LEFT)

    def refresh() -> None:
        snap = collect_snapshot()
        ram_var.set(f"{snap.ram_used_mb} MB usados / {snap.ram_available_mb} MB disp. / {snap.ram_total_mb} MB tot.")
        if snap.zram_orig_mb is not None and snap.zram_compr_mb is not None:
            ratio = f"{snap.zram_ratio:.2f}x" if snap.zram_ratio else "-"
            zram_var.set(f"{snap.zram_orig_mb:.1f} MB datos -> {snap.zram_compr_mb:.1f} MB RAM ({ratio})")
        else:
            zram_var.set("No activo")
        disk_var.set(f"{snap.disk_free_gb:.1f} GB libres de {snap.disk_total_gb:.1f} GB")
        temp_var.set(
            ", ".join(f"{n}: {v:.1f}°C" for n, v in snap.cpu_temps_c) if snap.cpu_temps_c else "No disponible"
        )
        bat_var.set(
            ", ".join(f"{n}: {c} ({s})" for n, c, s in snap.batteries)
            if snap.batteries
            else "Sin batería / AC"
        )
        sftp_var.set(snap.sftp_cmd)

        for item in tree.get_children():
            tree.delete(item)
        for unit, desc, state in snap.services:
            tag = "ok" if state == "active" else ("neutral" if state == "sin-systemd" else "bad")
            tree.insert("", tk.END, values=(unit, desc, state), tags=(tag,))
        status_var.set("Actualizado.")

    ttk.Button(bottom, text="Actualizar", command=refresh).pack(side=tk.RIGHT)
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
