#!/usr/bin/env bash
# Prueba rápida de cámara web usando mpv (0% CPU / 0 MB en reposo).

set -euo pipefail

notify_user() {
    local title="$1"
    local body="$2"
    if command -v notify-send >/dev/null 2>&1 && [[ -n "${DISPLAY:-}" ]]; then
        notify-send "$title" "$body" || true
    else
        printf '%s: %s\n' "$title" "$body"
    fi
}

cam=""
for dev in /dev/video*; do
    if [[ -e "$dev" ]]; then
        cam="$dev"
        break
    fi
done

if [[ -z "$cam" ]]; then
    notify_user "Cámara web" "No se detectó ninguna cámara web (/dev/video*)."
    exit 0
fi

if ! command -v mpv >/dev/null 2>&1; then
    notify_user "Cámara web" "Falta mpv para abrir ${cam}."
    exit 1
fi

exec mpv "av://v4l2:${cam}" --profile=low-latency --untimed \
    --title="Prueba de Cámara Web (${cam}) — Cerrar para salir"
