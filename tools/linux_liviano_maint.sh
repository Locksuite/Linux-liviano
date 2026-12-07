#!/usr/bin/env bash
# Utilidades administrativas bajo demanda invocadas con pkexec (siempre pide clave root).

set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    echo "Error: debe ejecutarse como root (vía pkexec)." >&2
    exit 1
fi

subcmd="${1:-}"
case "$subcmd" in
    smart)
        if ! command -v smartctl >/dev/null 2>&1; then
            echo "Falta instalar smartmontools."
            exit 1
        fi
        mapfile -t DISKS < <(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2 == "disk" && $1 !~ /^zram/ {print "/dev/" $1}')
        if [[ "${#DISKS[@]}" -eq 0 ]]; then
            echo "No se detectaron discos físicos."
            exit 0
        fi
        for d in "${DISKS[@]}"; do
            echo "=== ${d} ==="
            if ! smartctl -H "$d" 2>/dev/null; then
                smartctl -H -d sat "$d" 2>/dev/null || echo "S.M.A.R.T. no soportado o disco virtual (${d})."
            fi
        done
        ;;
    clean-apt)
        apt-get clean
        if command -v journalctl >/dev/null 2>&1; then
            journalctl --vacuum-size=30M >/dev/null 2>&1 || true
        fi
        echo "Caché APT y logs antiguos limpiados correctamente."
        ;;
    *)
        echo "Uso: linux-liviano-maint <smart|clean-apt>" >&2
        exit 1
        ;;
esac
