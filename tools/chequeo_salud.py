#!/usr/bin/env python3
"""Diagnóstico integral de salud de la PC, horas de uso (estilo CrystalDisk), batería, carga segura y temperaturas.

Consume 0 MB de RAM cuando está cerrado: no instala demonios, timers ni procesos en segundo plano.
Todas las lecturas son de solo lectura y seguras para notebooks viejas.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

MAINT_BIN = Path("/usr/local/bin/linux-liviano-maint")

CORE_SERVICES = (
    ("squid", "Proxy Lista Blanca"),
    ("nftables", "Firewall"),
    ("earlyoom", "Protección RAM"),
    ("tlp", "Ahorro de energía"),
    ("systemd-timesyncd", "Reloj / NTP"),
    ("unattended-upgrades", "Parches seguridad"),
)

BAD_BATTERY_HEALTH = {
    "overheat",
    "over voltage",
    "dead",
    "safety timer expire",
    "watchdog timer expire",
    "unspec failure",
}

HW_ERROR_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(buffer i/o error|i/o error|blk_update_request|medium error|unrecovered read)", re.I), "Error físico de lectura/escritura en disco"),
    (re.compile(r"(ext4-fs error|ext4-fs warning|remounting filesystem read-only|corrupt)", re.I), "Error de integridad en sistema de archivos"),
    (re.compile(r"(ata\d+.*(failed|hard resetting|exception|frozen)|nvme.*(error|reset|timeout|critical))", re.I), "Error o reinicio de controladora SATA/NVMe"),
    (re.compile(r"(machine check|mce[:\s]|hardware error|aer:.*(uncorrect|fatal))", re.I), "Error de hardware reportado por CPU/placa (MCE/PCIe)"),
    (re.compile(r"(critical temperature|overheat|thermal.*(shutdown|trip|throttl)|temperature above threshold)", re.I), "Alerta térmica o frenado por calor"),
    (re.compile(r"(over.?voltage|under.?voltage|brownout|ac adapter.*fail|battery.*(crit|fail|error))", re.I), "Alerta de voltaje, cargador o batería"),
    (re.compile(r"(oom-kill|out of memory|killed process)", re.I), "Sistema se quedó sin memoria RAM (OOM)"),
    (re.compile(r"(kernel panic|call trace|oops|bug: unable to handle)", re.I), "Fallo grave interno del kernel"),
]

# Status constants: "ok", "warn", "bad", "neutral"
STATUS_ORDER = {"ok": 0, "neutral": 0, "warn": 1, "bad": 2}
STATUS_LABEL = {
    "ok": "Bueno",
    "warn": "Precaución",
    "bad": "Atención",
    "neutral": "N/D",
}


@dataclass(frozen=True)
class BatteryInfo:
    name: str
    manufacturer: str
    model: str
    technology: str
    status: str
    capacity_pct: int | None
    health_pct: float | None
    health_note: str
    firmware_health: str
    energy_now_wh: float | None
    energy_full_wh: float | None
    energy_design_wh: float | None
    power_w: float | None
    voltage_v: float | None
    voltage_design_v: float | None
    temp_c: float | None
    cycle_count: int | None
    charge_start_pct: int | None
    charge_end_pct: int | None
    eta_hours: float | None
    safety_status: str
    safety_findings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ThermalSensor:
    name: str
    label: str
    kind: str  # cpu, disk, battery, gpu, other
    temp_c: float
    max_c: float | None
    crit_c: float | None
    status: str
    note: str


@dataclass(frozen=True)
class FanSensor:
    name: str
    rpm: int


@dataclass(frozen=True)
class CpuHealth:
    model: str
    cores: int
    governor: str
    cur_mhz: float | None
    max_mhz: float | None
    pkg_throttle_count: int | None
    core_throttle_count: int | None
    status: str
    note: str


@dataclass(frozen=True)
class DiskBasic:
    device: str
    model: str
    size_gb: float
    kind: str  # HDD, SSD/NVMe, USB, Otro
    rotational: bool | None
    removable: bool
    scheduler: str
    read_only: bool


@dataclass(frozen=True)
class DiskSpace:
    mount: str
    free_gb: float
    total_gb: float
    used_pct: float
    status: str


@dataclass(frozen=True)
class SmartAttribute:
    attr_id: str
    name: str
    current: str
    worst: str
    threshold: str
    raw_value: str
    status: str
    note: str


@dataclass(frozen=True)
class SmartDiskReport:
    device: str
    mode: str
    model: str
    serial: str
    firmware: str
    disk_type: str  # HDD, SSD, NVMe, Desconocido
    capacity_gb: float | None
    smart_passed: bool | None
    status: str  # ok, warn, bad, neutral
    status_text: str  # Bueno, Precaución, Malo, No soportado
    power_on_hours: int | None
    power_cycles: int | None
    temp_c: int | None
    health_pct: int | None
    tb_written: float | None
    tb_read: float | None
    error_log_count: int | None
    findings: list[str] = field(default_factory=list)
    attributes: list[SmartAttribute] = field(default_factory=list)
    raw_note: str = ""


@dataclass(frozen=True)
class HwErrorSummary:
    source: str
    total_lines: int
    findings: list[tuple[str, str]]  # (category_spanish, raw_line)
    raw_lines: list[str]
    status: str


@dataclass(frozen=True)
class CheckRow:
    area: str
    status: str
    value: str
    detail: str


@dataclass(frozen=True)
class HealthReport:
    generated_at: str
    uptime_seconds: float
    install_age_label: str
    ac_online: bool | None
    ac_names: list[str]
    batteries: list[BatteryInfo]
    temps: list[ThermalSensor]
    fans: list[FanSensor]
    cpu: CpuHealth
    ram_used_mb: int
    ram_avail_mb: int
    ram_total_mb: int
    zram_orig_mb: float | None
    zram_compr_mb: float | None
    zram_ratio: float | None
    hdd_swap_warning: str
    load_avg: tuple[float, float, float] | None
    mem_psi_some_avg60: float | None
    disks_basic: list[DiskBasic]
    disk_spaces: list[DiskSpace]
    services: list[tuple[str, str, str]]
    smartd_active: bool
    smart_reports: list[SmartDiskReport]
    hw_errors: HwErrorSummary | None
    checks: list[CheckRow]
    recommendations: list[str]
    overall_status: str
    overall_title: str
    overall_summary: str


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _read_int(path: Path) -> int | None:
    txt = _read_text(path)
    if not txt:
        return None
    try:
        return int(txt)
    except ValueError:
        return None


def _fmt_int(val: int) -> str:
    return f"{val:,}".replace(",", ".")


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    parts: list[str] = []
    if days > 0:
        parts.append(f"{days} d")
    if hours > 0 or days > 0:
        parts.append(f"{hours} h")
    parts.append(f"{mins} min")
    return " ".join(parts)


def format_power_on_hours(hours: int | None) -> str:
    if hours is None or hours < 0:
        return "No reportado"
    days, rem_h = divmod(hours, 24)
    years, rem_d = divmod(days, 365)
    months, rem_d = divmod(rem_d, 30)
    if hours < 24:
        approx = "< 1 día"
    else:
        chunks: list[str] = []
        if years:
            chunks.append(f"{years} {'año' if years == 1 else 'años'}")
        if months:
            chunks.append(f"{months} {'mes' if months == 1 else 'meses'}")
        if rem_d and not years:
            chunks.append(f"{rem_d} {'día' if rem_d == 1 else 'días'}")
        elif rem_d and len(chunks) < 2:
            chunks.append(f"{rem_d} d")
        approx = ", ".join(chunks) if chunks else f"{days} días"
    return f"{_fmt_int(hours)} h (≈ {approx})"


def _worst_status(*statuses: str) -> str:
    best = "ok"
    for st in statuses:
        if STATUS_ORDER.get(st, 0) > STATUS_ORDER.get(best, 0):
            best = st
    return best


def read_ac_and_batteries(power_supply_dir: Path = Path("/sys/class/power_supply")) -> tuple[bool | None, list[str], list[BatteryInfo]]:
    ac_online: bool | None = None
    ac_names: list[str] = []
    batteries: list[BatteryInfo] = []

    if not power_supply_dir.is_dir():
        return ac_online, ac_names, batteries

    entries = sorted(power_supply_dir.iterdir())
    for entry in entries:
        ps_type = _read_text(entry / "type").lower()
        name = entry.name
        if ps_type == "mains" or re.match(r"^(AC|ACAD|ADP)\d*$", name):
            online = _read_int(entry / "online")
            if online is not None:
                ac_names.append(f"{name}: {'conectado' if online == 1 else 'desconectado'}")
                ac_online = True if online == 1 else (False if ac_online is None else ac_online)

    for entry in entries:
        ps_type = _read_text(entry / "type").lower()
        name = entry.name
        if not (ps_type == "battery" or name.startswith("BAT")):
            continue
        present = _read_int(entry / "present")
        if present == 0:
            continue

        scope = _read_text(entry / "scope").lower()
        if scope == "device":
            # Skip mouse/keyboard wireless batteries so they aren't confused with laptop battery.
            continue

        manufacturer = _read_text(entry / "manufacturer")
        model = _read_text(entry / "model_name")
        technology = _read_text(entry / "technology")
        status = _read_text(entry / "status") or "Desconocido"
        cap = _read_int(entry / "capacity")
        fw_health = _read_text(entry / "health") or "Unknown"
        cycles = _read_int(entry / "cycle_count")
        if cycles is not None and cycles < 0:
            cycles = None

        v_now_uv = _read_int(entry / "voltage_now")
        v_des_uv = _read_int(entry / "voltage_min_design")
        voltage_v = round(v_now_uv / 1_000_000.0, 2) if v_now_uv and v_now_uv > 0 else None
        voltage_design_v = round(v_des_uv / 1_000_000.0, 2) if v_des_uv and v_des_uv > 0 else None

        e_now_uw = _read_int(entry / "energy_now")
        e_full_uw = _read_int(entry / "energy_full")
        e_des_uw = _read_int(entry / "energy_full_design")
        p_now_uw = _read_int(entry / "power_now")

        c_now_ua = _read_int(entry / "charge_now")
        c_full_ua = _read_int(entry / "charge_full")
        c_des_ua = _read_int(entry / "charge_full_design")
        i_now_ua = _read_int(entry / "current_now")

        ref_v = voltage_design_v or voltage_v or 0.0
        energy_now_wh: float | None = None
        energy_full_wh: float | None = None
        energy_design_wh: float | None = None

        if e_now_uw is not None and e_now_uw >= 0:
            energy_now_wh = round(e_now_uw / 1_000_000.0, 2)
        elif c_now_ua is not None and c_now_ua >= 0 and ref_v > 0:
            energy_now_wh = round((c_now_ua * ref_v) / 1_000_000.0, 2)

        if e_full_uw is not None and e_full_uw > 0:
            energy_full_wh = round(e_full_uw / 1_000_000.0, 2)
        elif c_full_ua is not None and c_full_ua > 0 and ref_v > 0:
            energy_full_wh = round((c_full_ua * ref_v) / 1_000_000.0, 2)

        if e_des_uw is not None and e_des_uw > 0:
            energy_design_wh = round(e_des_uw / 1_000_000.0, 2)
        elif c_des_ua is not None and c_des_ua > 0 and ref_v > 0:
            energy_design_wh = round((c_des_ua * ref_v) / 1_000_000.0, 2)

        power_w: float | None = None
        if p_now_uw is not None:
            power_w = round(abs(p_now_uw) / 1_000_000.0, 2)
        elif i_now_ua is not None and (voltage_v or ref_v) > 0:
            power_w = round((abs(i_now_ua) * (voltage_v or ref_v)) / 1_000_000.0, 2)

        temp_raw = _read_int(entry / "temp")
        temp_c: float | None = None
        if temp_raw is not None:
            t_cand = temp_raw / 10.0
            if -20.0 <= t_cand <= 120.0:
                temp_c = round(t_cand, 1)

        charge_start = _read_int(entry / "charge_control_start_threshold")
        charge_end = _read_int(entry / "charge_control_end_threshold")

        health_pct: float | None = None
        health_note = "No reportado por el firmware"
        if energy_full_wh and energy_design_wh and energy_design_wh > 0:
            health_pct = round((energy_full_wh / energy_design_wh) * 100.0, 1)
        elif c_full_ua and c_des_ua and c_des_ua > 0:
            health_pct = round((c_full_ua / c_des_ua) * 100.0, 1)

        if health_pct is not None:
            if health_pct > 110.0:
                health_note = f"Lectura anómala ({health_pct:.0f}%): conviene recalibrar batería"
            elif health_pct >= 80.0:
                health_note = f"Buena ({health_pct:.0f}% de su capacidad original)"
            elif health_pct >= 60.0:
                health_note = f"Aceptable ({health_pct:.0f}% — desgaste moderado)"
            elif health_pct >= 40.0:
                health_note = f"Desgastada ({health_pct:.0f}% — poca autonomía)"
            else:
                health_note = f"Crítica ({health_pct:.0f}% — batería al final de su vida útil)"

        if cap is None and energy_now_wh is not None and energy_full_wh and energy_full_wh > 0:
            cap = int(round(max(0.0, min(100.0, (energy_now_wh / energy_full_wh) * 100.0))))

        eta_hours: float | None = None
        st_low = status.lower()
        if power_w is not None and power_w > 0.3 and energy_now_wh is not None:
            if st_low == "charging" and energy_full_wh is not None and energy_full_wh > energy_now_wh:
                cand = (energy_full_wh - energy_now_wh) / power_w
                if 0.05 <= cand <= 48.0:
                    eta_hours = round(cand, 2)
            elif st_low == "discharging" and energy_now_wh > 0:
                cand = energy_now_wh / power_w
                if 0.05 <= cand <= 48.0:
                    eta_hours = round(cand, 2)

        # Safety checks for old laptops & chargers
        safety_status = "ok"
        findings: list[str] = []

        if fw_health.lower() in BAD_BATTERY_HEALTH:
            safety_status = _worst_status(safety_status, "bad")
            findings.append(f"El controlador de batería reporta estado crítico: {fw_health}.")
        elif fw_health.lower() == "cold":
            safety_status = _worst_status(safety_status, "warn")
            findings.append("La batería está demasiado fría; evitar carga rápida hasta templar.")

        if temp_c is not None:
            if temp_c >= 50.0:
                safety_status = _worst_status(safety_status, "bad")
                findings.append(f"PELIGRO: batería muy caliente ({temp_c:.1f}°C). Desenchufá el cargador y dejala enfriar.")
            elif temp_c >= 45.0:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(f"Batería tibia/caliente ({temp_c:.1f}°C). Mejorar ventilación o cargar apagada.")

        # Li-ion charging voltage reaches ~1.13x-1.18x nominal (e.g. 12.6V / 11.1V), so >1.25x signals anomaly.
        if voltage_v is not None and voltage_design_v is not None and voltage_design_v > 1.0:
            v_ratio = voltage_v / voltage_design_v
            if v_ratio > 1.25:
                safety_status = _worst_status(safety_status, "bad")
                findings.append(
                    f"Voltaje anormalmente alto ({voltage_v:.2f} V vs {voltage_design_v:.2f} V nominal). Desenchufá y revisá el cargador."
                )
            elif v_ratio < 0.72:
                safety_status = _worst_status(safety_status, "bad")
                findings.append(
                    f"Voltaje muy bajo ({voltage_v:.2f} V vs {voltage_design_v:.2f} V nominal). Posible celda dañada o descarga profunda."
                )

        if ac_online is True and st_low == "discharging" and (cap is None or cap < 95):
            safety_status = _worst_status(safety_status, "bad")
            extra = f" (−{power_w:.1f} W)" if power_w is not None and power_w > 0 else ""
            findings.append(
                f"Cargador enchufado pero la batería sigue descargándose{extra}. Revisá cargador, cable, jack o consumo excesivo."
            )
        elif ac_online is True and st_low == "not charging" and (cap is not None and cap < 80):
            if charge_end is not None and cap >= max(0, charge_end - 5):
                findings.append(f"Límite de cuidado de batería activo ({charge_end}%): normal y seguro.")
            else:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(
                    f"Enchufada al {cap}% pero no carga ('Not charging'). Puede ser cargador no reconocido, celda dañada o protección térmica."
                )
        elif st_low == "charging" and (cap is None or cap < 85) and power_w is not None:
            if 0.05 < power_w < 1.5:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(
                    f"Carga anormalmente lenta ({power_w:.1f} W). Verificá si el cargador es el original o está haciendo falso contacto."
                )
            elif power_w > 95.0:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(
                    f"Potencia de carga muy alta ({power_w:.1f} W). Confirmá que el cargador corresponda a esta notebook."
                )

        if health_pct is not None:
            if health_pct > 110.0:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(health_note + ".")
            elif health_pct < 40.0:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(
                    f"Batería muy gastada ({health_pct:.0f}% de capacidad). Revisar que no esté hinchada físicamente ni caliente."
                )
            elif health_pct < 60.0:
                safety_status = _worst_status(safety_status, "warn")
                findings.append(f"Desgaste importante de batería ({health_pct:.0f}%).")

        if cycles is not None and cycles >= 800:
            safety_status = _worst_status(safety_status, "warn")
            findings.append(f"Cantidad alta de ciclos de carga ({_fmt_int(cycles)} ciclos).")

        if not findings:
            if st_low == "charging":
                w_txt = f" a {power_w:.1f} W" if power_w else ""
                findings.append(f"Cargando de forma normal y segura{w_txt}.")
            elif st_low == "full":
                findings.append("Carga completa (100%). Sin señales anómalas.")
            elif st_low == "discharging":
                findings.append("Usando batería normalmente. Sin alertas térmicas ni de voltaje.")
            else:
                findings.append("Sin anomalías detectadas en la batería o el cargador.")

        batteries.append(
            BatteryInfo(
                name=name,
                manufacturer=manufacturer,
                model=model,
                technology=technology,
                status=status,
                capacity_pct=cap,
                health_pct=health_pct,
                health_note=health_note,
                firmware_health=fw_health,
                energy_now_wh=energy_now_wh,
                energy_full_wh=energy_full_wh,
                energy_design_wh=energy_design_wh,
                power_w=power_w,
                voltage_v=voltage_v,
                voltage_design_v=voltage_design_v,
                temp_c=temp_c,
                cycle_count=cycles,
                charge_start_pct=charge_start,
                charge_end_pct=charge_end,
                eta_hours=eta_hours,
                safety_status=safety_status,
                safety_findings=findings,
            )
        )

    return ac_online, ac_names, batteries


def _classify_sensor_kind(name: str, label: str) -> str:
    blob = f"{name} {label}".lower()
    if any(k in blob for k in ("nvme", "drivetemp", "hdd", "sata", "ssd")):
        return "disk"
    if any(k in blob for k in ("bat", "battery")):
        return "battery"
    if any(k in blob for k in ("amdgpu", "radeon", "nouveau", "i915", "gpu", "edge", "junction")):
        return "gpu"
    if any(k in blob for k in ("coretemp", "k10temp", "zenpower", "x86_pkg", "cpu", "package", "core ", "acpitz", "tctl", "tdie")):
        return "cpu"
    return "other"


def _evaluate_temp(kind: str, temp_c: float, max_c: float | None, crit_c: float | None) -> tuple[str, str]:
    if crit_c is not None and crit_c >= 40.0 and temp_c >= crit_c - 5.0:
        return "bad", f"Cerca del límite crítico ({crit_c:.0f}°C)"
    if max_c is not None and max_c >= 40.0 and temp_c >= max_c:
        return "bad", f"Alcanzó el máximo nominal ({max_c:.0f}°C)"

    if kind == "disk":
        if temp_c >= 65.0:
            return "bad", "Disco muy caliente (peligro de desgaste)"
        if temp_c >= 55.0:
            return "warn", "Disco tibio/caliente"
        return "ok", "Temperatura normal"
    if kind == "battery":
        if temp_c >= 50.0:
            return "bad", "Batería sobrecalentada"
        if temp_c >= 45.0:
            return "warn", "Batería caliente"
        return "ok", "Temperatura normal"
    if kind == "gpu":
        if temp_c >= 92.0:
            return "bad", "GPU sobrecalentada"
        if temp_c >= 82.0:
            return "warn", "GPU caliente"
        return "ok", "Temperatura normal"
    # cpu / other
    if temp_c >= 88.0:
        return "bad", "Sobrecalentamiento — limpiar ventilación/pasta térmica"
    if temp_c >= 75.0:
        return "warn", "Temperatura elevada (revisar ventilación)"
    return "ok", "Temperatura segura"


def read_thermals_and_fans(
    hwmon_dir: Path = Path("/sys/class/hwmon"),
    thermal_dir: Path = Path("/sys/class/thermal"),
) -> tuple[list[ThermalSensor], list[FanSensor]]:
    sensors: list[ThermalSensor] = []
    fans: list[FanSensor] = []
    seen_chip_names: set[str] = set()

    if hwmon_dir.is_dir():
        for chip in sorted(hwmon_dir.glob("hwmon*")):
            chip_name = _read_text(chip / "name") or chip.name
            chip_low = chip_name.lower()
            for temp_input in sorted(chip.glob("temp*_input")):
                raw = _read_int(temp_input)
                if raw is None:
                    continue
                temp_c = raw / 1000.0
                if temp_c <= 0.0 or temp_c > 130.0:
                    continue
                idx = temp_input.name.split("_", 1)[0]
                label = _read_text(chip / f"{idx}_label") or idx
                max_raw = _read_int(chip / f"{idx}_max")
                crit_raw = _read_int(chip / f"{idx}_crit")
                max_c = (max_raw / 1000.0) if (max_raw is not None and 20_000 <= max_raw <= 150_000) else None
                crit_c = (crit_raw / 1000.0) if (crit_raw is not None and 20_000 <= crit_raw <= 150_000) else None
                kind = _classify_sensor_kind(chip_name, label)
                st, note = _evaluate_temp(kind, temp_c, max_c, crit_c)
                sensors.append(
                    ThermalSensor(
                        name=chip_name,
                        label=label,
                        kind=kind,
                        temp_c=round(temp_c, 1),
                        max_c=round(max_c, 1) if max_c is not None else None,
                        crit_c=round(crit_c, 1) if crit_c is not None else None,
                        status=st,
                        note=note,
                    )
                )
                seen_chip_names.add(chip_low)

            for fan_input in sorted(chip.glob("fan*_input")):
                rpm = _read_int(fan_input)
                if rpm is None or rpm < 0:
                    continue
                idx = fan_input.name.split("_", 1)[0]
                label = _read_text(chip / f"{idx}_label") or f"{chip_name} {idx}"
                fans.append(FanSensor(name=label, rpm=rpm))

    if thermal_dir.is_dir():
        for zone in sorted(thermal_dir.glob("thermal_zone*")):
            ztype = _read_text(zone / "type") or zone.name
            if ztype.lower() in seen_chip_names:
                continue
            raw = _read_int(zone / "temp")
            if raw is None:
                continue
            temp_c = raw / 1000.0
            if temp_c <= 0.0 or temp_c > 130.0:
                continue
            crit_c: float | None = None
            for tp in sorted(zone.glob("trip_point_*_type")):
                if _read_text(tp).lower() in ("critical", "hot"):
                    tpath = zone / tp.name.replace("_type", "_temp")
                    traw = _read_int(tpath)
                    if traw is not None and 20_000 <= traw <= 150_000:
                        cand = traw / 1000.0
                        crit_c = cand if crit_c is None else min(crit_c, cand)
            kind = _classify_sensor_kind(ztype, ztype)
            st, note = _evaluate_temp(kind, temp_c, None, crit_c)
            sensors.append(
                ThermalSensor(
                    name=ztype,
                    label=zone.name,
                    kind=kind,
                    temp_c=round(temp_c, 1),
                    max_c=None,
                    crit_c=round(crit_c, 1) if crit_c is not None else None,
                    status=st,
                    note=note,
                )
            )

    return sensors, fans


def read_cpu_health(
    cpuinfo_path: Path = Path("/proc/cpuinfo"),
    cpu_sys_dir: Path = Path("/sys/devices/system/cpu"),
) -> CpuHealth:
    model = "Desconocido"
    cores = os.cpu_count() or 1
    if cpuinfo_path.is_file():
        for line in _read_text(cpuinfo_path).splitlines():
            if line.lower().startswith("model name") and ":" in line:
                model = line.split(":", 1)[1].strip()
                break

    governor = _read_text(cpu_sys_dir / "cpu0/cpufreq/scaling_governor") or "N/D"
    cur_khz = _read_int(cpu_sys_dir / "cpu0/cpufreq/scaling_cur_freq")
    max_khz = _read_int(cpu_sys_dir / "cpu0/cpufreq/cpuinfo_max_freq")
    cur_mhz = round(cur_khz / 1000.0, 0) if cur_khz else None
    max_mhz = round(max_khz / 1000.0, 0) if max_khz else None

    pkg_counts: list[int] = []
    core_counts: list[int] = []
    if cpu_sys_dir.is_dir():
        for cpu_dir in sorted(cpu_sys_dir.glob("cpu[0-9]*")):
            p_cnt = _read_int(cpu_dir / "thermal_throttle/package_throttle_count")
            c_cnt = _read_int(cpu_dir / "thermal_throttle/core_throttle_count")
            if p_cnt is not None:
                pkg_counts.append(p_cnt)
            if c_cnt is not None:
                core_counts.append(c_cnt)

    # Package count is shared across cores on the same socket; take max to avoid multiplying.
    pkg_throttle = max(pkg_counts) if pkg_counts else None
    core_throttle = max(core_counts) if core_counts else None

    if (pkg_throttle or 0) > 0 or (core_throttle or 0) > 0:
        cnt = max(pkg_throttle or 0, core_throttle or 0)
        return CpuHealth(
            model=model,
            cores=cores,
            governor=governor,
            cur_mhz=cur_mhz,
            max_mhz=max_mhz,
            pkg_throttle_count=pkg_throttle,
            core_throttle_count=core_throttle,
            status="warn",
            note=f"El procesador bajó su velocidad por calor ({_fmt_int(cnt)} evento(s) desde el arranque).",
        )
    return CpuHealth(
        model=model,
        cores=cores,
        governor=governor,
        cur_mhz=cur_mhz,
        max_mhz=max_mhz,
        pkg_throttle_count=pkg_throttle,
        core_throttle_count=core_throttle,
        status="ok",
        note="Sin frenado térmico (throttling) registrado desde el arranque.",
    )


def _read_meminfo_and_zram() -> tuple[int, int, int, float | None, float | None, float | None]:
    info: dict[str, int] = {}
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in _read_text(meminfo).splitlines():
            if ":" not in line:
                continue
            k, rest = line.split(":", 1)
            parts = rest.strip().split()
            if parts and parts[0].isdigit():
                info[k] = int(parts[0])
    total_kb = info.get("MemTotal", 0)
    avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
    used_kb = max(0, total_kb - avail_kb)

    z_orig: float | None = None
    z_compr: float | None = None
    z_ratio: float | None = None
    mm_stat = Path("/sys/block/zram0/mm_stat")
    if mm_stat.is_file():
        parts = _read_text(mm_stat).split()
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            ob, cb = int(parts[0]), int(parts[1])
            z_orig = round(ob / (1024 * 1024), 1)
            z_compr = round(cb / (1024 * 1024), 1)
            z_ratio = round(ob / cb, 2) if cb > 0 else None
    return used_kb // 1024, avail_kb // 1024, total_kb // 1024, z_orig, z_compr, z_ratio


def _read_uptime_and_age() -> tuple[float, str]:
    uptime = 0.0
    up_path = Path("/proc/uptime")
    if up_path.is_file():
        parts = _read_text(up_path).split()
        if parts:
            try:
                uptime = float(parts[0])
            except ValueError:
                uptime = 0.0

    age_label = "No determinable"
    for cand, desc in (
        (Path("/var/log/installer"), "instalación Debian"),
        (Path("/etc/machine-id"), "registro inicial del SO"),
    ):
        if cand.exists():
            try:
                ts = cand.stat().st_mtime
                dt = datetime.datetime.fromtimestamp(ts)
                days = max(0, int((time.time() - ts) // 86400))
                age_label = f"Desde {dt.strftime('%d/%m/%Y')} (~{_fmt_int(days)} días, {desc})"
                break
            except OSError:
                continue
    return uptime, age_label


def _read_load_and_psi() -> tuple[tuple[float, float, float] | None, float | None]:
    load_avg: tuple[float, float, float] | None = None
    try:
        la = os.getloadavg()
        load_avg = (round(la[0], 2), round(la[1], 2), round(la[2], 2))
    except OSError:
        pass

    psi_mem: float | None = None
    psi_path = Path("/proc/pressure/memory")
    if psi_path.is_file():
        for line in _read_text(psi_path).splitlines():
            if line.startswith("some "):
                m = re.search(r"avg60=([0-9.]+)", line)
                if m:
                    try:
                        psi_mem = float(m.group(1))
                    except ValueError:
                        pass
                break
    return load_avg, psi_mem


def _parse_active_scheduler(raw: str) -> str:
    m = re.search(r"\[([^\]]+)\]", raw)
    return m.group(1) if m else (raw.strip() or "N/D")


def read_disks_basic(block_dir: Path = Path("/sys/block")) -> list[DiskBasic]:
    disks: list[DiskBasic] = []
    if not block_dir.is_dir():
        return disks
    for dev in sorted(block_dir.iterdir()):
        name = dev.name
        if re.match(r"^(loop|zram|ram|sr|fd|dm-|md)", name) or re.match(r"^mmcblk\d+(boot|rpmb)\d*$", name):
            continue
        sectors = _read_int(dev / "size")
        if not sectors or sectors <= 0:
            continue
        size_gb = round((sectors * 512) / (1024**3), 1)
        rot_raw = _read_int(dev / "queue/rotational")
        rotational = None if rot_raw is None else (rot_raw == 1)
        rem_raw = _read_int(dev / "removable")
        removable = rem_raw == 1
        ro_raw = _read_int(dev / "ro")
        read_only = ro_raw == 1
        sched = _parse_active_scheduler(_read_text(dev / "queue/scheduler"))
        model = _read_text(dev / "device/model") or "Unidad de almacenamiento"
        if removable:
            kind = "USB / Removible"
        elif name.startswith("nvme"):
            kind = "NVMe SSD"
        elif rotational is True:
            kind = "HDD mecánico"
        elif rotational is False:
            kind = "SSD"
        else:
            kind = "Disco"
        disks.append(
            DiskBasic(
                device=f"/dev/{name}",
                model=model,
                size_gb=size_gb,
                kind=kind,
                rotational=rotational,
                removable=removable,
                scheduler=sched,
                read_only=read_only,
            )
        )
    return disks


def read_disk_spaces() -> list[DiskSpace]:
    spaces: list[DiskSpace] = []
    seen_devs: set[int] = set()
    for mount in ("/", "/home"):
        p = Path(mount)
        if not p.exists():
            continue
        try:
            st_dev = p.stat().st_dev
            if st_dev in seen_devs:
                continue
            seen_devs.add(st_dev)
            du = shutil.disk_usage(p)
        except OSError:
            continue
        total_gb = round(du.total / (1024**3), 1)
        free_gb = round(du.free / (1024**3), 1)
        used_pct = round(((du.total - du.free) / du.total * 100.0) if du.total > 0 else 0.0, 1)
        if free_gb < 2.0 or used_pct >= 93.0:
            status = "bad"
        elif free_gb < 5.0 or used_pct >= 85.0:
            status = "warn"
        else:
            status = "ok"
        spaces.append(DiskSpace(mount=mount, free_gb=free_gb, total_gb=total_gb, used_pct=used_pct, status=status))
    return spaces


def detect_hdd_swap_warning() -> str:
    swaps = Path("/proc/swaps")
    if not swaps.is_file() or not shutil.which("lsblk"):
        return ""
    for line in _read_text(swaps).splitlines()[1:]:
        parts = line.split()
        if not parts:
            continue
        dev = parts[0]
        if dev.startswith("/dev/zram"):
            continue
        target = dev
        if not dev.startswith("/dev/") and shutil.which("findmnt"):
            try:
                proc = subprocess.run(
                    ["findmnt", "-no", "SOURCE", "-T", dev],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=2,
                )
                target = proc.stdout.strip()
            except (OSError, subprocess.SubprocessError):
                target = ""
        if not target or not target.startswith("/dev/") or target.startswith("/dev/zram"):
            continue
        try:
            proc = subprocess.run(
                ["lsblk", "-s", "-no", "TYPE,ROTA,RM", target],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            for lrow in proc.stdout.splitlines():
                cols = lrow.split()
                if len(cols) >= 3 and cols[0] == "disk" and cols[1] == "1" and cols[2] == "0":
                    return f"Swap física en disco HDD detectada ({dev}): puede volver lenta la PC si se llena la RAM."
        except (OSError, subprocess.SubprocessError):
            continue
    return ""


def check_core_services() -> tuple[list[tuple[str, str, str]], bool]:
    has_systemd = Path("/run/systemd/system").exists() and shutil.which("systemctl") is not None
    rows: list[tuple[str, str, str]] = []
    for unit, desc in CORE_SERVICES:
        if not has_systemd:
            rows.append((unit, desc, "sin-systemd"))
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
        rows.append((unit, desc, state))

    smartd_active = False
    if has_systemd:
        try:
            proc = subprocess.run(
                ["systemctl", "is-active", "smartd"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            smartd_active = proc.returncode == 0 and proc.stdout.strip() == "active"
        except (OSError, subprocess.SubprocessError):
            pass
    return rows, smartd_active


def _parse_raw_leading_int(raw_obj: dict[str, Any] | None) -> int | None:
    if not isinstance(raw_obj, dict):
        return None
    s = str(raw_obj.get("string", "")).strip()
    m = re.match(r"^(\d+)", s)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    val = raw_obj.get("value")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(val)
    return None


def parse_smart_disk_entry(entry: dict[str, Any]) -> SmartDiskReport:
    device = str(entry.get("device", ""))
    mode = str(entry.get("mode", "auto"))
    if entry.get("error"):
        return SmartDiskReport(
            device=device,
            mode=mode,
            model="Error de lectura",
            serial="",
            firmware="",
            disk_type="Desconocido",
            capacity_gb=None,
            smart_passed=None,
            status="neutral",
            status_text="No disponible",
            power_on_hours=None,
            power_cycles=None,
            temp_c=None,
            health_pct=None,
            tb_written=None,
            tb_read=None,
            error_log_count=None,
            findings=[str(entry["error"])],
        )

    data = entry.get("smart")
    if not isinstance(data, dict):
        raw_note = str(entry.get("raw_text", "")).strip()
        return SmartDiskReport(
            device=device,
            mode=mode,
            model="Sin datos JSON S.M.A.R.T.",
            serial="",
            firmware="",
            disk_type="Desconocido",
            capacity_gb=None,
            smart_passed=None,
            status="neutral",
            status_text="No soportado",
            power_on_hours=None,
            power_cycles=None,
            temp_c=None,
            health_pct=None,
            tb_written=None,
            tb_read=None,
            error_log_count=None,
            findings=["El disco no devolvió información S.M.A.R.T. (posible VM o adaptador USB sin passthrough)."],
            raw_note=raw_note,
        )

    model = str(data.get("model_name") or data.get("scsi_model_name") or "Unidad desconocida")
    serial = str(data.get("serial_number") or "")
    firmware = str(data.get("firmware_version") or "")

    cap_bytes = None
    user_cap = data.get("user_capacity")
    if isinstance(user_cap, dict) and isinstance(user_cap.get("bytes"), (int, float)):
        cap_bytes = float(user_cap["bytes"])
    capacity_gb = round(cap_bytes / (1000**3), 1) if cap_bytes else None

    rot_rate = data.get("rotation_rate")
    nvme_log = data.get("nvme_smart_health_information_log")
    ata_table = (data.get("ata_smart_attributes") or {}).get("table")
    if isinstance(nvme_log, dict) or str((data.get("device") or {}).get("protocol", "")).upper() == "NVME":
        disk_type = "NVMe SSD"
    elif rot_rate == 0:
        disk_type = "SSD"
    elif isinstance(rot_rate, int) and rot_rate > 0:
        disk_type = f"HDD ({_fmt_int(rot_rate)} RPM)"
    else:
        disk_type = "Disco"

    smart_passed: bool | None = None
    smart_status = data.get("smart_status")
    if isinstance(smart_status, dict) and isinstance(smart_status.get("passed"), bool):
        smart_passed = smart_status["passed"]

    power_on_hours: int | None = None
    pot = data.get("power_on_time")
    if isinstance(pot, dict) and isinstance(pot.get("hours"), (int, float)):
        power_on_hours = int(pot["hours"])

    power_cycles: int | None = None
    if isinstance(data.get("power_cycle_count"), (int, float)):
        power_cycles = int(data["power_cycle_count"])

    temp_c: int | None = None
    temp_obj = data.get("temperature")
    if isinstance(temp_obj, dict) and isinstance(temp_obj.get("current"), (int, float)):
        t_val = int(temp_obj["current"])
        if 0 < t_val < 120:
            temp_c = t_val

    health_pct: int | None = None
    tb_written: float | None = None
    tb_read: float | None = None
    error_log_count: int | None = None
    err_sum = (data.get("ata_smart_error_log") or {}).get("summary")
    if isinstance(err_sum, dict) and isinstance(err_sum.get("count"), int):
        error_log_count = int(err_sum["count"])

    findings: list[str] = []
    attributes: list[SmartAttribute] = []
    status = "ok"

    has_any_smart = bool(smart_passed is not None or isinstance(nvme_log, dict) or isinstance(ata_table, list))
    if not has_any_smart:
        return SmartDiskReport(
            device=device,
            mode=mode,
            model=model,
            serial=serial,
            firmware=firmware,
            disk_type=disk_type,
            capacity_gb=capacity_gb,
            smart_passed=None,
            status="neutral",
            status_text="No soportado",
            power_on_hours=power_on_hours,
            power_cycles=power_cycles,
            temp_c=temp_c,
            health_pct=None,
            tb_written=None,
            tb_read=None,
            error_log_count=error_log_count,
            findings=["El dispositivo respondió identificación pero no expone contadores S.M.A.R.T."],
        )

    if smart_passed is False:
        status = _worst_status(status, "bad")
        findings.append("CRÍTICO: S.M.A.R.T. reporta FALLO DE DISCO. Hacé respaldo inmediato de tus archivos.")

    # NVMe health parsing
    if isinstance(nvme_log, dict):
        if power_on_hours is None and isinstance(nvme_log.get("power_on_hours"), (int, float)):
            power_on_hours = int(nvme_log["power_on_hours"])
        if power_cycles is None and isinstance(nvme_log.get("power_cycles"), (int, float)):
            power_cycles = int(nvme_log["power_cycles"])
        if temp_c is None and isinstance(nvme_log.get("temperature"), (int, float)):
            t_val = int(nvme_log["temperature"])
            if 0 < t_val < 120:
                temp_c = t_val

        crit_warn = int(nvme_log.get("critical_warning") or 0)
        pct_used = nvme_log.get("percentage_used")
        avail_spare = nvme_log.get("available_spare")
        spare_thr = nvme_log.get("available_spare_threshold")
        media_err = int(nvme_log.get("media_errors") or 0)
        unsafe_sd = nvme_log.get("unsafe_shutdowns")
        du_read = nvme_log.get("data_units_read")
        du_written = nvme_log.get("data_units_written")

        if isinstance(du_written, (int, float)) and du_written >= 0:
            tb_written = round((float(du_written) * 512_000.0) / (1000**4), 2)
        if isinstance(du_read, (int, float)) and du_read >= 0:
            tb_read = round((float(du_read) * 512_000.0) / (1000**4), 2)

        if isinstance(pct_used, (int, float)):
            health_pct = max(0, min(100, 100 - int(pct_used)))
            if pct_used >= 95:
                status = _worst_status(status, "bad")
                findings.append(f"Desgaste NVMe crítico ({int(pct_used)}% usado — salud restante {health_pct}%).")
            elif pct_used >= 80:
                status = _worst_status(status, "warn")
                findings.append(f"Desgaste NVMe alto ({int(pct_used)}% usado — salud restante {health_pct}%).")

        if crit_warn != 0:
            status = _worst_status(status, "bad")
            findings.append(f"Advertencia crítica NVMe activa (código {crit_warn}).")
        if media_err > 0:
            status = _worst_status(status, "bad")
            findings.append(f"Errores de datos/medios NVMe detectados: {_fmt_int(media_err)}.")
        if isinstance(avail_spare, (int, float)) and isinstance(spare_thr, (int, float)):
            if avail_spare < spare_thr:
                status = _worst_status(status, "bad")
                findings.append(f"Reserva NVMe agotada ({int(avail_spare)}% < umbral {int(spare_thr)}%).")

        nvme_rows = [
            ("01", "Advertencia crítica", str(crit_warn), "bad" if crit_warn else "ok", "0 es normal"),
            ("02", "Temperatura NVMe", f"{temp_c}°C" if temp_c is not None else "N/D", "ok", ""),
            ("03", "Reserva disponible", f"{avail_spare}%" if avail_spare is not None else "N/D", "bad" if (avail_spare is not None and spare_thr is not None and avail_spare < spare_thr) else "ok", f"Umbral: {spare_thr}%" if spare_thr is not None else ""),
            ("05", "Porcentaje usado", f"{pct_used}%" if pct_used is not None else "N/D", "bad" if (pct_used or 0) >= 95 else ("warn" if (pct_used or 0) >= 80 else "ok"), f"Salud restante: {health_pct}%" if health_pct is not None else ""),
            ("07", "Datos escritos (TBW)", f"{tb_written:.2f} TB" if tb_written is not None else "N/D", "ok", ""),
            ("06", "Datos leídos", f"{tb_read:.2f} TB" if tb_read is not None else "N/D", "ok", ""),
            ("0C", "Ciclos de encendido", _fmt_int(power_cycles) if power_cycles is not None else "N/D", "ok", ""),
            ("09", "Horas de encendido", _fmt_int(power_on_hours) if power_on_hours is not None else "N/D", "ok", format_power_on_hours(power_on_hours)),
            ("0D", "Apagados forzados", _fmt_int(int(unsafe_sd)) if isinstance(unsafe_sd, (int, float)) else "N/D", "ok", ""),
            ("0E", "Errores de medio", _fmt_int(media_err), "bad" if media_err > 0 else "ok", "Debe ser 0"),
        ]
        for aid, nm, raw_s, ast, note in nvme_rows:
            attributes.append(SmartAttribute(aid, nm, "-", "-", "-", raw_s, ast, note))

    # ATA/SATA attributes parsing
    if isinstance(ata_table, list):
        for item in ata_table:
            if not isinstance(item, dict):
                continue
            aid = int(item.get("id") or 0)
            aname = str(item.get("name") or f"Attr_{aid}")
            cur_v = item.get("value")
            worst_v = item.get("worst")
            thr_v = item.get("thresh")
            raw_obj = item.get("raw") if isinstance(item.get("raw"), dict) else {}
            raw_str = str(raw_obj.get("string") if raw_obj.get("string") is not None else raw_obj.get("value", ""))
            raw_int = _parse_raw_leading_int(raw_obj)
            when_failed = str(item.get("when_failed") or "").strip()

            ast = "ok"
            note = ""

            if aid == 9 and power_on_hours is None:
                m_dh = re.match(r"^(\d+)d\+(\d+)h", raw_str.strip())
                if m_dh:
                    power_on_hours = int(m_dh.group(1)) * 24 + int(m_dh.group(2))
                elif raw_int is not None and 0 <= raw_int <= 500_000:
                    power_on_hours = raw_int
            elif aid == 12 and power_cycles is None and raw_int is not None and raw_int >= 0:
                power_cycles = raw_int
            elif aid in (194, 190) and temp_c is None and raw_int is not None and 0 < raw_int < 120:
                temp_c = raw_int

            if when_failed:
                ast = "bad"
                status = _worst_status(status, "bad")
                note = f"Falló: {when_failed}"
                findings.append(f"Atributo crítico fallido: {aname} ({when_failed}).")

            if aid == 5 and raw_int is not None and raw_int > 0:
                lvl = "bad" if raw_int >= 50 else "warn"
                ast = _worst_status(ast, lvl)
                status = _worst_status(status, lvl)
                note = "Sectores dañados reemplazados"
                findings.append(f"Sectores reasignados detectados (ID 5): {_fmt_int(raw_int)}. Conviene respaldar y vigilar.")
            elif aid == 196 and raw_int is not None and raw_int > 0:
                ast = _worst_status(ast, "warn")
                status = _worst_status(status, "warn")
                note = "Eventos de reasignación"
                findings.append(f"Eventos de reasignación de sectores (ID 196): {_fmt_int(raw_int)}.")
            elif aid == 197 and raw_int is not None and raw_int > 0:
                lvl = "bad" if raw_int >= 20 else "warn"
                ast = _worst_status(ast, lvl)
                status = _worst_status(status, lvl)
                note = "Sectores pendientes inestables"
                findings.append(f"Sectores pendientes de lectura (ID 197): {_fmt_int(raw_int)}. Riesgo de pérdida de datos.")
            elif aid == 198 and raw_int is not None and raw_int > 0:
                ast = _worst_status(ast, "bad")
                status = _worst_status(status, "bad")
                note = "Sectores incorregibles"
                findings.append(f"Sectores incorregibles sin conexión (ID 198): {_fmt_int(raw_int)}. Respaldo urgente.")
            elif aid == 187 and raw_int is not None and raw_int > 0:
                ast = _worst_status(ast, "warn")
                status = _worst_status(status, "warn")
                note = "Errores de lectura reportados"
                findings.append(f"Errores incorregibles reportados (ID 187): {_fmt_int(raw_int)}.")
            elif aid == 10 and raw_int is not None and raw_int > 0:
                ast = _worst_status(ast, "warn")
                status = _worst_status(status, "warn")
                note = "Reintentos de arranque del motor HDD"
                findings.append(f"Reintentos de giro del motor (ID 10): {_fmt_int(raw_int)}.")
            elif aid == 199 and raw_int is not None and raw_int > 0:
                ast = _worst_status(ast, "warn")
                status = _worst_status(status, "warn")
                note = "Errores de cable/conector SATA"
                findings.append(f"Errores CRC de comunicación SATA (ID 199): {_fmt_int(raw_int)} (posible cable o conector flojo).")
            elif aid == 193 and raw_int is not None and raw_int >= 300_000:
                ast = _worst_status(ast, "warn")
                status = _worst_status(status, "warn")
                note = "Desgaste alto de aparcado de cabezales"
                findings.append(f"Ciclos de carga de cabezales altos (ID 193): {_fmt_int(raw_int)}.")
            elif aid in (231, 232, 233, 177, 202) and isinstance(cur_v, int) and 0 <= cur_v <= 100 and disk_type == "SSD":
                if health_pct is None or cur_v < health_pct:
                    health_pct = cur_v
                if cur_v <= 10:
                    ast = _worst_status(ast, "bad")
                    status = _worst_status(status, "bad")
                    note = "Vida útil SSD crítica"
                    findings.append(f"Vida útil estimada del SSD muy baja ({cur_v}%).")
                elif cur_v <= 25:
                    ast = _worst_status(ast, "warn")
                    status = _worst_status(status, "warn")
                    note = "Vida útil SSD reducida"
                    findings.append(f"Vida útil estimada del SSD reducida ({cur_v}%).")
                else:
                    note = "Indicador de vida SSD"

            attributes.append(
                SmartAttribute(
                    attr_id=f"{aid:02X}",
                    name=aname,
                    current=str(cur_v if cur_v is not None else "-"),
                    worst=str(worst_v if worst_v is not None else "-"),
                    threshold=str(thr_v if thr_v is not None else "-"),
                    raw_value=raw_str,
                    status=ast,
                    note=note,
                )
            )

    if temp_c is not None:
        if temp_c >= 60:
            status = _worst_status(status, "bad")
            findings.append(f"Temperatura crítica del disco ({temp_c}°C). Riesgo de daño térmico.")
        elif temp_c >= 50:
            status = _worst_status(status, "warn")
            findings.append(f"Temperatura elevada del disco ({temp_c}°C). Revisar ventilación.")

    if error_log_count is not None and error_log_count > 0:
        status = _worst_status(status, "warn")
        findings.append(f"El registro interno S.M.A.R.T. acumula {_fmt_int(error_log_count)} error(es) históricos.")

    if power_on_hours is not None and power_on_hours >= 30_000:
        status = _worst_status(status, "warn")
        findings.append(
            f"Uso acumulado prolongado ({format_power_on_hours(power_on_hours)}). Mantené copias de seguridad al día."
        )

    if not findings:
        findings.append("Disco saludable: sin sectores defectuosos ni alertas S.M.A.R.T.")

    status_text = {"ok": "Bueno", "warn": "Precaución", "bad": "Malo"}.get(status, "No soportado")
    return SmartDiskReport(
        device=device,
        mode=mode,
        model=model,
        serial=serial,
        firmware=firmware,
        disk_type=disk_type,
        capacity_gb=capacity_gb,
        smart_passed=smart_passed,
        status=status,
        status_text=status_text,
        power_on_hours=power_on_hours,
        power_cycles=power_cycles,
        temp_c=temp_c,
        health_pct=health_pct,
        tb_written=tb_written,
        tb_read=tb_read,
        error_log_count=error_log_count,
        findings=findings,
        attributes=attributes,
    )


def analyze_hw_errors(payload: dict[str, Any] | None) -> HwErrorSummary | None:
    if not isinstance(payload, dict):
        return None
    source = str(payload.get("source") or "none")
    raw_lines = [str(x).strip() for x in (payload.get("lines") or []) if str(x).strip()]
    findings: list[tuple[str, str]] = []
    seen_cats: set[str] = set()
    for line in raw_lines:
        for rx, desc in HW_ERROR_PATTERNS:
            if rx.search(line):
                findings.append((desc, line[:220]))
                seen_cats.add(desc)
                break
    status = "bad" if findings else ("ok" if source != "none" else "neutral")
    # Treat isolated minor OOM/thermal hints carefully; still alert clearly so user sees them.
    if findings and all("OOM" in c for c in seen_cats):
        status = "warn"
    return HwErrorSummary(
        source=source,
        total_lines=len(raw_lines),
        findings=findings[:25],
        raw_lines=raw_lines[-60:],
        status=status,
    )


def fetch_privileged_health_data(use_pkexec: bool = True, timeout: int = 35) -> tuple[list[SmartDiskReport], HwErrorSummary | None, str]:
    """Ejecuta linux-liviano-maint health-full (solo lectura) vía pkexec o directo si ya es root."""
    if os.name == "nt":
        return [], None, "Lectura S.M.A.R.T. y logs disponible únicamente en Debian Linux."
    if os.geteuid() == 0 and MAINT_BIN.is_file():
        cmd = [str(MAINT_BIN), "health-full"]
    elif use_pkexec and shutil.which("pkexec") and MAINT_BIN.is_file():
        cmd = ["pkexec", str(MAINT_BIN), "health-full"]
    else:
        return [], None, "Se requiere linux-liviano-maint y pkexec (o ejecutar como root)."

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", check=False, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], None, f"Error ejecutando diagnóstico privilegiado: {exc}"

    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0 and not out.startswith("{"):
        return [], None, err or "Autenticación cancelada o sin permisos."
    try:
        payload = json.loads(out)
    except json.JSONDecodeError:
        return [], None, f"Respuesta inesperada de mantenimiento: {(out or err)[:200]}"

    reports = [parse_smart_disk_entry(d) for d in (payload.get("disks") or []) if isinstance(d, dict)]
    hw_summary = analyze_hw_errors(payload.get("hw_errors"))
    return reports, hw_summary, ""


def build_health_report(
    smart_reports: list[SmartDiskReport] | None = None,
    hw_errors: HwErrorSummary | None = None,
    *,
    power_supply_dir: Path = Path("/sys/class/power_supply"),
    hwmon_dir: Path = Path("/sys/class/hwmon"),
    thermal_dir: Path = Path("/sys/class/thermal"),
    block_dir: Path = Path("/sys/block"),
    cpuinfo_path: Path = Path("/proc/cpuinfo"),
    cpu_sys_dir: Path = Path("/sys/devices/system/cpu"),
    check_services: bool = True,
) -> HealthReport:
    ac_online, ac_names, batteries = read_ac_and_batteries(power_supply_dir)
    temps, fans = read_thermals_and_fans(hwmon_dir, thermal_dir)
    cpu = read_cpu_health(cpuinfo_path, cpu_sys_dir)
    ram_used_mb, ram_avail_mb, ram_total_mb, z_orig, z_compr, z_ratio = _read_meminfo_and_zram()
    uptime_s, install_age = _read_uptime_and_age()
    load_avg, psi_mem = _read_load_and_psi()
    disks_basic = read_disks_basic(block_dir)
    disk_spaces = read_disk_spaces()
    hdd_swap_warn = detect_hdd_swap_warning() if check_services else ""
    services, smartd_active = check_core_services() if check_services else ([], False)
    smart_list = list(smart_reports or [])

    # Fan anomaly detection if CPU is hot while fan reports 0 RPM
    max_cpu_temp = max((t.temp_c for t in temps if t.kind == "cpu"), default=None)
    fan_alert = ""
    if max_cpu_temp is not None and max_cpu_temp >= 75.0 and fans and all(f.rpm == 0 for f in fans):
        fan_alert = f"Ventilador en 0 RPM con CPU a {max_cpu_temp:.1f}°C: posible ventilador trabado o desconectado."

    checks: list[CheckRow] = []
    recs: list[str] = []

    # 1. Battery & charging safety
    if not batteries:
        ac_txt = "AC conectado" if ac_online is True else "Sin batería detectada"
        checks.append(CheckRow("Batería y carga", "neutral", ac_txt, "Modo PC de escritorio / VM o batería removida."))
    else:
        for b in batteries:
            cap_txt = f"{b.capacity_pct}%" if b.capacity_pct is not None else "?"
            w_txt = f", {b.power_w:.1f} W" if b.power_w is not None else ""
            checks.append(
                CheckRow(
                    f"Batería ({b.name})",
                    b.safety_status,
                    f"{cap_txt} ({b.status}{w_txt})",
                    b.safety_findings[0],
                )
            )
            if b.safety_status in ("warn", "bad"):
                for f in b.safety_findings:
                    if f not in recs:
                        recs.append(f)

    # 2. Temperatures & cooling
    if temps:
        worst_t = max(temps, key=lambda s: (STATUS_ORDER.get(s.status, 0), s.temp_c))
        t_st = _worst_status(worst_t.status, "bad" if fan_alert else "ok")
        t_val = f"{worst_t.temp_c:.1f}°C ({worst_t.name})"
        t_det = fan_alert or worst_t.note
        checks.append(CheckRow("Temperaturas", t_st, t_val, t_det))
        if t_st == "bad":
            recs.append("Limpiá las rejillas de ventilación, usá la notebook sobre una superficie dura y revisá pasta térmica si sigue caliente.")
        elif t_st == "warn":
            recs.append("Evitá tapar las salidas de aire y cerrá pestañas pesadas si la temperatura supera 75°C.")
    else:
        checks.append(CheckRow("Temperaturas", "neutral", "No expuestas", "El hardware/VM no expone sensores térmicos."))

    # 3. CPU throttling
    cpu_val = f"{cpu.cores} núcleos • {cpu.governor}"
    if cpu.cur_mhz:
        cpu_val += f" ({cpu.cur_mhz:.0f} MHz)"
    checks.append(CheckRow("Procesador (CPU)", cpu.status, cpu_val, cpu.note))
    if cpu.status == "warn":
        recs.append("El CPU se frenó por calor al menos una vez; revisá ventilación y polvo interno.")

    # 4. RAM & zRAM & swap
    ram_pct = (ram_used_mb / ram_total_mb * 100.0) if ram_total_mb > 0 else 0.0
    if ram_total_mb > 0:
        if ram_pct >= 90.0:
            ram_st, ram_det = "bad", "Memoria RAM casi agotada; cerrá pestañas o apps."
        elif ram_pct >= 80.0 or (psi_mem is not None and psi_mem >= 5.0):
            ram_st, ram_det = "warn", "Uso elevado de RAM; zRAM ayuda pero conviene cerrar pestañas."
        else:
            ram_st, ram_det = "ok", f"{ram_avail_mb} MB libres" + (f" • zRAM {z_ratio:.2f}x" if z_ratio else "")
        if hdd_swap_warn:
            ram_st = _worst_status(ram_st, "warn")
            ram_det = hdd_swap_warn
            recs.append(hdd_swap_warn)
        checks.append(CheckRow("Memoria RAM / zRAM", ram_st, f"{ram_used_mb}/{ram_total_mb} MB ({ram_pct:.0f}%)", ram_det))

    # 5. Disk space
    for ds in disk_spaces:
        det = "Espacio suficiente." if ds.status == "ok" else "Conviene liberar espacio (Estado del Sistema → Liberar Espacio)."
        checks.append(CheckRow(f"Espacio en {ds.mount}", ds.status, f"{ds.free_gb:.1f} GB libres ({ds.used_pct:.0f}%)", det))
        if ds.status != "ok":
            recs.append(f"Queda poco espacio libre en {ds.mount} ({ds.free_gb:.1f} GB).")

    # 6. Disks & CrystalDisk SMART
    if smart_list:
        for sr in smart_list:
            hrs_txt = format_power_on_hours(sr.power_on_hours)
            checks.append(
                CheckRow(
                    f"Disco SMART ({sr.device})",
                    sr.status,
                    f"{sr.status_text} • {hrs_txt}",
                    sr.findings[0],
                )
            )
            if sr.status in ("warn", "bad"):
                for f in sr.findings:
                    if f not in recs:
                        recs.append(f)
    elif disks_basic:
        d0 = disks_basic[0]
        sched_note = "Planificador óptimo bfq" if (d0.rotational and d0.scheduler == "bfq") else f"Planificador: {d0.scheduler}"
        checks.append(
            CheckRow(
                "Disco (S.M.A.R.T.)",
                "neutral",
                f"{len(disks_basic)} unidad(es) — pendiente clave admin",
                f"{d0.kind}, {sched_note}. Tocá «S.M.A.R.T. y Logs» para ver horas de uso.",
            )
        )

    # 7. Hardware / kernel logs
    if hw_errors is not None:
        if hw_errors.source == "none":
            checks.append(CheckRow("Logs de hardware", "neutral", "Sin fuente", "No se pudo leer journalctl ni dmesg."))
        elif hw_errors.findings:
            cat0 = hw_errors.findings[0][0]
            checks.append(
                CheckRow(
                    "Logs de hardware",
                    hw_errors.status,
                    f"{len(hw_errors.findings)} alerta(s) / {hw_errors.total_lines} err",
                    cat0,
                )
            )
            recs.append(f"Se detectaron alertas en los logs del arranque: {cat0}.")
        else:
            checks.append(
                CheckRow(
                    "Logs de hardware",
                    "ok",
                    f"0 críticas ({hw_errors.total_lines} líneas err)",
                    "Sin errores graves de disco, CPU, calor ni energía en este arranque.",
                )
            )

    # 8. System services & guardrails
    if services:
        down = [u for u, _d, st in services if st not in ("active", "sin-systemd")]
        if smartd_active:
            checks.append(CheckRow("Guardrail smartd", "warn", "Activo", "smartd está encendido; debe permanecer apagado para 0% CPU."))
            recs.append("smartd está activo; conviene desactivarlo para ahorrar CPU/RAM en reposo.")
        if down:
            checks.append(CheckRow("Servicios clave", "warn", f"{len(down)} inactivo(s)", "Revisar: " + ", ".join(down)))
        else:
            checks.append(CheckRow("Servicios clave", "ok", f"{len(services)}/{len(services)} activos", "Seguridad, RAM y energía operando bien."))

    # Overall verdict
    overall_status = _worst_status(*(c.status for c in checks))
    n_bad = sum(1 for c in checks if c.status == "bad")
    n_warn = sum(1 for c in checks if c.status == "warn")

    if overall_status == "bad":
        overall_title = "Atención requerida"
        overall_summary = f"Se detectaron {n_bad} alerta(s) importante(s)" + (f" y {n_warn} observación(es)." if n_warn else ".")
    elif overall_status == "warn":
        overall_title = "Funcionando — con observaciones"
        overall_summary = f"Sin fallas críticas, pero hay {n_warn} punto(s) para revisar."
    else:
        overall_title = "Todo funcionando bien"
        suffix = " (Ejecutá «S.M.A.R.T. y Logs» para ver horas de uso del disco.)" if not smart_list else ""
        overall_summary = "Temperaturas, batería/carga y recursos en rangos seguros." + suffix

    if not recs:
        recs.append("Sin acciones urgentes. Mantené respaldos periódicos (Timeshift o disco externo) y las rejillas limpias.")

    return HealthReport(
        generated_at=datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        uptime_seconds=uptime_s,
        install_age_label=install_age,
        ac_online=ac_online,
        ac_names=ac_names,
        batteries=batteries,
        temps=temps,
        fans=fans,
        cpu=cpu,
        ram_used_mb=ram_used_mb,
        ram_avail_mb=ram_avail_mb,
        ram_total_mb=ram_total_mb,
        zram_orig_mb=z_orig,
        zram_compr_mb=z_compr,
        zram_ratio=z_ratio,
        hdd_swap_warning=hdd_swap_warn,
        load_avg=load_avg,
        mem_psi_some_avg60=psi_mem,
        disks_basic=disks_basic,
        disk_spaces=disk_spaces,
        services=services,
        smartd_active=smartd_active,
        smart_reports=smart_list,
        hw_errors=hw_errors,
        checks=checks,
        recommendations=recs,
        overall_status=overall_status,
        overall_title=overall_title,
        overall_summary=overall_summary,
    )


def format_report_text(rep: HealthReport) -> str:
    lines = [
        "=== Salud de la PC — Linux Liviano ===",
        f"Fecha        : {rep.generated_at}",
        f"Veredicto    : {rep.overall_title} — {rep.overall_summary}",
        f"Encendida    : {format_duration(rep.uptime_seconds)} (sesión actual)",
        f"Sistema      : {rep.install_age_label}",
        "",
        "Resumen de controles:",
    ]
    for c in rep.checks:
        lines.append(f"  [{STATUS_LABEL.get(c.status, c.status):<10}] {c.area:<24}: {c.value} — {c.detail}")

    if rep.batteries:
        lines.extend(["", "Batería y carga segura:"])
        for b in rep.batteries:
            lines.append(f"  {b.name}: {b.capacity_pct}% ({b.status}) | Salud: {b.health_note}")
            extra = []
            if b.power_w is not None:
                extra.append(f"Potencia: {b.power_w:.2f} W")
            if b.voltage_v is not None:
                vd = f" / nom {b.voltage_design_v:.2f} V" if b.voltage_design_v else ""
                extra.append(f"Voltaje: {b.voltage_v:.2f} V{vd}")
            if b.temp_c is not None:
                extra.append(f"Temp: {b.temp_c:.1f}°C")
            if b.cycle_count is not None:
                extra.append(f"Ciclos: {_fmt_int(b.cycle_count)}")
            if b.eta_hours is not None:
                extra.append(f"Tiempo est.: {format_duration(b.eta_hours * 3600)}")
            if extra:
                lines.append("    " + " | ".join(extra))
            for f in b.safety_findings:
                lines.append(f"    • {f}")

    if rep.temps or rep.fans:
        lines.extend(["", "Temperaturas y ventiladores:"])
        for t in rep.temps:
            lim = f" (máx {t.max_c:.0f}°C / crít {t.crit_c:.0f}°C)" if (t.max_c or t.crit_c) else ""
            lines.append(f"  {t.name} ({t.label}): {t.temp_c:.1f}°C [{STATUS_LABEL.get(t.status, t.status)}]{lim} — {t.note}")
        for fn in rep.fans:
            lines.append(f"  Ventilador {fn.name}: {_fmt_int(fn.rpm)} RPM")

    if rep.smart_reports:
        lines.extend(["", "Discos S.M.A.R.T. (estilo CrystalDisk):"])
        for sr in rep.smart_reports:
            lines.append(
                f"  {sr.device} — {sr.model} ({sr.disk_type}) | Estado: {sr.status_text} | Horas: {format_power_on_hours(sr.power_on_hours)}"
            )
            extras = []
            if sr.power_cycles is not None:
                extras.append(f"Encendidos: {_fmt_int(sr.power_cycles)}")
            if sr.temp_c is not None:
                extras.append(f"Temp: {sr.temp_c}°C")
            if sr.health_pct is not None:
                extras.append(f"Salud SSD/NVMe: {sr.health_pct}%")
            if sr.tb_written is not None:
                extras.append(f"TB escritos: {sr.tb_written:.2f} TB")
            if extras:
                lines.append("    " + " | ".join(extras))
            for f in sr.findings:
                lines.append(f"    • {f}")

    if rep.hw_errors and rep.hw_errors.findings:
        lines.extend(["", f"Alertas de hardware en logs ({rep.hw_errors.source}):"])
        for cat, raw in rep.hw_errors.findings[:10]:
            lines.append(f"  • {cat}: {raw}")

    lines.extend(["", "Recomendaciones:"])
    for r in rep.recommendations:
        lines.append(f"  - {r}")
    return "\n".join(lines)


def _status_palette(status: str) -> tuple[str, str, str]:
    import ui_theme

    if status == "ok":
        return ui_theme.BG_OK_SOFT, ui_theme.FG_OK, "● Bueno"
    if status == "warn":
        return ui_theme.BG_WARN_SOFT, ui_theme.FG_WARN, "▲ Precaución"
    if status == "bad":
        return ui_theme.BG_DANGER_SOFT, ui_theme.FG_ERR, "■ Atención"
    return ui_theme.BG_PAGE, ui_theme.FG_MUTED, "○ N/D"


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import ui_theme

    root = tk.Tk()
    root.title("Salud de la PC — Linux Liviano")
    ui_theme.fit_window(root, 880, 560, min_w=700, min_h=480)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    current_smart: list[SmartDiskReport] = []
    current_hw_errors: list[HwErrorSummary | None] = [None]
    current_report: list[HealthReport | None] = [None]
    sampling_active = [False]
    auto_after_id: list[str | None] = [None]
    auto_var = tk.BooleanVar(value=False)
    status_var = tk.StringVar(value="Listo • 0 MB de RAM cuando cerrás esta ventana.")

    smart_btn_ref: list[tk.Button] = []

    def _header_right(box: tk.Frame) -> None:
        sbtn = ui_theme.make_button(
            box,
            "🔑 S.M.A.R.T. y Logs",
            lambda: run_privileged_scan(),
            variant="primary",
            padx=9,
            pady=4,
            font_size=8,
        )
        sbtn.pack(side=tk.LEFT, padx=(0, 6))
        smart_btn_ref.append(sbtn)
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
        "Salud de la PC",
        "Diagnóstico estilo CrystalDisk, batería, carga segura y temperaturas",
        icon="🩺",
        right_widget_factory=_header_right,
    )

    body = tk.Frame(root, bg=ui_theme.BG_APP, padx=12, pady=8)
    body.pack(fill=tk.BOTH, expand=True)

    # Banner de veredicto general
    banner_outer = tk.Frame(body, bg=ui_theme.BG_OK_SOFT, highlightbackground=ui_theme.BORDER_CARD, highlightthickness=1)
    banner_outer.pack(fill=tk.X, pady=(0, 8))
    banner_in = tk.Frame(banner_outer, bg=ui_theme.BG_OK_SOFT, padx=12, pady=8)
    banner_in.pack(fill=tk.X)

    verdict_icon_var = tk.StringVar(value="●")
    verdict_title_var = tk.StringVar(value="Analizando...")
    verdict_sub_var = tk.StringVar(value="")
    verdict_meta_var = tk.StringVar(value="")

    verdict_icon_lbl = tk.Label(banner_in, textvariable=verdict_icon_var, bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_OK, font=(ui_theme.FONT_UI, 16, "bold"))
    verdict_icon_lbl.pack(side=tk.LEFT, padx=(0, 10))
    vtext = tk.Frame(banner_in, bg=ui_theme.BG_OK_SOFT)
    vtext.pack(side=tk.LEFT, fill=tk.X, expand=True)
    verdict_title_lbl = tk.Label(vtext, textvariable=verdict_title_var, bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 11, "bold"), anchor="w")
    verdict_title_lbl.pack(fill=tk.X)
    verdict_sub_lbl = tk.Label(vtext, textvariable=verdict_sub_var, bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8), anchor="w")
    verdict_sub_lbl.pack(fill=tk.X)
    verdict_meta_lbl = tk.Label(banner_in, textvariable=verdict_meta_var, bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_MONO, 8), justify=tk.RIGHT)
    verdict_meta_lbl.pack(side=tk.RIGHT, padx=(10, 0))

    notebook = ttk.Notebook(body)
    notebook.pack(fill=tk.BOTH, expand=True)

    # --- Tab 1: Resumen ---
    tab_sum = tk.Frame(notebook, bg=ui_theme.BG_APP, padx=8, pady=8)
    notebook.add(tab_sum, text="📋 Resumen")

    sum_tree = ttk.Treeview(tab_sum, columns=("area", "state", "value", "detail"), show="headings", height=8)
    sum_tree.heading("area", text="Área")
    sum_tree.heading("state", text="Estado")
    sum_tree.heading("value", text="Medición")
    sum_tree.heading("detail", text="Diagnóstico")
    sum_tree.column("area", width=155, stretch=False)
    sum_tree.column("state", width=95, anchor=tk.CENTER, stretch=False)
    sum_tree.column("value", width=185)
    sum_tree.column("detail", width=330)
    sum_tree.tag_configure("ok", foreground=ui_theme.FG_OK)
    sum_tree.tag_configure("warn", foreground=ui_theme.FG_WARN)
    sum_tree.tag_configure("bad", foreground=ui_theme.FG_ERR)
    sum_tree.tag_configure("neutral", foreground=ui_theme.FG_MUTED)
    ui_theme.attach_scrollbars(tab_sum, sum_tree).pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    rec_card, rec_in = ui_theme.make_card(tab_sum, padx=10, pady=6)
    rec_card.pack(fill=tk.X)
    tk.Label(rec_in, text="Recomendaciones", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X)
    rec_txt = tk.Text(rec_in, height=3, font=(ui_theme.FONT_UI, 8), bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, wrap=tk.WORD, bd=0, highlightthickness=0)
    ui_theme.attach_scrollbars(rec_in, rec_txt).pack(fill=tk.X, expand=False, pady=(2, 0))

    # --- Tab 2: Batería y Carga ---
    tab_bat = tk.Frame(notebook, bg=ui_theme.BG_APP, padx=8, pady=8)
    notebook.add(tab_bat, text="🔋 Batería y Carga")

    bat_kpi = tk.Frame(tab_bat, bg=ui_theme.BG_APP)
    bat_kpi.pack(fill=tk.X, pady=(0, 6))
    for i in range(4):
        bat_kpi.columnconfigure(i, weight=1, uniform="bkpi")

    b_cap_var = tk.StringVar(value="N/D")
    b_cap_sub = tk.StringVar(value="")
    b_hlt_var = tk.StringVar(value="N/D")
    b_hlt_sub = tk.StringVar(value="")
    b_pwr_var = tk.StringVar(value="N/D")
    b_pwr_sub = tk.StringVar(value="")
    b_tmp_var = tk.StringVar(value="N/D")
    b_tmp_sub = tk.StringVar(value="")

    for col, title, vmain, vsub in (
        (0, "Carga actual", b_cap_var, b_cap_sub),
        (1, "Salud batería", b_hlt_var, b_hlt_sub),
        (2, "Potencia / Voltaje", b_pwr_var, b_pwr_sub),
        (3, "Temp / Ciclos", b_tmp_var, b_tmp_sub),
    ):
        card, cin = ui_theme.make_card(bat_kpi, padx=10, pady=7)
        card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 3, 0 if col == 3 else 3))
        tk.Label(cin, text=title, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
        tk.Label(cin, textvariable=vmain, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 12, "bold")).pack(anchor="w", pady=(1, 1))
        tk.Label(cin, textvariable=vsub, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), wraplength=150, justify=tk.LEFT).pack(anchor="w")

    bat_ctrl = tk.Frame(tab_bat, bg=ui_theme.BG_APP)
    bat_ctrl.pack(fill=tk.X, pady=(0, 6))
    sample_btn_ref: list[tk.Button] = []

    bat_txt = tk.Text(tab_bat, height=10, font=(ui_theme.FONT_UI, 9), bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, wrap=tk.WORD, bd=1, relief=tk.SOLID, padx=8, pady=6)
    bat_txt.tag_configure("ok", foreground=ui_theme.FG_OK, font=(ui_theme.FONT_UI, 9, "bold"))
    bat_txt.tag_configure("warn", foreground=ui_theme.FG_WARN, font=(ui_theme.FONT_UI, 9, "bold"))
    bat_txt.tag_configure("bad", foreground=ui_theme.FG_ERR, font=(ui_theme.FONT_UI, 9, "bold"))
    bat_txt.tag_configure("head", foreground=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"))

    def run_charge_sample() -> None:
        if sampling_active[0]:
            return
        sampling_active[0] = True
        if sample_btn_ref:
            sample_btn_ref[0].configure(state=tk.DISABLED)
        status_var.set("Muestreando carga y temperatura durante 6 segundos (3 lecturas)...")

        def worker() -> None:
            samples: list[str] = []
            for idx in range(3):
                ac_on, _acn, bats = read_ac_and_batteries()
                ts_list, _fs = read_thermals_and_fans()
                max_t = max((t.temp_c for t in ts_list if t.kind == "cpu"), default=None)
                if bats:
                    b0 = bats[0]
                    w_s = f"{b0.power_w:.2f} W" if b0.power_w is not None else "N/D"
                    v_s = f"{b0.voltage_v:.2f} V" if b0.voltage_v is not None else "N/D"
                    t_s = f" | Temp CPU: {max_t:.1f}°C" if max_t is not None else ""
                    samples.append(f"Lectura {idx + 1}: {b0.capacity_pct}% ({b0.status}, AC={'sí' if ac_on else 'no'}) | {w_s} | {v_s}{t_s}")
                else:
                    t_s = f" | Temp CPU: {max_t:.1f}°C" if max_t is not None else ""
                    samples.append(f"Lectura {idx + 1}: Sin batería detectada (AC={'sí' if ac_on else 'no'}){t_s}")
                if idx < 2:
                    time.sleep(2.0)

            def finish() -> None:
                sampling_active[0] = False
                if sample_btn_ref:
                    sample_btn_ref[0].configure(state=tk.NORMAL)
                refresh()
                bat_txt.configure(state=tk.NORMAL)
                bat_txt.insert(tk.END, "\n\n--- Muestreo de estabilidad (6 s) ---\n", "head")
                for ln in samples:
                    bat_txt.insert(tk.END, ln + "\n")
                bat_txt.see(tk.END)
                bat_txt.configure(state=tk.DISABLED)
                status_var.set("Muestreo de carga completado.")

            try:
                root.after(0, finish)
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    s_btn = ui_theme.make_button(bat_ctrl, "⏱️ Probar estabilidad (6 s)", run_charge_sample, variant="secondary", padx=10, pady=4, font_size=8)
    s_btn.pack(side=tk.LEFT)
    sample_btn_ref.append(s_btn)

    def _toggle_auto() -> None:
        if auto_after_id[0] is not None:
            try:
                root.after_cancel(auto_after_id[0])
            except tk.TclError:
                pass
            auto_after_id[0] = None
        if auto_var.get():
            status_var.set("Actualización automática cada 5 s activa (solo mientras la ventana siga abierta).")
            _schedule_auto()
        else:
            status_var.set("Actualización automática desactivada.")

    def _schedule_auto() -> None:
        if not auto_var.get():
            return
        refresh()
        try:
            auto_after_id[0] = root.after(5000, _schedule_auto)
        except tk.TclError:
            auto_after_id[0] = None

    tk.Checkbutton(
        bat_ctrl,
        text="Auto-actualizar cada 5 s (solo con esta ventana abierta)",
        variable=auto_var,
        command=_toggle_auto,
        bg=ui_theme.BG_APP,
        fg=ui_theme.FG_TEXT,
        activebackground=ui_theme.BG_APP,
        font=(ui_theme.FONT_UI, 8),
    ).pack(side=tk.LEFT, padx=(12, 0))

    ui_theme.attach_scrollbars(tab_bat, bat_txt).pack(fill=tk.BOTH, expand=True)

    # --- Tab 3: Temperaturas y CPU ---
    tab_tmp = tk.Frame(notebook, bg=ui_theme.BG_APP, padx=8, pady=8)
    notebook.add(tab_tmp, text="🌡️ Temp y CPU")

    cpu_card, cpu_in = ui_theme.make_card(tab_tmp, padx=10, pady=7)
    cpu_card.pack(fill=tk.X, pady=(0, 6))
    cpu_line_var = tk.StringVar(value="")
    cpu_note_var = tk.StringVar(value="")
    fan_line_var = tk.StringVar(value="")
    tk.Label(cpu_in, textvariable=cpu_line_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X)
    tk.Label(cpu_in, textvariable=cpu_note_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8), anchor="w").pack(fill=tk.X, pady=(2, 0))
    tk.Label(cpu_in, textvariable=fan_line_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w").pack(fill=tk.X, pady=(2, 0))

    tmp_tree = ttk.Treeview(tab_tmp, columns=("sensor", "label", "temp", "limits", "state", "note"), show="headings", height=7)
    tmp_tree.heading("sensor", text="Chip / Zona")
    tmp_tree.heading("label", text="Sensor")
    tmp_tree.heading("temp", text="Actual")
    tmp_tree.heading("limits", text="Máx / Crít")
    tmp_tree.heading("state", text="Estado")
    tmp_tree.heading("note", text="Evaluación")
    tmp_tree.column("sensor", width=120, stretch=False)
    tmp_tree.column("label", width=110, stretch=False)
    tmp_tree.column("temp", width=75, anchor=tk.CENTER, stretch=False)
    tmp_tree.column("limits", width=105, anchor=tk.CENTER, stretch=False)
    tmp_tree.column("state", width=95, anchor=tk.CENTER, stretch=False)
    tmp_tree.column("note", width=260)
    tmp_tree.tag_configure("ok", foreground=ui_theme.FG_OK)
    tmp_tree.tag_configure("warn", foreground=ui_theme.FG_WARN)
    tmp_tree.tag_configure("bad", foreground=ui_theme.FG_ERR)
    ui_theme.attach_scrollbars(tab_tmp, tmp_tree).pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    tk.Label(
        tab_tmp,
        text="Tip para PCs viejas: CPU < 75°C es normal • 75–87°C tibia/revisar polvo • ≥ 88°C sobrecalentamiento (apagar, limpiar rejilla o cambiar pasta térmica).",
        bg=ui_theme.BG_APP,
        fg=ui_theme.FG_MUTED,
        font=(ui_theme.FONT_UI, 8),
        wraplength=760,
        justify=tk.LEFT,
        anchor="w",
    ).pack(fill=tk.X)

    # --- Tab 4: Disco (CrystalDisk) y Logs ---
    tab_disk = tk.Frame(notebook, bg=ui_theme.BG_APP, padx=8, pady=8)
    notebook.add(tab_disk, text="💿 Disco (CrystalDisk)")

    dtop_card, dtop_in = ui_theme.make_card(tab_disk, padx=10, pady=7)
    dtop_card.pack(fill=tk.X, pady=(0, 6))
    dtop_row = tk.Frame(dtop_in, bg=ui_theme.BG_CARD)
    dtop_row.pack(fill=tk.X)

    disk_sel_var = tk.StringVar(value="")
    disk_combo = ttk.Combobox(dtop_row, textvariable=disk_sel_var, state="readonly", width=34)
    disk_combo.pack(side=tk.LEFT, padx=(0, 8))

    dsum_var = tk.StringVar(value="Tocá «🔑 S.M.A.R.T. y Logs» para leer horas de uso, ciclos, salud y errores del disco.")
    dtop_btn = ui_theme.make_button(dtop_row, "🔑 Leer horas y salud", lambda: run_privileged_scan(), variant="primary", padx=10, pady=3, font_size=8)
    dtop_btn.pack(side=tk.RIGHT)
    smart_btn_ref.append(dtop_btn)

    tk.Label(dtop_in, textvariable=dsum_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8), wraplength=760, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(5, 0))

    smart_kpi = tk.Frame(tab_disk, bg=ui_theme.BG_APP)
    smart_kpi.pack(fill=tk.X, pady=(0, 6))
    for i in range(4):
        smart_kpi.columnconfigure(i, weight=1, uniform="skpi")

    d_st_var = tk.StringVar(value="Pendiente")
    d_hr_var = tk.StringVar(value="—")
    d_hr_sub = tk.StringVar(value="Horas totales (CrystalDisk)")
    d_cy_var = tk.StringVar(value="—")
    d_tp_var = tk.StringVar(value="—")

    for col, lbl, val_v, sub_t in (
        (0, "Estado disco", d_st_var, "Bueno / Precaución / Malo"),
        (1, "Horas de uso", d_hr_var, ""),
        (2, "Encendidos / TBW", d_cy_var, "Ciclos de energía"),
        (3, "Temp / Salud", d_tp_var, "S.M.A.R.T."),
    ):
        c, ci = ui_theme.make_card(smart_kpi, padx=9, pady=6)
        c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 3, 0 if col == 3 else 3))
        tk.Label(ci, text=lbl, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
        tk.Label(ci, textvariable=val_v, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 10, "bold")).pack(anchor="w", pady=(1, 0))
        if col == 1:
            tk.Label(ci, textvariable=d_hr_sub, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 7), wraplength=150, justify=tk.LEFT).pack(anchor="w")
        else:
            tk.Label(ci, text=sub_t, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 7)).pack(anchor="w")

    smart_tree = ttk.Treeview(tab_disk, columns=("id", "name", "cur", "worst", "thr", "raw", "note"), show="headings", height=6)
    for cid, ctxt, cw, anc in (
        ("id", "ID", 42, tk.CENTER),
        ("name", "Atributo", 190, tk.W),
        ("cur", "Actual", 55, tk.CENTER),
        ("worst", "Peor", 55, tk.CENTER),
        ("thr", "Umbral", 55, tk.CENTER),
        ("raw", "Valor crudo", 115, tk.W),
        ("note", "Notas / Estado", 240, tk.W),
    ):
        smart_tree.heading(cid, text=ctxt)
        smart_tree.column(cid, width=cw, anchor=anc, stretch=(cid in ("name", "note")))
    smart_tree.tag_configure("ok", foreground=ui_theme.FG_TITLE)
    smart_tree.tag_configure("warn", foreground=ui_theme.FG_WARN)
    smart_tree.tag_configure("bad", foreground=ui_theme.FG_ERR)
    ui_theme.attach_scrollbars(tab_disk, smart_tree, horizontal=True).pack(fill=tk.BOTH, expand=True, pady=(0, 5))

    hw_note_var = tk.StringVar(value="Logs del arranque (errores hardware/kernel): pendientes de consulta con clave admin.")
    tk.Label(tab_disk, textvariable=hw_note_var, bg=ui_theme.BG_APP, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w", wraplength=760, justify=tk.LEFT).pack(fill=tk.X)

    # Footer
    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=12, pady=6)
    footer.pack(fill=tk.X)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)

    def copy_report() -> None:
        if current_report[0] is not None:
            ui_theme.copy_clipboard(format_report_text(current_report[0]), root)
            status_var.set("✓ Reporte copiado al portapapeles.")

    def save_report() -> None:
        if current_report[0] is None:
            return
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
        path = filedialog.asksaveasfilename(
            parent=root,
            title="Guardar reporte de salud",
            initialdir=str(Path.home() / "Documentos") if (Path.home() / "Documentos").is_dir() else str(Path.home()),
            initialfile=f"salud-pc-{stamp}.txt",
            defaultextension=".txt",
            filetypes=[("Texto", "*.txt"), ("Todos", "*.*")],
        )
        if not path:
            return
        try:
            Path(path).write_text(format_report_text(current_report[0]), encoding="utf-8")
            status_var.set(f"✓ Guardado en {path}")
        except OSError as exc:
            messagebox.showerror("Error al guardar", str(exc), parent=root)

    ui_theme.make_button(footer, "📋 Copiar", copy_report, variant="secondary", padx=9, pady=4, font_size=8).pack(side=tk.LEFT, padx=(6, 4))
    ui_theme.make_button(footer, "💾 Guardar .txt", save_report, variant="secondary", padx=9, pady=4, font_size=8).pack(side=tk.LEFT, padx=(0, 4))
    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=11, pady=4, font_size=8).pack(side=tk.LEFT)

    def render_selected_smart(*_args: object) -> None:
        for row_id in smart_tree.get_children():
            smart_tree.delete(row_id)
        if not current_smart:
            d_st_var.set("Pendiente")
            d_hr_var.set("—")
            d_hr_sub.set("Requiere clave admin (solo lectura)")
            d_cy_var.set("—")
            d_tp_var.set("—")
            if current_report[0] and current_report[0].disks_basic:
                for db in current_report[0].disks_basic:
                    smart_tree.insert("", tk.END, values=("--", f"{db.device} ({db.model})", "-", "-", "-", f"{db.size_gb} GB", f"{db.kind} • sched: {db.scheduler}"), tags=("ok",))
            return
        idx = disk_combo.current()
        if idx < 0 or idx >= len(current_smart):
            idx = 0
        sr = current_smart[idx]
        d_st_var.set(sr.status_text)
        d_hr_var.set(f"{_fmt_int(sr.power_on_hours)} h" if sr.power_on_hours is not None else "N/D")
        d_hr_sub.set(format_power_on_hours(sr.power_on_hours) if sr.power_on_hours is not None else "No reportado")
        cy_parts = []
        if sr.power_cycles is not None:
            cy_parts.append(f"{_fmt_int(sr.power_cycles)}x")
        if sr.tb_written is not None:
            cy_parts.append(f"{sr.tb_written:.1f} TB")
        d_cy_var.set(" / ".join(cy_parts) if cy_parts else "N/D")
        tp_parts = []
        if sr.temp_c is not None:
            tp_parts.append(f"{sr.temp_c}°C")
        if sr.health_pct is not None:
            tp_parts.append(f"{sr.health_pct}%")
        d_tp_var.set(" / ".join(tp_parts) if tp_parts else "N/D")

        head_bits = [f"{sr.device} — {sr.model} ({sr.disk_type})"]
        if sr.capacity_gb:
            head_bits.append(f"{sr.capacity_gb:.0f} GB")
        if sr.serial:
            head_bits.append(f"Serie: {sr.serial}")
        dsum_var.set(" | ".join(head_bits) + "\n" + " • ".join(sr.findings))

        for attr in sr.attributes:
            smart_tree.insert(
                "",
                tk.END,
                values=(attr.attr_id, attr.name, attr.current, attr.worst, attr.threshold, attr.raw_value, attr.note or ("OK" if attr.status == "ok" else STATUS_LABEL.get(attr.status, ""))),
                tags=(attr.status if attr.status in ("ok", "warn", "bad") else "ok",),
            )
        if not sr.attributes and sr.raw_note:
            smart_tree.insert("", tk.END, values=("--", "Salida", "-", "-", "-", "-", sr.raw_note[:200]), tags=("ok",))

    disk_combo.bind("<<ComboboxSelected>>", render_selected_smart)

    def refresh() -> None:
        rep = build_health_report(smart_reports=current_smart, hw_errors=current_hw_errors[0])
        current_report[0] = rep

        b_bg, b_fg, _lbl = _status_palette(rep.overall_status)
        icon_char = {"ok": "✓", "warn": "▲", "bad": "■"}.get(rep.overall_status, "●")
        for w in (banner_outer, banner_in, verdict_icon_lbl, vtext, verdict_title_lbl, verdict_sub_lbl, verdict_meta_lbl):
            w.configure(bg=b_bg)
        verdict_icon_lbl.configure(fg=b_fg)
        verdict_icon_var.set(icon_char)
        verdict_title_var.set(rep.overall_title)
        verdict_sub_var.set(rep.overall_summary)
        verdict_meta_var.set(f"Encendida: {format_duration(rep.uptime_seconds)}\n{rep.generated_at.split()[-1]}")

        # Tab 1: Resumen
        for rid in sum_tree.get_children():
            sum_tree.delete(rid)
        for c in rep.checks:
            _bg, _fg, badge = _status_palette(c.status)
            sum_tree.insert("", tk.END, values=(c.area, badge, c.value, c.detail), tags=(c.status,))

        rec_txt.configure(state=tk.NORMAL)
        rec_txt.delete("1.0", tk.END)
        rec_txt.insert("1.0", "\n".join(f"• {r}" for r in rep.recommendations))
        rec_txt.configure(state=tk.DISABLED)

        # Tab 2: Batería y carga
        bat_txt.configure(state=tk.NORMAL)
        bat_txt.delete("1.0", tk.END)
        if rep.batteries:
            b0 = rep.batteries[0]
            b_cap_var.set(f"{b0.capacity_pct}%" if b0.capacity_pct is not None else "N/D")
            eta_s = f" (~{format_duration(b0.eta_hours * 3600)})" if b0.eta_hours is not None else ""
            b_cap_sub.set(f"{b0.status}{eta_s}")
            b_hlt_var.set(f"{b0.health_pct:.0f}%" if b0.health_pct is not None else "N/D")
            b_hlt_sub.set(b0.health_note)
            b_pwr_var.set(f"{b0.power_w:.1f} W" if b0.power_w is not None else "N/D")
            v_str = f"{b0.voltage_v:.2f} V" if b0.voltage_v is not None else "Voltaje N/D"
            if b0.voltage_design_v:
                v_str += f" (nom {b0.voltage_design_v:.1f} V)"
            b_pwr_sub.set(v_str)
            b_tmp_var.set(f"{b0.temp_c:.1f}°C" if b0.temp_c is not None else "Sin sensor")
            b_tmp_sub.set(f"Ciclos: {_fmt_int(b0.cycle_count)}" if b0.cycle_count is not None else "Ciclos: N/D")

            ac_lbl = "Conectado" if rep.ac_online is True else ("Desconectado" if rep.ac_online is False else "No reportado")
            bat_txt.insert(tk.END, f"Cargador AC: {ac_lbl}", "head")
            if rep.ac_names:
                bat_txt.insert(tk.END, f"  ({', '.join(rep.ac_names)})\n")
            else:
                bat_txt.insert(tk.END, "\n")

            for b in rep.batteries:
                st_tag = b.safety_status if b.safety_status in ("ok", "warn", "bad") else "ok"
                st_title = {"ok": "CARGA / BATERÍA SEGURA", "warn": "REVISAR CARGA O DESGASTE", "bad": "ALERTA DE SEGURIDAD EN BATERÍA / CARGADOR"}.get(st_tag, "")
                bat_txt.insert(tk.END, f"\n[{b.name}] {st_title}\n", st_tag)
                if b.manufacturer or b.model:
                    bat_txt.insert(tk.END, f"Modelo: {b.manufacturer} {b.model} ({b.technology or 'Li-ion'})\n")
                if b.energy_full_wh and b.energy_design_wh:
                    bat_txt.insert(tk.END, f"Capacidad actual / fábrica: {b.energy_full_wh:.1f} Wh / {b.energy_design_wh:.1f} Wh\n")
                if b.charge_end_pct is not None:
                    bat_txt.insert(tk.END, f"Umbral de carga configurado: {b.charge_start_pct or '?'}% – {b.charge_end_pct}%\n")
                bat_txt.insert(tk.END, f"Estado firmware: {b.firmware_health}\n")
                for f in b.safety_findings:
                    bat_txt.insert(tk.END, f"  • {f}\n")
        else:
            b_cap_var.set("Sin bat.")
            b_cap_sub.set("PC / VM / AC directo")
            b_hlt_var.set("N/A")
            b_hlt_sub.set("Sin batería instalada")
            b_pwr_var.set("N/A")
            b_pwr_sub.set(f"AC: {'sí' if rep.ac_online else 'no/N/D'}")
            b_tmp_var.set("N/A")
            b_tmp_sub.set("—")
            bat_txt.insert(tk.END, "No se detectó batería de notebook en este equipo (o está corriendo en una VM / sin batería instalada).\n\n", "head")
            bat_txt.insert(tk.END, "Si esta es una notebook real con batería colocada y no aparece aquí, verificá que esté bien encastrada y limpia de sulfato.\n")
        bat_txt.insert(tk.END, "\nConsejos de seguridad eléctrica para notebooks viejas:\n", "head")
        bat_txt.insert(tk.END, "• Usá siempre un cargador con el mismo voltaje (V) y amperaje (A) igual o mayor.\n")
        bat_txt.insert(tk.END, "• Si el cargador quema al tacto, chispea o la batería se hincha, dejá de usarlo inmediatamente.\n")
        bat_txt.insert(tk.END, "• Evitá cargar la notebook sobre la cama o almohadas.\n")
        bat_txt.configure(state=tk.DISABLED)

        # Tab 3: Temp y CPU
        freq_s = f"{rep.cpu.cur_mhz:.0f} MHz" if rep.cpu.cur_mhz else "N/D"
        if rep.cpu.max_mhz:
            freq_s += f" / máx {rep.cpu.max_mhz:.0f} MHz"
        cpu_line_var.set(f"{rep.cpu.model}  •  {rep.cpu.cores} núcleos  •  {freq_s}  •  {rep.cpu.governor}")
        cpu_note_var.set(rep.cpu.note)
        fan_line_var.set(
            "Ventiladores: " + ", ".join(f"{f.name}: {_fmt_int(f.rpm)} RPM" for f in rep.fans)
            if rep.fans
            else "Ventiladores: RPM no expuestas por el firmware/BIOS."
        )
        for rid in tmp_tree.get_children():
            tmp_tree.delete(rid)
        if rep.temps:
            for t in rep.temps:
                _bg, _fg, badge = _status_palette(t.status)
                lim = f"{t.max_c:.0f}°C / {t.crit_c:.0f}°C" if (t.max_c and t.crit_c) else (f"crít {t.crit_c:.0f}°C" if t.crit_c else (f"máx {t.max_c:.0f}°C" if t.max_c else "Estándar"))
                tmp_tree.insert("", tk.END, values=(t.name, t.label, f"{t.temp_c:.1f}°C", lim, badge, t.note), tags=(t.status,))
        else:
            tmp_tree.insert("", tk.END, values=("Sin sensores", "-", "-", "-", "○ N/D", "Este equipo/VM no expone sensores térmicos."), tags=("ok",))

        # Tab 4: Disco y Logs
        if current_smart:
            opts = [f"{sr.device} — {sr.model} ({sr.status_text})" for sr in current_smart]
            disk_combo["values"] = opts
            if disk_combo.current() < 0 or disk_combo.current() >= len(opts):
                disk_combo.current(0)
        else:
            disk_combo["values"] = ["(Tocá «Leer horas y salud» para escanear)"]
            disk_combo.current(0)
        render_selected_smart()

        if rep.hw_errors is not None:
            if rep.hw_errors.findings:
                cats = ", ".join(sorted({c for c, _r in rep.hw_errors.findings})[:3])
                hw_note_var.set(f"Logs ({rep.hw_errors.source}): {len(rep.hw_errors.findings)} alerta(s) detectada(s) — {cats}.")
            elif rep.hw_errors.source == "none":
                hw_note_var.set("Logs del arranque no disponibles en este entorno.")
            else:
                hw_note_var.set(f"Logs ({rep.hw_errors.source}): 0 alertas críticas de hardware ({rep.hw_errors.total_lines} líneas de error general).")

    def run_privileged_scan() -> None:
        for b in smart_btn_ref:
            b.configure(state=tk.DISABLED)
        status_var.set("Solicitando lectura S.M.A.R.T. y logs de hardware (solo lectura)...")

        def worker() -> None:
            reports, hw_err, err_msg = fetch_privileged_health_data()

            def apply_result() -> None:
                for b in smart_btn_ref:
                    b.configure(state=tk.NORMAL)
                if err_msg:
                    status_var.set(err_msg)
                    return
                current_smart[:] = reports
                current_hw_errors[0] = hw_err
                refresh()
                notebook.select(tab_disk)
                status_var.set(f"✓ Lectura S.M.A.R.T. completada ({len(reports)} disco(s)).")

            try:
                root.after(0, apply_result)
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_destroy(event: tk.Event) -> None:
        if event.widget is root and auto_after_id[0] is not None:
            try:
                root.after_cancel(auto_after_id[0])
            except tk.TclError:
                pass
            auto_after_id[0] = None

    root.bind("<Destroy>", _on_destroy, add="+")
    root.bind("<Escape>", lambda _e: root.destroy())
    refresh()
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico de salud de PC, CrystalDisk S.M.A.R.T., batería y temperaturas.")
    parser.add_argument("--cli", action="store_true", help="Mostrar reporte completo en consola")
    parser.add_argument("--json", action="store_true", help="Emitir reporte en formato JSON")
    parser.add_argument("--smart", action="store_true", help="Incluir lectura S.M.A.R.T. y logs (usa pkexec o root)")
    args = parser.parse_args(argv)

    smart_list: list[SmartDiskReport] = []
    hw_err: HwErrorSummary | None = None
    if args.smart:
        smart_list, hw_err, err_msg = fetch_privileged_health_data(use_pkexec=(os.geteuid() != 0 if hasattr(os, "geteuid") else True))
        if err_msg and not args.json:
            print(f"Aviso S.M.A.R.T.: {err_msg}", file=sys.stderr)

    rep = build_health_report(smart_reports=smart_list, hw_errors=hw_err)
    if args.json:
        print(json.dumps(asdict(rep), ensure_ascii=False, indent=2))
        return 0
    if args.cli:
        print(format_report_text(rep))
        return 0
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
