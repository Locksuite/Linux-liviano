#!/usr/bin/env bash
# Shared utilities for Linux-liviano (Debian 13 Trixie amd64) installer scripts.
# Sourced by install.sh and scripts/01..07*.sh.

set -euo pipefail
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

if [[ -z "${REPO_ROOT:-}" ]]; then
    REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi

BACKUP_ROOT="${BACKUP_ROOT:-/var/backups/linux-liviano}"
LOG_FILE="${LOG_FILE:-}"
FORCE_DISTRO="${FORCE_DISTRO:-0}"
_APT_UPDATED="${_APT_UPDATED:-0}"

if [[ -t 1 ]]; then
    _C_RESET=$'\033[0m'
    _C_INFO=$'\033[1;34m'
    _C_OK=$'\033[1;32m'
    _C_WARN=$'\033[1;33m'
    _C_ERR=$'\033[1;31m'
    _C_STEP=$'\033[1;36m'
else
    _C_RESET=''
    _C_INFO=''
    _C_OK=''
    _C_WARN=''
    _C_ERR=''
    _C_STEP=''
fi

_write_log_line() {
    local line="$1"
    if [[ -n "${LOG_FILE:-}" ]]; then
        local log_dir
        log_dir="$(dirname "$LOG_FILE")"
        if [[ -d "$log_dir" || -w "$(dirname "$log_dir")" ]] 2>/dev/null; then
            mkdir -p "$log_dir" 2>/dev/null || true
            printf '%s\n' "$line" >> "$LOG_FILE" 2>/dev/null || true
        fi
    fi
}

log_info() {
    local msg="$*"
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    printf '%s[INFO]%s %s\n' "$_C_INFO" "$_C_RESET" "$msg"
    _write_log_line "[$ts] [INFO] $msg"
}

log_ok() {
    local msg="$*"
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    printf '%s[ OK ]%s %s\n' "$_C_OK" "$_C_RESET" "$msg"
    _write_log_line "[$ts] [OK]   $msg"
}

log_warn() {
    local msg="$*"
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    printf '%s[WARN]%s %s\n' "$_C_WARN" "$_C_RESET" "$msg" >&2
    _write_log_line "[$ts] [WARN] $msg"
}

log_err() {
    local msg="$*"
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    printf '%s[ERR ]%s %s\n' "$_C_ERR" "$_C_RESET" "$msg" >&2
    _write_log_line "[$ts] [ERR]  $msg"
}

log_step() {
    local msg="$*"
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    printf '\n%s==> %s%s\n' "$_C_STEP" "$msg" "$_C_RESET"
    _write_log_line "[$ts] [STEP] $msg"
}

die() {
    log_err "$*"
    exit 1
}

require_root() {
    if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
        die "Este script debe ejecutarse como root (ej: su - y luego bash ...)."
    fi
}

require_debian_amd64() {
    local arch=""
    if command -v dpkg >/dev/null 2>&1; then
        arch="$(dpkg --print-architecture)"
    else
        arch="$(uname -m)"
    fi

    if [[ "$arch" != "amd64" && "$arch" != "x86_64" ]]; then
        if [[ "$FORCE_DISTRO" == "1" ]]; then
            log_warn "Arquitectura detectada '$arch' (esperada: amd64). Continuando por --force."
        else
            die "Arquitectura no soportada: '$arch'. Se requiere Debian amd64 (64 bits). Usa --force para omitir."
        fi
    fi

    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        source /etc/os-release
        local id_val="${ID:-}"
        local codename="${VERSION_CODENAME:-}"
        if [[ "$id_val" != "debian" || "$codename" != "trixie" ]]; then
            if [[ "$FORCE_DISTRO" == "1" ]]; then
                log_warn "Sistema detectado '${id_val:-desconocido} ${codename:-desconocido}' (esperado: debian trixie). Continuando por --force."
            else
                die "Sistema operativo detectado: '${id_val:-desconocido} ${codename:-desconocido}'. Se requiere Debian 13 (trixie). Usa --force para omitir."
            fi
        fi
    else
        if [[ "$FORCE_DISTRO" == "1" ]]; then
            log_warn "No se encontró /etc/os-release. Continuando por --force."
        else
            die "No se encontró /etc/os-release para verificar Debian 13."
        fi
    fi
}

require_valid_user() {
    local user="${1:-}"
    if [[ -z "$user" ]]; then
        die "Debe especificarse un usuario estándar objetivo (no root)."
    fi
    if [[ "$user" == "root" ]]; then
        die "El usuario objetivo no puede ser 'root'."
    fi
    if ! id "$user" >/dev/null 2>&1; then
        die "El usuario '$user' no existe en el sistema."
    fi
    local uid
    uid="$(id -u "$user")"
    if [[ "$uid" -lt 1000 ]]; then
        die "El usuario '$user' tiene UID=$uid (< 1000). Debe ser un usuario estándar humano."
    fi
    local home_dir
    home_dir="$(getent passwd "$user" | cut -d: -f6)"
    if [[ -z "$home_dir" || ! -d "$home_dir" ]]; then
        die "El directorio HOME de '$user' ('$home_dir') no existe."
    fi
}

user_home() {
    local user="$1"
    getent passwd "$user" | cut -d: -f6
}

backup_file() {
    local src="$1"
    if [[ ! -e "$src" ]]; then
        return 0
    fi
    local rel="${src#/}"
    local dst="${BACKUP_ROOT}/${rel}.orig"
    if [[ ! -e "$dst" ]]; then
        mkdir -p "$(dirname "$dst")"
        cp -a "$src" "$dst"
        log_info "Respaldo original guardado: $dst"
    fi
}

install_file() {
    local src="$1"
    local dst="$2"
    local mode="$3"
    local owner="${4:-root:root}"

    [[ -f "$src" ]] || die "Archivo fuente no encontrado: $src"
    local dir
    dir="$(dirname "$dst")"
    mkdir -p "$dir"
    local tmp
    tmp="$(mktemp "${dir}/.tmp.XXXXXX")"
    cp "$src" "$tmp"
    chmod "$mode" "$tmp"
    chown "$owner" "$tmp"
    mv -f "$tmp" "$dst"
}

apt_update_once() {
    if [[ "${_APT_UPDATED}" != "1" ]]; then
        log_info "Actualizando índices de paquetes APT..."
        DEBIAN_FRONTEND=noninteractive apt-get update -qq
        export _APT_UPDATED=1
    fi
}

apt_pkg_available() {
    local pkg="$1"
    local cand
    cand="$(LC_ALL=C apt-cache policy "$pkg" 2>/dev/null | awk '/Candidate:/ {print $2; exit}')"
    [[ -n "$cand" && "$cand" != "(none)" ]]
}

apt_install_no_recommends() {
    apt_update_once
    if [[ "$#" -eq 0 ]]; then
        return 0
    fi
    log_info "Instalando (sin recomendados): $*"
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
}

apt_install() {
    apt_update_once
    if [[ "$#" -eq 0 ]]; then
        return 0
    fi
    log_info "Instalando paquetes: $*"
    DEBIAN_FRONTEND=noninteractive apt-get install -y "$@"
}

enable_service_now() {
    local svc="$1"
    if command -v systemctl >/dev/null 2>&1; then
        if systemctl is-system-running >/dev/null 2>&1 || [[ -d /run/systemd/system ]]; then
            systemctl enable --now "$svc" || systemctl enable "$svc"
        else
            systemctl enable "$svc"
        fi
    fi
}

restart_service_if_running() {
    local svc="$1"
    if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
        systemctl restart "$svc"
    fi
}
