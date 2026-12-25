#!/usr/bin/env bash
# Fase 2: Escritorio XFCE mínimo estilo Windows, auto-login, Redshift offline y atajos.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

TARGET_USER="${1:-${TARGET_USER:-}}"
REDSHIFT_LAT="${REDSHIFT_LAT:--34.60}"
REDSHIFT_LON="${REDSHIFT_LON:--58.38}"
KBD_LAYOUT="${KBD_LAYOUT:-latam}"

seed_panel_launcher() {
    local panel_dir="$1"
    local launcher_id="$2"
    local desktop_name="$3"
    local target_dir="${panel_dir}/launcher-${launcher_id}"

    mkdir -p "$target_dir"
    if [[ -f "/usr/share/applications/${desktop_name}" ]]; then
        cp -f "/usr/share/applications/${desktop_name}" "${target_dir}/${desktop_name}"
    fi
}

main() {
    require_root
    require_debian_amd64
    require_valid_user "$TARGET_USER"

    local home_dir
    home_dir="$(user_home "$TARGET_USER")"

    log_step "Fase 2: Escritorio XFCE estilo Windows para '${TARGET_USER}'"

    local polkit_pkg="pkexec"
    if ! apt_pkg_available pkexec && apt_pkg_available policykit-1; then
        polkit_pkg="policykit-1"
    fi

    local color_pkg=""
    if apt_pkg_available gcolor3; then
        color_pkg="gcolor3"
    elif apt_pkg_available xcolor; then
        color_pkg="xcolor"
    fi

    local extra_gui_pkgs=()
    for opt_pkg in arandr xzoom xinput librsvg2-common "$color_pkg" \
        fonts-noto-color-emoji fonts-dejavu-core fonts-culmus; do
        if [[ -n "$opt_pkg" ]] && apt_pkg_available "$opt_pkg"; then
            extra_gui_pkgs+=("$opt_pkg")
        fi
    done

    apt_install_no_recommends \
        xorg lightdm lightdm-gtk-greeter light-locker \
        xfce4-session xfwm4 xfce4-panel xfdesktop4 xfce4-settings \
        xfce4-notifyd xfce4-terminal xfce4-taskmanager xfce4-appfinder \
        xfce4-whiskermenu-plugin xfce4-clipman-plugin xfce4-screenshooter \
        xfce4-systemload-plugin redshift lxpolkit polkitd "$polkit_pkg" \
        papirus-icon-theme arc-theme galculator xclip dbus-x11 \
        python3-tk libnotify-bin libglib2.0-bin desktop-file-utils xdg-utils \
        xdg-user-dirs xdg-user-dirs-gtk \
        "${extra_gui_pkgs[@]}"

    # Auto-login en LightDM (experiencia de un solo usuario)
    mkdir -p /etc/lightdm/lightdm.conf.d
    cat > /etc/lightdm/lightdm.conf.d/50-autologin.conf <<EOF
[Seat:*]
autologin-user=${TARGET_USER}
autologin-user-timeout=0
autologin-session=xfce
EOF
    chmod 0644 /etc/lightdm/lightdm.conf.d/50-autologin.conf

    # Touchpad, mouse y distribución de teclado en Xorg
    install_file "${REPO_ROOT}/config/xorg-touchpad.conf" /etc/X11/xorg.conf.d/30-touchpad.conf 0644
    install_file "${REPO_ROOT}/config/xorg-mouse.conf" /etc/X11/xorg.conf.d/31-mouse.conf 0644
    mkdir -p /etc/X11/xorg.conf.d
    cat > /etc/X11/xorg.conf.d/00-keyboard.conf <<EOF
Section "InputClass"
    Identifier "system-keyboard"
    MatchIsKeyboard "on"
    Option "XkbLayout" "${KBD_LAYOUT}"
EndSection
EOF
    chmod 0644 /etc/X11/xorg.conf.d/00-keyboard.conf

    # Herramientas de 0 MB RAM en reposo y guía rápida de usuario
    install_file "${REPO_ROOT}/tools/ui_theme.py" /usr/local/lib/linux-liviano/ui_theme.py 0644
    install_file "${REPO_ROOT}/tools/sha256_check.py" /usr/local/lib/linux-liviano/sha256_check.py 0644
    install_file "${REPO_ROOT}/tools/sha256-check.sh" /usr/local/bin/sha256-check 0755
    install_file "${REPO_ROOT}/tools/sha256-check.desktop" /usr/share/applications/sha256-check.desktop 0644
    install_file "${REPO_ROOT}/tools/selector_simbolos.py" /usr/local/bin/selector-simbolos 0755
    install_file "${REPO_ROOT}/tools/selector-simbolos.desktop" /usr/share/applications/selector-simbolos.desktop 0644
    install_file "${REPO_ROOT}/tools/toggle_touchpad.sh" /usr/local/bin/toggle-touchpad 0755
    install_file "${REPO_ROOT}/tools/toggle-touchpad.desktop" /usr/share/applications/toggle-touchpad.desktop 0644
    install_file "${REPO_ROOT}/tools/config_mouse.py" /usr/local/bin/config-mouse 0755
    install_file "${REPO_ROOT}/tools/config-mouse.desktop" /usr/share/applications/config-mouse.desktop 0644
    install_file "${REPO_ROOT}/tools/asistente_kb.py" /usr/local/lib/linux-liviano/asistente_kb.py 0644
    install_file "${REPO_ROOT}/tools/asistente_core.py" /usr/local/lib/linux-liviano/asistente_core.py 0644
    install_file "${REPO_ROOT}/tools/asistente_local.py" /usr/local/bin/asistente-local 0755
    install_file "${REPO_ROOT}/tools/asistente-local.svg" /usr/share/icons/hicolor/scalable/apps/asistente-local.svg 0644
    install_file "${REPO_ROOT}/tools/asistente-local.desktop" /usr/share/applications/asistente-local.desktop 0644
    install_file "${REPO_ROOT}/tools/centro_utilidades.py" /usr/local/bin/centro-utilidades 0755
    install_file "${REPO_ROOT}/tools/centro-utilidades.desktop" /usr/share/applications/centro-utilidades.desktop 0644
    install_file "${REPO_ROOT}/docs/MANUAL_USUARIO.md" /usr/local/share/doc/linux-liviano/MANUAL_USUARIO.md 0644
    cat > /usr/share/applications/manual-linux-liviano.desktop <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Guía Rápida del Sistema
Comment=Atajos Windows, Lista Blanca, Quick Share y Respaldos
Exec=mousepad /usr/local/share/doc/linux-liviano/MANUAL_USUARIO.md
Icon=help-contents
Terminal=false
Categories=Documentation;Utility;
EOF
    chmod 0644 /usr/share/applications/manual-linux-liviano.desktop

    # Aplicar perfil XFCE estilo Windows al usuario y a /etc/skel
    local profile_src="${REPO_ROOT}/config/xfce-windows-profile"
    local base_target
    for base_target in "${home_dir}/.config" "/etc/skel/.config"; do
        mkdir -p "${base_target}/xfce4/xfconf/xfce-perchannel-xml"
        mkdir -p "${base_target}/xfce4/panel"
        mkdir -p "${base_target}/Thunar"
        mkdir -p "${base_target}/autostart"

        cp -f "${profile_src}/xfconf/"*.xml "${base_target}/xfce4/xfconf/xfce-perchannel-xml/"
        cp -f "${profile_src}/panel/whiskermenu-1.rc" "${base_target}/xfce4/panel/whiskermenu-1.rc"
        cp -f "${profile_src}/thunar/uca.xml" "${base_target}/Thunar/uca.xml"

        seed_panel_launcher "${base_target}/xfce4/panel" 2 "thunar.desktop"
        seed_panel_launcher "${base_target}/xfce4/panel" 3 "firefox-esr.desktop"
        seed_panel_launcher "${base_target}/xfce4/panel" 5 "estado-sistema.desktop"

        cat > "${base_target}/xfce4/helpers.rc" <<'EOF'
WebBrowser=firefox-esr
FileManager=Thunar
TerminalEmulator=xfce4-terminal
EOF
        chmod 0644 "${base_target}/xfce4/helpers.rc"

        cat > "${base_target}/autostart/lxpolkit.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=LXPolKit (XFCE)
Comment=Agente de autenticación gráfica para acciones administrativas
Exec=lxpolkit
Terminal=false
Hidden=false
NoDisplay=false
NotShowIn=
OnlyShowIn=XFCE;LXDE;
X-XFCE-Autostart-Override=true
EOF
        chmod 0644 "${base_target}/autostart/lxpolkit.desktop"

        cat > "${base_target}/autostart/xfce4-clipman-plugin-autostart.desktop" <<'EOF'
[Desktop Entry]
Hidden=true
EOF
        chmod 0644 "${base_target}/autostart/xfce4-clipman-plugin-autostart.desktop"

        cat > "${base_target}/autostart/hplip-systray.desktop" <<'EOF'
[Desktop Entry]
Hidden=true
EOF
        chmod 0644 "${base_target}/autostart/hplip-systray.desktop"

        cat > "${base_target}/autostart/mouse-config-apply.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Aplicar ajustes de Mouse y Touchpad
Comment=Aplica sensibilidad y velocidad guardadas al iniciar sesión (0 MB residente)
Exec=/usr/local/bin/config-mouse --apply
Terminal=false
OnlyShowIn=XFCE;
StartupNotify=false
EOF
        chmod 0644 "${base_target}/autostart/mouse-config-apply.desktop"
    done

    # Redshift 100% offline con coordenadas manuales (usuario actual y /etc/skel)
    sed -e "s/__LAT__/${REDSHIFT_LAT}/g" -e "s/__LON__/${REDSHIFT_LON}/g" \
        "${REPO_ROOT}/config/redshift.conf" > "${home_dir}/.config/redshift.conf"
    chmod 0644 "${home_dir}/.config/redshift.conf"
    cp -f "${home_dir}/.config/redshift.conf" /etc/skel/.config/redshift.conf
    chmod 0644 /etc/skel/.config/redshift.conf

    cat > "${home_dir}/.config/autostart/redshift.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Redshift Luz Nocturna
Comment=Ajuste automático de color de pantalla sin conexión
Exec=redshift -c ${home_dir}/.config/redshift.conf
Terminal=false
Hidden=false
X-GNOME-Autostart-enabled=true
EOF
    chmod 0644 "${home_dir}/.config/autostart/redshift.desktop"

    cat > /etc/skel/.config/autostart/redshift.desktop <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Redshift Luz Nocturna
Comment=Ajuste automático de color de pantalla sin conexión
Exec=redshift
Terminal=false
Hidden=false
X-GNOME-Autostart-enabled=true
EOF
    chmod 0644 /etc/skel/.config/autostart/redshift.desktop

    # Crear carpetas estándar del usuario en español (Escritorio, Descargas, Documentos, etc.)
    su -s /bin/sh "$TARGET_USER" -c "xdg-user-dirs-update" >/dev/null 2>&1 || true

    # Evitar que el bloqueador XFCE o salvapantallas pesado interfiera con light-locker
    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/.config"

    if command -v systemctl >/dev/null 2>&1; then
        systemctl enable lightdm.service
    fi

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
    fi

    log_ok "Fase 2 completada."
}

main "$@"
