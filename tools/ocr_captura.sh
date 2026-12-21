#!/usr/bin/env bash
# Extractor de texto offline (OCR) desde captura de pantalla, imagen o PDF al portapapeles.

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

copy_clipboard() {
    local text="$1"
    if command -v xclip >/dev/null 2>&1 && [[ -n "${DISPLAY:-}" ]]; then
        printf '%s' "$text" | xclip -i -selection clipboard >/dev/null 2>&1
    else
        printf '%s\n' "$text"
    fi
}

detect_ocr_langs() {
    local available
    available="$(tesseract --list-langs 2>/dev/null | tail -n +2 || true)"
    local chosen=()
    for lang in spa eng heb; do
        if printf '%s\n' "$available" | grep -qx "$lang"; then
            chosen+=("$lang")
        fi
    done
    if [[ "${#chosen[@]}" -eq 0 ]]; then
        local first_lang
        first_lang="$(printf '%s\n' "$available" | head -n 1 || true)"
        printf '%s' "${first_lang:-eng}"
        return 0
    fi
    local joined
    printf -v joined '+%s' "${chosen[@]}"
    printf '%s' "${joined#+}"
}

ocr_image_file() {
    local img_path="$1"
    local langs="$2"
    local psm="${3:-6}"
    local tmp_conv=""
    local target="$img_path"

    if [[ "${img_path,,}" == *.webp ]] && python3 -c "from PIL import Image" >/dev/null 2>&1; then
        tmp_conv="$(mktemp /tmp/ocr-webp-XXXXXX.png)"
        python3 - "$img_path" "$tmp_conv" <<'PYEOF'
import sys
from PIL import Image
Image.open(sys.argv[1]).convert("RGB").save(sys.argv[2], "PNG")
PYEOF
        target="$tmp_conv"
    fi

    local out
    out="$(tesseract "$target" stdout -l "$langs" --psm "$psm" 2>/dev/null || true)"
    if [[ -n "$tmp_conv" ]]; then
        rm -f "$tmp_conv"
    fi
    printf '%s' "$out"
}

main() {
    if ! command -v tesseract >/dev/null 2>&1; then
        notify_user "OCR no disponible" "Falta instalar tesseract-ocr."
        exit 1
    fi

    local langs
    langs="$(detect_ocr_langs)"
    local mode="${1:---region}"
    local tmp_dir
    tmp_dir="$(mktemp -d /tmp/ocr-captura.XXXXXX)"
    trap 'rm -rf "$tmp_dir"' EXIT

    local extracted=""

    if [[ "$mode" == "--region" ]]; then
        if ! command -v xfce4-screenshooter >/dev/null 2>&1; then
            notify_user "OCR" "Falta xfce4-screenshooter para capturar la zona."
            exit 1
        fi
        local cap="${tmp_dir}/captura.png"
        xfce4-screenshooter -r -s "$cap" || true
        if [[ ! -s "$cap" ]]; then
            exit 0
        fi
        extracted="$(ocr_image_file "$cap" "$langs")"
    else
        local input_file="$mode"
        if [[ ! -f "$input_file" ]]; then
            notify_user "OCR" "No se encontró el archivo: $input_file"
            exit 1
        fi
        if [[ "${input_file,,}" == *.pdf ]]; then
            if ! command -v pdftoppm >/dev/null 2>&1; then
                notify_user "OCR" "Falta poppler-utils (pdftoppm) para leer PDFs."
                exit 1
            fi
            notify_user "OCR en curso" "Leyendo hasta las primeras 10 páginas del PDF..."
            if ! pdftoppm -png -r 200 -f 1 -l 10 "$input_file" "${tmp_dir}/page" >/dev/null 2>&1; then
                notify_user "OCR PDF" "No se pudo leer el PDF (puede estar dañado o protegido con clave)."
                exit 1
            fi
            local page_txt=""
            for p in "${tmp_dir}"/page*.png; do
                [[ -f "$p" ]] || continue
                page_txt="$(ocr_image_file "$p" "$langs" 3)"
                if [[ -n "$page_txt" ]]; then
                    extracted+="${page_txt}"$'\n\n'
                fi
            done
        else
            extracted="$(ocr_image_file "$input_file" "$langs" 3)"
        fi
    fi

    extracted="$(printf '%s' "$extracted" | sed -e 's/[[:space:]]*$//')"
    if [[ -z "$extracted" ]]; then
        notify_user "OCR sin texto" "No se detectó texto legible en la selección."
        exit 0
    fi

    copy_clipboard "$extracted"
    local chars="${#extracted}"
    notify_user "Texto copiado (OCR)" "Se copiaron ${chars} caracteres al portapapeles (${langs})."
}

main "$@"
