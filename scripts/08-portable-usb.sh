#!/usr/bin/env bash
# Fase 8 opcional: Configuración de pendrive USB portable dual-boot (UEFI Secure Boot + Legacy BIOS),
# firmware multi-hardware, menor desgaste flash y auto-expansión de raíz en primer arranque.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

detect_storage_layout() {
    ROOT_DEV="${PORTABLE_ROOT_DEV:-$(findmnt -no SOURCE /)}"
    [[ -b "$ROOT_DEV" ]] || die "No se pudo determinar el dispositivo raíz (/): '$ROOT_DEV'"

    local disk_name=""
    if [[ -n "${PORTABLE_TARGET_DISK:-}" ]]; then
        TARGET_DISK="$PORTABLE_TARGET_DISK"
    else
        disk_name="$(lsblk -no PKNAME "$ROOT_DEV" | head -n 1 || true)"
        [[ -n "$disk_name" ]] || die "No se pudo determinar el disco padre de '$ROOT_DEV'"
        TARGET_DISK="/dev/${disk_name}"
    fi
    [[ -b "$TARGET_DISK" ]] || die "Disco objetivo inválido: '$TARGET_DISK'"

    DISK_PTTYPE="$(blkid -s PTTYPE -o value "$TARGET_DISK" 2>/dev/null || true)"
    if [[ "$DISK_PTTYPE" != "dos" && "$DISK_PTTYPE" != "gpt" ]]; then
        die "El disco '$TARGET_DISK' tiene tabla '${DISK_PTTYPE:-desconocida}' (se requiere MBR/dos o GPT)."
    fi

    if ! mountpoint -q /boot/efi; then
        die "/boot/efi no está montado. Se requiere una partición EFI FAT32 montada en /boot/efi."
    fi
    ESP_DEV="${PORTABLE_ESP_DEV:-$(findmnt -no SOURCE /boot/efi)}"
    [[ -b "$ESP_DEV" ]] || die "No se pudo determinar el dispositivo EFI (/boot/efi): '$ESP_DEV'"

    ROOT_UUID="$(blkid -s UUID -o value "$ROOT_DEV")"
    ESP_UUID="$(blkid -s UUID -o value "$ESP_DEV")"
    [[ -n "$ROOT_UUID" ]] || die "No se pudo obtener UUID de '$ROOT_DEV'"
    [[ -n "$ESP_UUID" ]] || die "No se pudo obtener UUID de '$ESP_DEV'"

    log_ok "Disco ${DISK_PTTYPE^^} detectado: $TARGET_DISK (raíz=$ROOT_DEV UUID=$ROOT_UUID, EFI=$ESP_DEV UUID=$ESP_UUID)"
}

install_portable_packages() {
    local boot_pkgs=()
    local pkg
    for pkg in \
        grub-pc-bin grub-efi-amd64-bin grub-efi-amd64-signed shim-signed \
        efibootmgr dosfstools fdisk parted gdisk cloud-guest-utils e2fsprogs rsync; do
        if apt_pkg_available "$pkg"; then
            boot_pkgs+=("$pkg")
        fi
    done
    if [[ "${#boot_pkgs[@]}" -gt 0 ]]; then
        apt_install_no_recommends "${boot_pkgs[@]}"
    fi

    for req_pkg in grub-pc-bin grub-efi-amd64-bin grub-efi-amd64-signed shim-signed; do
        if ! dpkg-query -W -f='${Status}' "$req_pkg" 2>/dev/null | grep -q "install ok installed"; then
            die "Falta paquete obligatorio para arranque dual Secure Boot + BIOS: $req_pkg"
        fi
    done

    local fw_pkgs=()
    for pkg in \
        intel-microcode amd64-microcode \
        firmware-linux-nonfree firmware-misc-nonfree \
        firmware-intel-graphics firmware-amd-graphics \
        firmware-intel-sound firmware-sof-signed \
        firmware-iwlwifi firmware-realtek firmware-atheros \
        alsa-ucm-conf thermald i965-va-driver intel-media-va-driver mesa-va-drivers; do
        if apt_pkg_available "$pkg"; then
            fw_pkgs+=("$pkg")
        fi
    done
    if [[ "${#fw_pkgs[@]}" -gt 0 ]]; then
        apt_install_no_recommends "${fw_pkgs[@]}" || log_warn "Algunos firmwares opcionales no se pudieron instalar."
    fi
}

configure_partitions_and_fstab() {
    local esp_part="" root_part=""
    local esp_sys="/sys/class/block/$(basename "$ESP_DEV")/partition"
    local root_sys="/sys/class/block/$(basename "$ROOT_DEV")/partition"
    if [[ -r "$esp_sys" ]]; then
        esp_part="$(tr -d '[:space:]' < "$esp_sys")"
    fi
    if [[ -r "$root_sys" ]]; then
        root_part="$(tr -d '[:space:]' < "$root_sys")"
    fi
    [[ "$esp_part" =~ ^[0-9]+$ ]] || die "No se pudo determinar el número de partición EFI para '$ESP_DEV'."
    [[ "$root_part" =~ ^[0-9]+$ ]] || die "No se pudo determinar el número de partición raíz para '$ROOT_DEV'."
    [[ "$esp_part" != "$root_part" ]] || die "Colisión de particiones: ESP y raíz apuntan ambas a la partición ${esp_part}."

    if [[ "$DISK_PTTYPE" == "dos" ]]; then
        local esp_start="" root_start=""
        if [[ -r "/sys/class/block/$(basename "$ESP_DEV")/start" ]]; then
            esp_start="$(tr -d '[:space:]' < "/sys/class/block/$(basename "$ESP_DEV")/start")"
        fi
        if [[ -r "/sys/class/block/$(basename "$ROOT_DEV")/start" ]]; then
            root_start="$(tr -d '[:space:]' < "/sys/class/block/$(basename "$ROOT_DEV")/start")"
        fi
        local first_start="$esp_start"
        if [[ -n "$root_start" && "$root_start" =~ ^[0-9]+$ ]]; then
            if [[ -z "$first_start" || ! "$first_start" =~ ^[0-9]+$ || "$root_start" -lt "$first_start" ]]; then
                first_start="$root_start"
            fi
        fi
        [[ "$first_start" =~ ^[0-9]+$ && "$first_start" -ge 2048 ]] || \
            die "Hueco inicial MBR insuficiente (${first_start:-?} sectores); se requieren >= 2048 sectores (1 MiB) para GRUB i386-pc."

        local cur_esp_type cur_root_type
        cur_esp_type="$(sfdisk --part-type "$TARGET_DISK" "$esp_part" 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]' || true)"
        cur_esp_type="${cur_esp_type#0x}"
        if [[ "$cur_esp_type" != "ef" ]]; then
            sfdisk --no-reread --part-type "$TARGET_DISK" "$esp_part" ef >/dev/null
        fi

        cur_root_type="$(sfdisk --part-type "$TARGET_DISK" "$root_part" 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]' || true)"
        cur_root_type="${cur_root_type#0x}"
        if [[ "$cur_root_type" != "83" ]]; then
            sfdisk --no-reread --part-type "$TARGET_DISK" "$root_part" 83 >/dev/null
        fi

        if ! sfdisk -d "$TARGET_DISK" 2>/dev/null | grep -qE "^${ROOT_DEV}[[:space:]]*:.*bootable"; then
            sfdisk --no-reread --activate "$TARGET_DISK" "$root_part" >/dev/null
        fi
        log_ok "Tabla MBR (dos) asegurada en $TARGET_DISK (part ${esp_part} 0xEF ESP, part ${root_part} 0x83 activa, gap=${first_start} sectores)."
    else
        local bios_part=""
        bios_part="$(sgdisk -p "$TARGET_DISK" | awk '$6 == "EF02" {print $1; exit}' || true)"
        [[ "$bios_part" =~ ^[0-9]+$ ]] || die "No se encontró partición bios_grub (EF02) en '$TARGET_DISK'. Creala antes de ejecutar Fase 8."
        [[ "$bios_part" != "$esp_part" ]] || die "Colisión de particiones: bios_grub y ESP apuntan ambas a la partición ${esp_part}."

        sgdisk -t "${bios_part}:EF02" "$TARGET_DISK" >/dev/null
        sgdisk -t "${esp_part}:EF00" "$TARGET_DISK" >/dev/null
        parted -s "$TARGET_DISK" disk_set pmbr_boot on || true
        log_ok "Flags GPT y PMBR boot asegurados en $TARGET_DISK (part ${bios_part} EF02 bios_grub, part ${esp_part} EF00 ESP)."
    fi

    backup_file /etc/fstab
    local tmp_fstab
    tmp_fstab="$(mktemp /tmp/fstab-portable.XXXXXX)"
    cat > "$tmp_fstab" <<EOF
# /etc/fstab: sistema portable USB Linux-liviano (sin swap en disco)
UUID=${ROOT_UUID}	/	ext4	noatime,commit=60,errors=remount-ro	0	1
UUID=${ESP_UUID}	/boot/efi	vfat	umask=0077,nofail	0	2
EOF

    if ! findmnt --verify --tab-file "$tmp_fstab" >/dev/null 2>&1; then
        rm -f "$tmp_fstab"
        die "findmnt --verify falló al validar el nuevo /etc/fstab."
    fi
    mv -f "$tmp_fstab" /etc/fstab
    chmod 0644 /etc/fstab
    log_ok "/etc/fstab actualizado (UUID únicamente, noatime,commit=60 y sin swap)."
}

configure_initramfs_and_flash_tuning() {
    mkdir -p /etc/initramfs-tools/conf.d
    printf 'RESUME=none\n' > /etc/initramfs-tools/conf.d/resume
    chmod 0644 /etc/initramfs-tools/conf.d/resume

    local mod_file="/etc/initramfs-tools/modules"
    touch "$mod_file"
    local mod
    for mod in usb_storage uas xhci_pci xhci_hcd ehci_pci ohci_pci sd_mod ext4; do
        if ! grep -qxF "$mod" "$mod_file"; then
            printf '%s\n' "$mod" >> "$mod_file"
        fi
    done

    log_info "Regenerando initramfs con módulos USB para arranque portable..."
    update-initramfs -u -k all

    mkdir -p /etc/systemd/journald.conf.d
    cat > /etc/systemd/journald.conf.d/20-portable-usb.conf <<'EOF'
# Reduce escrituras en pendrives USB conservando 10-lowspace.conf
[Journal]
Storage=volatile
RuntimeMaxUse=16M
EOF
    chmod 0644 /etc/systemd/journald.conf.d/20-portable-usb.conf
    restart_service_if_running systemd-journald || true

    if [[ -f /etc/default/grub ]]; then
        python3 - /etc/default/grub <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
pattern = re.compile(r'^#?\s*GRUB_DISABLE_OS_PROBER=.*$')
out = []
replaced = False
for ln in lines:
    if pattern.match(ln):
        if not replaced:
            out.append("GRUB_DISABLE_OS_PROBER=true")
            replaced = True
    else:
        out.append(ln)
if not replaced:
    out.append("GRUB_DISABLE_OS_PROBER=true")
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
    fi
}

install_growroot_service() {
    cat > /usr/local/sbin/linux-liviano-growroot.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

STAMP="/var/lib/linux-liviano-grown"
if [[ -f "$STAMP" ]]; then
    exit 0
fi

ROOT_DEV="$(findmnt -no SOURCE /)"
DISK_NAME="$(lsblk -no PKNAME "$ROOT_DEV" | head -n 1 || true)"
PART_BASE="$(basename "$ROOT_DEV")"
PART_NUM=""
if [[ -r "/sys/class/block/${PART_BASE}/partition" ]]; then
    PART_NUM="$(cat "/sys/class/block/${PART_BASE}/partition")"
fi

if [[ -z "$DISK_NAME" || -z "$PART_NUM" ]]; then
    echo "No se pudo detectar disco/partición raíz para expandir ($ROOT_DEV)." >&2
    exit 1
fi

DISK="/dev/${DISK_NAME}"
PTTYPE="$(blkid -s PTTYPE -o value "$DISK" 2>/dev/null || true)"
if [[ "$PTTYPE" == "gpt" ]] && command -v sgdisk >/dev/null 2>&1; then
    sgdisk -e "$DISK" >/dev/null 2>&1 || true
fi
partprobe "$DISK" >/dev/null 2>&1 || true

rc=0
growpart "$DISK" "$PART_NUM" || rc=$?
if [[ "$rc" -ne 0 && "$rc" -ne 1 ]]; then
    echo "growpart devolvió error $rc en $DISK partición $PART_NUM" >&2
    exit "$rc"
fi

resize2fs "$ROOT_DEV"
mkdir -p "$(dirname "$STAMP")"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$STAMP"
EOF
    chmod 0755 /usr/local/sbin/linux-liviano-growroot.sh
    chown root:root /usr/local/sbin/linux-liviano-growroot.sh

    cat > /etc/systemd/system/linux-liviano-growroot.service <<'EOF'
[Unit]
Description=Expandir particion raiz de Linux-liviano en el primer arranque USB
DefaultDependencies=no
After=local-fs.target
Before=multi-user.target
ConditionPathExists=!/var/lib/linux-liviano-grown

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/linux-liviano-growroot.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
    chmod 0644 /etc/systemd/system/linux-liviano-growroot.service

    if command -v systemctl >/dev/null 2>&1; then
        systemctl daemon-reload
        systemctl enable linux-liviano-growroot.service
    fi
    log_ok "Servicio linux-liviano-growroot.service habilitado para primer arranque (sin ejecutar durante build)."
}

verify_signed_binary() {
    local dst="$1"
    local signed_src="$2"
    [[ -f "$signed_src" ]] || die "Falta binario firmado de origen: $signed_src"
    if [[ ! -f "$dst" ]] || ! cmp -s "$dst" "$signed_src"; then
        cp -f "$signed_src" "$dst"
        chmod 0644 "$dst"
    fi
}

install_offline_disk_installer() {
    log_info "Instalando asistente gráfico 100% offline para clonar el pendrive al disco interno..."
    install_file "${REPO_ROOT}/tools/ui_theme.py" /usr/local/lib/linux-liviano/ui_theme.py 0644
    install_file "${REPO_ROOT}/tools/instalar_en_disco_core.py" /usr/local/lib/linux-liviano/instalar_en_disco_core.py 0644
    install_file "${REPO_ROOT}/tools/instalar_en_disco.py" /usr/local/bin/instalar-en-disco 0755
    install_file "${REPO_ROOT}/tools/linux_liviano_install_disk.sh" /usr/local/sbin/linux-liviano-install-disk.sh 0755
    install_file "${REPO_ROOT}/config/polkit-linux-liviano-installer.policy" /usr/share/polkit-1/actions/org.local.linux-liviano-installer.policy 0644
    install_file "${REPO_ROOT}/tools/instalar-en-disco.desktop" /usr/share/applications/instalar-en-disco.desktop 0644

    # Acceso directo visible en el escritorio del usuario con auto-login y en /etc/skel
    local target_user=""
    if [[ -f /etc/lightdm/lightdm.conf.d/50-autologin.conf ]]; then
        target_user="$(awk -F= '/^autologin-user=/ {print $2; exit}' /etc/lightdm/lightdm.conf.d/50-autologin.conf | tr -d '[:space:]' || true)"
    fi

    mkdir -p /etc/skel/Escritorio
    install_file "${REPO_ROOT}/tools/instalar-en-disco.desktop" /etc/skel/Escritorio/instalar-en-disco.desktop 0755

    if [[ -n "$target_user" ]] && id "$target_user" >/dev/null 2>&1; then
        local home_dir
        home_dir="$(user_home "$target_user")"
        local desk_dir
        for desk_dir in "${home_dir}/Escritorio" "${home_dir}/Desktop"; do
            if [[ -d "$desk_dir" || "$desk_dir" == "${home_dir}/Escritorio" ]]; then
                mkdir -p "$desk_dir"
                install_file "${REPO_ROOT}/tools/instalar-en-disco.desktop" "${desk_dir}/instalar-en-disco.desktop" 0755
                chown -R "${target_user}:${target_user}" "$desk_dir" || true
            fi
        done
    fi

    # Helper oneshot (0 MB residente) para marcar como confiable el lanzador del Escritorio en XFCE 4.20
    cat > /usr/local/bin/linux-liviano-trust-desktop <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

[[ -f /etc/linux-liviano-live-usb ]] || exit 0
command -v gio >/dev/null 2>&1 || exit 0
command -v sha256sum >/dev/null 2>&1 || exit 0

for f in "${HOME}/Escritorio/instalar-en-disco.desktop" "${HOME}/Desktop/instalar-en-disco.desktop"; do
    if [[ -f "$f" ]]; then
        chmod +x "$f" 2>/dev/null || true
        sha="$(sha256sum "$f" | awk '{print $1}')"
        if [[ -n "$sha" ]]; then
            gio set -t string "$f" metadata::xfce-exe-checksum "$sha" 2>/dev/null || true
        fi
    fi
done
EOF
    chmod 0755 /usr/local/bin/linux-liviano-trust-desktop
    chown root:root /usr/local/bin/linux-liviano-trust-desktop

    local trust_autostart_dirs=("/etc/skel/.config/autostart")
    local user_autostart_dir=""
    if [[ -n "$target_user" ]] && id "$target_user" >/dev/null 2>&1; then
        user_autostart_dir="$(user_home "$target_user")/.config/autostart"
        trust_autostart_dirs+=("$user_autostart_dir")
    fi
    local trust_autostart_dir
    for trust_autostart_dir in "${trust_autostart_dirs[@]}"; do
        mkdir -p "$trust_autostart_dir"
        cat > "${trust_autostart_dir}/linux-liviano-trust-desktop.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Confiar lanzador de instalación USB
Comment=Marca como confiable el acceso directo de instalación en el Escritorio (0 MB residente)
Exec=/usr/local/bin/linux-liviano-trust-desktop
Terminal=false
OnlyShowIn=XFCE;
StartupNotify=false
EOF
        chmod 0644 "${trust_autostart_dir}/linux-liviano-trust-desktop.desktop"
        if [[ -n "$user_autostart_dir" && "$trust_autostart_dir" == "$user_autostart_dir" ]]; then
            chown "${target_user}:${target_user}" "${trust_autostart_dir}/linux-liviano-trust-desktop.desktop" || true
        fi
    done

    if [[ ! -f /etc/linux-liviano/version.json && -f "${REPO_ROOT}/tools/actualizar_sistema_core.py" && -f "${REPO_ROOT}/VERSION" ]]; then
        mkdir -p /etc/linux-liviano
        local repo_ver repo_commit
        repo_ver="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
        repo_commit="${LINUX_LIVIANO_COMMIT:-$(git -C "${REPO_ROOT}" rev-parse --short HEAD 2>/dev/null || true)}"
        python3 "${REPO_ROOT}/tools/actualizar_sistema_core.py" \
            --write-version "$repo_ver" \
            --commit "$repo_commit" \
            --source "portable-usb" \
            --state /etc/linux-liviano/version.json >/dev/null 2>&1 || true
    fi

    date -u '+%Y-%m-%dT%H:%M:%SZ' > /etc/linux-liviano-live-usb
    chmod 0644 /etc/linux-liviano-live-usb

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi
    log_ok "Instalador gráfico offline instalado en menú Inicio y Escritorio."
}

install_safe_video_grub_entry() {
    cat > /etc/grub.d/15_linux_liviano_safe_video <<'EOF'
#!/bin/sh
set -e

ROOT_UUID="$(findmnt -no UUID / 2>/dev/null || true)"
if [ -z "$ROOT_UUID" ]; then
    ROOT_UUID="__ROOT_UUID__"
fi
latest_kernel="$(ls -1 /boot/vmlinuz-* 2>/dev/null | sort -V | tail -n 1 || true)"
if [ -z "$latest_kernel" ]; then
    exit 0
fi
kver="${latest_kernel#/boot/vmlinuz-}"
initrd_file="/boot/initrd.img-${kver}"

cat <<ENTRY
menuentry 'Linux-liviano (Modo Video Seguro - PCs viejas / NVIDIA)' --unrestricted {
    load_video
    insmod gzio
    insmod part_msdos
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root ${ROOT_UUID}
    echo 'Cargando kernel en Modo Video Seguro (nomodeset nouveau.modeset=0)...'
    linux /boot/vmlinuz-${kver} root=UUID=${ROOT_UUID} ro quiet nomodeset nouveau.modeset=0
ENTRY
if [ -f "$initrd_file" ]; then
    cat <<INITRD
    initrd /boot/initrd.img-${kver}
INITRD
fi
cat <<ENDENTRY
}
ENDENTRY
EOF
    sed -i "s/__ROOT_UUID__/${ROOT_UUID}/g" /etc/grub.d/15_linux_liviano_safe_video
    chmod 0755 /etc/grub.d/15_linux_liviano_safe_video
    chown root:root /etc/grub.d/15_linux_liviano_safe_video

    # Dar tiempo en el pendrive para elegir Modo Video Seguro en PCs viejas
    if [[ -f /etc/default/grub ]]; then
        python3 - /etc/default/grub <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
pattern = re.compile(r'^#?\s*GRUB_TIMEOUT=.*$')
out = []
replaced = False
for ln in lines:
    if pattern.match(ln):
        if not replaced:
            out.append("GRUB_TIMEOUT=4")
            replaced = True
    else:
        out.append(ln)
if not replaced:
    out.append("GRUB_TIMEOUT=4")
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
    fi
    log_ok "Entrada GRUB 'Modo Video Seguro' agregada y GRUB_TIMEOUT=4 en pendrive USB."
}

install_dual_grub() {
    log_info "Instalando GRUB Legacy BIOS (i386-pc) en ${TARGET_DISK}..."
    grub-install --target=i386-pc --recheck "$TARGET_DISK"

    log_info "Instalando GRUB UEFI Secure Boot removible (x86_64-efi)..."
    grub-install \
        --target=x86_64-efi \
        --efi-directory=/boot/efi \
        --bootloader-id=debian \
        --removable \
        --no-nvram \
        --uefi-secure-boot

    local shim_signed="/usr/lib/shim/shimx64.efi.signed"
    local grub_signed="/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"
    local boot_efi_dir="/boot/efi/EFI/BOOT"
    local deb_efi_dir="/boot/efi/EFI/debian"
    mkdir -p "$boot_efi_dir" "$deb_efi_dir"

    verify_signed_binary "${boot_efi_dir}/BOOTX64.EFI" "$shim_signed"
    verify_signed_binary "${boot_efi_dir}/grubx64.efi" "$grub_signed"
    if [[ -f "/usr/lib/shim/mmx64.efi.signed" ]]; then
        verify_signed_binary "${boot_efi_dir}/mmx64.efi" "/usr/lib/shim/mmx64.efi.signed"
    fi
    rm -f "${boot_efi_dir}/fbx64.efi" "${boot_efi_dir}/BOOTX64.CSV"

    local stub_cfg
    stub_cfg="$(printf "search.fs_uuid %s root\nset prefix=(\$root)'/boot/grub'\nconfigfile \$prefix/grub.cfg\n" "$ROOT_UUID")"
    printf '%s\n' "$stub_cfg" > "${boot_efi_dir}/grub.cfg"
    printf '%s\n' "$stub_cfg" > "${deb_efi_dir}/grub.cfg"
    chmod 0644 "${boot_efi_dir}/grub.cfg" "${deb_efi_dir}/grub.cfg"

    install_safe_video_grub_entry

    log_info "Regenerando /boot/grub/grub.cfg..."
    update-grub
    chmod 0600 /boot/grub/grub.cfg
    grub-script-check /boot/grub/grub.cfg

    grep -q 'set superusers="admin"' /boot/grub/grub.cfg || die "grub.cfg no contiene superusers=\"admin\""
    grep -q 'password_pbkdf2 admin' /boot/grub/grub.cfg || die "grub.cfg no contiene password_pbkdf2 admin"
    grep -q -- '--unrestricted' /boot/grub/grub.cfg || die "grub.cfg no contiene --unrestricted"
    log_ok "GRUB dual-boot (UEFI Secure Boot + BIOS) verificado y protegido."
}

main() {
    require_root
    require_debian_amd64

    log_step "Fase 8 (Portable USB): Dual-Boot UEFI Secure Boot + BIOS, Firmware y Auto-Expansión"

    detect_storage_layout
    install_portable_packages
    configure_partitions_and_fstab
    configure_initramfs_and_flash_tuning
    install_growroot_service
    install_offline_disk_installer
    install_dual_grub

    log_ok "Fase 8 portable USB completada."
}

main "$@"
