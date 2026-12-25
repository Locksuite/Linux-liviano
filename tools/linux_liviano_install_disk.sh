#!/usr/bin/env bash
# Backend privilegiado del instalador gráfico 100% offline de Linux-liviano (USB -> disco interno).
# La contraseña de administrador (root y GRUB) se lee EXCLUSIVAMENTE por stdin (nunca por argv).

set -euo pipefail

export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

VALID_DISK_RE='^/dev/(sd[a-z]+|nvme[0-9]+n[0-9]+|vd[a-z]+|mmcblk[0-9]+)$'

TARGET_DISK=""
LOCALE_NAME="es_AR.UTF-8"
TIMEZONE_NAME="America/Argentina/Buenos_Aires"
KBD_LAYOUT="latam"
REDSHIFT_LAT="-34.60"
REDSHIFT_LON="-58.38"
TARGET_USER="usuario"
SAFE_VIDEO="0"
SAFE_VIDEO_PARAM="nomodeset nouveau.modeset=0"
PARTITION_TABLE="auto"
EFFECTIVE_PT="mbr"
DRY_RUN=0

MNT=""
MOUNTED_BINDS=()
MOUNTED_ESP=0
MOUNTED_ROOT=0
MONITOR_PID=""

progress() {
    local pct="$1"
    local msg="$2"
    printf 'PROGRESS:%s:%s\n' "$pct" "$msg"
}

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

usage() {
    cat <<'EOF'
Uso: linux_liviano_install_disk.sh --disk /dev/sdX [opciones]

Lee la contraseña secreta de administrador (root y GRUB) desde la primera línea de stdin.
Opciones:
  --disk PATH               Disco destino (obligatorio, ej. /dev/sda o /dev/nvme0n1)
  --locale LOCALE           Locale del sistema (default: es_AR.UTF-8)
  --timezone TZ             Zona horaria IANA (default: America/Argentina/Buenos_Aires)
  --kbd LAYOUT              Distribución de teclado X11 (default: latam)
  --lat VALOR               Latitud para Redshift offline (default: -34.60)
  --lon VALOR               Longitud para Redshift offline (default: -58.38)
  --user NOMBRE             Usuario cotidiano con auto-login (default: usuario)
  --safe-video 0|1          Activar Modo Video Seguro en GRUB (default: 0)
  --safe-video-param VAL    nomodeset nouveau.modeset=0, nouveau.modeset=0 o nomodeset (default: nomodeset nouveau.modeset=0)
  --partition-table MODO    Tabla de particiones: auto|mbr|gpt (default: auto)
  --dry-run                 Validar parámetros y simular sin modificar discos
  -h, --help                Mostrar esta ayuda
EOF
}

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --disk)
            TARGET_DISK="${2:-}"
            shift 2
            ;;
        --locale)
            LOCALE_NAME="${2:-}"
            shift 2
            ;;
        --timezone)
            TIMEZONE_NAME="${2:-}"
            shift 2
            ;;
        --kbd)
            KBD_LAYOUT="${2:-}"
            shift 2
            ;;
        --lat)
            REDSHIFT_LAT="${2:-}"
            shift 2
            ;;
        --lon)
            REDSHIFT_LON="${2:-}"
            shift 2
            ;;
        --user)
            TARGET_USER="${2:-}"
            shift 2
            ;;
        --safe-video)
            SAFE_VIDEO="${2:-0}"
            shift 2
            ;;
        --safe-video-param)
            SAFE_VIDEO_PARAM="${2:-nomodeset nouveau.modeset=0}"
            shift 2
            ;;
        --partition-table)
            PARTITION_TABLE="${2:-auto}"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            die "Opción desconocida: $1"
            ;;
    esac
done

stop_monitor() {
    if [[ -n "$MONITOR_PID" ]]; then
        kill "$MONITOR_PID" >/dev/null 2>&1 || true
        wait "$MONITOR_PID" >/dev/null 2>&1 || true
        MONITOR_PID=""
    fi
}

cleanup() {
    local rc=$?
    set +e
    stop_monitor
    if [[ -n "$MNT" && -d "$MNT" ]]; then
        local idx
        for (( idx=${#MOUNTED_BINDS[@]}-1; idx>=0; idx-- )); do
            umount "${MNT}/${MOUNTED_BINDS[$idx]}" >/dev/null 2>&1 || umount -lf "${MNT}/${MOUNTED_BINDS[$idx]}" >/dev/null 2>&1 || true
        done
        if [[ "$MOUNTED_ESP" -eq 1 ]]; then
            umount "${MNT}/boot/efi" >/dev/null 2>&1 || umount -lf "${MNT}/boot/efi" >/dev/null 2>&1 || true
        fi
        if [[ "$MOUNTED_ROOT" -eq 1 ]]; then
            umount "$MNT" >/dev/null 2>&1 || umount -lf "$MNT" >/dev/null 2>&1 || true
        fi
        rmdir "$MNT" >/dev/null 2>&1 || true
    fi
    return "$rc"
}
trap cleanup EXIT

part_path() {
    local disk="$1"
    local num="$2"
    if [[ "$disk" =~ [0-9]$ ]]; then
        printf '%sp%s' "$disk" "$num"
    else
        printf '%s%s' "$disk" "$num"
    fi
}

detect_boot_disk() {
    if ! command -v findmnt >/dev/null 2>&1 || ! command -v lsblk >/dev/null 2>&1; then
        printf ''
        return 0
    fi
    local root_src pkname
    root_src="$(findmnt -no SOURCE / 2>/dev/null | head -n 1 || true)"
    if [[ -z "$root_src" || "$root_src" != /dev/* ]]; then
        printf ''
        return 0
    fi
    pkname="$(lsblk -no PKNAME "$root_src" 2>/dev/null | head -n 1 || true)"
    if [[ -n "$pkname" ]]; then
        printf '/dev/%s' "$pkname"
    else
        printf '%s' "$root_src"
    fi
}

validate_inputs() {
    [[ -n "$TARGET_DISK" ]] || die "Falta el parámetro obligatorio --disk."
    [[ "$TARGET_DISK" =~ $VALID_DISK_RE ]] || die "Disco destino inválido: $TARGET_DISK"
    [[ "$SAFE_VIDEO" == "0" || "$SAFE_VIDEO" == "1" ]] || die "--safe-video debe ser 0 o 1."
    [[ "$SAFE_VIDEO_PARAM" == "nomodeset nouveau.modeset=0" || "$SAFE_VIDEO_PARAM" == "nouveau.modeset=0" || "$SAFE_VIDEO_PARAM" == "nomodeset" ]] || \
        die "--safe-video-param inválido: $SAFE_VIDEO_PARAM"
    [[ "$PARTITION_TABLE" == "auto" || "$PARTITION_TABLE" == "mbr" || "$PARTITION_TABLE" == "gpt" ]] || \
        die "--partition-table inválido: $PARTITION_TABLE (usar auto, mbr o gpt)"
    [[ "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || die "Nombre de usuario inválido: $TARGET_USER"
    [[ "$LOCALE_NAME" =~ ^[A-Za-z0-9_.@-]+$ ]] || die "Locale inválido: $LOCALE_NAME"
    [[ "$TIMEZONE_NAME" =~ ^[A-Za-z0-9_/+.-]+$ ]] || die "Zona horaria inválida: $TIMEZONE_NAME"
    [[ "$KBD_LAYOUT" =~ ^[a-z,]+$ ]] || die "Teclado inválido: $KBD_LAYOUT"
    [[ "$REDSHIFT_LAT" =~ ^-?[0-9]+(\.[0-9]+)?$ ]] || die "Latitud inválida: $REDSHIFT_LAT"
    [[ "$REDSHIFT_LON" =~ ^-?[0-9]+(\.[0-9]+)?$ ]] || die "Longitud inválida: $REDSHIFT_LON"

    local boot_disk
    boot_disk="$(detect_boot_disk)"
    if [[ -n "$boot_disk" && "$TARGET_DISK" == "$boot_disk" ]]; then
        die "Seguridad: '$TARGET_DISK' es el mismo disco desde el que iniciaste el sistema."
    fi

    if [[ "$DRY_RUN" -eq 0 ]]; then
        [[ "$EUID" -eq 0 ]] || die "Este script debe ejecutarse como root (vía pkexec)."
        [[ -b "$TARGET_DISK" ]] || die "El dispositivo de bloque no existe: $TARGET_DISK"
        for tool in wipefs sfdisk blockdev sgdisk partprobe mkfs.vfat mkfs.ext4 rsync blkid findmnt chpasswd update-grub grub-install grub-mkpasswd-pbkdf2 grub-script-check update-initramfs; do
            command -v "$tool" >/dev/null 2>&1 || die "Falta herramienta requerida en el pendrive: $tool"
        done
    fi
}

read_admin_password() {
    ADMIN_PASS=""
    IFS= read -r ADMIN_PASS || true
    ADMIN_PASS="${ADMIN_PASS%$'\r'}"
    if [[ "${#ADMIN_PASS}" -lt 6 ]]; then
        die "La contraseña de administrador recibida por stdin es demasiado corta (mínimo 6 caracteres)."
    fi
}

unmount_target_disk() {
    local p
    while read -r p; do
        [[ -n "$p" ]] || continue
        swapoff "$p" >/dev/null 2>&1 || true
        umount "$p" >/dev/null 2>&1 || umount -lf "$p" >/dev/null 2>&1 || true
    done < <(lsblk -ln -o PATH "$TARGET_DISK" 2>/dev/null | tail -n +2 | tac || true)

    if command -v vgchange >/dev/null 2>&1; then
        local vg
        while read -r vg; do
            [[ -n "$vg" ]] || continue
            vgchange -an "$vg" >/dev/null 2>&1 || true
        done < <(pvs --noheadings -o vg_name "${TARGET_DISK}"* 2>/dev/null | awk 'NF {print $1}' | sort -u || true)
    fi
}

resolve_partition_table() {
    if [[ "$PARTITION_TABLE" == "mbr" || "$PARTITION_TABLE" == "gpt" ]]; then
        EFFECTIVE_PT="$PARTITION_TABLE"
        return 0
    fi
    local disk_bytes=0
    if [[ "$DRY_RUN" -eq 0 && -b "$TARGET_DISK" ]]; then
        disk_bytes="$(blockdev --getsize64 "$TARGET_DISK" 2>/dev/null || echo 0)"
    fi
    if [[ "$disk_bytes" =~ ^[0-9]+$ && "$disk_bytes" -gt 2199023255552 ]]; then
        EFFECTIVE_PT="gpt"
    elif [[ -d /sys/firmware/efi ]]; then
        EFFECTIVE_PT="gpt"
    else
        EFFECTIVE_PT="mbr"
    fi
}

partition_and_format() {
    resolve_partition_table
    progress 8 "Preparando particiones (${EFFECTIVE_PT^^}) del disco ${TARGET_DISK}..."
    unmount_target_disk
    wipefs -a "$TARGET_DISK" >/dev/null
    sgdisk --zap-all "$TARGET_DISK" >/dev/null 2>&1 || true

    if [[ "$EFFECTIVE_PT" == "mbr" ]]; then
        local sector_size esp_start esp_sectors root_start
        sector_size="$(blockdev --getss "$TARGET_DISK" 2>/dev/null || echo 512)"
        [[ "$sector_size" =~ ^[0-9]+$ && "$sector_size" -gt 0 ]] || sector_size=512
        esp_start=$(( 1048576 / sector_size ))
        esp_sectors=$(( (256 * 1048576) / sector_size ))
        root_start=$(( esp_start + esp_sectors ))

        sfdisk --wipe always --wipe-partitions always "$TARGET_DISK" >/dev/null <<EOF
label: dos
unit: sectors
start=${esp_start}, size=${esp_sectors}, type=ef
start=${root_start}, type=83, bootable
EOF
        partprobe "$TARGET_DISK" >/dev/null 2>&1 || true
        udevadm settle >/dev/null 2>&1 || sleep 2

        ESP_PART="$(part_path "$TARGET_DISK" 1)"
        ROOT_PART="$(part_path "$TARGET_DISK" 2)"
    else
        sgdisk \
            -n 1:0:+2M -t 1:EF02 -c 1:BIOSBOOT \
            -n 2:0:+256M -t 2:EF00 -c 2:EFI \
            -n 3:0:0 -t 3:8300 -c 3:LinuxLiviano \
            "$TARGET_DISK" >/dev/null
        parted -s "$TARGET_DISK" disk_set pmbr_boot on >/dev/null 2>&1 || true
        partprobe "$TARGET_DISK" >/dev/null 2>&1 || true
        udevadm settle >/dev/null 2>&1 || sleep 2

        ESP_PART="$(part_path "$TARGET_DISK" 2)"
        ROOT_PART="$(part_path "$TARGET_DISK" 3)"
    fi
    [[ -b "$ESP_PART" && -b "$ROOT_PART" ]] || die "No aparecieron las particiones esperadas (${ESP_PART}, ${ROOT_PART})."

    progress 16 "Formateando particiones del disco interno..."
    mkfs.vfat -F 32 -n EFI "$ESP_PART" >/dev/null
    mkfs.ext4 -F -L LinuxLiviano "$ROOT_PART" >/dev/null

    ROOT_UUID="$(blkid -s UUID -o value "$ROOT_PART")"
    ESP_UUID="$(blkid -s UUID -o value "$ESP_PART")"
    [[ -n "$ROOT_UUID" && -n "$ESP_UUID" ]] || die "No se pudieron leer los UUIDs de las particiones nuevas."
}

start_rsync_progress_monitor() {
    local total_mb="$1"
    if [[ ! "$total_mb" =~ ^[0-9]+$ || "$total_mb" -lt 100 ]]; then
        total_mb=4000
    fi
    (
        set +e
        while true; do
            sleep 3
            local used_raw used_mb pct
            used_raw="$(df -BM --output=used "$MNT" 2>/dev/null | tail -n 1 | tr -dc '0-9' || true)"
            used_mb="${used_raw:-0}"
            pct=$(( 28 + (used_mb * 38) / total_mb ))
            if [[ "$pct" -gt 66 ]]; then
                pct=66
            elif [[ "$pct" -lt 28 ]]; then
                pct=28
            fi
            printf 'PROGRESS:%s:Copiando el sistema al disco interno (%s MB / ~%s MB)...\n' "$pct" "$used_mb" "$total_mb"
        done
    ) &
    MONITOR_PID="$!"
}

clone_system() {
    MNT="$(mktemp -d /mnt/linux-liviano-install.XXXXXX)"
    progress 22 "Montando disco interno destino..."
    mount "$ROOT_PART" "$MNT"
    MOUNTED_ROOT=1
    mkdir -p "${MNT}/boot/efi"
    mount "$ESP_PART" "${MNT}/boot/efi"
    MOUNTED_ESP=1

    local total_mb
    total_mb="$(df -BM --output=used / 2>/dev/null | tail -n 1 | tr -dc '0-9' || true)"
    total_mb="${total_mb:-4000}"

    progress 28 "Copiando el sistema al disco interno (esto demora unos minutos, no apagues la PC)..."
    start_rsync_progress_monitor "$total_mb"

    local rsync_opts=(
        -aHAX
        --numeric-ids
        --exclude=/dev/*
        --exclude=/proc/*
        --exclude=/sys/*
        --exclude=/tmp/*
        --exclude=/run/*
        --exclude=/mnt/*
        --exclude=/media/*
        --exclude=/lost+found
        --exclude=/var/tmp/*
        --exclude=/var/log/journal/*
        --exclude=/var/log/squid/*
        --exclude=/var/cache/apt/archives/*.deb
        --exclude=/home/*/.cache/*
        --exclude=/root/.cache/*
        --exclude=/etc/NetworkManager/system-connections/*
        --exclude=/var/lib/NetworkManager/*
        --exclude=/var/lib/dhcp/*
        --exclude=/var/lib/dhcpcd/*
        --exclude=/var/lib/linux-liviano-grown
        --exclude=/etc/systemd/journald.conf.d/20-portable-usb.conf
        --exclude=/etc/systemd/system/linux-liviano-growroot.service
        --exclude=/etc/systemd/system/multi-user.target.wants/linux-liviano-growroot.service
        --exclude=/usr/local/sbin/linux-liviano-growroot.sh
        --exclude=/etc/grub.d/15_linux_liviano_safe_video
        --exclude=/usr/share/applications/instalar-en-disco.desktop
        --exclude=/usr/share/polkit-1/actions/org.local.linux-liviano-installer.policy
        --exclude=/usr/local/bin/instalar-en-disco
        --exclude=/usr/local/bin/linux-liviano-trust-desktop
        --exclude=/usr/local/sbin/linux-liviano-install-disk.sh
        --exclude=/usr/local/lib/linux-liviano/instalar_en_disco_core.py
        --exclude=/home/*/Escritorio/instalar-en-disco.desktop
        --exclude=/home/*/Desktop/instalar-en-disco.desktop
        --exclude=/home/*/.config/autostart/linux-liviano-trust-desktop.desktop
        --exclude=/etc/skel/Escritorio/instalar-en-disco.desktop
        --exclude=/etc/skel/Desktop/instalar-en-disco.desktop
        --exclude=/etc/skel/.config/autostart/linux-liviano-trust-desktop.desktop
        --exclude=/etc/linux-liviano-live-usb
    )
    local rc=0
    rsync "${rsync_opts[@]}" / "${MNT}/" || rc=$?
    stop_monitor
    if [[ "$rc" -ne 0 && "$rc" -ne 24 ]]; then
        die "Error al copiar archivos del sistema (rsync exit ${rc})."
    fi

    mkdir -p "${MNT}/dev" "${MNT}/proc" "${MNT}/sys" "${MNT}/tmp" "${MNT}/var/tmp" "${MNT}/run" "${MNT}/mnt" "${MNT}/media"
    chmod 1777 "${MNT}/tmp" "${MNT}/var/tmp"
    mkdir -p "${MNT}/etc/NetworkManager/system-connections" "${MNT}/var/lib/NetworkManager" "${MNT}/var/lib/dhcp" "${MNT}/var/lib/dhcpcd" "${MNT}/var/log/journal"
    chmod 0700 "${MNT}/etc/NetworkManager/system-connections"

    mkdir -p "${MNT}/var/log/squid"
    if chroot "$MNT" id -u proxy >/dev/null 2>&1; then
        chroot "$MNT" chown proxy:proxy /var/log/squid || true
    fi
    chmod 0750 "${MNT}/var/log/squid" || true
}

configure_target_system() {
    progress 68 "Aplicando idioma, región, teclado y configuración de disco..."
    cat > "${MNT}/etc/fstab" <<EOF
# /etc/fstab: Linux-liviano instalado en disco interno (sin swap física)
UUID=${ROOT_UUID}	/	ext4	noatime,commit=30,errors=remount-ro	0	1
UUID=${ESP_UUID}	/boot/efi	vfat	umask=0077,nofail	0	2
EOF
    chmod 0644 "${MNT}/etc/fstab"
    findmnt --verify --tab-file "${MNT}/etc/fstab" >/dev/null || die "El nuevo /etc/fstab no pasó findmnt --verify."

    # Actualizar UUIDs de Timeshift para el disco interno (siempre estrictamente manual)
    if [[ -f "${MNT}/etc/timeshift/timeshift.json" ]]; then
        python3 - "${MNT}/etc/timeshift/timeshift.json" "$ROOT_UUID" <<'PYEOF'
import json
import sys
from pathlib import Path

p = Path(sys.argv[1])
root_uuid = sys.argv[2]
try:
    data = json.loads(p.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    sys.exit(0)
data["backup_device_uuid"] = root_uuid
data["parent_device_uuid"] = root_uuid
for key in ("schedule_monthly", "schedule_weekly", "schedule_daily", "schedule_hourly", "schedule_boot"):
    data[key] = "false"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PYEOF
        chmod 0644 "${MNT}/etc/timeshift/timeshift.json"
    fi

    # Limpiar identidad única del pendrive para regenerarla en el chroot destino
    rm -f "${MNT}/etc/machine-id" "${MNT}/var/lib/dbus/machine-id"
    rm -f "${MNT}/etc/ssh/ssh_host_"*

    # Zona horaria
    if [[ -f "${MNT}/usr/share/zoneinfo/${TIMEZONE_NAME}" ]]; then
        printf '%s\n' "$TIMEZONE_NAME" > "${MNT}/etc/timezone"
        ln -sf "/usr/share/zoneinfo/${TIMEZONE_NAME}" "${MNT}/etc/localtime"
    fi

    # Locale
    cat > "${MNT}/etc/default/locale" <<EOF
LANG=${LOCALE_NAME}
LANGUAGE=${LOCALE_NAME%%.*}
EOF
    chmod 0644 "${MNT}/etc/default/locale"

    # Teclado X11 y consola
    mkdir -p "${MNT}/etc/X11/xorg.conf.d"
    cat > "${MNT}/etc/X11/xorg.conf.d/00-keyboard.conf" <<EOF
Section "InputClass"
    Identifier "system-keyboard"
    MatchIsKeyboard "on"
    Option "XkbLayout" "${KBD_LAYOUT}"
EndSection
EOF
    chmod 0644 "${MNT}/etc/X11/xorg.conf.d/00-keyboard.conf"

    if [[ -f "${MNT}/etc/default/keyboard" ]]; then
        local first_layout="${KBD_LAYOUT%%,*}"
        sed -i "s/^XKBLAYOUT=.*/XKBLAYOUT=\"${first_layout}\"/" "${MNT}/etc/default/keyboard" || true
    fi

    # Redshift offline (latitud / longitud)
    local user_home="${MNT}/home/${TARGET_USER}"
    local cfg_root
    for cfg_root in "${user_home}/.config" "${MNT}/etc/skel/.config"; do
        mkdir -p "$cfg_root"
        if [[ -f "${cfg_root}/redshift.conf" ]]; then
            sed -i \
                -e "s/^lat=.*/lat=${REDSHIFT_LAT}/" \
                -e "s/^lon=.*/lon=${REDSHIFT_LON}/" \
                "${cfg_root}/redshift.conf"
        else
            cat > "${cfg_root}/redshift.conf" <<EOF
[redshift]
temp-day=6500
temp-night=3800
transition=1
location-provider=manual
adjustment-method=randr

[manual]
lat=${REDSHIFT_LAT}
lon=${REDSHIFT_LON}
EOF
            chmod 0644 "${cfg_root}/redshift.conf"
        fi
    done
    if [[ -d "$user_home" ]]; then
        chroot "$MNT" chown -R "${TARGET_USER}:${TARGET_USER}" "/home/${TARGET_USER}/.config/redshift.conf" >/dev/null 2>&1 || true
    fi
}

mount_chroot_binds() {
    local d
    for d in dev dev/pts proc sys run; do
        mkdir -p "${MNT}/${d}"
        mount --bind "/${d}" "${MNT}/${d}"
        MOUNTED_BINDS+=("$d")
    done
    if mountpoint -q /sys/firmware/efi/efivars; then
        mkdir -p "${MNT}/sys/firmware/efi/efivars"
        mount --bind /sys/firmware/efi/efivars "${MNT}/sys/firmware/efi/efivars" >/dev/null 2>&1 && \
            MOUNTED_BINDS+=("sys/firmware/efi/efivars") || true
    fi
}

verify_and_copy_signed() {
    local dst="$1"
    local src="$2"
    if [[ -f "$src" ]]; then
        cp -f "$src" "$dst"
        chmod 0644 "$dst"
    fi
}

configure_security_and_bootloader() {
    progress 76 "Configurando identidad, contraseña de administrador y arranque seguro..."
    mount_chroot_binds

    # Regenerar machine-id y claves SSH del equipo destino
    if chroot "$MNT" command -v systemd-machine-id-setup >/dev/null 2>&1; then
        chroot "$MNT" systemd-machine-id-setup >/dev/null 2>&1 || true
    elif chroot "$MNT" command -v dbus-uuidgen >/dev/null 2>&1; then
        chroot "$MNT" dbus-uuidgen --ensure=/etc/machine-id >/dev/null 2>&1 || true
    fi
    if [[ -f "${MNT}/etc/machine-id" ]]; then
        mkdir -p "${MNT}/var/lib/dbus"
        ln -sf /etc/machine-id "${MNT}/var/lib/dbus/machine-id"
    fi
    if chroot "$MNT" command -v ssh-keygen >/dev/null 2>&1; then
        chroot "$MNT" ssh-keygen -A >/dev/null 2>&1 || true
    fi
    if chroot "$MNT" command -v update-desktop-database >/dev/null 2>&1; then
        chroot "$MNT" update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi

    # Generar locale de forma exacta (sin wildcard regex de sed)
    if [[ -f "${MNT}/etc/locale.gen" ]]; then
        python3 - "${MNT}/etc/locale.gen" "$LOCALE_NAME" <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
loc = sys.argv[2]
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
target_pat = re.compile(rf'^#?\s*{re.escape(loc)}\s+UTF-8\s*$')
active_line = f"{loc} UTF-8"
found = False
out = []
for ln in lines:
    if target_pat.match(ln):
        if not found:
            out.append(active_line)
            found = True
    else:
        out.append(ln)
if not found:
    out.append(active_line)
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
        chroot "$MNT" locale-gen >/dev/null 2>&1 || true
        if chroot "$MNT" command -v update-locale >/dev/null 2>&1; then
            chroot "$MNT" update-locale "LANG=${LOCALE_NAME}" "LANGUAGE=${LOCALE_NAME%%.*}" >/dev/null 2>&1 || true
        fi
    fi

    # Establecer contraseña secreta de root vía stdin
    printf 'root:%s\n' "$ADMIN_PASS" | chroot "$MNT" /usr/sbin/chpasswd

    # Proteger GRUB con la misma contraseña (hash PBKDF2)
    local grub_hash
    grub_hash="$(printf '%s\n%s\n' "$ADMIN_PASS" "$ADMIN_PASS" | chroot "$MNT" grub-mkpasswd-pbkdf2 | awk '/grub\.pbkdf2\./ {print $NF; exit}')"
    [[ -n "$grub_hash" && "$grub_hash" == grub.pbkdf2.* ]] || die "No se pudo generar el hash PBKDF2 de GRUB."
    unset ADMIN_PASS

    cat > "${MNT}/etc/grub.d/40_custom" <<EOF
#!/bin/sh
exec tail -n +3 \$0
# Protección administrativa de GRUB generada por el instalador offline de Linux-liviano
set superusers="admin"
password_pbkdf2 admin ${grub_hash}
EOF
    chmod 0700 "${MNT}/etc/grub.d/40_custom"
    chown root:root "${MNT}/etc/grub.d/40_custom"

    # Garantizar --unrestricted en /etc/grub.d/10_linux (mismo parche idempotente que Fase 6)
    if [[ -f "${MNT}/etc/grub.d/10_linux" ]]; then
        python3 - "${MNT}/etc/grub.d/10_linux" <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8", errors="replace")
out_lines = []
changed = False
for line in text.splitlines():
    if re.match(r'^\s*CLASS="[^"]*"\s*$', line) and "--unrestricted" not in line:
        line = re.sub(r'"\s*$', ' --unrestricted"', line)
        changed = True
    out_lines.append(line)
if changed:
    p.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
PYEOF
        chmod 0755 "${MNT}/etc/grub.d/10_linux"
    fi

    # Actualizar /etc/default/grub (recovery desactivado, os-prober desactivado, timeout 2s, toggle video seguro)
    python3 - "${MNT}/etc/default/grub" "$SAFE_VIDEO" "$SAFE_VIDEO_PARAM" <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
safe_video = sys.argv[2] == "1"
safe_param = sys.argv[3]
lines = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []

def upsert(lines_in, key, value_literal):
    pat = re.compile(rf'^#?\s*{re.escape(key)}=.*$')
    out = []
    done = False
    for ln in lines_in:
        if pat.match(ln):
            if not done:
                out.append(f"{key}={value_literal}")
                done = True
        else:
            out.append(ln)
    if not done:
        out.append(f"{key}={value_literal}")
    return out

lines = upsert(lines, "GRUB_DISABLE_RECOVERY", '"true"')
lines = upsert(lines, "GRUB_TIMEOUT", "2")
lines = upsert(lines, "GRUB_DISABLE_OS_PROBER", '"true"')

out = []
found = False
for ln in lines:
    m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"\s*$', ln)
    if m:
        found = True
        tokens = [t for t in m.group(1).strip().split() if t not in ("nouveau.modeset=0", "nomodeset")]
        if safe_video:
            for tok in safe_param.split():
                if tok not in tokens:
                    tokens.append(tok)
        out.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(tokens)}"')
    else:
        out.append(ln)
if not found:
    default_cmd = f"quiet {safe_param}" if safe_video else "quiet"
    out.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{default_cmd}"')
lines = out

p.write_text("\n".join(lines) + "\n", encoding="utf-8")
PYEOF

    progress 84 "Actualizando initramfs para el hardware de esta PC..."
    chroot "$MNT" update-initramfs -u -k all >/dev/null

    progress 90 "Instalando cargador de arranque dual (BIOS + UEFI Secure Boot)..."
    chroot "$MNT" grub-install --target=i386-pc --recheck "$TARGET_DISK" >/dev/null
    if [[ -f "${MNT}/usr/lib/shim/shimx64.efi.signed" && -f "${MNT}/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed" ]]; then
        chroot "$MNT" grub-install \
            --target=x86_64-efi \
            --efi-directory=/boot/efi \
            --bootloader-id=debian \
            --removable \
            --no-nvram \
            --uefi-secure-boot >/dev/null

        if mountpoint -q "${MNT}/sys/firmware/efi/efivars"; then
            chroot "$MNT" grub-install \
                --target=x86_64-efi \
                --efi-directory=/boot/efi \
                --bootloader-id=debian \
                --uefi-secure-boot >/dev/null || true
        fi

        mkdir -p "${MNT}/boot/efi/EFI/BOOT" "${MNT}/boot/efi/EFI/debian"
        verify_and_copy_signed "${MNT}/boot/efi/EFI/BOOT/BOOTX64.EFI" "${MNT}/usr/lib/shim/shimx64.efi.signed"
        verify_and_copy_signed "${MNT}/boot/efi/EFI/BOOT/grubx64.efi" "${MNT}/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"
        verify_and_copy_signed "${MNT}/boot/efi/EFI/BOOT/mmx64.efi" "${MNT}/usr/lib/shim/mmx64.efi.signed"
        rm -f "${MNT}/boot/efi/EFI/BOOT/fbx64.efi" "${MNT}/boot/efi/EFI/BOOT/BOOTX64.CSV"
        local stub_cfg
        stub_cfg="$(printf "search.fs_uuid %s root\nset prefix=(\$root)'/boot/grub'\nconfigfile \$prefix/grub.cfg\n" "$ROOT_UUID")"
        printf '%s\n' "$stub_cfg" > "${MNT}/boot/efi/EFI/BOOT/grub.cfg"
        printf '%s\n' "$stub_cfg" > "${MNT}/boot/efi/EFI/debian/grub.cfg"
        chmod 0644 "${MNT}/boot/efi/EFI/BOOT/grub.cfg" "${MNT}/boot/efi/EFI/debian/grub.cfg"
    fi

    progress 95 "Generando y verificando menú de arranque GRUB..."
    chroot "$MNT" update-grub >/dev/null
    chmod 0600 "${MNT}/boot/grub/grub.cfg"
    chroot "$MNT" grub-script-check /boot/grub/grub.cfg
    grep -q 'set superusers="admin"' "${MNT}/boot/grub/grub.cfg" || die "grub.cfg no contiene superusers=\"admin\""
    grep -q 'password_pbkdf2 admin' "${MNT}/boot/grub/grub.cfg" || die "grub.cfg no contiene password_pbkdf2 admin"
    grep -q -- '--unrestricted' "${MNT}/boot/grub/grub.cfg" || die "grub.cfg no contiene --unrestricted"
    grep -q "${ROOT_UUID}" "${MNT}/boot/grub/grub.cfg" || die "grub.cfg no apunta al UUID del disco interno (${ROOT_UUID})"

    sync
}

main() {
    validate_inputs
    read_admin_password

    if [[ "$DRY_RUN" -eq 1 ]]; then
        resolve_partition_table
        progress 10 "Modo simulación: parámetros validados correctamente."
        printf 'DRY_RUN disk=%s locale=%s tz=%s kbd=%s lat=%s lon=%s user=%s safe_video=%s safe_video_param=%s pt=%s\n' \
            "$TARGET_DISK" "$LOCALE_NAME" "$TIMEZONE_NAME" "$KBD_LAYOUT" \
            "$REDSHIFT_LAT" "$REDSHIFT_LON" "$TARGET_USER" "$SAFE_VIDEO" "$SAFE_VIDEO_PARAM" "$EFFECTIVE_PT"
        unset ADMIN_PASS
        progress 100 "Simulación completada sin modificar discos."
        exit 0
    fi

    partition_and_format
    clone_system
    configure_target_system
    configure_security_and_bootloader
    progress 100 "¡Instalación completada con éxito!"
}

main
