#!/usr/bin/env bash
# Fase 7: Instalación del Gestor Gráfico de Lista Blanca protegido con pkexec (root).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

main() {
    require_root
    require_debian_amd64

    log_step "Fase 7: Gestor Gráfico de Lista Blanca (pkexec + Polkit)"

    mkdir -p /usr/local/lib/whitelist-panel
    chmod 0755 /usr/local/lib/whitelist-panel
    chown root:root /usr/local/lib/whitelist-panel

    install_file "${REPO_ROOT}/panel-whitelist/whitelist_presets.py" \
        /usr/local/lib/whitelist-panel/whitelist_presets.py 0644 root:root
    install_file "${REPO_ROOT}/panel-whitelist/whitelist_core.py" \
        /usr/local/lib/whitelist-panel/whitelist_core.py 0644 root:root
    install_file "${REPO_ROOT}/panel-whitelist/whitelist_manager.py" \
        /usr/local/lib/whitelist-panel/whitelist_manager.py 0755 root:root

    cat > /usr/local/bin/whitelist-manager <<'EOF'
#!/usr/bin/env bash
exec /usr/bin/python3 /usr/local/lib/whitelist-panel/whitelist_manager.py "$@"
EOF
    chmod 0755 /usr/local/bin/whitelist-manager
    chown root:root /usr/local/bin/whitelist-manager

    install_file "${REPO_ROOT}/config/polkit-whitelist-manager.policy" \
        /usr/share/polkit-1/actions/org.local.whitelist-manager.policy 0644 root:root
    install_file "${REPO_ROOT}/panel-whitelist/whitelist-manager.desktop" \
        /usr/share/applications/whitelist-manager.desktop 0644 root:root

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi

    log_ok "Fase 7 completada. Disponible en Inicio → Gestor de Lista Blanca."
}

main "$@"
