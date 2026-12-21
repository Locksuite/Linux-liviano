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
if command -v v4l2-ctl >/dev/null 2>&1; then
    while IFS= read -r line; do
        if [[ "$line" =~ ^[[:space:]]*(/dev/video[0-9]+)$ ]] && [[ -e "${BASH_REMATCH[1]}" ]]; then
            cam="${BASH_REMATCH[1]}"
            break
        fi
    done < <(v4l2-ctl --list-devices 2>/dev/null || true)
fi

if [[ -z "$cam" ]]; then
    for dev in /dev/video*; do
        if [[ -e "$dev" ]]; then
            cam="$dev"
            break
        fi
    done
fi

if [[ -z "$cam" ]]; then
    notify_user "Cámara web" "No se detectó ninguna cámara web (/dev/video*)."
    exit 0
fi

if ! command -v mpv >/dev/null 2>&1; then
    notify_user "Cámara web" "Falta mpv para abrir ${cam}."
    exit 1
fi

err_log="$(mktemp /tmp/probar-camara.XXXXXX.log)"
trap 'rm -f "$err_log"' EXIT

if ! mpv "av://v4l2:${cam}" --profile=low-latency --untimed \
    --title="Prueba de Cámara Web (${cam}) — Cerrar para salir" 2>"$err_log"; then
    reason="$(tail -n 3 "$err_log" 2>/dev/null | tr '\n' ' ' | sed 's/  */ /g')"
    notify_user "Cámara web" "No se pudo abrir ${cam}. ${reason:-Verificá que no esté en uso.}"
    exit 1
fi
