#!/usr/bin/env bash
# Activa o desactiva el touchpad con un atajo (Win + Alt + T), 0% CPU en reposo.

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

if ! command -v xinput >/dev/null 2>&1; then
    notify_user "Touchpad" "Falta el paquete xinput."
    exit 1
fi

mapfile -t TOUCHPAD_IDS < <(
    xinput list --short 2>/dev/null \
        | awk 'tolower($0) ~ /(touchpad|synaptics|elan|trackpad|alps)/ {
            for (i = 1; i <= NF; i++) {
                if ($i ~ /^id=[0-9]+$/) {
                    sub(/^id=/, "", $i);
                    print $i;
                }
            }
        }'
)

if [[ "${#TOUCHPAD_IDS[@]}" -eq 0 ]]; then
    while IFS= read -r dev_id; do
        [[ -n "$dev_id" ]] || continue
        if xinput list-props "$dev_id" 2>/dev/null | grep -qi "libinput Tapping Enabled"; then
            TOUCHPAD_IDS+=("$dev_id")
        fi
    done < <(xinput list --id-only 2>/dev/null || true)
fi

if [[ "${#TOUCHPAD_IDS[@]}" -eq 0 ]]; then
    notify_user "Touchpad" "No se detectó ningún touchpad en este equipo."
    exit 0
fi

target_val=""
new_state=""
for dev_id in "${TOUCHPAD_IDS[@]}"; do
    cur="$(xinput list-props "$dev_id" 2>/dev/null | awk -F: '/Device Enabled/ {gsub(/[[:space:]]/, "", $2); print $2; exit}')"
    [[ -n "$cur" ]] || continue
    if [[ "$cur" == "1" ]]; then
        target_val="0"
        new_state="desactivado"
    else
        target_val="1"
        new_state="activado"
    fi
    break
done

if [[ -n "$target_val" ]]; then
    for dev_id in "${TOUCHPAD_IDS[@]}"; do
        xinput set-prop "$dev_id" "Device Enabled" "$target_val" 2>/dev/null || true
    done
    notify_user "Touchpad ${new_state}" "Presioná Win + Alt + T para volver a cambiarlo."
fi
