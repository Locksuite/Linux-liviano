#!/usr/bin/env bash
# Acciones rápidas bajo demanda para Thunar: PDF, imágenes, documentos y multimedia (0% CPU en reposo).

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

unique_path() {
    local desired="$1"
    if [[ ! -e "$desired" ]]; then
        printf '%s' "$desired"
        return 0
    fi
    local dir base ext n=2
    dir="$(dirname "$desired")"
    base="$(basename "$desired")"
    if [[ "$base" == *.* ]]; then
        ext=".${base##*.}"
        base="${base%.*}"
    else
        ext=""
    fi
    while [[ -e "${dir}/${base}-${n}${ext}" ]]; do
        n=$((n + 1))
    done
    printf '%s' "${dir}/${base}-${n}${ext}"
}

cmd_pdf_unir() {
    if [[ "$#" -lt 2 ]]; then
        notify_user "Unir PDFs" "Seleccioná al menos 2 archivos PDF en Thunar."
        exit 1
    fi
    if ! command -v pdfunite >/dev/null 2>&1; then
        notify_user "Unir PDFs" "Falta poppler-utils (pdfunite)."
        exit 1
    fi
    local out_dir out_file
    out_dir="$(dirname "$1")"
    out_file="$(unique_path "${out_dir}/unido.pdf")"
    if ! pdfunite "$@" "$out_file" 2>/dev/null; then
        rm -f "$out_file"
        notify_user "Unir PDFs" "No se pudieron unir los PDFs (revisá si alguno tiene clave o está dañado)."
        exit 1
    fi
    notify_user "PDFs unidos" "Guardado en: $(basename "$out_file")"
}

cmd_pdf_comprimir() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! command -v gs >/dev/null 2>&1; then
        notify_user "Comprimir PDF" "Falta el paquete ghostscript (gs)."
        exit 1
    fi
    for f in "$@"; do
        [[ -f "$f" ]] || continue
        local out_file before_kb after_kb
        out_file="$(unique_path "${f%.[pP][dD][fF]}_liviano.pdf")"
        before_kb=$(( $(stat -c '%s' "$f") / 1024 ))
        if ! gs -sDEVICE=pdfwrite -dCompatibilityLevel=1.4 -dPDFSETTINGS=/ebook \
            -dNOPAUSE -dQUIET -dBATCH -sOutputFile="$out_file" "$f" 2>/dev/null || [[ ! -s "$out_file" ]]; then
            rm -f "$out_file"
            notify_user "Comprimir PDF" "No se pudo comprimir $(basename "$f") (puede tener clave o estar dañado)."
            continue
        fi
        after_kb=$(( $(stat -c '%s' "$out_file") / 1024 ))
        notify_user "PDF comprimido" "$(basename "$out_file"): ${before_kb} KB -> ${after_kb} KB"
    done
}

detect_ocr_langs() {
    if ! command -v tesseract >/dev/null 2>&1; then
        printf 'spa+eng'
        return 0
    fi
    local available chosen=()
    available="$(tesseract --list-langs 2>/dev/null | tail -n +2 || true)"
    for lang in spa eng heb; do
        if printf '%s\n' "$available" | grep -qx "$lang"; then
            chosen+=("$lang")
        fi
    done
    if [[ "${#chosen[@]}" -eq 0 ]]; then
        printf 'eng'
        return 0
    fi
    local joined
    printf -v joined '+%s' "${chosen[@]}"
    printf '%s' "${joined#+}"
}

cmd_pdf_ocr() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! command -v ocrmypdf >/dev/null 2>&1; then
        notify_user "Hacer PDF buscable" "Falta instalar ocrmypdf."
        exit 1
    fi
    local langs
    langs="$(detect_ocr_langs)"
    for f in "$@"; do
        [[ -f "$f" ]] || continue
        local out_file
        out_file="$(unique_path "${f%.[pP][dD][fF]}_buscable.pdf")"
        notify_user "OCR en curso" "Agregando texto buscable (${langs}) a $(basename "$f")..."
        ocrmypdf -l "$langs" --skip-text "$f" "$out_file" >/dev/null 2>&1 || true
        if [[ -s "$out_file" ]]; then
            notify_user "PDF buscable listo" "Guardado en: $(basename "$out_file")"
        else
            rm -f "$out_file"
            notify_user "OCR PDF" "No se pudo procesar $(basename "$f")."
        fi
    done
}

cmd_meta_limpiar() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! command -v mat2 >/dev/null 2>&1; then
        notify_user "Limpiar metadatos" "Falta instalar mat2."
        exit 1
    fi
    local ok_count=0 fail_count=0
    for f in "$@"; do
        [[ -f "$f" ]] || continue
        if mat2 "$f" >/dev/null 2>&1; then
            ok_count=$((ok_count + 1))
        else
            fail_count=$((fail_count + 1))
        fi
    done
    if [[ "$ok_count" -gt 0 && "$fail_count" -eq 0 ]]; then
        notify_user "Metadatos limpiados" "Se guardaron ${ok_count} copia(s) limpia(s) (*.cleaned.*) en la misma carpeta."
    elif [[ "$ok_count" -gt 0 ]]; then
        notify_user "Metadatos limpiados (parcial)" "${ok_count} limpio(s), ${fail_count} fallaron (formato no soportado o protegido)."
    else
        notify_user "Limpiar metadatos" "No se pudieron limpiar los metadatos (formato no soportado o error)."
        exit 1
    fi
}

choose_image_preset() {
    python3 - <<'PYEOF'
import tkinter as tk
from tkinter import ttk

choice = [""]
root = tk.Tk()
root.title("Convertir / Reducir Imagen")
root.geometry("360x240")
root.resizable(False, False)

frame = ttk.Frame(root, padding=12)
frame.pack(fill=tk.BOTH, expand=True)
ttk.Label(frame, text="Elegí qué hacer con las imágenes:", font=("Sans", 9, "bold")).pack(anchor=tk.W, pady=(0, 8))

var = tk.StringVar(value="resize1280")
options = [
    ("Reducir a máx. 1280px (JPG 85%)", "resize1280"),
    ("Reducir a máx. 800px (JPG 80%)", "resize800"),
    ("Convertir a JPG (90%)", "jpg90"),
    ("Convertir a PNG", "png"),
]
for label, val in options:
    ttk.Radiobutton(frame, text=label, value=val, variable=var).pack(anchor=tk.W, pady=2)

btns = ttk.Frame(frame)
btns.pack(fill=tk.X, pady=(12, 0))

def ok():
    choice[0] = var.get()
    root.destroy()

ttk.Button(btns, text="Cancelar", command=root.destroy).pack(side=tk.RIGHT)
ttk.Button(btns, text="Aplicar", command=ok).pack(side=tk.RIGHT, padx=(0, 8))
root.bind("<Escape>", lambda _e: root.destroy())
root.mainloop()
print(choice[0])
PYEOF
}

cmd_img_convertir() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! python3 -c "from PIL import Image" >/dev/null 2>&1; then
        notify_user "Convertir imagen" "Falta python3-pil."
        exit 1
    fi
    local preset=""
    if [[ "${1:-}" == "--preset" && "$#" -ge 3 ]]; then
        preset="$2"
        shift 2
    else
        preset="$(choose_image_preset)"
    fi
    [[ -n "$preset" ]] || exit 0

    python3 - "$preset" "$@" <<'PYEOF'
import os
import sys
from pathlib import Path
from PIL import Image, ImageOps

preset = sys.argv[1]
files = sys.argv[2:]

def unique(p: Path) -> Path:
    if not p.exists():
        return p
    n = 2
    while True:
        cand = p.with_name(f"{p.stem}-{n}{p.suffix}")
        if not cand.exists():
            return cand
        n += 1

for raw in files:
    src = Path(raw)
    if not src.is_file():
        continue
    img = ImageOps.exif_transpose(Image.open(src))
    if preset == "png":
        dst = unique(src.with_name(f"{src.stem}_editada.png"))
        img.save(dst, "PNG", optimize=True)
        continue

    if preset == "resize1280":
        img.thumbnail((1280, 1280))
        q = 85
        suffix = "_1280.jpg"
    elif preset == "resize800":
        img.thumbnail((800, 800))
        q = 80
        suffix = "_800.jpg"
    else:
        q = 90
        suffix = "_editada.jpg"

    if img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[3])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")

    dst = unique(src.with_name(f"{src.stem}{suffix}"))
    img.save(dst, "JPEG", quality=q, optimize=True)
PYEOF
    notify_user "Imágenes listas" "Se guardaron copias convertidas en la misma carpeta."
}

cmd_media_audio() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! command -v ffmpeg >/dev/null 2>&1; then
        notify_user "Extraer audio" "Falta el paquete ffmpeg."
        exit 1
    fi
    for f in "$@"; do
        [[ -f "$f" ]] || continue
        local base="${f%.*}"
        local out_file
        if ffmpeg -hide_banner -encoders 2>/dev/null | grep -q "libmp3lame"; then
            out_file="$(unique_path "${base}.mp3")"
            if ! ffmpeg -y -i "$f" -vn -c:a libmp3lame -q:a 4 "$out_file" >/dev/null 2>&1 || [[ ! -s "$out_file" ]]; then
                rm -f "$out_file"
                notify_user "Extraer audio" "No se pudo extraer audio de $(basename "$f") (¿tiene pista de audio?)."
                continue
            fi
        else
            out_file="$(unique_path "${base}.m4a")"
            if ! ffmpeg -y -i "$f" -vn -c:a aac -b:a 128k "$out_file" >/dev/null 2>&1 || [[ ! -s "$out_file" ]]; then
                rm -f "$out_file"
                notify_user "Extraer audio" "No se pudo extraer audio de $(basename "$f") (¿tiene pista de audio?)."
                continue
            fi
        fi
        notify_user "Audio extraído" "Guardado: $(basename "$out_file")"
    done
}

cmd_media_comprimir() {
    if [[ "$#" -lt 1 ]]; then
        exit 1
    fi
    if ! command -v ffmpeg >/dev/null 2>&1; then
        notify_user "Comprimir video" "Falta el paquete ffmpeg."
        exit 1
    fi
    for f in "$@"; do
        [[ -f "$f" ]] || continue
        local base="${f%.*}"
        local out_file
        out_file="$(unique_path "${base}_liviano.mp4")"
        notify_user "Comprimiendo video..." "$(basename "$f") (puede demorar unos segundos)"
        if ! ffmpeg -y -i "$f" -vf "scale='min(1280,iw)':-2" \
            -c:v libx264 -preset veryfast -crf 28 -c:a aac -b:a 96k \
            "$out_file" >/dev/null 2>&1 || [[ ! -s "$out_file" ]]; then
            rm -f "$out_file"
            notify_user "Comprimir video" "No se pudo comprimir $(basename "$f")."
            continue
        fi
        notify_user "Video comprimido" "Guardado: $(basename "$out_file")"
    done
}

usage() {
    cat <<'EOF'
Uso: accion-archivo <pdf-unir|pdf-comprimir|pdf-ocr|meta-limpiar|img-convertir|media-audio|media-comprimir> <archivos...>
EOF
}

if [[ "$#" -lt 1 ]]; then
    usage >&2
    exit 1
fi

subcmd="$1"
shift
case "$subcmd" in
    pdf-unir) cmd_pdf_unir "$@" ;;
    pdf-comprimir) cmd_pdf_comprimir "$@" ;;
    pdf-ocr) cmd_pdf_ocr "$@" ;;
    meta-limpiar) cmd_meta_limpiar "$@" ;;
    img-convertir) cmd_img_convertir "$@" ;;
    media-audio) cmd_media_audio "$@" ;;
    media-comprimir) cmd_media_comprimir "$@" ;;
    -h|--help) usage ;;
    *)
        echo "Subcomando desconocido: $subcmd" >&2
        exit 1
        ;;
esac
