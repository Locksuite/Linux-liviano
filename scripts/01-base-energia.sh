#!/usr/bin/env bash
# Fase 1: Base del sistema, zRAM (zstd), sysctl, MGLRU, earlyoom, TLP, journald y parches de seguridad.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

configure_apt_sources() {
    local deb822="/etc/apt/sources.list.d/debian.sources"
    local classic="/etc/apt/sources.list"

    if [[ -f "$deb822" ]]; then
        backup_file "$deb822"
        awk '
        /^Components:/ {
            line = $0
            comps = "main contrib non-free non-free-firmware"
            split(comps, arr, " ")
            for (i in arr) {
                if (line !~ "(^|[[:space:]])" arr[i] "([[:space:]]|$)") {
                    line = line " " arr[i]
                }
            }
            print line
            next
        }
        { print }
        ' "$deb822" > "${deb822}.tmp"
        mv -f "${deb822}.tmp" "$deb822"
        log_ok "Componentes main contrib non-free non-free-firmware asegurados en $deb822"
    fi

    if [[ -f "$classic" ]]; then
        backup_file "$classic"
        awk '
        /^[[:space:]]*deb[[:space:]]+cdrom:/ {
            print "# Deshabilitado por Linux-liviano: " $0
            next
        }
        /^[[:space:]]*deb(-src)?[[:space:]]+/ && $0 !~ /cdrom:/ {
            line = $0
            comps = "main contrib non-free non-free-firmware"
            split(comps, arr, " ")
            for (i in arr) {
                if (line !~ "(^|[[:space:]])" arr[i] "([[:space:]]|$)") {
                    line = line " " arr[i]
                }
            }
            print line
            next
        }
        { print }
        ' "$classic" > "${classic}.tmp"
        mv -f "${classic}.tmp" "$classic"
        log_ok "Repositorios actualizados en $classic (cdrom deshabilitado)"
    fi
}

install_microcode_and_firmware() {
    local cpu_vendor=""
    if [[ -r /proc/cpuinfo ]]; then
        cpu_vendor="$(awk -F: '/vendor_id/ {gsub(/^[ \t]+/, "", $2); print $2; exit}' /proc/cpuinfo || true)"
    fi

    case "$cpu_vendor" in
        GenuineIntel)
            if apt_pkg_available intel-microcode; then
                apt_install intel-microcode || log_warn "No se pudo instalar intel-microcode"
            fi
            ;;
        AuthenticAMD)
            if apt_pkg_available amd64-microcode; then
                apt_install amd64-microcode || log_warn "No se pudo instalar amd64-microcode"
            fi
            ;;
        *)
            log_info "Vendor de CPU '${cpu_vendor:-desconocido}' (sin microcódigo específico)"
            ;;
    esac

    local fw_pkgs=()
    for pkg in firmware-linux-nonfree firmware-iwlwifi firmware-realtek firmware-atheros; do
        if apt_pkg_available "$pkg"; then
            fw_pkgs+=("$pkg")
        fi
    done
    if [[ "${#fw_pkgs[@]}" -gt 0 ]]; then
        apt_install "${fw_pkgs[@]}" || log_warn "Algunos firmwares opcionales no se pudieron instalar."
    fi
}

optimize_fstab_noatime() {
    local fstab="/etc/fstab"
    if [[ ! -f "$fstab" ]]; then
        return 0
    fi
    backup_file "$fstab"
    local tmp_fstab
    tmp_fstab="$(mktemp /tmp/fstab.XXXXXX)"
    python3 - "$fstab" "$tmp_fstab" <<'PYEOF'
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
target_fs = {"ext4", "btrfs", "xfs"}
out = []

for line in src.read_text(encoding="utf-8", errors="replace").splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        out.append(line)
        continue
    parts = line.split()
    if len(parts) >= 4 and parts[2] in target_fs:
        opts = [o for o in parts[3].split(",") if o]
        line_changed = False
        if "noatime" not in opts:
            if "relatime" in opts:
                opts = ["noatime" if o == "relatime" else o for o in opts]
            else:
                opts.append("noatime")
            line_changed = True
        if parts[2] == "ext4" and not any(o.startswith("commit=") for o in opts):
            opts.append("commit=30")
            line_changed = True
        if line_changed:
            parts[3] = ",".join(opts)
            line = "\t".join(parts)
    out.append(line)

dst.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
    if command -v findmnt >/dev/null 2>&1 && findmnt --verify --tab-file "$tmp_fstab" >/dev/null 2>&1; then
        mv -f "$tmp_fstab" "$fstab"
        chmod 0644 "$fstab"
        log_ok "Opciones noatime (y commit=30 en ext4) verificadas en $fstab."
    else
        rm -f "$tmp_fstab"
        log_warn "No se modificó $fstab (findmnt --verify no pudo validar en este entorno)."
    fi
}

configure_hdd_io_scheduler() {
    local dst="/etc/udev/rules.d/60-linux-liviano-ioscheduler.rules"
    install_file "${REPO_ROOT}/config/udev-io-scheduler.rules" "$dst" 0644

    local has_hdd=0
    if command -v lsblk >/dev/null 2>&1; then
        if lsblk -dno NAME,ROTA,RM,TYPE 2>/dev/null | awk '$1 ~ /^sd[a-z]$/ && $2 == "1" && $3 == "0" && $4 == "disk" {found=1} END {exit !found}'; then
            has_hdd=1
        fi
    fi

    if [[ "$has_hdd" -eq 1 ]] && command -v modprobe >/dev/null 2>&1; then
        modprobe bfq >/dev/null 2>&1 || true
    fi

    if command -v udevadm >/dev/null 2>&1 && [[ -d /run/udev ]]; then
        udevadm control --reload-rules >/dev/null 2>&1 || true
        if [[ "$has_hdd" -eq 1 ]]; then
            udevadm trigger --subsystem-match=block --property-match=DEVTYPE=disk --action=change >/dev/null 2>&1 || true
        fi
    fi
    log_ok "Regla udev I/O scheduler 'bfq' instalada para HDDs mecánicos (SSD/NVMe/USB sin cambios)."
}

warn_hdd_swap_if_present() {
    if [[ ! -r /proc/swaps ]] || ! command -v lsblk >/dev/null 2>&1; then
        return 0
    fi
    local dev src_dev
    while read -r dev _; do
        [[ "$dev" == /* && "$dev" != /dev/zram* ]] || continue
        src_dev="$dev"
        if [[ ! -b "$src_dev" && -e "$src_dev" ]] && command -v df >/dev/null 2>&1; then
            src_dev="$(df -P "$src_dev" 2>/dev/null | awk 'NR==2 {print $1}' || true)"
        fi
        [[ -n "$src_dev" && -b "$src_dev" ]] || continue
        if lsblk -s -no TYPE,ROTA,RM "$src_dev" 2>/dev/null | awk '$1 == "disk" && $2 == "1" && $3 == "0" {found=1} END {exit !found}'; then
            log_warn "Swap física detectada en HDD (${dev}); zRAM tiene prioridad 100, pero conviene evitar llenar zRAM para no paginar en disco."
        fi
    done < <(tail -n +2 /proc/swaps)
}

install_gpu_vaapi_and_thermald() {
    local vga_info=""
    if command -v lspci >/dev/null 2>&1; then
        vga_info="$(lspci 2>/dev/null | grep -iE 'vga|3d|display' || true)"
    fi

    local gpu_pkgs=()
    if echo "$vga_info" | grep -qi 'intel'; then
        for pkg in thermald i965-va-driver intel-media-va-driver; do
            if apt_pkg_available "$pkg"; then
                gpu_pkgs+=("$pkg")
            fi
        done
    elif echo "$vga_info" | grep -qiE 'amd|radeon|ati'; then
        if apt_pkg_available mesa-va-drivers; then
            gpu_pkgs+=(mesa-va-drivers)
        fi
    else
        # Fallback genérico seguro para portables multi-hardware o contenedores
        if apt_pkg_available mesa-va-drivers; then
            gpu_pkgs+=(mesa-va-drivers)
        fi
    fi

    if [[ "${#gpu_pkgs[@]}" -gt 0 ]]; then
        apt_install_no_recommends "${gpu_pkgs[@]}" || log_warn "Algunos drivers VA-API/thermald opcionales no se pudieron instalar."
    fi

    if dpkg-query -W -f='${Status}' thermald 2>/dev/null | grep -q "install ok installed"; then
        enable_service_now thermald || true
    fi
}

restrict_heavy_timers_to_ac() {
    local svc
    for svc in apt-daily.service apt-daily-upgrade.service plocate-updatedb.service fstrim.service; do
        local dropin_dir="/etc/systemd/system/${svc}.d"
        mkdir -p "$dropin_dir"
        cat > "${dropin_dir}/10-ac-only.conf" <<'EOF'
# Ejecutar tareas pesadas únicamente en AC y con prioridad mínima de CPU/disco (fluido en HDD)
[Unit]
ConditionACPower=true

[Service]
Nice=19
IOSchedulingClass=idle
EOF
        chmod 0644 "${dropin_dir}/10-ac-only.conf"
    done
    log_ok "Tareas pesadas restringidas a AC con prioridad I/O idle (apt-daily, plocate, fstrim)."
}

configure_legacy_nvidia_safe_video() {
    if ! command -v lspci >/dev/null 2>&1 || [[ ! -f /etc/default/grub ]]; then
        return 0
    fi
    local gpu_line
    gpu_line="$(lspci -nn 2>/dev/null | grep -iE 'vga|3d|display' | grep -iE 'nvidia|10de:' | grep -iE 'c51|geforce go 6|geforce 6|geforce go 7|geforce 7|geforce 8|geforce 9|mcp61|mcp67|mcp73|mcp77|mcp79|nv4[0-9a-e]|g7[0-3]|quadro nvs' | head -n 1 || true)"
    if [[ -z "$gpu_line" ]]; then
        return 0
    fi
    if grep -qE '^GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\bnomodeset\b[^"]*"' /etc/default/grub \
        && grep -qE '^GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\bnouveau\.modeset=0\b[^"]*"' /etc/default/grub; then
        log_ok "GPU NVIDIA antigua detectada; nomodeset nouveau.modeset=0 ya está configurado en /etc/default/grub."
        return 0
    fi

    backup_file /etc/default/grub
    python3 - /etc/default/grub <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
out = []
found = False
for ln in lines:
    m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"\s*$', ln)
    if m:
        found = True
        tokens = m.group(1).strip().split()
        for needed in ("nomodeset", "nouveau.modeset=0"):
            if needed not in tokens:
                tokens.append(needed)
        out.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(tokens)}"')
    else:
        out.append(ln)
if not found:
    out.append('GRUB_CMDLINE_LINUX_DEFAULT="quiet nomodeset nouveau.modeset=0"')
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF

    if command -v update-grub >/dev/null 2>&1; then
        update-grub >/dev/null 2>&1 || log_warn "update-grub reportó advertencias tras agregar nomodeset nouveau.modeset=0."
    fi
    log_ok "GPU NVIDIA antigua detectada (${gpu_line}): nomodeset nouveau.modeset=0 activado para evitar congelamientos o consola sin escritorio."
}

main() {
    require_root
    require_debian_amd64

    log_step "Fase 1: Base del sistema, memoria zRAM, energía y parches silenciosos"

    configure_apt_sources
    _APT_UPDATED=0
    apt_update_once

    apt_install \
        curl wget ca-certificates gnupg zstd jq \
        systemd-zram-generator earlyoom tlp smartmontools \
        unattended-upgrades systemd-timesyncd \
        firmware-linux-free

    install_microcode_and_firmware
    install_gpu_vaapi_and_thermald
    configure_legacy_nvidia_safe_video

    backup_file /etc/systemd/zram-generator.conf
    install_file "${REPO_ROOT}/config/zram-generator.conf" /etc/systemd/zram-generator.conf 0644

    backup_file /etc/sysctl.d/99-lowram.conf
    install_file "${REPO_ROOT}/config/sysctl-lowram.conf" /etc/sysctl.d/99-lowram.conf 0644
    sysctl --system >/dev/null 2>&1 || log_warn "sysctl --system reportó advertencias (normal en contenedor)"

    install_file "${REPO_ROOT}/config/tmpfiles-mglru.conf" /etc/tmpfiles.d/10-mglru.conf 0644
    systemd-tmpfiles --create /etc/tmpfiles.d/10-mglru.conf >/dev/null 2>&1 || true

    install_file "${REPO_ROOT}/config/journald-lowspace.conf" /etc/systemd/journald.conf.d/10-lowspace.conf 0644
    restart_service_if_running systemd-journald || true

    backup_file /etc/default/earlyoom
    install_file "${REPO_ROOT}/config/earlyoom.default" /etc/default/earlyoom 0644
    enable_service_now earlyoom
    restart_service_if_running earlyoom || true

    install_file "${REPO_ROOT}/config/tlp-notebook.conf" /etc/tlp.d/10-notebook-liviana.conf 0644
    enable_service_now tlp
    if command -v systemctl >/dev/null 2>&1; then
        systemctl mask systemd-rfkill.service systemd-rfkill.socket >/dev/null 2>&1 || true
    fi

    backup_file /etc/apt/apt.conf.d/50unattended-upgrades
    backup_file /etc/apt/apt.conf.d/20auto-upgrades
    install_file "${REPO_ROOT}/config/unattended-upgrades.conf" /etc/apt/apt.conf.d/50unattended-upgrades 0644
    install_file "${REPO_ROOT}/config/20auto-upgrades" /etc/apt/apt.conf.d/20auto-upgrades 0644
    enable_service_now unattended-upgrades

    enable_service_now systemd-timesyncd
    enable_service_now fstrim.timer || true
    restrict_heavy_timers_to_ac

    # smartmontools solo bajo demanda (0% CPU en reposo)
    if command -v systemctl >/dev/null 2>&1; then
        systemctl disable --now smartd.service smartd.socket smartmontools.service >/dev/null 2>&1 || true
        systemctl mask smartd.service >/dev/null 2>&1 || true
    fi

    optimize_fstab_noatime
    configure_hdd_io_scheduler
    warn_hdd_swap_if_present

    if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
        systemctl daemon-reload
        systemctl restart systemd-zram-setup@zram0.service >/dev/null 2>&1 || true
    fi

    log_ok "Fase 1 completada."
}

main "$@"
