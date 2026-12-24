#!/usr/bin/env bash
# Fase 4: Hardware de notebook, Wi-Fi, PipeWire, CUPS, Bluetooth, Quick Share, LocalSend, SSH LAN y grupos.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

TARGET_USER="${1:-${TARGET_USER:-}}"

install_github_deb() {
    local repo="$1"
    local regex="$2"
    local label="$3"

    local api_url="https://api.github.com/repos/${repo}/releases/latest"
    local dl_url=""
    local parse_asset_py='
import json, re, sys
raw = sys.stdin.read().strip()
if not raw:
    sys.exit(0)
try:
    data = json.loads(raw)
except Exception:
    sys.exit(0)
pat = re.compile(sys.argv[1])
for asset in data.get("assets", []):
    name = asset.get("name", "")
    if pat.search(name):
        print(asset.get("browser_download_url", ""))
        break
'
    local base_headers=(-H "Accept: application/vnd.github+json" -H "User-Agent: linux-liviano-installer")
    if [[ -n "${GITHUB_TOKEN:-}" ]]; then
        dl_url="$(curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 15 \
            "${base_headers[@]}" -H "Authorization: Bearer ${GITHUB_TOKEN}" "$api_url" 2>/dev/null \
            | python3 -c "$parse_asset_py" "$regex" || true)"
    fi
    if [[ -z "$dl_url" ]]; then
        dl_url="$(curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 15 \
            "${base_headers[@]}" "$api_url" 2>/dev/null \
            | python3 -c "$parse_asset_py" "$regex" || true)"
    fi

    if [[ -z "$dl_url" ]]; then
        log_warn "No se encontró asset .deb para ${label} (${repo}) en GitHub Releases."
        return 1
    fi

    local tmp_deb
    tmp_deb="$(mktemp /tmp/pkg-XXXXXX.deb)"
    if curl -fsSL --retry 3 --connect-timeout 20 -o "$tmp_deb" "$dl_url"; then
        DEBIAN_FRONTEND=noninteractive apt-get install -y "$tmp_deb"
        rm -f "$tmp_deb"
        log_ok "${label} instalado desde release oficial."
        return 0
    fi
    rm -f "$tmp_deb"
    log_warn "Falló la descarga o instalación de ${label}."
    return 1
}

configure_bluetooth_policy() {
    local bt_conf="/etc/bluetooth/main.conf"
    if [[ ! -f "$bt_conf" ]]; then
        return 0
    fi
    backup_file "$bt_conf"
    python3 - "$bt_conf" <<'PYEOF'
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
out = []
in_policy = False
found_policy = False
set_auto = False

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if in_policy and not set_auto:
            out.append("AutoEnable=false")
            set_auto = True
        in_policy = (stripped.lower() == "[policy]")
        if in_policy:
            found_policy = True
        out.append(line)
        continue
    if in_policy and (stripped.startswith("AutoEnable") or stripped.startswith("#AutoEnable")):
        if not set_auto:
            out.append("AutoEnable=false")
            set_auto = True
        continue
    out.append(line)

if in_policy and not set_auto:
    out.append("AutoEnable=false")
elif not found_policy:
    out.extend(["", "[Policy]", "AutoEnable=false"])

p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
    chmod 0644 "$bt_conf"
}

enforce_user_groups() {
    local user="$1"

    for admin_grp in sudo adm wheel; do
        if getent group "$admin_grp" >/dev/null 2>&1 && id -nG "$user" | tr ' ' '\n' | grep -qx "$admin_grp"; then
            gpasswd -d "$user" "$admin_grp" || true
            log_info "Usuario '$user' removido del grupo privilegiado '$admin_grp'."
        fi
    done

    for grp in netdev bluetooth lp lpadmin plugdev cdrom optical audio video scanner saned; do
        if getent group "$grp" >/dev/null 2>&1; then
            usermod -aG "$grp" "$user"
        fi
    done
    log_ok "Permisos de hardware asignados a '$user' (sin sudo)."
}

main() {
    require_root
    require_debian_amd64
    require_valid_user "$TARGET_USER"

    local home_dir
    home_dir="$(user_home "$TARGET_USER")"

    log_step "Fase 4: Hardware, Impresoras, Bluetooth, Quick Share, LocalSend y SSH LAN"

    apt_install \
        xfce4-power-manager xfce4-power-manager-plugins upower \
        network-manager network-manager-gnome \
        pipewire pipewire-pulse pipewire-alsa wireplumber pavucontrol xfce4-pulseaudio-plugin \
        cups system-config-printer printer-driver-gutenprint \
        printer-driver-cups-pdf sane-utils zbar-tools \
        avahi-daemon libnss-mdns \
        bluez blueman libspa-0.2-bluetooth \
        openssh-server

    if apt_pkg_available hplip; then
        apt_install_no_recommends hplip
    fi

    if apt_pkg_available simple-scan; then
        apt_install_no_recommends simple-scan
    fi
    if apt_pkg_available simplescreenrecorder; then
        apt_install_no_recommends simplescreenrecorder
    fi
    for opt_cal in hdate calcurse remind; do
        if apt_pkg_available "$opt_cal"; then
            apt_install_no_recommends "$opt_cal"
        fi
    done

    # Desactivar daemons innecesarios en reposo (ahorra RAM y wakeups mDNS)
    if command -v systemctl >/dev/null 2>&1; then
        systemctl disable --now saned.socket saned.service cups-browsed.service >/dev/null 2>&1 || true
        systemctl disable saned.socket saned.service cups-browsed.service >/dev/null 2>&1 || true
    fi

    install_file "${REPO_ROOT}/tools/compartir_wifi.py" /usr/local/bin/compartir-wifi 0755
    install_file "${REPO_ROOT}/tools/compartir-wifi.desktop" /usr/share/applications/compartir-wifi.desktop 0644
    install_file "${REPO_ROOT}/tools/calendario_hebreo.py" /usr/local/bin/calendario-hebreo 0755
    install_file "${REPO_ROOT}/tools/calendario-hebreo.desktop" /usr/share/applications/calendario-hebreo.desktop 0644
    rm -f "${home_dir}/.config/autostart/"*simplescreenrecorder*.desktop 2>/dev/null || true

    install_file "${REPO_ROOT}/config/nm-no-connectivity.conf" \
        /etc/NetworkManager/conf.d/20-no-connectivity-check.conf 0644
    restart_service_if_running NetworkManager || true

    configure_bluetooth_policy

    enable_service_now NetworkManager
    enable_service_now cups
    enable_service_now avahi-daemon
    enable_service_now bluetooth
    enable_service_now ssh

    # open-quickshare y LocalSend (uso bajo demanda, 0 MB RAM en reposo)
    if command -v rquickshare >/dev/null 2>&1 || dpkg-query -W -f='${Status}' open-quickshare 2>/dev/null | grep -q "install ok installed"; then
        log_ok "open-quickshare ya está instalado."
    else
        install_github_deb "ignotusbucius/open-quickshare" 'open-quickshare_.*_(x86_64|amd64)\.deb$' "open-quickshare" || true
    fi
    if command -v localsend_app >/dev/null 2>&1 || dpkg-query -W -f='${Status}' localsend 2>/dev/null | grep -q "install ok installed"; then
        log_ok "LocalSend ya está instalado."
    else
        install_github_deb "localsend/localsend" 'LocalSend-.*-linux-(x86-64|x86_64|amd64)\.deb$' "LocalSend" || true
    fi

    # Fijar puerto LAN 51812 para open-quickshare compatible con nftables
    local oqs_dir="${home_dir}/.local/share/com.github.ignotusbucius.openquickshare"
    mkdir -p "$oqs_dir"
    python3 - "${oqs_dir}/.settings.json" "${oqs_dir}/settings.json" <<'PYEOF'
import json
import sys
from pathlib import Path

for raw_p in sys.argv[1:]:
    p = Path(raw_p)
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["port"] = 51812
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PYEOF
    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/.local"

    # Garantizar que ni Quick Share ni LocalSend arranquen solos al iniciar sesión
    rm -f "${home_dir}/.config/autostart/"*quickshare*.desktop "${home_dir}/.config/autostart/"*localsend*.desktop 2>/dev/null || true

    # Ahorro de ~100 MB de RAM en reposo: ocultar applets residentes de impresora y blueman
    # (Impresoras y Bluetooth siguen 100% disponibles bajo demanda desde el menú Inicio)
    local autostart_dir
    for autostart_dir in "${home_dir}/.config/autostart" "/etc/skel/.config/autostart"; do
        mkdir -p "$autostart_dir"
        for hidden_app in print-applet.desktop blueman.desktop; do
            printf '[Desktop Entry]\nHidden=true\n' > "${autostart_dir}/${hidden_app}"
            chmod 0644 "${autostart_dir}/${hidden_app}"
        done
    done
    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/.config/autostart"

    # SSH/SFTP endurecido solo LAN
    mkdir -p /etc/ssh/sshd_config.d
    sed "s/__USER__/${TARGET_USER}/g" "${REPO_ROOT}/config/sshd-lan-only.conf" > /etc/ssh/sshd_config.d/99-lan-only.conf
    chmod 0644 /etc/ssh/sshd_config.d/99-lan-only.conf
    mkdir -p /run/sshd
    sshd -t
    restart_service_if_running ssh || true

    enforce_user_groups "$TARGET_USER"

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi

    log_ok "Fase 4 completada."
}

main "$@"
