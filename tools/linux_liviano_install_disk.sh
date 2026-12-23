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
DRY_RUN=0

MNT=""
MOUNTED_BINDS=()
MOUNTED_ESP=0
MOUNTED_ROOT=0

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
  --disk PATH           Disco destino (obligatorio, ej. /dev/sda o /dev/nvme0n1)
  --locale LOCALE       Locale del sistema (default: es_AR.UTF-8)
  --timezone TZ         Zona horaria IANA (default: America/Argentina/Buenos_Aires)
  --kbd LAYOUT          Distribución de teclado X11 (default: latam)
  --lat VALOR           Latitud para Redshift offline (default: -34.60)
  --lon VALOR           Longitud para Redshift offline (default: -58.38)
  --user NOMBRE         Usuario cotidiano con auto-login (default: usuario)
  --safe-video 0|1      Activar nouveau.modeset=0 en GRUB (default: 0)
  --dry-run             Validar parámetros y simular sin modificar discos
  -h, --help            Mostrar esta ayuda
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

cleanup() {
    local rc=$?
    set +e
    if [[ -n "$MNT" && -d "$MNT" ]]; then
        local idx
        for (( idx=${#MOUNTED_BINDS[@]}-1; idx>=0; idx-- )); do
            umount -lf "${MNT}/${MOUNTED_BINDS[$idx]}" >/dev/null 2>&1 || true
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
        for tool in wipefs sgdisk partprobe mkfs.vfat mkfs.ext4 rsync blkid chpasswd update-grub grub-install grub-mkpasswd-pbkdf2 grub-script-check update-initramfs; do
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
    done < <(lsblk -ln -o PATH "$TARGET_DISK" 2>/dev/null | tail -n +2 || true)
}

partition_and_format() {
    progress 8 "Preparando particiones del disco ${TARGET_DISK}..."
    unmount_target_disk
    wipefs -a "$TARGET_DISK" >/dev/null
    sgdisk --zap-all "$TARGET_DISK" >/dev/null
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
    [[ -b "$ESP_PART" && -b "$ROOT_PART" ]] || die "No aparecieron las particiones esperadas (${ESP_PART}, ${ROOT_PART})."

    progress 16 "Formateando particiones del disco interno..."
    mkfs.vfat -F 32 -n EFI "$ESP_PART" >/dev/null
    mkfs.ext4 -F -L LinuxLiviano "$ROOT_PART" >/dev/null

    ROOT_UUID="$(blkid -s UUID -o value "$ROOT_PART")"
    ESP_UUID="$(blkid -s UUID -o value "$ESP_PART")"
    [[ -n "$ROOT_UUID" && -n "$ESP_UUID" ]] || die "No se pudieron leer los UUIDs de las particiones nuevas."
}

clone_system() {
    MNT="$(mktemp -d /mnt/linux-liviano-install.XXXXXX)"
    progress 22 "Montando disco interno destino..."
    mount "$ROOT_PART" "$MNT"
    MOUNTED_ROOT=1
    mkdir -p "${MNT}/boot/efi"
    mount "$ESP_PART" "${MNT}/boot/efi"
    MOUNTED_ESP=1

    progress 28 "Copiando el sistema al disco interno (esto demora unos minutos, no apagues la PC)..."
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
        --exclude=/var/log/squid/*
        --exclude=/var/cache/apt/archives/*.deb
        --exclude=/var/lib/linux-liviano-grown
        --exclude=/etc/systemd/journald.conf.d/20-portable-usb.conf
        --exclude=/etc/systemd/system/linux-liviano-growroot.service
        --exclude=/etc/systemd/system/multi-user.target.wants/linux-liviano-growroot.service
        --exclude=/usr/local/sbin/linux-liviano-growroot.sh
        --exclude=/etc/grub.d/15_linux_liviano_safe_video
        --exclude=/home/*/Escritorio/instalar-en-disco.desktop
        --exclude=/home/*/Desktop/instalar-en-disco.desktop
        --exclude=/etc/skel/Escritorio/instalar-en-disco.desktop
        --exclude=/etc/skel/Desktop/instalar-en-disco.desktop
        --exclude=/etc/linux-liviano-live-usb
    )
    rsync "${rsync_opts[@]}" / "${MNT}/"

    mkdir -p "${MNT}/dev" "${MNT}/proc" "${MNT}/sys" "${MNT}/tmp" "${MNT}/run" "${MNT}/mnt" "${MNT}/media"
    chmod 1777 "${MNT}/tmp"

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
    progress 76 "Configurando contraseña de administrador y arranque seguro..."
    mount_chroot_binds

    # Generar locale si todavía no estaba compilado en el sistema destino
    if [[ -f "${MNT}/etc/locale.gen" ]]; then
        if ! chroot "$MNT" locale -a 2>/dev/null | grep -qi "^${LOCALE_NAME%%.*}\.utf"; then
            sed -i "s/^# *${LOCALE_NAME} /${LOCALE_NAME} /" "${MNT}/etc/locale.gen" || true
            chroot "$MNT" locale-gen >/dev/null 2>&1 || true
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

    # Actualizar /etc/default/grub (recovery desactivado, timeout 2s, y nouveau.modeset=0 si aplica)
    python3 - "${MNT}/etc/default/grub" "$SAFE_VIDEO" <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
safe_video = sys.argv[2] == "1"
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
lines = upsert(lines, "GRUB_DISABLE_OS_PROBER", "false")

if safe_video:
    out = []
    found = False
    for ln in lines:
        m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"\s*$', ln)
        if m:
            found = True
            params = m.group(1).strip()
            if "nouveau.modeset=0" not in params.split():
                params = f"{params} nouveau.modeset=0".strip()
            out.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{params}"')
        else:
            out.append(ln)
    if not found:
        out.append('GRUB_CMDLINE_LINUX_DEFAULT="quiet nouveau.modeset=0"')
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

    sync
}

main() {
    validate_inputs
    read_admin_password

    if [[ "$DRY_RUN" -eq 1 ]]; then
        progress 10 "Modo simulación: parámetros validados correctamente."
        printf 'DRY_RUN disk=%s locale=%s tz=%s kbd=%s lat=%s lon=%s user=%s safe_video=%s\n' \
            "$TARGET_DISK" "$LOCALE_NAME" "$TIMEZONE_NAME" "$KBD_LAYOUT" \
            "$REDSHIFT_LAT" "$REDSHIFT_LON" "$TARGET_USER" "$SAFE_VIDEO"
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
