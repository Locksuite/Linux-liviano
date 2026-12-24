#!/usr/bin/env bash
# Fase 3: Firefox ESR bloqueado + extensiones offline, FreeOffice 2024, Thunar, multimedia, editores y FSearch.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

TARGET_USER="${1:-${TARGET_USER:-}}"
LOCALE_FF="${LOCALE_FF:-es-ar}"

download_firefox_extension() {
    local url="$1"
    local dest="$2"
    local tmp="${dest}.tmp"

    mkdir -p "$(dirname "$dest")"
    if [[ -f "$dest" ]] && python3 -m zipfile -t "$dest" >/dev/null 2>&1; then
        chmod 0644 "$dest"
        return 0
    fi
    if curl -fsSL --retry 3 --connect-timeout 15 -o "$tmp" "$url" && python3 -m zipfile -t "$tmp" >/dev/null 2>&1; then
        mv -f "$tmp" "$dest"
        chmod 0644 "$dest"
        return 0
    fi
    rm -f "$tmp"
    return 1
}

configure_firefox() {
    local l10n_pkg="firefox-esr-l10n-${LOCALE_FF}"
    if ! apt_pkg_available "$l10n_pkg"; then
        l10n_pkg="firefox-esr-l10n-es-es"
    fi
    apt_install firefox-esr "$l10n_pkg"

    local ext_dir="/usr/local/share/firefox-extensions"
    local ublock_xpi="${ext_dir}/ublock-origin.xpi"
    local atd_xpi="${ext_dir}/auto-tab-discard.xpi"
    local ublock_url="https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi"
    local atd_url="https://addons.mozilla.org/firefox/downloads/latest/auto-tab-discard/latest.xpi"

    local ublock_policy_url="file://${ublock_xpi}"
    local atd_policy_url="file://${atd_xpi}"

    if download_firefox_extension "$ublock_url" "$ublock_xpi"; then
        log_ok "Extensión uBlock Origin descargada offline: $ublock_xpi"
    else
        log_warn "No se pudo pre-descargar uBlock Origin; usando URL de AMO en policies.json"
        ublock_policy_url="$ublock_url"
    fi

    if download_firefox_extension "$atd_url" "$atd_xpi"; then
        log_ok "Extensión Auto Tab Discard descargada offline: $atd_xpi"
    else
        log_warn "No se pudo pre-descargar Auto Tab Discard; usando URL de AMO en policies.json"
        atd_policy_url="$atd_url"
    fi

    mkdir -p /etc/firefox/policies
    python3 - "${REPO_ROOT}/config/firefox-policies.json" /etc/firefox/policies/policies.json \
        "$ublock_policy_url" "$atd_policy_url" <<'PYEOF'
import json
import sys
from pathlib import Path

src, dst, ublock_url, atd_url = sys.argv[1:5]
data = json.loads(Path(src).read_text(encoding="utf-8"))
ext = data["policies"]["ExtensionSettings"]
ext["uBlock0@raymondhill.net"]["install_url"] = ublock_url
ext["{c2c003ee-bd69-42a2-b0e9-6f34222cb046}"]["install_url"] = atd_url
Path(dst).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PYEOF
    chmod 0644 /etc/firefox/policies/policies.json
    python3 -m json.tool /etc/firefox/policies/policies.json >/dev/null

    install_file "${REPO_ROOT}/config/firefox-lowram.js" /usr/lib/firefox-esr/defaults/pref/99-linux-liviano.js 0644
    log_ok "Firefox ESR configurado en /etc/firefox/policies/policies.json y /usr/lib/firefox-esr/defaults/pref/99-linux-liviano.js"
}

install_freeoffice() {
    if dpkg-query -W -f='${Status}' softmaker-freeoffice-2024 2>/dev/null | grep -q "install ok installed"; then
        log_ok "SoftMaker FreeOffice 2024 ya está instalado."
        return 0
    fi

    local tmp_script
    tmp_script="$(mktemp /tmp/install-freeoffice.XXXXXX.sh)"
    if curl -fsSL --retry 3 --connect-timeout 20 -o "$tmp_script" "https://softmaker.net/down/install-softmaker-freeoffice-2024.sh"; then
        chmod 0755 "$tmp_script"
        log_info "Ejecutando instalador oficial de SoftMaker FreeOffice 2024..."
        DEBIAN_FRONTEND=noninteractive bash "$tmp_script" < /dev/null || \
            log_warn "El script oficial de FreeOffice devolvió error; verificá manualmente si el repo cambió."
    else
        log_warn "No se pudo descargar el instalador de SoftMaker FreeOffice 2024."
    fi
    rm -f "$tmp_script"
}

find_desktop_basename() {
    local pattern="$1"
    local match=""
    match="$(find /usr/share/applications -maxdepth 2 -type f -iname "$pattern" 2>/dev/null | head -n 1 || true)"
    if [[ -n "$match" ]]; then
        basename "$match"
    fi
}

configure_desktop_integrations() {
    local home_dir="$1"

    local pdf_desk img_desk vid_desk txt_desk epub_desk arch_desk gnum_desk
    tm_desk="$(find_desktop_basename '*textmaker*.desktop')"
    pm_desk="$(find_desktop_basename '*planmaker*.desktop')"
    pr_desk="$(find_desktop_basename '*presentations*.desktop')"
    pdf_desk="$(find_desktop_basename '*qpdfview*.desktop')"
    img_desk="$(find_desktop_basename '*viewnior*.desktop')"
    vid_desk="$(find_desktop_basename '*celluloid*.desktop')"
    txt_desk="$(find_desktop_basename '*mousepad*.desktop')"
    arch_desk="$(find_desktop_basename '*xarchiver*.desktop')"
    gnum_desk="$(find_desktop_basename '*gnumeric*.desktop')"
    epub_desk="$(find_desktop_basename '*fbreader*.desktop')"
    if [[ -z "$epub_desk" ]]; then
        epub_desk="$(find_desktop_basename '*mupdf*.desktop')"
    fi

    # Refrescar lanzadores en barra inferior XFCE (usuario actual y /etc/skel)
    local panel_dir
    for panel_dir in "${home_dir}/.config/xfce4/panel" "/etc/skel/.config/xfce4/panel"; do
        mkdir -p "${panel_dir}/launcher-2" "${panel_dir}/launcher-3" "${panel_dir}/launcher-4"
        [[ -f /usr/share/applications/thunar.desktop ]] && cp -f /usr/share/applications/thunar.desktop "${panel_dir}/launcher-2/thunar.desktop"
        [[ -f /usr/share/applications/firefox-esr.desktop ]] && cp -f /usr/share/applications/firefox-esr.desktop "${panel_dir}/launcher-3/firefox-esr.desktop"

        local l4_desk="$tm_desk"
        if [[ -z "$l4_desk" ]]; then
            if [[ -n "$txt_desk" && -f "/usr/share/applications/${txt_desk}" ]]; then
                l4_desk="$txt_desk"
            elif [[ -f /usr/share/applications/geany.desktop ]]; then
                l4_desk="geany.desktop"
            fi
        fi
        if [[ -n "$l4_desk" && -f "/usr/share/applications/${l4_desk}" ]]; then
            cp -f "/usr/share/applications/${l4_desk}" "${panel_dir}/launcher-4/${l4_desk}"
            local panel_xml
            panel_xml="$(dirname "$panel_dir")/xfconf/xfce-perchannel-xml/xfce4-panel.xml"
            if [[ -f "$panel_xml" && "$l4_desk" != "freeoffice-textmaker.desktop" ]]; then
                sed -i "s/freeoffice-textmaker\\.desktop/${l4_desk}/g" "$panel_xml"
            fi
        fi
    done

    # Asociaciones MIME predeterminadas
    mkdir -p "${home_dir}/.config"
    local mime_file="${home_dir}/.config/mimeapps.list"
    python3 - "$mime_file" "${tm_desk:-}" "${pm_desk:-}" "${pr_desk:-}" \
        "${pdf_desk:-}" "${img_desk:-}" "${vid_desk:-}" "${txt_desk:-}" "${epub_desk:-}" \
        "${arch_desk:-}" "${gnum_desk:-}" <<'PYEOF'
import configparser
import sys
from pathlib import Path

mime_path = Path(sys.argv[1])
tm, pm, pr, pdf, img, vid, txt, epub, arch, gnum = sys.argv[2:12]

cfg = configparser.ConfigParser(interpolation=None)
cfg.optionxform = str
if mime_path.exists():
    cfg.read(mime_path, encoding="utf-8")

if "Default Applications" not in cfg:
    cfg["Default Applications"] = {}
d = cfg["Default Applications"]

for m in ("x-scheme-handler/http", "x-scheme-handler/https", "text/html", "application/xhtml+xml"):
    d[m] = "firefox-esr.desktop"
d["inode/directory"] = "thunar.desktop"

if tm:
    for m in (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
        "application/rtf",
    ):
        d[m] = tm
if pm:
    for m in (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "text/csv",
    ):
        d[m] = pm
elif gnum:
    d["text/csv"] = gnum
if pr:
    for m in (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.ms-powerpoint",
    ):
        d[m] = pr
if pdf:
    d["application/pdf"] = pdf
    d["image/vnd.djvu"] = pdf
if epub:
    d["application/epub+zip"] = epub
if img:
    for m in ("image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp"):
        d[m] = img
if vid:
    for m in (
        "video/mp4", "video/x-matroska", "video/webm", "video/avi",
        "audio/mpeg", "audio/ogg", "audio/flac", "audio/wav", "audio/mp4",
    ):
        d[m] = vid
if arch:
    for m in (
        "application/zip", "application/x-7z-compressed", "application/x-rar",
        "application/vnd.rar", "application/x-tar", "application/gzip",
    ):
        d[m] = arch
if txt:
    for m in ("text/plain", "text/markdown"):
        d[m] = txt

with mime_path.open("w", encoding="utf-8") as fh:
    cfg.write(fh, space_around_delimiters=False)
PYEOF

    # Configurar FSearch para indexar /home/<usuario> automáticamente
    mkdir -p "${home_dir}/.config/fsearch"
    cat > "${home_dir}/.config/fsearch/fsearch.conf" <<EOF
[General]
update_database_on_launch=true
exclude_hidden_files_and_folders=true

[Database]
locations=${home_dir};
EOF

    chown -R "${TARGET_USER}:${TARGET_USER}" "${home_dir}/.config"
}

main() {
    require_root
    require_debian_amd64
    require_valid_user "$TARGET_USER"

    local home_dir
    home_dir="$(user_home "$TARGET_USER")"

    log_step "Fase 3: Navegador, Ofimática, Archivos, Multimedia, Editores y Búsqueda"

    configure_firefox
    install_freeoffice

    local extra_pkgs=()
    for opt_pkg in 7zip-rar qpdfview-djvu-plugin tesseract-ocr-eng tesseract-ocr-heb hunspell-he \
        ripgrep-all rmlint dosfstools eject udftools libdvdnav4; do
        if apt_pkg_available "$opt_pkg"; then
            extra_pkgs+=("$opt_pkg")
        fi
    done
    if apt_pkg_available libdvdread8t64; then
        extra_pkgs+=(libdvdread8t64)
    elif apt_pkg_available libdvdread8; then
        extra_pkgs+=(libdvdread8)
    fi
    if apt_pkg_available libcdio-cdda2t64; then
        extra_pkgs+=(libcdio-cdda2t64)
    elif apt_pkg_available libcdio-cdda2; then
        extra_pkgs+=(libcdio-cdda2)
    fi
    if apt_pkg_available libcdio-paranoia2t64; then
        extra_pkgs+=(libcdio-paranoia2t64)
    elif apt_pkg_available libcdio-paranoia2; then
        extra_pkgs+=(libcdio-paranoia2)
    fi
    if apt_pkg_available mtpaint; then
        extra_pkgs+=(mtpaint)
    elif apt_pkg_available drawing; then
        extra_pkgs+=(drawing)
    fi
    if apt_pkg_available fbreader; then
        extra_pkgs+=(fbreader)
    elif apt_pkg_available mupdf; then
        extra_pkgs+=(mupdf)
    fi

    apt_install \
        fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea \
        hunspell-es hunspell-en-us \
        thunar thunar-archive-plugin thunar-volman xarchiver \
        unzip zip 7zip unrar-free tumbler \
        ntfs-3g exfatprogs gvfs gvfs-backends gvfs-fuse udisks2 \
        mpv celluloid viewnior qpdfview \
        poppler-utils ghostscript qrencode ffmpeg python3-pil \
        tesseract-ocr tesseract-ocr-spa ncdu \
        mousepad geany plocate fsearch catfish \
        ripgrep fd-find pdfgrep fzf fdupes \
        dos2unix convmv recode rename pandoc \
        libimage-exiftool-perl qpdf optipng jpegoptim trash-cli micro \
        "${extra_pkgs[@]}"

    local no_rec_pkgs=()
    for opt_pkg in pdfarranger baobab keepassxc meld gnumeric sqlitebrowser ghex xournalpp \
        qalculate-gtk zim ocrmypdf mat2 imagemagick visidata xfburn; do
        if apt_pkg_available "$opt_pkg"; then
            no_rec_pkgs+=("$opt_pkg")
        fi
    done
    if [[ "${#no_rec_pkgs[@]}" -gt 0 ]]; then
        apt_install_no_recommends "${no_rec_pkgs[@]}"
    fi

    # Opciones de montaje NTFS compatibles con Windows para pendrives USB (udisks2)
    install_file "${REPO_ROOT}/config/udisks2-mount-options.conf" /etc/udisks2/mount_options.conf 0644

    # Alias cómodo 'fd' -> 'fdfind' cuando no existe otro binario llamado fd
    if command -v fdfind >/dev/null 2>&1 && [[ ! -e /usr/local/bin/fd ]]; then
        ln -sf "$(command -v fdfind)" /usr/local/bin/fd
    fi

    # Optimización de CPU/I/O en Tumbler y mpv
    backup_file /etc/xdg/tumbler/tumbler.rc
    install_file "${REPO_ROOT}/config/tumbler.rc" /etc/xdg/tumbler/tumbler.rc 0644
    backup_file /etc/mpv/mpv.conf
    install_file "${REPO_ROOT}/config/mpv.conf" /etc/mpv/mpv.conf 0644

    # Configurar Qalculate 100% offline (sin buscar tasas ni actualizaciones al abrir)
    for q_base in "${home_dir}/.config/qalculate" "/etc/skel/.config/qalculate"; do
        mkdir -p "$q_base"
        install_file "${REPO_ROOT}/config/qalculate-offline.cfg" "${q_base}/qalculate-gtk.cfg" 0644
    done

    # Utilidades bajo demanda (0% CPU en reposo)
    install_file "${REPO_ROOT}/tools/ocr_captura.sh" /usr/local/bin/ocr-captura 0755
    install_file "${REPO_ROOT}/tools/ocr-captura.desktop" /usr/share/applications/ocr-captura.desktop 0644
    install_file "${REPO_ROOT}/tools/accion_archivo.sh" /usr/local/bin/accion-archivo 0755
    install_file "${REPO_ROOT}/tools/probar_camara.sh" /usr/local/bin/probar-camara 0755
    install_file "${REPO_ROOT}/tools/probar-camara.desktop" /usr/share/applications/probar-camara.desktop 0644
    install_file "${REPO_ROOT}/tools/buscador_contenido.py" /usr/local/bin/buscador-contenido 0755
    install_file "${REPO_ROOT}/tools/buscador-contenido.desktop" /usr/share/applications/buscador-contenido.desktop 0644
    install_file "${REPO_ROOT}/tools/herramientas_archivos.py" /usr/local/bin/herramientas-archivos 0755
    install_file "${REPO_ROOT}/tools/herramientas-archivos.desktop" /usr/share/applications/herramientas-archivos.desktop 0644

    rm -f "${home_dir}/.config/autostart/"*keepassxc*.desktop "${home_dir}/.config/autostart/"*zim*.desktop 2>/dev/null || true

    configure_desktop_integrations "$home_dir"

    # Evitar escaneo diario de disco en HDDs viejos de 5400 rpm (FSearch y Buscador Avanzado cubren la búsqueda)
    if command -v systemctl >/dev/null 2>&1; then
        systemctl disable --now plocate-updatedb.timer >/dev/null 2>&1 || true
        systemctl disable plocate-updatedb.timer >/dev/null 2>&1 || true
    fi

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
    fi

    log_ok "Fase 3 completada."
}

main "$@"
