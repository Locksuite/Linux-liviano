#!/usr/bin/env python3
"""Motor puro para el instalador gráfico 100% offline de Linux-liviano (0 MB en reposo).

Provee detección segura de discos internos (excluyendo el pendrive de arranque),
presets de idioma/región/teclado, detección de GPU NVIDIA antigua para Modo Video Seguro,
validaciones y construcción de comandos sin exponer contraseñas en argv.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Iterable

MIN_DISK_BYTES = 10 * 1024 * 1024 * 1024  # 10 GiB
VALID_DISK_RE = re.compile(r"^/dev/(sd[a-z]+|nvme[0-9]+n[0-9]+|vd[a-z]+|mmcblk[0-9]+)$")
EXCLUDED_PREFIXES = ("loop", "ram", "zram", "sr", "fd", "dm-")
LEGACY_NVIDIA_TOKENS = (
    "c51",
    "geforce go 6",
    "geforce 6",
    "geforce go 7",
    "geforce 7",
    "geforce 8",
    "geforce 9",
    "mcp61",
    "mcp67",
    "mcp73",
    "mcp77",
    "mcp79",
    "nv40",
    "nv41",
    "nv42",
    "nv43",
    "nv44",
    "nv46",
    "nv47",
    "nv49",
    "nv4b",
    "nv4c",
    "nv4e",
    "g70",
    "g71",
    "g72",
    "g73",
    "quadro nvs",
)
SAFE_VIDEO_PARAM_LEGACY_NVIDIA = "nomodeset nouveau.modeset=0"
ALLOWED_SAFE_VIDEO_PARAMS = (
    SAFE_VIDEO_PARAM_LEGACY_NVIDIA,
    "nouveau.modeset=0",
    "nomodeset",
)


@dataclass(frozen=True)
class RegionPreset:
    key: str
    label: str
    locale: str
    timezone: str
    kbd_layout: str
    redshift_lat: str
    redshift_lon: str
    firefox_lang: str


REGION_PRESETS: tuple[RegionPreset, ...] = (
    RegionPreset(
        key="ar",
        label="Argentina — Español (latam, UTC-3)",
        locale="es_AR.UTF-8",
        timezone="America/Argentina/Buenos_Aires",
        kbd_layout="latam",
        redshift_lat="-34.60",
        redshift_lon="-58.38",
        firefox_lang="es-ar",
    ),
    RegionPreset(
        key="es",
        label="España — Español (es, UTC+1)",
        locale="es_ES.UTF-8",
        timezone="Europe/Madrid",
        kbd_layout="es",
        redshift_lat="40.42",
        redshift_lon="-3.70",
        firefox_lang="es-es",
    ),
    RegionPreset(
        key="mx",
        label="México — Español (latam, UTC-6)",
        locale="es_MX.UTF-8",
        timezone="America/Mexico_City",
        kbd_layout="latam",
        redshift_lat="19.43",
        redshift_lon="-99.13",
        firefox_lang="es-mx",
    ),
    RegionPreset(
        key="co",
        label="Colombia — Español (latam, UTC-5)",
        locale="es_CO.UTF-8",
        timezone="America/Bogota",
        kbd_layout="latam",
        redshift_lat="4.71",
        redshift_lon="-74.07",
        firefox_lang="es-ar",
    ),
    RegionPreset(
        key="cl",
        label="Chile — Español (latam, UTC-4)",
        locale="es_CL.UTF-8",
        timezone="America/Santiago",
        kbd_layout="latam",
        redshift_lat="-33.45",
        redshift_lon="-70.67",
        firefox_lang="es-cl",
    ),
    RegionPreset(
        key="uy",
        label="Uruguay — Español (latam, UTC-3)",
        locale="es_UY.UTF-8",
        timezone="America/Montevideo",
        kbd_layout="latam",
        redshift_lat="-34.90",
        redshift_lon="-56.16",
        firefox_lang="es-ar",
    ),
    RegionPreset(
        key="il",
        label="Israel — Español / Hebreo (latam+il, UTC+2)",
        locale="es_AR.UTF-8",
        timezone="Asia/Jerusalem",
        kbd_layout="latam,il",
        redshift_lat="31.77",
        redshift_lon="35.21",
        firefox_lang="es-ar",
    ),
    RegionPreset(
        key="us",
        label="Estados Unidos — English (us, UTC-5)",
        locale="en_US.UTF-8",
        timezone="America/New_York",
        kbd_layout="us",
        redshift_lat="40.71",
        redshift_lon="-74.01",
        firefox_lang="en-us",
    ),
)

DEFAULT_REGION_KEY = "ar"


def get_region_preset(key: str) -> RegionPreset:
    for preset in REGION_PRESETS:
        if preset.key == key:
            return preset
    return REGION_PRESETS[0]


@dataclass(frozen=True)
class DiskInfo:
    path: str
    name: str
    size_bytes: int
    model: str
    transport: str
    removable: bool
    rotational: bool

    @property
    def media_type(self) -> str:
        return "HDD" if self.rotational else "SSD/NVMe"

    @property
    def size_gb_str(self) -> str:
        gb = self.size_bytes / (1000 ** 3)
        if gb >= 100:
            return f"{round(gb)} GB"
        return f"{gb:.1f} GB"

    @property
    def display_label(self) -> str:
        model = self.model.strip() or "Disco sin nombre"
        extra = " [USB/Removible]" if self.removable or self.transport.lower() == "usb" else ""
        return f"{self.path} — {model} — {self.size_gb_str} ({self.media_type}){extra}"


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "si", "sí")
    return False


def _as_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        raw = value.strip()
        if raw.isdigit():
            return int(raw)
    return 0


def _normalize_disk_path(disk: str) -> str:
    cleaned = (disk or "").strip()
    if not cleaned:
        return ""
    if not cleaned.startswith("/dev/"):
        cleaned = f"/dev/{cleaned}"
    return cleaned.rstrip("/")


def parse_lsblk_disks(
    lsblk_json: str,
    boot_disk: str = "",
    include_removable: bool = False,
) -> list[DiskInfo]:
    """Filtra discos de destino seguros a partir de la salida JSON de lsblk."""
    if not lsblk_json or not lsblk_json.strip():
        return []
    try:
        payload = json.loads(lsblk_json)
    except json.JSONDecodeError:
        return []

    blockdevices = payload.get("blockdevices", [])
    if not isinstance(blockdevices, list):
        return []

    boot_norm = _normalize_disk_path(boot_disk)
    disks: list[DiskInfo] = []

    for dev in blockdevices:
        if not isinstance(dev, dict):
            continue
        dev_type = str(dev.get("type") or "").strip().lower()
        if dev_type != "disk":
            continue

        name = str(dev.get("name") or dev.get("kname") or "").strip()
        if not name or name.startswith(EXCLUDED_PREFIXES):
            continue

        path = _normalize_disk_path(str(dev.get("path") or name))
        if not VALID_DISK_RE.match(path):
            continue
        if boot_norm and path == boot_norm:
            continue

        size_bytes = _as_int(dev.get("size"))
        if size_bytes < MIN_DISK_BYTES:
            continue

        transport = str(dev.get("tran") or "").strip().lower()
        removable = _as_bool(dev.get("rm"))
        hotplug = _as_bool(dev.get("hotplug"))
        is_ext = transport == "usb" or removable or hotplug
        if is_ext and not include_removable:
            continue

        rotational = _as_bool(dev.get("rota"))
        model = str(dev.get("model") or "").strip()
        disks.append(
            DiskInfo(
                path=path,
                name=name,
                size_bytes=size_bytes,
                model=model,
                transport=transport,
                removable=is_ext,
                rotational=rotational,
            )
        )

    disks.sort(key=lambda d: (1 if d.removable else 0, d.path))
    return disks


def detect_boot_disk() -> str:
    """Devuelve el disco físico desde el cual está montado '/' (ej. /dev/sdb)."""
    if not shutil.which("findmnt") or not shutil.which("lsblk"):
        return ""
    try:
        src_proc = subprocess.run(
            ["findmnt", "-no", "SOURCE", "/"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        root_src = src_proc.stdout.strip().splitlines()[0] if src_proc.stdout.strip() else ""
        if not root_src or not root_src.startswith("/dev/"):
            return ""
        pk_proc = subprocess.run(
            ["lsblk", "-no", "PKNAME", root_src],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        pkname = pk_proc.stdout.strip().splitlines()[0] if pk_proc.stdout.strip() else ""
        if not pkname:
            # Podría estar montado directo sobre el dispositivo de bloque entero.
            return _normalize_disk_path(root_src)
        return _normalize_disk_path(pkname)
    except (OSError, subprocess.SubprocessError, IndexError):
        return ""


def list_target_disks(include_removable: bool = False) -> tuple[list[DiskInfo], str]:
    """Ejecuta lsblk y retorna (discos_candidatos, disco_de_arranque)."""
    boot_disk = detect_boot_disk()
    if not shutil.which("lsblk"):
        return [], boot_disk
    try:
        proc = subprocess.run(
            ["lsblk", "-J", "-b", "-o", "NAME,KNAME,PATH,SIZE,MODEL,TRAN,RM,ROTA,TYPE,HOTPLUG"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
        if proc.returncode != 0:
            return [], boot_disk
        return parse_lsblk_disks(proc.stdout, boot_disk=boot_disk, include_removable=include_removable), boot_disk
    except (OSError, subprocess.SubprocessError):
        return [], boot_disk


def detect_safe_video_recommendation(
    lspci_text: str | None = None,
    cmdline_text: str | None = None,
) -> tuple[bool, str, str]:
    """Detecta si conviene activar Modo Video Seguro y qué parámetro de kernel usar.

    Retorna (recommended, kernel_param, reason), donde kernel_param es
    'nomodeset nouveau.modeset=0', 'nouveau.modeset=0' o 'nomodeset'.
    """
    if cmdline_text is None:
        cmdline_path = Path("/proc/cmdline")
        try:
            cmdline_text = cmdline_path.read_text(encoding="utf-8", errors="replace") if cmdline_path.is_file() else ""
        except OSError:
            cmdline_text = ""

    if lspci_text is None:
        lspci_text = ""
        if shutil.which("lspci"):
            try:
                proc = subprocess.run(
                    ["lspci", "-nn"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                    check=False,
                )
                if proc.returncode == 0:
                    lspci_text = proc.stdout
            except (OSError, subprocess.SubprocessError):
                lspci_text = ""

    for line in lspci_text.splitlines():
        low = line.lower()
        if not any(tag in low for tag in ("vga", "3d", "display")):
            continue
        if "nvidia" not in low and "10de:" not in low:
            continue
        if any(tok in low for tok in LEGACY_NVIDIA_TOKENS):
            desc = line.split(":", 2)[-1].strip() if ":" in line else line.strip()
            if len(desc) > 64:
                desc = desc[:61] + "..."
            return (
                True,
                SAFE_VIDEO_PARAM_LEGACY_NVIDIA,
                f"GPU NVIDIA antigua detectada ({desc}) — recomendado para evitar pantalla con rayas o consola sin escritorio",
            )

    cmd_tokens = cmdline_text.lower().split()
    if "nouveau.modeset=0" in cmd_tokens:
        return True, SAFE_VIDEO_PARAM_LEGACY_NVIDIA, "Arranque actual en Modo Video Seguro (nomodeset nouveau.modeset=0)"
    if "nomodeset" in cmd_tokens:
        return True, "nomodeset", "Arranque actual en Modo Video Seguro (nomodeset)"

    return False, SAFE_VIDEO_PARAM_LEGACY_NVIDIA, ""


def detect_legacy_nvidia_gpu(
    lspci_text: str | None = None,
    cmdline_text: str | None = None,
) -> tuple[bool, str]:
    """Wrapper compatible: detecta si conviene activar Modo Video Seguro."""
    rec, _param, reason = detect_safe_video_recommendation(lspci_text=lspci_text, cmdline_text=cmdline_text)
    return rec, reason


def detect_autologin_user(conf_path: str = "/etc/lightdm/lightdm.conf.d/50-autologin.conf") -> str:
    """Lee el usuario configurado con auto-login en LightDM (o 'usuario')."""
    path = Path(conf_path)
    try:
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if stripped.startswith("autologin-user="):
                    user = stripped.split("=", 1)[1].strip()
                    if re.match(r"^[a-z_][a-z0-9_-]{0,31}$", user):
                        return user
    except OSError:
        pass
    return "usuario"


def partition_path_for(disk_path: str, part_num: int) -> str:
    """Retorna la ruta de partición compatible con SATA/USB (/dev/sda1) y NVMe/eMMC (/dev/nvme0n1p1)."""
    disk = _normalize_disk_path(disk_path)
    if disk and disk[-1].isdigit():
        return f"{disk}p{part_num}"
    return f"{disk}{part_num}"


def validate_admin_password(pw1: str, pw2: str) -> tuple[bool, str]:
    """Valida la contraseña secreta de administrador (root y GRUB)."""
    if not pw1:
        return False, "Escribí una contraseña de administrador."
    if any(ch in pw1 for ch in ("\x00", "\n", "\r")):
        return False, "La contraseña contiene caracteres no permitidos."
    if len(pw1) < 6:
        return False, "La contraseña debe tener al menos 6 caracteres."
    if pw1 != pw2:
        return False, "Las contraseñas no coinciden. Revisá ambos campos."
    return True, ""


def validate_target_disk(
    disk_path: str,
    boot_disk: str,
    available_disks: Iterable[DiskInfo],
) -> tuple[bool, str]:
    """Valida que el disco seleccionado sea válido, no sea el de arranque y tenga tamaño suficiente."""
    norm = _normalize_disk_path(disk_path)
    boot_norm = _normalize_disk_path(boot_disk)
    if not norm:
        return False, "Seleccioná un disco interno de destino."
    if not VALID_DISK_RE.match(norm):
        return False, f"Ruta de disco inválida: {norm}"
    if boot_norm and norm == boot_norm:
        return False, "Por seguridad, no podés instalar sobre el mismo pendrive desde el que iniciaste."
    matched = next((d for d in available_disks if d.path == norm), None)
    if matched is None:
        return False, "El disco seleccionado ya no está disponible. Pulsá Actualizar."
    if matched.size_bytes < MIN_DISK_BYTES:
        return False, "El disco seleccionado es demasiado pequeño (mínimo 10 GB)."
    return True, ""


def generate_target_fstab(root_uuid: str, esp_uuid: str) -> str:
    """Genera el /etc/fstab optimizado para el disco interno (sin swap en disco)."""
    r_uuid = root_uuid.strip()
    e_uuid = esp_uuid.strip()
    if not r_uuid or not e_uuid:
        raise ValueError("Los UUIDs de raíz y EFI son obligatorios.")
    return (
        "# /etc/fstab: Linux-liviano instalado en disco interno (sin swap física)\n"
        f"UUID={r_uuid}\t/\text4\tnoatime,commit=30,errors=remount-ro\t0\t1\n"
        f"UUID={e_uuid}\t/boot/efi\tvfat\tumask=0077,nofail\t0\t2\n"
    )


def build_install_command(
    backend_path: str,
    disk_path: str,
    preset: RegionPreset,
    target_user: str,
    safe_video: bool,
    dry_run: bool = False,
    safe_video_param: str = SAFE_VIDEO_PARAM_LEGACY_NVIDIA,
) -> list[str]:
    """Construye la lista de argumentos para el backend privilegiado SIN la contraseña."""
    cmd = [
        str(backend_path),
        "--disk",
        _normalize_disk_path(disk_path),
        "--locale",
        preset.locale,
        "--timezone",
        preset.timezone,
        "--kbd",
        preset.kbd_layout,
        "--lat",
        preset.redshift_lat,
        "--lon",
        preset.redshift_lon,
        "--user",
        target_user.strip() or "usuario",
        "--safe-video",
        "1" if safe_video else "0",
    ]
    if safe_video and safe_video_param in ALLOWED_SAFE_VIDEO_PARAMS:
        cmd.extend(["--safe-video-param", safe_video_param])
    if dry_run:
        cmd.append("--dry-run")
    return cmd
