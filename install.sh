#!/usr/bin/env bash
# Orquestador principal de Linux-liviano (Debian 13 Trixie amd64).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export REPO_ROOT
export LOG_FILE="${LOG_FILE:-/var/log/linux-liviano-install.log}"

# shellcheck source=lib/common.sh
source "${REPO_ROOT}/lib/common.sh"

usage() {
    cat <<'EOF'
Uso: bash install.sh [usuario] [opciones]

Opciones:
  --lat VALOR                Latitud para Redshift offline (default: -34.60)
  --lon VALOR                Longitud para Redshift offline (default: -58.38)
  --lang CODIGO              Idioma Firefox ESR (default: es-ar)
  --kbd LAYOUT               Distribución de teclado X11 (default: latam)
  --grub-password-file PATH  Archivo de 1 línea con contraseña secreta para GRUB
  --from N                   Ejecutar desde la fase N (1..7)
  --only N                   Ejecutar únicamente la fase N (1..7)
  --skip-verify              Omitir verificación automática final
  --non-interactive          No pedir confirmaciones interactivas
  --force                    Omitir validación estricta de distro/arquitectura
  -h, --help                 Mostrar esta ayuda
EOF
}

TARGET_USER=""
REDSHIFT_LAT="${REDSHIFT_LAT:--34.60}"
REDSHIFT_LON="${REDSHIFT_LON:--58.38}"
LOCALE_FF="${LOCALE_FF:-es-ar}"
KBD_LAYOUT="${KBD_LAYOUT:-latam}"
GRUB_PASSWORD_FILE="${GRUB_PASSWORD_FILE:-}"
FROM_PHASE=1
ONLY_PHASE=""
SKIP_VERIFY=0
NON_INTERACTIVE=0

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --lat)
            REDSHIFT_LAT="${2:-}"
            shift 2
            ;;
        --lon)
            REDSHIFT_LON="${2:-}"
            shift 2
            ;;
        --lang)
            LOCALE_FF="${2:-}"
            shift 2
            ;;
        --kbd)
            KBD_LAYOUT="${2:-}"
            shift 2
            ;;
        --grub-password-file)
            GRUB_PASSWORD_FILE="${2:-}"
            shift 2
            ;;
        --from)
            FROM_PHASE="${2:-1}"
            shift 2
            ;;
        --only)
            ONLY_PHASE="${2:-}"
            shift 2
            ;;
        --skip-verify)
            SKIP_VERIFY=1
            shift
            ;;
        --non-interactive)
            NON_INTERACTIVE=1
            shift
            ;;
        --force)
            FORCE_DISTRO=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        -*)
            die "Opción desconocida: $1"
            ;;
        *)
            if [[ -z "$TARGET_USER" ]]; then
                TARGET_USER="$1"
                shift
            else
                die "Argumento posicional inesperado: $1"
            fi
            ;;
    esac
done

export FORCE_DISTRO REDSHIFT_LAT REDSHIFT_LON LOCALE_FF KBD_LAYOUT GRUB_PASSWORD_FILE

require_root
require_debian_amd64

if [[ -z "$TARGET_USER" ]]; then
    if [[ "$NON_INTERACTIVE" -eq 0 && -t 0 ]]; then
        read -r -p "Nombre del usuario estándar cotidiano (sin sudo): " TARGET_USER
    else
        die "Debe indicarse el nombre del usuario estándar. Ej: bash install.sh usuario"
    fi
fi

require_valid_user "$TARGET_USER"
export TARGET_USER

if [[ "$NON_INTERACTIVE" -eq 0 && -t 0 ]]; then
    echo "============================================================"
    echo " Linux-liviano — Instalación sobre Debian 13 (amd64)"
    echo "============================================================"
    read -r -p "Latitud Redshift offline [${REDSHIFT_LAT}]: " in_lat
    REDSHIFT_LAT="${in_lat:-$REDSHIFT_LAT}"
    read -r -p "Longitud Redshift offline [${REDSHIFT_LON}]: " in_lon
    REDSHIFT_LON="${in_lon:-$REDSHIFT_LON}"
    read -r -p "Distribución de teclado X11 [${KBD_LAYOUT}]: " in_kbd
    KBD_LAYOUT="${in_kbd:-$KBD_LAYOUT}"
    export REDSHIFT_LAT REDSHIFT_LON KBD_LAYOUT

    needs_grub=0
    if [[ -n "$ONLY_PHASE" && "$ONLY_PHASE" -eq 6 ]] || [[ -z "$ONLY_PHASE" && "$FROM_PHASE" -le 6 ]]; then
        needs_grub=1
    fi

    if [[ "$needs_grub" -eq 1 && -z "${GRUB_PASSWORD_HASH:-}" && -z "${GRUB_PASS:-}" && -z "${GRUB_PASSWORD_FILE:-}" ]]; then
        while true; do
            read -r -s -p "Contraseña secreta de GRUB/admin (para proteger arranque): " gp1
            echo ""
            read -r -s -p "Repetí la contraseña de GRUB/admin: " gp2
            echo ""
            if [[ -z "$gp1" ]]; then
                echo "La contraseña no puede estar vacía."
                continue
            fi
            if [[ "$gp1" != "$gp2" ]]; then
                echo "Las contraseñas no coinciden. Intentá de nuevo."
                continue
            fi
            if command -v grub-mkpasswd-pbkdf2 >/dev/null 2>&1; then
                GRUB_PASSWORD_HASH="$(printf '%s\n%s\n' "$gp1" "$gp1" | grub-mkpasswd-pbkdf2 | awk '/grub\.pbkdf2\./ {print $NF; exit}')"
                export GRUB_PASSWORD_HASH
            else
                export GRUB_PASS="$gp1"
            fi
            unset gp1 gp2
            break
        done
    fi
fi

PHASES=(
    "1:${REPO_ROOT}/scripts/01-base-energia.sh"
    "2:${REPO_ROOT}/scripts/02-escritorio-windows.sh"
    "3:${REPO_ROOT}/scripts/03-apps-productividad.sh"
    "4:${REPO_ROOT}/scripts/04-hardware-conectividad.sh"
    "5:${REPO_ROOT}/scripts/05-dev-ia-respaldos.sh"
    "6:${REPO_ROOT}/scripts/06-seguridad-whitelist.sh"
    "7:${REPO_ROOT}/scripts/07-panel-whitelist.sh"
)

run_phase() {
    local num="$1"
    local script="$2"
    [[ -f "$script" ]] || die "Script de fase faltante: $script"
    log_step "Ejecutando fase ${num}: $(basename "$script")"
    bash "$script" "$TARGET_USER"
    if command -v free >/dev/null 2>&1; then
        local ram_line
        ram_line="$(free -m | awk '/^Mem:/ {printf "%s MB usados / %s MB disp. (total %s MB)", $3, $7, $2}')"
        log_info "RAM tras fase ${num}: ${ram_line}"
    fi
}

if [[ -n "$ONLY_PHASE" ]]; then
    if [[ ! "$ONLY_PHASE" =~ ^[1-7]$ ]]; then
        die "--only requiere un número entre 1 y 7."
    fi
    for entry in "${PHASES[@]}"; do
        num="${entry%%:*}"
        script="${entry#*:}"
        if [[ "$num" == "$ONLY_PHASE" ]]; then
            run_phase "$num" "$script"
        fi
    done
else
    if [[ ! "$FROM_PHASE" =~ ^[1-7]$ ]]; then
        die "--from requiere un número entre 1 y 7."
    fi
    for entry in "${PHASES[@]}"; do
        num="${entry%%:*}"
        script="${entry#*:}"
        if [[ "$num" -ge "$FROM_PHASE" ]]; then
            run_phase "$num" "$script"
        fi
    done

    if [[ "$SKIP_VERIFY" -eq 0 ]]; then
        log_step "Fase 8: Verificación automática del sistema"
        bash "${REPO_ROOT}/tests/verify.sh" "$TARGET_USER"
    fi
fi

echo ""
log_ok "Instalación finalizada."
echo "Próximos pasos recomendados:"
echo "  1. Reiniciá el equipo: systemctl reboot"
echo "  2. Abrí Inicio -> Timeshift (pedirá clave root) y creá tu primer snapshot manual limpio."
echo "  3. Configurá una contraseña de supervisor en el BIOS/UEFI y bloqueá el arranque libre por USB."
echo "  4. Verificá los dominios permitidos en Inicio -> Gestor de Lista Blanca."
