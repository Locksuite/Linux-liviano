#!/usr/bin/env bash
# Constructor reproducible de imagen USB portable Linux-liviano (Debian 13 Trixie amd64).
# Genera un archivo .img.xz listo para grabar con Rufus (dual-boot UEFI Secure Boot + Legacy BIOS)
# con todas las fases (01..08), instalador gráfico 100% offline, Modo Video Seguro y Actualizador.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

VERSION_STR="1.18.2"
if [[ -f "${REPO_ROOT}/VERSION" ]]; then
    VERSION_STR="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
fi
REPO_COMMIT="${LINUX_LIVIANO_COMMIT:-$(git -C "${REPO_ROOT}" rev-parse --short HEAD 2>/dev/null || true)}"

OUTPUT_PATH="${REPO_ROOT}/dist/linux-liviano-usb-v${VERSION_STR}.img.xz"
SIZE_GB=10
TARGET_USER="usuario"
USB_ROOT_PASS="${USB_ROOT_PASS:-linuxliviano}"
KEEP_RAW=0
SKIP_QEMU_TEST=0

WORK_DIR=""
RAW_IMG=""
LOOP_DEV=""
MNT=""
MOUNTED_BINDS=()
MOUNTED_ESP=0
MOUNTED_ROOT=0

log() { printf '[BUILD] %s\n' "$*"; }
warn() { printf '[WARN ] %s\n' "$*" >&2; }
die() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Uso: sudo bash scripts/build-usb-image.sh [opciones]

Opciones:
  --output PATH         Ruta de salida .img.xz (default: ./dist/linux-liviano-usb-v<VERSION>.img.xz)
  --size-gb N           Tamaño de la imagen raw en GiB (default: 10)
  --user NOMBRE         Usuario cotidiano con auto-login (default: usuario)
  --usb-root-pass PASS  Contraseña root inicial del pendrive (default: linuxliviano)
  --keep-raw            Conservar el archivo .img sin comprimir junto al .img.xz
  --skip-qemu-test      Omitir prueba automática de arranque en QEMU (-snapshot)
  -h, --help            Mostrar esta ayuda
EOF
}

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --output)
            OUTPUT_PATH="${2:-}"
            shift 2
            ;;
        --size-gb)
            SIZE_GB="${2:-10}"
            shift 2
            ;;
        --user)
            TARGET_USER="${2:-usuario}"
            shift 2
            ;;
        --usb-root-pass)
            USB_ROOT_PASS="${2:-}"
            shift 2
            ;;
        --keep-raw)
            KEEP_RAW=1
            shift
            ;;
        --skip-qemu-test)
            SKIP_QEMU_TEST=1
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

unmount_chroot_tree() {
    set +e
    if [[ -n "$MNT" && -d "$MNT" ]]; then
        local idx
        for (( idx=${#MOUNTED_BINDS[@]}-1; idx>=0; idx-- )); do
            umount "${MNT}/${MOUNTED_BINDS[$idx]}" >/dev/null 2>&1 || umount -lf "${MNT}/${MOUNTED_BINDS[$idx]}" >/dev/null 2>&1 || true
        done
        MOUNTED_BINDS=()
        if [[ "$MOUNTED_ESP" -eq 1 ]]; then
            umount "${MNT}/boot/efi" >/dev/null 2>&1 || umount -lf "${MNT}/boot/efi" >/dev/null 2>&1 || true
            MOUNTED_ESP=0
        fi
        if [[ "$MOUNTED_ROOT" -eq 1 ]]; then
            umount "$MNT" >/dev/null 2>&1 || umount -lf "$MNT" >/dev/null 2>&1 || true
            MOUNTED_ROOT=0
        fi
    fi
    set -e
}

detach_loop() {
    set +e
    if [[ -n "$LOOP_DEV" ]]; then
        losetup -d "$LOOP_DEV" >/dev/null 2>&1 || true
        LOOP_DEV=""
    fi
    set -e
}

cleanup() {
    local rc=$?
    set +e
    unmount_chroot_tree
    detach_loop
    if [[ "$KEEP_RAW" -eq 0 && -n "$RAW_IMG" && -f "$RAW_IMG" ]]; then
        rm -f "$RAW_IMG" >/dev/null 2>&1 || true
    fi
    if [[ -n "$WORK_DIR" && -d "$WORK_DIR" ]]; then
        rm -rf "$WORK_DIR" >/dev/null 2>&1 || true
    fi
    return "$rc"
}
trap cleanup EXIT

check_prereqs() {
    [[ "$EUID" -eq 0 ]] || die "Este script debe ejecutarse como root (sudo)."
    [[ "$SIZE_GB" =~ ^[0-9]+$ && "$SIZE_GB" -ge 8 ]] || die "--size-gb debe ser un entero >= 8."
    [[ "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || die "Usuario inválido: $TARGET_USER"
    [[ -n "$USB_ROOT_PASS" && "${#USB_ROOT_PASS}" -ge 6 ]] || die "--usb-root-pass debe tener al menos 6 caracteres."

    local tool
    for tool in debootstrap losetup sfdisk blockdev partprobe mkfs.vfat mkfs.ext4 blkid e2fsck fsck.vfat xz sha256sum rsync; do
        command -v "$tool" >/dev/null 2>&1 || die "Falta herramienta requerida en el host: $tool"
    done
}

prepare_disk_and_mounts() {
    local out_dir
    out_dir="$(dirname "$OUTPUT_PATH")"
    mkdir -p "$out_dir"
    WORK_DIR="$(mktemp -d /tmp/linux-liviano-build.XXXXXX)"
    MNT="${WORK_DIR}/mnt"
    mkdir -p "$MNT"

    if [[ "$KEEP_RAW" -eq 1 ]]; then
        RAW_IMG="${OUTPUT_PATH%.xz}"
        if [[ "$RAW_IMG" == "$OUTPUT_PATH" ]]; then
            RAW_IMG="${OUTPUT_PATH}.img"
        fi
    else
        RAW_IMG="${WORK_DIR}/linux-liviano-portable.img"
    fi

    log "Creando imagen raw sparse de ${SIZE_GB} GiB en ${RAW_IMG}..."
    truncate -s "${SIZE_GB}G" "$RAW_IMG"
    LOOP_DEV="$(losetup --find --show --partscan "$RAW_IMG")"
    [[ -b "$LOOP_DEV" ]] || die "No se pudo asociar loop device."

    local sector_size esp_start esp_sectors root_start
    sector_size="$(blockdev --getss "$LOOP_DEV" 2>/dev/null || echo 512)"
    [[ "$sector_size" =~ ^[0-9]+$ && "$sector_size" -gt 0 ]] || sector_size=512
    esp_start=$(( 1048576 / sector_size ))
    esp_sectors=$(( (256 * 1048576) / sector_size ))
    root_start=$(( esp_start + esp_sectors ))

    log "Particionando MBR (dos) en ${LOOP_DEV} (p1 ESP FAT32 0xEF 256M desde 1M + p2 ext4 0x83 activa)..."
    sfdisk --wipe always --wipe-partitions always "$LOOP_DEV" >/dev/null <<EOF
label: dos
unit: sectors
start=${esp_start}, size=${esp_sectors}, type=ef
start=${root_start}, type=83, bootable
EOF
    partprobe "$LOOP_DEV" >/dev/null 2>&1 || true
    udevadm settle >/dev/null 2>&1 || sleep 2

    ESP_PART="${LOOP_DEV}p1"
    ROOT_PART="${LOOP_DEV}p2"
    [[ -b "$ESP_PART" && -b "$ROOT_PART" ]] || die "No aparecieron particiones loop (${ESP_PART}, ${ROOT_PART})."

    log "Formateando ESP (FAT32) y raíz (ext4)..."
    mkfs.vfat -F 32 -n EFI "$ESP_PART" >/dev/null
    mkfs.ext4 -F -L LinuxLiviano "$ROOT_PART" >/dev/null

    ROOT_UUID="$(blkid -s UUID -o value "$ROOT_PART")"
    ESP_UUID="$(blkid -s UUID -o value "$ESP_PART")"
    [[ -n "$ROOT_UUID" && -n "$ESP_UUID" ]] || die "No se pudieron obtener UUIDs de las particiones."

    mount "$ROOT_PART" "$MNT"
    MOUNTED_ROOT=1
    mkdir -p "${MNT}/boot/efi"
    mount "$ESP_PART" "${MNT}/boot/efi"
    MOUNTED_ESP=1
    log "Particiones montadas: ROOT=${ROOT_PART} (${ROOT_UUID}), ESP=${ESP_PART} (${ESP_UUID})"
}

bootstrap_debian_trixie() {
    local trixie_script="/usr/share/debootstrap/scripts/trixie"
    local created_symlink=0
    if [[ ! -e "$trixie_script" && -e /usr/share/debootstrap/scripts/sid ]]; then
        ln -s sid "$trixie_script"
        created_symlink=1
    fi

    local deboot_opts=(
        --arch=amd64
        --components=main,contrib,non-free,non-free-firmware
        --include=systemd-sysv,ca-certificates,locales,keyboard-configuration,console-setup,pciutils,usbutils,iproute2,iputils-ping,dhcpcd-base,netbase,less,nano,kmod,udev,dbus,initramfs-tools,fdisk,gdisk,parted,dosfstools,e2fsprogs,rsync,git,curl,python3,gnupg,sudo
    )
    if [[ -f /usr/share/keyrings/debian-archive-keyring.gpg ]]; then
        deboot_opts+=(--keyring=/usr/share/keyrings/debian-archive-keyring.gpg)
    fi

    log "Ejecutando debootstrap Debian 13 (trixie amd64)..."
    debootstrap "${deboot_opts[@]}" trixie "$MNT" http://deb.debian.org/debian

    if [[ "$created_symlink" -eq 1 ]]; then
        rm -f "$trixie_script" || true
    fi
}

configure_base_chroot() {
    log "Configurando base Debian 13 dentro del chroot..."
    cat > "${MNT}/usr/sbin/policy-rc.d" <<'EOF'
#!/bin/sh
exit 101
EOF
    chmod 0755 "${MNT}/usr/sbin/policy-rc.d"

    cat > "${MNT}/etc/apt/sources.list" <<'EOF'
deb http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
deb http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
deb http://security.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
EOF
    chmod 0644 "${MNT}/etc/apt/sources.list"

    printf 'linux-liviano\n' > "${MNT}/etc/hostname"
    cat > "${MNT}/etc/hosts" <<'EOF'
127.0.0.1	localhost
127.0.1.1	linux-liviano
::1		localhost ip6-localhost ip6-loopback
EOF
    chmod 0644 "${MNT}/etc/hosts"

    cat > "${MNT}/etc/fstab" <<EOF
UUID=${ROOT_UUID}	/	ext4	noatime,commit=60,errors=remount-ro	0	1
UUID=${ESP_UUID}	/boot/efi	vfat	umask=0077,nofail	0	2
EOF
    chmod 0644 "${MNT}/etc/fstab"

    mkdir -p "${MNT}/boot/grub" "${MNT}/etc/default"
    cat > "${MNT}/etc/default/grub" <<'EOF'
GRUB_DEFAULT=0
GRUB_TIMEOUT=2
GRUB_DISTRIBUTOR="Linux-liviano"
GRUB_CMDLINE_LINUX_DEFAULT="quiet"
GRUB_CMDLINE_LINUX=""
EOF
    chmod 0644 "${MNT}/etc/default/grub"

    if [[ -f /etc/resolv.conf ]]; then
        rm -f "${MNT}/etc/resolv.conf"
        cp -L /etc/resolv.conf "${MNT}/etc/resolv.conf"
    fi

    # Bind mounts (NO bind-montar /run para no mezclar con systemd del host runner)
    local d
    for d in dev dev/pts proc sys; do
        mkdir -p "${MNT}/${d}"
        mount --bind "/${d}" "${MNT}/${d}"
        MOUNTED_BINDS+=("$d")
    done
    mkdir -p "${MNT}/run/sshd" "${MNT}/tmp" "${MNT}/var/tmp"
    chmod 1777 "${MNT}/tmp" "${MNT}/var/tmp"

    # Locales, zona horaria, kernel y paquetes de arranque
    chroot "$MNT" /bin/bash -euo pipefail -c '
export DEBIAN_FRONTEND=noninteractive
sed -i "s/^# *es_AR.UTF-8 UTF-8/es_AR.UTF-8 UTF-8/" /etc/locale.gen
sed -i "s/^# *en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/" /etc/locale.gen
grep -qxF "es_AR.UTF-8 UTF-8" /etc/locale.gen || echo "es_AR.UTF-8 UTF-8" >> /etc/locale.gen
grep -qxF "en_US.UTF-8 UTF-8" /etc/locale.gen || echo "en_US.UTF-8 UTF-8" >> /etc/locale.gen
locale-gen
printf "LANG=es_AR.UTF-8\nLANGUAGE=es_AR:es\n" > /etc/default/locale
printf "America/Argentina/Buenos_Aires\n" > /etc/timezone
ln -sf /usr/share/zoneinfo/America/Argentina/Buenos_Aires /etc/localtime
apt-get update -qq
apt-get install -y --no-install-recommends \
    linux-image-amd64 grub-common grub2-common \
    grub-pc-bin grub-efi-amd64-bin grub-efi-amd64-signed shim-signed \
    efibootmgr cloud-guest-utils
'

    # Contraseña inicial de root del pendrive (por stdin) y usuario estándar sin sudo
    printf 'root:%s\n' "$USB_ROOT_PASS" | chroot "$MNT" /usr/sbin/chpasswd
    chroot "$MNT" useradd -m -s /bin/bash "$TARGET_USER"
    printf '%s:%s\n' "$TARGET_USER" "$TARGET_USER" | chroot "$MNT" /usr/sbin/chpasswd
}

run_linux_liviano_installer() {
    log "Copiando repositorio a /root/Linux-liviano en la imagen..."
    mkdir -p "${MNT}/root/Linux-liviano"
    rsync -a \
        --exclude=.git \
        --exclude=dist \
        --exclude='*.img' \
        --exclude='*.img.xz' \
        --exclude='*.xz' \
        --exclude=__pycache__ \
        "${REPO_ROOT}/" "${MNT}/root/Linux-liviano/"

    log "Ejecutando install.sh (Fases 1..7) y scripts/08-portable-usb.sh dentro del chroot..."
    chroot "$MNT" env \
        HOME=/root \
        LANG=es_AR.UTF-8 \
        LC_ALL=es_AR.UTF-8 \
        DEBIAN_FRONTEND=noninteractive \
        GRUB_PASS="$USB_ROOT_PASS" \
        LINUX_LIVIANO_COMMIT="$REPO_COMMIT" \
        GITHUB_TOKEN="${GITHUB_TOKEN:-}" \
        PORTABLE_ROOT_DEV="$ROOT_PART" \
        PORTABLE_ESP_DEV="$ESP_PART" \
        PORTABLE_TARGET_DISK="$LOOP_DEV" \
        /bin/bash -euo pipefail -c "
cd /root/Linux-liviano
bash install.sh '${TARGET_USER}' --non-interactive --skip-verify --lat -34.60 --lon -58.38 --lang es-ar --kbd latam
bash scripts/08-portable-usb.sh
"

    # Ajustar UUIDs reales de Timeshift (en chroot findmnt / lee el host)
    if [[ -f "${MNT}/etc/timeshift/timeshift.json" ]]; then
        python3 - "${MNT}/etc/timeshift/timeshift.json" "$ROOT_UUID" <<'PYEOF'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
d = json.loads(p.read_text(encoding="utf-8"))
d["backup_device_uuid"] = sys.argv[2]
d["parent_device_uuid"] = sys.argv[2]
for k in ("schedule_monthly", "schedule_weekly", "schedule_daily", "schedule_hourly", "schedule_boot"):
    d[k] = "false"
p.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
PYEOF
    fi
}

cleanup_chroot_and_verify() {
    log "Limpiando residuos del chroot y verificando invariantes críticas..."
    chroot "$MNT" /bin/bash -euo pipefail -c '
if command -v systemctl >/dev/null 2>&1; then
    systemctl disable smartd.service smartd.socket saned.socket saned.service cups-browsed.service plocate-updatedb.timer >/dev/null 2>&1 || true
    systemctl mask smartd.service systemd-rfkill.service systemd-rfkill.socket >/dev/null 2>&1 || true
fi
rm -f /usr/sbin/policy-rc.d
rm -rf /root/Linux-liviano
rm -f /var/cache/apt/archives/*.deb /var/cache/apt/archives/partial/*
rm -rf /tmp/* /var/tmp/* /var/log/journal/*
rm -f /var/log/squid/*
chmod 1777 /tmp /var/tmp
mkdir -p /var/log/squid /run/sshd
if id -u proxy >/dev/null 2>&1; then chown proxy:proxy /var/log/squid; fi
chmod 0750 /var/log/squid
'

    # Dejar /etc/resolv.conf listo para NetworkManager
    rm -f "${MNT}/etc/resolv.conf"
    touch "${MNT}/etc/resolv.conf"
    chmod 0644 "${MNT}/etc/resolv.conf"

    # Verificaciones estrictas dentro del chroot
    chroot "$MNT" env TARGET_USER="$TARGET_USER" ROOT_UUID="$ROOT_UUID" /bin/bash -euo pipefail -c '
ls /boot/vmlinuz-* >/dev/null 2>&1
ls /boot/initrd.img-* >/dev/null 2>&1
test ! -e /usr/sbin/policy-rc.d

test "$(stat -c "%a" /boot/grub/grub.cfg)" = "600"
grub-script-check /boot/grub/grub.cfg
grep -q "superusers=\"admin\"" /boot/grub/grub.cfg
grep -q "password_pbkdf2 admin" /boot/grub/grub.cfg
grep -q -- "--unrestricted" /boot/grub/grub.cfg
grep -q "Modo Video Seguro" /boot/grub/grub.cfg
grep -q "${ROOT_UUID}" /boot/grub/grub.cfg

test -f /boot/efi/EFI/BOOT/BOOTX64.EFI
test -f /boot/efi/EFI/BOOT/grubx64.efi
test -f /boot/efi/EFI/BOOT/grub.cfg
test -f /boot/efi/EFI/debian/grub.cfg
test ! -e /boot/efi/EFI/BOOT/fbx64.efi
test ! -e /boot/efi/EFI/BOOT/BOOTX64.CSV

squid -k parse
nft -c -f /etc/nftables.conf
mkdir -p /run/sshd
sshd -t
findmnt --verify --tab-file /etc/fstab >/dev/null

python3 -m json.tool /etc/firefox/policies/policies.json >/dev/null
python3 - <<PYEOF
import json, zipfile
from pathlib import Path
data = json.loads(Path("/etc/firefox/policies/policies.json").read_text(encoding="utf-8"))["policies"]
for ext_id in ("uBlock0@raymondhill.net", "{c2c003ee-bd69-42a2-b0e9-6f34222cb046}"):
    url = data["ExtensionSettings"][ext_id]["install_url"]
    if url.startswith("file://"):
        p = Path(url[len("file://"):])
        assert p.is_file() and zipfile.is_zipfile(p), f"XPI invalido: {p}"
PYEOF

for f in \
    /usr/local/bin/whitelist-manager \
    /usr/local/bin/instalar-en-disco \
    /usr/local/sbin/linux-liviano-install-disk.sh \
    /usr/local/bin/actualizar-sistema \
    /usr/local/sbin/linux-liviano-update.sh \
    /usr/local/bin/chequeo-salud \
    /usr/local/bin/asistente-local \
    /usr/local/bin/estado-sistema \
    /usr/share/applications/instalar-en-disco.desktop \
    /home/${TARGET_USER}/Escritorio/instalar-en-disco.desktop \
    /etc/linux-liviano-live-usb \
    /etc/linux-liviano/version.json; do
    test -e "$f" || { echo "FALTA: $f" >&2; exit 1; }
done

for bad_grp in sudo adm wheel; do
    if id -nG "$TARGET_USER" | tr " " "\n" | grep -qx "$bad_grp"; then
        echo "ERROR: ${TARGET_USER} pertenece a ${bad_grp}" >&2
        exit 1
    fi
done

test -u /usr/bin/pkexec
test -u /usr/lib/polkit-1/polkit-agent-helper-1
grep -q "^X-XFCE-Autostart-Override=true$" "/home/${TARGET_USER}/.config/autostart/lxpolkit.desktop"
grep -q "^NotShowIn=$" "/home/${TARGET_USER}/.config/autostart/lxpolkit.desktop"
test -x /usr/local/bin/linux-liviano-trust-desktop
command -v gio >/dev/null 2>&1
'
    log "Verificación estructural en chroot: OK."
}

zerofill_and_fsck() {
    log "Poniendo a cero espacio libre para mejorar la compresión .xz..."
    dd if=/dev/zero of="${MNT}/zero.fill" bs=16M status=none 2>/dev/null || true
    sync
    rm -f "${MNT}/zero.fill"
    dd if=/dev/zero of="${MNT}/boot/efi/zero.fill" bs=4M status=none 2>/dev/null || true
    sync
    rm -f "${MNT}/boot/efi/zero.fill"
    sync

    unmount_chroot_tree

    log "Verificando integridad de tabla MBR (dos), ext4 y FAT32..."
    [[ "$(blkid -s PTTYPE -o value "$LOOP_DEV" 2>/dev/null || true)" == "dos" ]] || \
        die "La tabla de particiones final no es MBR (dos)."
    sfdisk --verify "$LOOP_DEV" >/dev/null
    python3 - "$LOOP_DEV" <<'PYEOF'
import struct, sys

with open(sys.argv[1], "rb") as f:
    data = f.read(1024)
assert len(data) == 1024, "No se pudieron leer los primeros 1024 bytes del disco"
mbr = data[:512]
assert mbr[510:512] == b"\x55\xaa", f"Firma MBR invalida: {mbr[510:512]!r}"
assert any(mbr[:440]), "Codigo de arranque GRUB stage 1 vacio en el MBR"

p0_boot, p0_type, p0_start, p0_sectors = struct.unpack_from("<BxxxBxxxII", mbr, 446)
assert p0_boot == 0x00 and p0_type == 0xEF, f"p1 invalida: boot={p0_boot:#x} type={p0_type:#x}"
assert p0_start == 2048 and p0_sectors == 524288, f"p1 offsets inesperados: start={p0_start} sectors={p0_sectors}"

p1_boot, p1_type, p1_start, p1_sectors = struct.unpack_from("<BxxxBxxxII", mbr, 462)
assert p1_boot == 0x80 and p1_type == 0x83, f"p2 invalida: boot={p1_boot:#x} type={p1_type:#x}"
assert p1_start == 526336 and p1_sectors > 0, f"p2 offsets inesperados: start={p1_start} sectors={p1_sectors}"

assert mbr[478:510] == bytes(32), "Entradas MBR 3/4 no estan vacias (posible resto 0xEE o hibrido)"
assert data[512:520] != b"EFI PART", "Se detecto cabecera GPT residual en LBA 1"
PYEOF
    e2fsck -fn "$ROOT_PART"
    fsck.vfat -n "$ESP_PART" >/dev/null
    detach_loop
    log "Verificación de particiones y sistemas de archivos: OK."
}

wait_for_ssh_banner() {
    local port="$1"
    local timeout_s="$2"
    local elapsed=0
    while [[ "$elapsed" -lt "$timeout_s" ]]; do
        if python3 -c "
import socket, sys
try:
    s = socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=2)
    data = s.recv(64)
    s.close()
    sys.exit(0 if b'OpenSSH' in data else 1)
except Exception:
    sys.exit(1)
" "$port"; then
            return 0
        fi
        sleep 3
        elapsed=$((elapsed + 3))
    done
    return 1
}

stop_qemu_pidfile() {
    local pidfile="$1"
    if [[ -f "$pidfile" ]]; then
        local qpid=""
        qpid="$(tr -d '[:space:]' < "$pidfile" 2>/dev/null || true)"
        if [[ "$qpid" =~ ^[0-9]+$ ]]; then
            kill "$qpid" >/dev/null 2>&1 || true
            local _i
            for _i in 1 2 3 4 5; do
                kill -0 "$qpid" >/dev/null 2>&1 || break
                sleep 1
            done
            kill -9 "$qpid" >/dev/null 2>&1 || true
        fi
        rm -f "$pidfile" >/dev/null 2>&1 || true
    fi
}

verify_qemu_live_session() {
    local port="$1"
    if ! command -v ssh >/dev/null 2>&1 || ! command -v sshpass >/dev/null 2>&1; then
        warn "ssh/sshpass no disponibles en el host; omitiendo verificación de sesión gráfica en vivo dentro de QEMU."
        return 0
    fi

    log "Verificando sesión gráfica, LightDM, XFCE, lxpolkit y polkitd en vivo dentro de QEMU..."
    local remote_script
    read -r -d '' remote_script <<'REMOTEOF' || true
set -euo pipefail
IFS= read -r ROOT_PW
export ROOT_PW
U="${TARGET_USER}"
H="/home/${U}"
export U H

dump_diag() {
    echo "=== DIAG: ps -ef ===" >&2
    ps -ef >&2 || true
    echo "=== DIAG: loginctl list-sessions ===" >&2
    loginctl list-sessions --no-pager >&2 || true
    echo "=== DIAG: ~/.xsession-errors ===" >&2
    cat "${H}/.xsession-errors" >&2 || true
    echo "=== DIAG: desktop launcher gio info ===" >&2
    gio info "${H}/Escritorio/instalar-en-disco.desktop" >&2 || true
}

ready=0
for _try in $(seq 1 30); do
    if systemctl is-active --quiet lightdm polkit squid nftables NetworkManager \
        && pgrep -u "$U" -x xfce4-session >/dev/null 2>&1 \
        && pgrep -u "$U" -x lxpolkit >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 2
done
if [[ "$ready" -ne 1 ]]; then
    echo "ERROR: Timeout esperando lightdm/polkit/squid/nftables/NetworkManager/xfce4-session/lxpolkit." >&2
    dump_diag
    exit 1
fi
echo "[QEMU-LIVE] Servicios base + xfce4-session + lxpolkit activos: OK"

# Verificar sesión activa en systemd-logind
sess_ok=0
while read -r sid _uid suser _rest; do
    [[ "$suser" == "$U" && -n "$sid" ]] || continue
    s_active="$(loginctl show-session "$sid" -p Active --value 2>/dev/null || true)"
    s_state="$(loginctl show-session "$sid" -p State --value 2>/dev/null || true)"
    if [[ "$s_active" == "yes" && "$s_state" == "active" ]]; then
        sess_ok=1
        break
    fi
done < <(loginctl list-sessions --no-legend 2>/dev/null || true)
if [[ "$sess_ok" -ne 1 ]]; then
    echo "ERROR: No se encontró sesión loginctl activa (Active=yes, State=active) para ${U}." >&2
    dump_diag
    exit 1
fi
echo "[QEMU-LIVE] loginctl Active=yes State=active para ${U}: OK"

# Verificar políticas Polkit personalizadas
for action_id in \
    org.local.linux-liviano-installer.run \
    org.local.linux-liviano-updater.run \
    org.local.whitelist-manager.run \
    org.local.linux-liviano-maint.run; do
    if ! pkaction --action-id "$action_id" >/dev/null 2>&1; then
        echo "ERROR: Política Polkit no reconocida por pkaction: ${action_id}" >&2
        dump_diag
        exit 1
    fi
done
echo "[QEMU-LIVE] pkaction (4 políticas personalizadas): OK"

# Asegurar acceso al bus de sesión del usuario para consultar metadata GVFS con gio
XDG_RUNTIME_DIR="/run/user/$(id -u "$U")"
export XDG_RUNTIME_DIR
if [[ -S "${XDG_RUNTIME_DIR}/bus" ]]; then
    export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
fi

# Verificar que el lanzador del Escritorio esté marcado como confiable (metadata::xfce-exe-checksum)
desk_file="${H}/Escritorio/instalar-en-disco.desktop"
if [[ ! -f "$desk_file" ]]; then
    echo "ERROR: Falta ${desk_file}" >&2
    exit 1
fi
expected_sha="$(sha256sum "$desk_file" | awk '{print $1}')"
trust_ok=0
for _try in $(seq 1 10); do
    cur_sha="$(gio info -a metadata::xfce-exe-checksum "$desk_file" 2>/dev/null | awk -F': ' '/metadata::xfce-exe-checksum:/ {print $2; exit}' | tr -d '[:space:]' || true)"
    if [[ -n "$cur_sha" && "$cur_sha" == "$expected_sha" ]]; then
        trust_ok=1
        break
    fi
    sleep 2
done
if [[ "$trust_ok" -ne 1 ]]; then
    echo "ERROR: metadata::xfce-exe-checksum no coincide con SHA-256 en ${desk_file} (esperado=${expected_sha}, actual=${cur_sha:-vacio})." >&2
    dump_diag
    exit 1
fi
echo "[QEMU-LIVE] Lanzador del Escritorio confiable (gio checksum): OK"

# Verificar como root (vía PTY sin exponer ROOT_PW en argv): polkitd agent registered + 0 errores rules + Tkinter X11
python3 - <<'PYEOF'
import os, pty, select, subprocess, sys, time

root_pw = os.environ.pop("ROOT_PW", "")
user = os.environ["U"]
home = os.environ["H"]

root_cmd = f"""
set -euo pipefail
echo "=== polkitd journal check ==="
p_log="$(journalctl -u polkit --no-pager 2>/dev/null || true)"
if echo "$p_log" | grep -qiE "(error|fail|syntax|invalid).*49-root-only-admin\\.rules|49-root-only-admin\\.rules.*(error|fail|syntax|invalid)"; then
    echo "POLKIT_RULES_ERR:"
    echo "$p_log" | grep -i "49-root-only-admin\\.rules" || true
    exit 11
fi
if ! echo "$p_log" | grep -q "Registered Authentication Agent"; then
    echo "NO_AGENT_REGISTERED:"
    echo "$p_log" | tail -n 40
    exit 12
fi
echo "[QEMU-LIVE] polkitd Registered Authentication Agent (0 errores rules): OK"

echo "=== Tkinter X11 as root check ==="
DISPLAY=:0 XAUTHORITY="{home}/.Xauthority" python3 -c "import tkinter as tk; r = tk.Tk(); r.update(); r.destroy(); print('[QEMU-LIVE] Tkinter X11 as root: OK')"

echo "=== RAM & zRAM ==="
free -m
zramctl 2>/dev/null || true
"""

master_fd, slave_fd = pty.openpty()
env = os.environ.copy()
env["LC_ALL"] = "C"
env["TERM"] = "dumb"
proc = subprocess.Popen(
    ["su", "-", "root", "-c", root_cmd],
    stdin=slave_fd,
    stdout=slave_fd,
    stderr=slave_fd,
    env=env,
    close_fds=True,
)
os.close(slave_fd)

buf = bytearray()
sent_pw = False
deadline = time.time() + 45
while time.time() < deadline:
    r, _, _ = select.select([master_fd], [], [], 0.25)
    if r:
        try:
            chunk = os.read(master_fd, 4096)
        except OSError:
            break
        if not chunk:
            break
        buf.extend(chunk)
        if not sent_pw and b"Password:" in buf:
            os.write(master_fd, (root_pw + "\n").encode("utf-8"))
            sent_pw = True
    elif proc.poll() is not None:
        break

os.close(master_fd)
rc = proc.wait(timeout=10)
out = buf.decode("utf-8", errors="replace").replace(root_pw, "***") if root_pw else buf.decode("utf-8", errors="replace")
print(out)
if rc != 0:
    sys.exit(rc)
PYEOF
REMOTEOF

    local b64_script
    b64_script="$(printf '%s\n' "$remote_script" | base64 | tr -d '\n')"
    if ! printf '%s\n' "$USB_ROOT_PASS" | sshpass -p "$TARGET_USER" ssh \
        -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR \
        -o ConnectTimeout=10 \
        -p "$port" "${TARGET_USER}@127.0.0.1" \
        "TARGET_USER='${TARGET_USER}' bash -c 'eval \"\$(printf %s ${b64_script} | base64 -d)\"'"; then
        return 1
    fi
    log "QEMU live session check: OK."
    return 0
}

run_qemu_boot_tests() {
    if [[ "$SKIP_QEMU_TEST" -eq 1 ]]; then
        log "Prueba QEMU omitida por --skip-qemu-test."
        return 0
    fi
    if ! command -v qemu-system-x86_64 >/dev/null 2>&1; then
        warn "qemu-system-x86_64 no instalado; omitiendo prueba de arranque."
        return 0
    fi

    local accel_args=()
    if [[ -r /dev/kvm && -w /dev/kvm ]]; then
        accel_args=(-enable-kvm -cpu host)
    else
        accel_args=(-cpu qemu64)
    fi

    # 1. Prueba Legacy BIOS (-snapshot, no modifica RAW_IMG)
    log "QEMU prueba 1/2: Legacy BIOS (-snapshot)..."
    local bios_log="${WORK_DIR}/qemu-bios.log"
    qemu-system-x86_64 \
        "${accel_args[@]}" \
        -m 2048 -smp 2 -snapshot \
        -display none -serial "file:${bios_log}" \
        -drive "file=${RAW_IMG},format=raw,if=virtio" \
        -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:22221-:22" \
        -daemonize -pidfile "${WORK_DIR}/qemu-bios.pid"

    local bios_ok=0
    local live_ok=0
    if wait_for_ssh_banner 22221 150; then
        bios_ok=1
        log "QEMU Legacy BIOS: OK (OpenSSH respondió)."
        if verify_qemu_live_session 22221; then
            live_ok=1
        fi
    fi
    stop_qemu_pidfile "${WORK_DIR}/qemu-bios.pid"
    if [[ "$bios_ok" -ne 1 ]]; then
        tail -n 40 "$bios_log" >&2 || true
        die "Falló la prueba de arranque QEMU Legacy BIOS."
    fi
    if [[ "$live_ok" -ne 1 ]]; then
        tail -n 40 "$bios_log" >&2 || true
        die "Falló la verificación en vivo de sesión XFCE/Polkit dentro de QEMU Legacy BIOS."
    fi

    # 2. Prueba UEFI (si OVMF está disponible)
    local ovmf_code="" ovmf_vars_src=""
    if [[ -f /usr/share/OVMF/OVMF_CODE_4M.fd && -f /usr/share/OVMF/OVMF_VARS_4M.fd ]]; then
        ovmf_code="/usr/share/OVMF/OVMF_CODE_4M.fd"
        ovmf_vars_src="/usr/share/OVMF/OVMF_VARS_4M.fd"
    elif [[ -f /usr/share/OVMF/OVMF_CODE.fd && -f /usr/share/OVMF/OVMF_VARS.fd ]]; then
        ovmf_code="/usr/share/OVMF/OVMF_CODE.fd"
        ovmf_vars_src="/usr/share/OVMF/OVMF_VARS.fd"
    fi
    if [[ -n "$ovmf_code" ]]; then
        log "QEMU prueba 2/2: UEFI (-snapshot)..."
        local ovmf_vars="${WORK_DIR}/OVMF_VARS.fd"
        cp -f "$ovmf_vars_src" "$ovmf_vars"
        local uefi_log="${WORK_DIR}/qemu-uefi.log"
        qemu-system-x86_64 \
            "${accel_args[@]}" \
            -m 2048 -smp 2 -snapshot \
            -display none -serial "file:${uefi_log}" \
            -drive "if=pflash,format=raw,readonly=on,file=${ovmf_code}" \
            -drive "if=pflash,format=raw,file=${ovmf_vars}" \
            -drive "file=${RAW_IMG},format=raw,if=virtio" \
            -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:22222-:22" \
            -daemonize -pidfile "${WORK_DIR}/qemu-uefi.pid"

        local uefi_ok=0
        if wait_for_ssh_banner 22222 150; then
            uefi_ok=1
            log "QEMU UEFI: OK (OpenSSH respondió)."
        fi
        stop_qemu_pidfile "${WORK_DIR}/qemu-uefi.pid"
        if [[ "$uefi_ok" -ne 1 ]]; then
            tail -n 40 "$uefi_log" >&2 || true
            die "Falló la prueba de arranque QEMU UEFI."
        fi
    else
        warn "OVMF no encontrado; prueba QEMU UEFI omitida."
    fi
}

compress_and_checksum() {
    log "Comprimiendo imagen a ${OUTPUT_PATH}..."
    xz -T0 -6 --memlimit=75% -c "$RAW_IMG" > "$OUTPUT_PATH"
    local size_bytes
    size_bytes="$(stat -c '%s' "$OUTPUT_PATH")"
    local max_bytes=$((1980 * 1024 * 1024))
    if [[ "$size_bytes" -gt "$max_bytes" ]]; then
        warn "La imagen comprimida superó 1980 MiB (${size_bytes} bytes); recomprimiendo con -9e..."
        xz -T0 -9e --memlimit=85% -c "$RAW_IMG" > "$OUTPUT_PATH"
        size_bytes="$(stat -c '%s' "$OUTPUT_PATH")"
    fi
    if [[ "$size_bytes" -gt "$max_bytes" ]]; then
        die "La imagen comprimida sigue superando el límite de GitHub Releases (2 GiB): ${size_bytes} bytes."
    fi

    local sha_file="${OUTPUT_PATH}.sha256"
    (cd "$(dirname "$OUTPUT_PATH")" && sha256sum "$(basename "$OUTPUT_PATH")") > "$sha_file"
    log "Imagen generada: ${OUTPUT_PATH} ($((size_bytes / 1024 / 1024)) MiB)"
    log "SHA-256: $(cat "$sha_file")"
}

main() {
    check_prereqs
    prepare_disk_and_mounts
    bootstrap_debian_trixie
    configure_base_chroot
    run_linux_liviano_installer
    cleanup_chroot_and_verify
    zerofill_and_fsck
    run_qemu_boot_tests
    compress_and_checksum
    log "Build completo exitoso."
}

main "$@"
