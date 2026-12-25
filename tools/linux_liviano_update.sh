#!/usr/bin/env bash
# Backend privilegiado de actualizaciones in-place de Linux-liviano (GitHub o paquete USB offline).
# Actualiza el panel LockSuite, herramientas 0 MB, configuraciones y documentación SIN borrar
# archivos del usuario, contraseñas, lista blanca, GRUB, fstab ni apps propias en ~/mis-apps/.

set -euo pipefail

export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

DEFAULT_REPO="Locksuite/Linux-liviano"
DEFAULT_BRANCH="main"
STATE_FILE="/etc/linux-liviano/version.json"
LOG_FILE="/var/log/linux-liviano-update.log"
BACKUP_BASE="/var/backups/linux-liviano"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_PY=""
if [[ -f "${SCRIPT_DIR}/actualizar_sistema_core.py" ]]; then
    CORE_PY="${SCRIPT_DIR}/actualizar_sistema_core.py"
elif [[ -f "/usr/local/lib/linux-liviano/actualizar_sistema_core.py" ]]; then
    CORE_PY="/usr/local/lib/linux-liviano/actualizar_sistema_core.py"
fi

MODE=""
AS_JSON=0
FROM_ARCHIVE=""
FROM_DIR=""
EXPORT_BUNDLE=""
WITH_APT=0
REPO="$DEFAULT_REPO"
BRANCH="$DEFAULT_BRANCH"
DRY_RUN=0

TMP_WORK=""

progress() {
    local pct="$1"
    local msg="$2"
    printf 'PROGRESS:%s:%s\n' "$pct" "$msg"
}

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

log_update() {
    local msg="$1"
    if [[ "$EUID" -eq 0 && "$DRY_RUN" -eq 0 ]]; then
        mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || true
        printf '[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$msg" >> "$LOG_FILE" 2>/dev/null || true
    fi
}

cleanup() {
    local rc=$?
    set +e
    if [[ -n "$TMP_WORK" && -d "$TMP_WORK" ]]; then
        rm -rf "$TMP_WORK" >/dev/null 2>&1 || true
    fi
    return "$rc"
}
trap cleanup EXIT

usage() {
    cat <<'EOF'
Uso: linux_liviano_update.sh [modo] [opciones]

Modos:
  --check                  Consultar si hay actualizaciones en GitHub
  --apply                  Descargar y aplicar la última versión desde GitHub
  --from-archive PATH      Aplicar actualización offline desde un archivo .tar.gz / .zip
  --from-dir PATH          Aplicar actualización desde un directorio local del repo
  --export-bundle PATH     Crear paquete offline .tar.gz desde el repo actual o --from-dir

Opciones:
  --json                   Salida JSON (solo con --check)
  --with-apt               Actualizar también paquetes de seguridad de Debian (APT)
  --repo OWNER/REPO        Repositorio GitHub (default: Locksuite/Linux-liviano)
  --branch BRANCH          Rama de GitHub (default: main)
  --dry-run                Validar y simular sin modificar archivos del sistema
  -h, --help               Mostrar esta ayuda
EOF
}

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --check)
            MODE="check"
            shift
            ;;
        --apply)
            MODE="apply"
            shift
            ;;
        --from-archive)
            MODE="archive"
            FROM_ARCHIVE="${2:-}"
            shift 2
            ;;
        --from-dir)
            if [[ -z "$MODE" ]]; then
                MODE="dir"
            fi
            FROM_DIR="${2:-}"
            shift 2
            ;;
        --export-bundle)
            MODE="export"
            EXPORT_BUNDLE="${2:-}"
            shift 2
            ;;
        --json)
            AS_JSON=1
            shift
            ;;
        --with-apt)
            WITH_APT=1
            shift
            ;;
        --repo)
            REPO="${2:-}"
            shift 2
            ;;
        --branch)
            BRANCH="${2:-}"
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

[[ -n "$MODE" ]] || die "Indicá un modo: --check, --apply, --from-archive, --from-dir o --export-bundle."
[[ -n "$CORE_PY" && -f "$CORE_PY" ]] || die "Falta el módulo actualizar_sistema_core.py."

validate_repo_branch() {
    python3 - "$CORE_PY" "$REPO" "$BRANCH" <<'PYEOF'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("updater_core", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ok, err = mod.validate_repo_and_branch(sys.argv[2], sys.argv[3])
if not ok:
    print(err, file=sys.stderr)
    sys.exit(1)
PYEOF
}

install_file_safe() {
    local src="$1"
    local dst="$2"
    local mode="${3:-0644}"
    local owner="${4:-root:root}"
    [[ -f "$src" ]] || return 0
    mkdir -p "$(dirname "$dst")"
    cp -f "$src" "$dst"
    chmod "$mode" "$dst"
    chown "$owner" "$dst" 2>/dev/null || true
}

resolve_system_uids() {
    local uids=()
    local u uid
    for u in root proxy _apt systemd-timesync _chrony; do
        if id -u "$u" >/dev/null 2>&1; then
            uid="$(id -u "$u")"
            uids+=("$uid")
        fi
    done
    if [[ "${#uids[@]}" -eq 0 ]]; then
        uids=(0)
    fi
    local joined
    printf -v joined '%s, ' "${uids[@]}"
    printf '%s' "${joined%, }"
}

detect_target_user() {
    local u=""
    if [[ -f /etc/lightdm/lightdm.conf.d/50-autologin.conf ]]; then
        u="$(awk -F= '/^autologin-user=/ {print $2; exit}' /etc/lightdm/lightdm.conf.d/50-autologin.conf | tr -d '[:space:]' || true)"
    fi
    if [[ -n "$u" ]] && id "$u" >/dev/null 2>&1; then
        printf '%s' "$u"
    else
        printf ''
    fi
}

update_firefox_policies() {
    local src_policy="$1"
    local dst_policy="/etc/firefox/policies/policies.json"
    [[ -f "$src_policy" ]] || return 0
    mkdir -p "$(dirname "$dst_policy")"

    local ublock_url="https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi"
    local atd_url="https://addons.mozilla.org/firefox/downloads/latest/auto-tab-discard/latest.xpi"
    local ext_dir="/usr/local/share/firefox-extensions"
    if [[ -f "${ext_dir}/ublock-origin.xpi" ]]; then
        ublock_url="file://${ext_dir}/ublock-origin.xpi"
    fi
    if [[ -f "${ext_dir}/auto-tab-discard.xpi" ]]; then
        atd_url="file://${ext_dir}/auto-tab-discard.xpi"
    fi

    python3 - "$src_policy" "$dst_policy" "$ublock_url" "$atd_url" <<'PYEOF'
import json
import sys
from pathlib import Path

src, dst, ublock_url, atd_url = sys.argv[1:5]
data = json.loads(Path(src).read_text(encoding="utf-8"))
ext = data.get("policies", {}).get("ExtensionSettings", {})
if "uBlock0@raymondhill.net" in ext:
    ext["uBlock0@raymondhill.net"]["install_url"] = ublock_url
if "{c2c003ee-bd69-42a2-b0e9-6f34222cb046}" in ext:
    ext["{c2c003ee-bd69-42a2-b0e9-6f34222cb046}"]["install_url"] = atd_url
Path(dst).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PYEOF
    chmod 0644 "$dst_policy"
    python3 -m json.tool "$dst_policy" >/dev/null
}

backup_critical_state() {
    local bdir="$1"
    mkdir -p "$bdir"
    local f
    for f in \
        /etc/squid/squid.conf \
        /etc/nftables.conf \
        /etc/ssh/sshd_config.d/99-lan-only.conf \
        /etc/firefox/policies/policies.json \
        /etc/whitelist/config.json \
        /etc/default/grub \
        /etc/linux-liviano/version.json; do
        if [[ -f "$f" ]]; then
            local rel="${f#/}"
            mkdir -p "${bdir}/$(dirname "$rel")"
            cp -a "$f" "${bdir}/${rel}"
        fi
    done
    local d
    for d in /usr/local/lib/whitelist-panel /usr/local/lib/linux-liviano; do
        if [[ -d "$d" ]]; then
            local rel="${d#/}"
            mkdir -p "${bdir}/$(dirname "$rel")"
            cp -a "$d" "${bdir}/${rel}"
        fi
    done
}

restore_file_from_backup() {
    local bdir="$1"
    local target="$2"
    local rel="${target#/}"
    if [[ -f "${bdir}/${rel}" ]]; then
        cp -a "${bdir}/${rel}" "$target"
    fi
}

repair_legacy_nvidia_grub_cmdline() {
    local bdir="$1"
    [[ -f /etc/default/grub ]] || return 0
    if ! grep -qE '^GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\bnouveau\.modeset=0\b[^"]*"' /etc/default/grub; then
        return 0
    fi
    if grep -qE '^GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\bnomodeset\b[^"]*"' /etc/default/grub; then
        return 0
    fi

    python3 - /etc/default/grub <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
out = []
changed = False
for ln in lines:
    m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"\s*$', ln)
    if m:
        tokens = m.group(1).strip().split()
        if "nouveau.modeset=0" in tokens and "nomodeset" not in tokens:
            idx = tokens.index("nouveau.modeset=0")
            tokens.insert(idx, "nomodeset")
            changed = True
        out.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(tokens)}"')
    else:
        out.append(ln)
if changed:
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF

    if command -v update-grub >/dev/null 2>&1; then
        if ! update-grub >/dev/null 2>&1; then
            restore_file_from_backup "$bdir" /etc/default/grub
            update-grub >/dev/null 2>&1 || true
            die "update-grub falló al reparar nomodeset en /etc/default/grub; se restauró el respaldo."
        fi
        if [[ -f /boot/grub/grub.cfg ]]; then
            chmod 0600 /boot/grub/grub.cfg
            if command -v grub-script-check >/dev/null 2>&1 && ! grub-script-check /boot/grub/grub.cfg >/dev/null 2>&1; then
                restore_file_from_backup "$bdir" /etc/default/grub
                update-grub >/dev/null 2>&1 || true
                chmod 0600 /boot/grub/grub.cfg 2>/dev/null || true
                die "grub-script-check falló tras reparar nomodeset; se restauró /etc/default/grub."
            fi
        fi
    fi
}

apply_update_from_tree() {
    local src_root="$1"
    local source_label="$2"
    local target_commit="$3"

    progress 25 "Validando integridad del paquete de actualización..."
    local new_ver
    new_ver="$(python3 "$CORE_PY" --validate-tree "$src_root")" || die "El paquete de actualización no pasó la validación."

    local sh_check
    for sh_check in "${src_root}/tools/linux_liviano_update.sh" "${src_root}/tools/linux_liviano_maint.sh"; do
        if [[ -f "$sh_check" ]]; then
            bash -n "$sh_check" || die "Error de sintaxis Bash en $(basename "$sh_check")."
        fi
    done

    local cur_ver="0.0.0"
    if [[ -f "$STATE_FILE" ]]; then
        cur_ver="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("version","0.0.0"))' "$STATE_FILE" 2>/dev/null || echo "0.0.0")"
    fi

    if [[ "$DRY_RUN" -eq 1 ]]; then
        printf 'DRY_RUN source=%s current_version=%s new_version=%s commit=%s with_apt=%s\n' \
            "$source_label" "$cur_ver" "$new_ver" "${target_commit:-none}" "$WITH_APT"
        progress 100 "Simulación de actualización completada sin cambios (actual: ${cur_ver} -> nueva: ${new_ver})."
        return 0
    fi

    [[ "$EUID" -eq 0 ]] || die "Aplicar actualizaciones requiere permisos de administrador (root vía pkexec)."

    local ts bdir
    ts="$(date '+%Y%m%d-%H%M%S')"
    bdir="${BACKUP_BASE}/pre-update-${ts}"
    progress 35 "Creando respaldo de seguridad en ${bdir}..."
    backup_critical_state "$bdir"

    progress 45 "Actualizando Panel LockSuite y sincronizando lista blanca..."
    mkdir -p /usr/local/lib/whitelist-panel
    chmod 0755 /usr/local/lib/whitelist-panel
    install_file_safe "${src_root}/panel-whitelist/whitelist_presets.py" /usr/local/lib/whitelist-panel/whitelist_presets.py 0644
    install_file_safe "${src_root}/panel-whitelist/whitelist_core.py" /usr/local/lib/whitelist-panel/whitelist_core.py 0644
    install_file_safe "${src_root}/panel-whitelist/whitelist_manager.py" /usr/local/lib/whitelist-panel/whitelist_manager.py 0755
    install_file_safe "${src_root}/panel-whitelist/whitelist-manager.desktop" /usr/share/applications/whitelist-manager.desktop 0644
    install_file_safe "${src_root}/config/polkit-whitelist-manager.policy" /usr/share/polkit-1/actions/org.local.whitelist-manager.policy 0644

    # Sincronizar presets nuevos conservando los dominios/bloqueos propios del usuario
    if [[ -d /etc/whitelist ]]; then
        python3 /usr/local/lib/whitelist-panel/whitelist_core.py --sync-files \
            --config /etc/whitelist/config.json \
            --whitelist-dir /etc/whitelist \
            --legacy-domains /etc/whitelist/domains.txt >/dev/null 2>&1 || true
    fi

    progress 55 "Actualizando herramientas de sistema, iconos y documentación..."
    mkdir -p /usr/local/lib/linux-liviano
    install_file_safe "${src_root}/tools/ui_theme.py" /usr/local/lib/linux-liviano/ui_theme.py 0644
    install_file_safe "${src_root}/tools/sha256_check.py" /usr/local/lib/linux-liviano/sha256_check.py 0644
    install_file_safe "${src_root}/tools/asistente_kb.py" /usr/local/lib/linux-liviano/asistente_kb.py 0644
    install_file_safe "${src_root}/tools/asistente_core.py" /usr/local/lib/linux-liviano/asistente_core.py 0644
    install_file_safe "${src_root}/tools/actualizar_sistema_core.py" /usr/local/lib/linux-liviano/actualizar_sistema_core.py 0644

    install_file_safe "${src_root}/tools/sha256-check.sh" /usr/local/bin/sha256-check 0755
    install_file_safe "${src_root}/tools/selector_simbolos.py" /usr/local/bin/selector-simbolos 0755
    install_file_safe "${src_root}/tools/toggle_touchpad.sh" /usr/local/bin/toggle-touchpad 0755
    install_file_safe "${src_root}/tools/config_mouse.py" /usr/local/bin/config-mouse 0755
    install_file_safe "${src_root}/tools/asistente_local.py" /usr/local/bin/asistente-local 0755
    install_file_safe "${src_root}/tools/centro_utilidades.py" /usr/local/bin/centro-utilidades 0755
    install_file_safe "${src_root}/tools/ocr_captura.sh" /usr/local/bin/ocr-captura 0755
    install_file_safe "${src_root}/tools/accion_archivo.sh" /usr/local/bin/accion-archivo 0755
    install_file_safe "${src_root}/tools/probar_camara.sh" /usr/local/bin/probar-camara 0755
    install_file_safe "${src_root}/tools/buscador_contenido.py" /usr/local/bin/buscador-contenido 0755
    install_file_safe "${src_root}/tools/herramientas_archivos.py" /usr/local/bin/herramientas-archivos 0755
    install_file_safe "${src_root}/tools/compartir_wifi.py" /usr/local/bin/compartir-wifi 0755
    install_file_safe "${src_root}/tools/calendario_hebreo.py" /usr/local/bin/calendario-hebreo 0755
    install_file_safe "${src_root}/tools/estado_sistema.py" /usr/local/bin/estado-sistema 0755
    install_file_safe "${src_root}/tools/chequeo_salud.py" /usr/local/bin/chequeo-salud 0755
    install_file_safe "${src_root}/tools/rescate_discos.py" /usr/local/bin/rescate-discos 0755
    install_file_safe "${src_root}/tools/paquetes_offline.py" /usr/local/bin/paquetes-offline 0755
    install_file_safe "${src_root}/tools/actualizar_sistema.py" /usr/local/bin/actualizar-sistema 0755
    install_file_safe "${src_root}/tools/linux_liviano_maint.sh" /usr/local/bin/linux-liviano-maint 0755
    install_file_safe "${src_root}/tools/linux_liviano_update.sh" /usr/local/sbin/linux-liviano-update.sh 0755

    install_file_safe "${src_root}/tools/asistente-local.svg" /usr/share/icons/hicolor/scalable/apps/asistente-local.svg 0644
    install_file_safe "${src_root}/config/polkit-linux-liviano-maint.policy" /usr/share/polkit-1/actions/org.local.linux-liviano-maint.policy 0644
    install_file_safe "${src_root}/config/polkit-linux-liviano-updater.policy" /usr/share/polkit-1/actions/org.local.linux-liviano-updater.policy 0644

    local df_path
    for df_path in "${src_root}/tools/"*.desktop; do
        [[ -f "$df_path" ]] || continue
        local base_df
        base_df="$(basename "$df_path")"
        # No instalar el clonador USB->disco en una PC ya instalada (salvo en el pendrive vivo)
        if [[ "$base_df" == "instalar-en-disco.desktop" && ! -f /etc/linux-liviano-live-usb ]]; then
            continue
        fi
        install_file_safe "$df_path" "/usr/share/applications/${base_df}" 0644
    done

    # Si estamos actualizando el propio pendrive USB vivo, actualizar también su instalador offline
    if [[ -f /etc/linux-liviano-live-usb ]]; then
        install_file_safe "${src_root}/tools/instalar_en_disco_core.py" /usr/local/lib/linux-liviano/instalar_en_disco_core.py 0644
        install_file_safe "${src_root}/tools/instalar_en_disco.py" /usr/local/bin/instalar-en-disco 0755
        install_file_safe "${src_root}/tools/linux_liviano_install_disk.sh" /usr/local/sbin/linux-liviano-install-disk.sh 0755
        install_file_safe "${src_root}/config/polkit-linux-liviano-installer.policy" /usr/share/polkit-1/actions/org.local.linux-liviano-installer.policy 0644
        install_file_safe "${src_root}/tools/instalar-en-disco.desktop" /usr/share/applications/instalar-en-disco.desktop 0644
    fi

    install_file_safe "${src_root}/docs/MANUAL_USUARIO.md" /usr/local/share/doc/linux-liviano/MANUAL_USUARIO.md 0644

    # Actualizar plantillas de ~/mis-apps/ SIN tocar programas propios del usuario
    local target_user
    target_user="$(detect_target_user)"
    if [[ -n "$target_user" ]]; then
        local home_dir
        home_dir="$(getent passwd "$target_user" | cut -d: -f6)"
        if [[ -d "${home_dir}/mis-apps" ]]; then
            install_file_safe "${src_root}/templates/mis-apps/GUIA_IA.md" "${home_dir}/mis-apps/GUIA_IA.md" 0644 "${target_user}:${target_user}"
            install_file_safe "${src_root}/templates/mis-apps/crear-app.sh" "${home_dir}/mis-apps/crear-app.sh" 0755 "${target_user}:${target_user}"
        fi
    fi

    progress 68 "Actualizando configuraciones seguras del sistema (preservando tus ajustes personales)..."
    install_file_safe "${src_root}/config/sysctl-lowram.conf" /etc/sysctl.d/99-lowram.conf 0644
    install_file_safe "${src_root}/config/tmpfiles-mglru.conf" /etc/tmpfiles.d/10-mglru.conf 0644
    install_file_safe "${src_root}/config/journald-lowspace.conf" /etc/systemd/journald.conf.d/10-lowspace.conf 0644
    install_file_safe "${src_root}/config/earlyoom.default" /etc/default/earlyoom 0644
    install_file_safe "${src_root}/config/tlp-notebook.conf" /etc/tlp.d/10-notebook-liviana.conf 0644
    install_file_safe "${src_root}/config/udev-io-scheduler.rules" /etc/udev/rules.d/60-linux-liviano-ioscheduler.rules 0644
    install_file_safe "${src_root}/config/udisks2-mount-options.conf" /etc/udisks2/mount_options.conf 0644
    install_file_safe "${src_root}/config/xorg-touchpad.conf" /etc/X11/xorg.conf.d/30-touchpad.conf 0644
    install_file_safe "${src_root}/config/xorg-mouse.conf" /etc/X11/xorg.conf.d/31-mouse.conf 0644
    install_file_safe "${src_root}/config/nm-no-connectivity.conf" /etc/NetworkManager/conf.d/20-no-connectivity-check.conf 0644
    install_file_safe "${src_root}/config/tumbler.rc" /etc/xdg/tumbler/tumbler.rc 0644
    install_file_safe "${src_root}/config/mpv.conf" /etc/mpv/mpv.conf 0644
    install_file_safe "${src_root}/config/firefox-lowram.js" /usr/lib/firefox-esr/defaults/pref/99-linux-liviano.js 0644
    install_file_safe "${src_root}/config/polkit-root-only.rules" /etc/polkit-1/rules.d/49-root-only-admin.rules 0644
    install_file_safe "${src_root}/config/squid-error-blocked.html" /etc/squid/errors-es/ERR_ACCESS_DENIED 0644
    install_file_safe "${src_root}/config/squid-logrotate.conf" /etc/logrotate.d/squid 0644
    install_file_safe "${src_root}/config/unattended-upgrades.conf" /etc/apt/apt.conf.d/50unattended-upgrades 0644
    install_file_safe "${src_root}/config/20auto-upgrades" /etc/apt/apt.conf.d/20auto-upgrades 0644

    if [[ -d /etc/firefox/policies ]]; then
        update_firefox_policies "${src_root}/config/firefox-policies.json"
    fi

    # Reparar autostart de lxpolkit en XFCE 4.20 (Debian 13 trae NotShowIn=XFCE en /etc/xdg/autostart)
    local autostart_dirs=("/etc/skel/.config/autostart")
    local user_autostart_dir=""
    if [[ -n "$target_user" ]]; then
        local home_dir_polkit
        home_dir_polkit="$(getent passwd "$target_user" | cut -d: -f6)"
        if [[ -n "$home_dir_polkit" && -d "$home_dir_polkit" ]]; then
            user_autostart_dir="${home_dir_polkit}/.config/autostart"
            autostart_dirs+=("$user_autostart_dir")
        fi
    fi
    local autostart_dir
    for autostart_dir in "${autostart_dirs[@]}"; do
        mkdir -p "$autostart_dir"
        cat > "${autostart_dir}/lxpolkit.desktop" <<'EOF'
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
        chmod 0644 "${autostart_dir}/lxpolkit.desktop"
        if [[ -n "$user_autostart_dir" && "$autostart_dir" == "$user_autostart_dir" ]]; then
            chown "${target_user}:${target_user}" "${autostart_dir}/lxpolkit.desktop" 2>/dev/null || true
        fi
    done

    repair_legacy_nvidia_grub_cmdline "$bdir"

    progress 76 "Validando Squid, firewall nftables y SSH con rollback automático..."
    # Squid
    if [[ -f "${src_root}/config/squid.conf" && -d /etc/squid ]] && command -v squid >/dev/null 2>&1; then
        install_file_safe "${src_root}/config/squid.conf" /etc/squid/squid.conf 0644
        if ! squid -k parse >/dev/null 2>&1; then
            restore_file_from_backup "$bdir" /etc/squid/squid.conf
            restore_file_from_backup "$bdir" /etc/whitelist/config.json
            die "squid -k parse falló con la nueva configuración; se restauró la versión anterior."
        fi
        systemctl reload squid >/dev/null 2>&1 || systemctl restart squid >/dev/null 2>&1 || true
    fi

    # nftables
    if [[ -f "${src_root}/config/nftables.conf" && -f /etc/nftables.conf ]] && command -v nft >/dev/null 2>&1; then
        local system_uids tmp_nft
        system_uids="$(resolve_system_uids)"
        tmp_nft="$(mktemp /tmp/nft-upd.XXXXXX.conf)"
        sed "s/__SYSTEM_UIDS__/${system_uids}/g" "${src_root}/config/nftables.conf" > "$tmp_nft"
        chmod 0644 "$tmp_nft"
        if ! nft -c -f "$tmp_nft" >/dev/null 2>&1; then
            rm -f "$tmp_nft"
            restore_file_from_backup "$bdir" /etc/nftables.conf
            die "nft -c -f falló con el nuevo firewall; se mantuvo el anterior."
        fi
        mv -f "$tmp_nft" /etc/nftables.conf
        nft -f /etc/nftables.conf >/dev/null 2>&1 || {
            restore_file_from_backup "$bdir" /etc/nftables.conf
            nft -f /etc/nftables.conf >/dev/null 2>&1 || true
            die "No se pudo aplicar el nuevo nftables; se restauró el anterior."
        }
    fi

    # sshd LAN only
    if [[ -f "${src_root}/config/sshd-lan-only.conf" && -d /etc/ssh/sshd_config.d ]] && command -v sshd >/dev/null 2>&1; then
        install_file_safe "${src_root}/config/sshd-lan-only.conf" /etc/ssh/sshd_config.d/99-lan-only.conf 0644
        if ! sshd -t >/dev/null 2>&1; then
            restore_file_from_backup "$bdir" /etc/ssh/sshd_config.d/99-lan-only.conf
            die "sshd -t falló con la nueva configuración; se restauró la anterior."
        fi
        systemctl reload ssh >/dev/null 2>&1 || true
    fi

    # Refrescar caches de sistema
    sysctl --system >/dev/null 2>&1 || true
    udevadm control --reload-rules >/dev/null 2>&1 || true
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
    fi

    # Actualizaciones de seguridad opcionales de Debian (APT)
    if [[ "$WITH_APT" -eq 1 ]] && command -v apt-get >/dev/null 2>&1; then
        progress 86 "Actualizando paquetes de seguridad de Debian (APT)..."
        apt-get update -qq || die "No se pudo actualizar índices APT (verificá internet)."
        DEBIAN_FRONTEND=noninteractive apt-get upgrade -y -o Dpkg::Options::="--force-confold" || \
            die "Hubo un error al actualizar paquetes APT."
        if command -v systemctl >/dev/null 2>&1; then
            systemctl disable --now smartd.service smartd.socket saned.socket saned.service cups-browsed.service plocate-updatedb.timer >/dev/null 2>&1 || true
        fi
    fi

    progress 95 "Guardando versión instalada..."
    python3 "$CORE_PY" \
        --write-version "$new_ver" \
        --commit "$target_commit" \
        --source "$source_label" \
        --repo "$REPO" \
        --branch "$BRANCH" \
        --state "$STATE_FILE"

    log_update "Actualización completada: ${cur_ver} -> ${new_ver} (commit=${target_commit:-none}, fuente=${source_label}, apt=${WITH_APT})"
    progress 100 "¡Sistema actualizado a ${new_ver} sin perder tus archivos ni contraseñas!"
}

main() {
    case "$MODE" in
        check)
            validate_repo_branch
            if [[ "$AS_JSON" -eq 1 ]]; then
                exec python3 "$CORE_PY" --check-json --repo "$REPO" --branch "$BRANCH" --state "$STATE_FILE"
            fi
            python3 "$CORE_PY" --check-json --repo "$REPO" --branch "$BRANCH" --state "$STATE_FILE" | python3 -c '
import json, sys
data = json.load(sys.stdin)
inst = data.get("installed", {})
print(f"Instalado: {inst.get(\"version\", \"0.0.0\")} ({inst.get(\"commit\", \"sin commit\")[:7]})")
if not data.get("ok"):
    print("Error:", data.get("error", "desconocido"), file=sys.stderr)
    sys.exit(1)
print(data.get("reason", ""))
rem = data.get("remote") or {}
for c in rem.get("commits", []):
    print("  -", c)
'
            ;;
        apply)
            validate_repo_branch
            if [[ "$DRY_RUN" -eq 0 && "$EUID" -ne 0 ]]; then
                die "Aplicar actualizaciones requiere root (vía pkexec)."
            fi
            command -v curl >/dev/null 2>&1 || die "Falta curl para descargar desde GitHub."
            progress 5 "Consultando última versión en GitHub (${REPO})..."
            local check_json tarball_url target_commit
            check_json="$(python3 "$CORE_PY" --check-json --repo "$REPO" --branch "$BRANCH" --state "$STATE_FILE")" || \
                die "No se pudo consultar GitHub. Verificá tu conexión o usá un paquete USB offline."
            read -r tarball_url target_commit < <(python3 -c '
import json, sys
d = json.loads(sys.argv[1])
r = d.get("remote") or {}
print(r.get("tarball_url", ""), r.get("commit", ""))
' "$check_json")
            [[ -n "$tarball_url" && -n "$target_commit" ]] || die "GitHub no devolvió una URL válida de actualización."

            TMP_WORK="$(mktemp -d /tmp/linux-liviano-update.XXXXXX)"
            local archive_file="${TMP_WORK}/update.tar.gz"
            progress 15 "Descargando actualización desde GitHub..."
            curl --noproxy '*' -fsSL --retry 3 --connect-timeout 20 -o "$archive_file" "$tarball_url" || \
                die "Falló la descarga del paquete desde GitHub."

            local extracted_root
            extracted_root="$(python3 "$CORE_PY" --extract-and-validate "$archive_file" "${TMP_WORK}/src")" || \
                die "El paquete descargado no pasó las validaciones de seguridad."
            apply_update_from_tree "$extracted_root" "github:${REPO}@${BRANCH}" "$target_commit"
            ;;
        archive)
            [[ -n "$FROM_ARCHIVE" && -f "$FROM_ARCHIVE" ]] || die "Archivo no encontrado: $FROM_ARCHIVE"
            if [[ "$DRY_RUN" -eq 0 && "$EUID" -ne 0 ]]; then
                die "Aplicar actualizaciones requiere root (vía pkexec)."
            fi
            TMP_WORK="$(mktemp -d /tmp/linux-liviano-update.XXXXXX)"
            progress 12 "Extrayendo y verificando paquete USB offline..."
            local extracted_root
            extracted_root="$(python3 "$CORE_PY" --extract-and-validate "$FROM_ARCHIVE" "${TMP_WORK}/src")" || \
                die "El archivo de actualización es inválido o inseguro."
            apply_update_from_tree "$extracted_root" "usb:$(basename "$FROM_ARCHIVE")" ""
            ;;
        dir)
            [[ -n "$FROM_DIR" && -d "$FROM_DIR" ]] || die "Directorio no encontrado: $FROM_DIR"
            local dir_commit=""
            dir_commit="$(git -C "$FROM_DIR" rev-parse --short HEAD 2>/dev/null || true)"
            apply_update_from_tree "$FROM_DIR" "dir:$(basename "$FROM_DIR")" "$dir_commit"
            ;;
        export)
            [[ -n "$EXPORT_BUNDLE" ]] || die "Indicá la ruta de salida para --export-bundle."
            local src_dir="${FROM_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
            python3 "$CORE_PY" --create-bundle "$src_dir" "$EXPORT_BUNDLE"
            ;;
    esac
}

main
