#!/usr/bin/env bash
# Fase 6 (SIEMPRE AL FINAL): Squid lista blanca, firewall nftables estricto, Polkit y protección GRUB.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

TARGET_USER="${1:-${TARGET_USER:-}}"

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

configure_squid() {
    mkdir -p /etc/whitelist
    if [[ -f /etc/whitelist/config.json ]]; then
        log_info "Configuración existente preservada en /etc/whitelist/config.json; sincronizando ACLs..."
    else
        log_info "Generando configuración inicial LockSuite en /etc/whitelist/config.json..."
    fi
    python3 "${REPO_ROOT}/panel-whitelist/whitelist_core.py" --sync-files \
        --config /etc/whitelist/config.json \
        --whitelist-dir /etc/whitelist \
        --legacy-domains /etc/whitelist/domains.txt
    log_ok "Archivos ACL de Squid sincronizados en /etc/whitelist/"

    # Plantillas de error amigables en español
    mkdir -p /etc/squid/errors-es
    if [[ -d /usr/share/squid/errors/es ]]; then
        cp -rf /usr/share/squid/errors/es/. /etc/squid/errors-es/
    elif [[ -d /usr/share/squid/errors/en ]]; then
        cp -rf /usr/share/squid/errors/en/. /etc/squid/errors-es/
    fi
    install_file "${REPO_ROOT}/config/squid-error-blocked.html" /etc/squid/errors-es/ERR_ACCESS_DENIED 0644

    mkdir -p /var/log/squid
    chown -R proxy:proxy /var/log/squid
    chmod 0750 /var/log/squid

    backup_file /etc/squid/squid.conf
    install_file "${REPO_ROOT}/config/squid.conf" /etc/squid/squid.conf 0644
    backup_file /etc/logrotate.d/squid
    rm -f /etc/logrotate.d/squid-whitelist
    install_file "${REPO_ROOT}/config/squid-logrotate.conf" /etc/logrotate.d/squid 0644

    log_info "Validando sintaxis de Squid..."
    squid -k parse
    enable_service_now squid
    restart_service_if_running squid || true
    log_ok "Squid activo en 127.0.0.1:3128 con validación OK."
}

configure_nftables() {
    local system_uids
    system_uids="$(resolve_system_uids)"
    log_info "Cuentas autorizadas en salida nftables (UIDs): ${system_uids}"

    backup_file /etc/nftables.conf
    local tmp_nft
    tmp_nft="$(mktemp /tmp/nftables.XXXXXX.conf)"
    sed "s/__SYSTEM_UIDS__/${system_uids}/g" "${REPO_ROOT}/config/nftables.conf" > "$tmp_nft"
    chmod 0644 "$tmp_nft"

    log_info "Validando sintaxis de nftables..."
    nft -c -f "$tmp_nft"
    mv -f "$tmp_nft" /etc/nftables.conf
    chmod 0644 /etc/nftables.conf

    enable_service_now nftables
    if [[ -d /run/systemd/system ]]; then
        nft -f /etc/nftables.conf
        log_ok "Firewall nftables aplicado y habilitado."
    else
        log_info "Entorno chroot sin systemd activo: nftables validado con nft -c -f y habilitado para el primer arranque."
    fi
}

obtain_grub_hash() {
    if [[ -n "${GRUB_PASSWORD_HASH:-}" ]]; then
        if [[ "${GRUB_PASSWORD_HASH}" != grub.pbkdf2.* ]]; then
            die "GRUB_PASSWORD_HASH no tiene formato válido (debe comenzar con 'grub.pbkdf2.')."
        fi
        printf '%s' "$GRUB_PASSWORD_HASH"
        return 0
    fi

    local pass=""
    if [[ -n "${GRUB_PASSWORD_FILE:-}" && -r "${GRUB_PASSWORD_FILE}" ]]; then
        pass="$(head -n 1 "${GRUB_PASSWORD_FILE}" | tr -d '\r\n')"
    elif [[ -n "${GRUB_PASS:-}" ]]; then
        pass="${GRUB_PASS}"
    elif [[ -t 0 ]]; then
        local p1="" p2=""
        while true; do
            read -r -s -p "Contraseña secreta para GRUB (usuario 'admin'): " p1
            echo "" >&2
            read -r -s -p "Repetí la contraseña de GRUB: " p2
            echo "" >&2
            if [[ -z "$p1" ]]; then
                log_warn "La contraseña de GRUB no puede estar vacía." >&2
                continue
            fi
            if [[ "$p1" != "$p2" ]]; then
                log_warn "Las contraseñas no coinciden. Intentá nuevamente." >&2
                continue
            fi
            pass="$p1"
            break
        done
    else
        die "Falta contraseña de GRUB. Usá GRUB_PASSWORD_HASH, GRUB_PASS, --grub-password-file o modo interactivo."
    fi

    [[ -n "$pass" ]] || die "La contraseña de GRUB está vacía."

    local hash
    hash="$(printf '%s\n%s\n' "$pass" "$pass" | grub-mkpasswd-pbkdf2 | awk '/grub\.pbkdf2\./ {print $NF; exit}')"
    if [[ -z "$hash" || "$hash" != grub.pbkdf2.* ]]; then
        die "No se pudo generar el hash PBKDF2 de GRUB."
    fi
    printf '%s' "$hash"
}

protect_grub() {
    if ! command -v update-grub >/dev/null 2>&1 || ! command -v grub-mkpasswd-pbkdf2 >/dev/null 2>&1; then
        die "Faltan herramientas de GRUB (update-grub / grub-mkpasswd-pbkdf2)."
    fi

    local grub_hash
    grub_hash="$(obtain_grub_hash)"

    backup_file /etc/grub.d/10_linux
    backup_file /etc/grub.d/40_custom
    backup_file /etc/default/grub
    backup_file /boot/grub/grub.cfg

    # 1. Configurar superusuario y hash PBKDF2 en 40_custom (permisos 700)
    cat > /etc/grub.d/40_custom <<EOF
#!/bin/sh
exec tail -n +3 \$0
# Protección administrativa de GRUB generada por Linux-liviano
set superusers="admin"
password_pbkdf2 admin ${grub_hash}
EOF
    chmod 0700 /etc/grub.d/40_custom
    chown root:root /etc/grub.d/40_custom

    # 2. Agregar --unrestricted en /etc/grub.d/10_linux sin duplicarlo
    python3 - /etc/grub.d/10_linux <<'PYEOF'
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

if not changed and "--unrestricted" not in text:
    raise SystemExit("No se encontró la variable CLASS=\"...\" en /etc/grub.d/10_linux")

p.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
PYEOF
    chmod 0755 /etc/grub.d/10_linux

    # 3. Desactivar modo recovery y ajustar timeout en /etc/default/grub
    python3 - /etc/default/grub <<'PYEOF'
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="replace").splitlines()

def upsert(lines_in, key, value_literal):
    pattern = re.compile(rf'^#?\s*{re.escape(key)}=.*$')
    replaced = False
    res = []
    for ln in lines_in:
        if pattern.match(ln):
            if not replaced:
                res.append(f"{key}={value_literal}")
                replaced = True
        else:
            res.append(ln)
    if not replaced:
        res.append(f"{key}={value_literal}")
    return res

lines = upsert(lines, "GRUB_DISABLE_RECOVERY", '"true"')
lines = upsert(lines, "GRUB_TIMEOUT", "2")
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
PYEOF

    log_info "Regenerando /boot/grub/grub.cfg..."
    update-grub
    chmod 0600 /boot/grub/grub.cfg

    grub-script-check /boot/grub/grub.cfg
    grep -q 'set superusers="admin"' /boot/grub/grub.cfg || die "grub.cfg no contiene superusers=\"admin\""
    grep -q 'password_pbkdf2 admin' /boot/grub/grub.cfg || die "grub.cfg no contiene password_pbkdf2"
    grep -q -- '--unrestricted' /boot/grub/grub.cfg || die "grub.cfg no contiene --unrestricted"

    log_ok "GRUB protegido con contraseña PBKDF2 y arranque normal --unrestricted."
}

main() {
    require_root
    require_debian_amd64
    if [[ -n "$TARGET_USER" ]]; then
        require_valid_user "$TARGET_USER"
    fi

    log_step "Fase 6: Lista Blanca (Squid), Firewall (nftables), Polkit y Protección GRUB"

    apt_install squid nftables logrotate

    configure_squid
    configure_nftables

    install_file "${REPO_ROOT}/config/polkit-root-only.rules" /etc/polkit-1/rules.d/49-root-only-admin.rules 0644

    protect_grub

    log_ok "Fase 6 completada."
}

main "$@"
