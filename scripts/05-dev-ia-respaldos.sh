#!/usr/bin/env bash
# Fase 5: Entorno de desarrollo IA en ~/mis-apps/, Estado del Sistema y Timeshift estrictamente manual.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

TARGET_USER="${1:-${TARGET_USER:-}}"

main() {
    require_root
    require_debian_amd64
    require_valid_user "$TARGET_USER"

    local home_dir
    home_dir="$(user_home "$TARGET_USER")"

    log_step "Fase 5: Entorno de desarrollo IA, Estado del Sistema y Timeshift manual"

    apt_install \
        python3 python3-venv python3-pip python3-tk python3-gi gir1.2-gtk-3.0 \
        git timeshift \
        testdisk gddrescue partclone rsync htop inxi cryptsetup dpkg-dev

    local rescue_gui_pkgs=()
    for opt_pkg in gnome-disk-utility grsync apt-offline; do
        if apt_pkg_available "$opt_pkg"; then
            rescue_gui_pkgs+=("$opt_pkg")
        fi
    done
    if apt_pkg_available hardinfo2; then
        rescue_gui_pkgs+=(hardinfo2)
    elif apt_pkg_available hardinfo; then
        rescue_gui_pkgs+=(hardinfo)
    fi
    if [[ "${#rescue_gui_pkgs[@]}" -gt 0 ]]; then
        apt_install_no_recommends "${rescue_gui_pkgs[@]}"
    fi

    # Preparar ~/mis-apps/ con plantilla Tkinter/Web y guía para agentes IA
    local apps_dir="${home_dir}/mis-apps"
    local user_desktop_dir="${home_dir}/.local/share/applications"
    mkdir -p "${apps_dir}/ejemplo-notas" "$user_desktop_dir"

    install_file "${REPO_ROOT}/templates/mis-apps/GUIA_IA.md" "${apps_dir}/GUIA_IA.md" 0644 "${TARGET_USER}:${TARGET_USER}"
    install_file "${REPO_ROOT}/templates/mis-apps/crear-app.sh" "${apps_dir}/crear-app.sh" 0755 "${TARGET_USER}:${TARGET_USER}"
    install_file "${REPO_ROOT}/templates/mis-apps/ejemplo-notas/notas.py" "${apps_dir}/ejemplo-notas/notas.py" 0755 "${TARGET_USER}:${TARGET_USER}"

    sed "s/__USER__/${TARGET_USER}/g" \
        "${REPO_ROOT}/templates/mis-apps/ejemplo-notas/ejemplo-notas.desktop" \
        > "${user_desktop_dir}/ejemplo-notas.desktop"
    chmod 0644 "${user_desktop_dir}/ejemplo-notas.desktop"
    chown -R "${TARGET_USER}:${TARGET_USER}" "$apps_dir" "$user_desktop_dir"

    # Configurar Timeshift estrictamente manual (0 MB RAM y sin snapshots automáticos)
    mkdir -p /etc/timeshift
    backup_file /etc/timeshift/timeshift.json
    local root_uuid=""
    if command -v findmnt >/dev/null 2>&1; then
        root_uuid="$(findmnt -no UUID / 2>/dev/null || true)"
    fi

    python3 - "${REPO_ROOT}/config/timeshift-manual.json" /etc/timeshift/timeshift.json "$root_uuid" <<'PYEOF'
import json
import sys
from pathlib import Path

src, dst, root_uuid = sys.argv[1:4]
data = json.loads(Path(src).read_text(encoding="utf-8"))
if root_uuid:
    data["backup_device_uuid"] = root_uuid
    data["parent_device_uuid"] = root_uuid
for key in ("schedule_monthly", "schedule_weekly", "schedule_daily", "schedule_hourly", "schedule_boot"):
    data[key] = "false"
Path(dst).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PYEOF
    chmod 0644 /etc/timeshift/timeshift.json

    # Desactivar cualquier cron automático residual de Timeshift
    rm -f /etc/cron.d/timeshift-hourly /etc/cron.d/timeshift-boot 2>/dev/null || true

    # Instalar monitor bajo demanda Estado del Sistema, Salud de la PC, Rescate, Paquetes Offline y helper Polkit (0 MB RAM en reposo)
    install_file "${REPO_ROOT}/tools/estado_sistema.py" /usr/local/bin/estado-sistema 0755
    install_file "${REPO_ROOT}/tools/estado-sistema.desktop" /usr/share/applications/estado-sistema.desktop 0644
    install_file "${REPO_ROOT}/tools/chequeo_salud.py" /usr/local/bin/chequeo-salud 0755
    install_file "${REPO_ROOT}/tools/chequeo-salud.desktop" /usr/share/applications/chequeo-salud.desktop 0644
    install_file "${REPO_ROOT}/tools/rescate_discos.py" /usr/local/bin/rescate-discos 0755
    install_file "${REPO_ROOT}/tools/rescate-discos.desktop" /usr/share/applications/rescate-discos.desktop 0644
    install_file "${REPO_ROOT}/tools/paquetes_offline.py" /usr/local/bin/paquetes-offline 0755
    install_file "${REPO_ROOT}/tools/paquetes-offline.desktop" /usr/share/applications/paquetes-offline.desktop 0644
    install_file "${REPO_ROOT}/tools/linux_liviano_maint.sh" /usr/local/bin/linux-liviano-maint 0755 root:root
    install_file "${REPO_ROOT}/config/polkit-linux-liviano-maint.policy" \
        /usr/share/polkit-1/actions/org.local.linux-liviano-maint.policy 0644 root:root
    install_file "${REPO_ROOT}/tools/actualizar_sistema_core.py" /usr/local/lib/linux-liviano/actualizar_sistema_core.py 0644 root:root
    install_file "${REPO_ROOT}/tools/actualizar_sistema.py" /usr/local/bin/actualizar-sistema 0755 root:root
    install_file "${REPO_ROOT}/tools/linux_liviano_update.sh" /usr/local/sbin/linux-liviano-update.sh 0755 root:root
    install_file "${REPO_ROOT}/tools/actualizar-sistema.desktop" /usr/share/applications/actualizar-sistema.desktop 0644 root:root
    install_file "${REPO_ROOT}/config/polkit-linux-liviano-updater.policy" \
        /usr/share/polkit-1/actions/org.local.linux-liviano-updater.policy 0644 root:root

    if [[ -f "${REPO_ROOT}/VERSION" ]]; then
        mkdir -p /etc/linux-liviano
        local repo_ver repo_commit
        repo_ver="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
        repo_commit="${LINUX_LIVIANO_COMMIT:-$(git -C "${REPO_ROOT}" rev-parse --short HEAD 2>/dev/null || true)}"
        python3 "${REPO_ROOT}/tools/actualizar_sistema_core.py" \
            --write-version "$repo_ver" \
            --commit "$repo_commit" \
            --source "install" \
            --state /etc/linux-liviano/version.json >/dev/null 2>&1 || true
    fi

    mkdir -p "${home_dir}/paquetes-offline"
    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/paquetes-offline"

    local launcher5_dir
    for launcher5_dir in "${home_dir}/.config/xfce4/panel/launcher-5" "/etc/skel/.config/xfce4/panel/launcher-5"; do
        mkdir -p "$launcher5_dir"
        cp -f /usr/share/applications/estado-sistema.desktop "${launcher5_dir}/estado-sistema.desktop"
    done
    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/.config/xfce4/panel/launcher-5"

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi

    log_ok "Fase 5 completada."
}

main "$@"
