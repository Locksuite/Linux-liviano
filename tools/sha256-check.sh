#!/usr/bin/env bash
# Calcula y verifica la huella SHA-256 (interfaz gráfica moderna o CLI si no hay X11).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_TOOL="/usr/local/lib/linux-liviano/sha256_check.py"
if [[ ! -f "$PY_TOOL" && -f "${SCRIPT_DIR}/sha256_check.py" ]]; then
    PY_TOOL="${SCRIPT_DIR}/sha256_check.py"
fi

if [[ -n "${DISPLAY:-}" ]] && python3 -c "import tkinter" >/dev/null 2>&1 && [[ -f "$PY_TOOL" ]]; then
    exec python3 "$PY_TOOL" "$@"
fi

if [[ "$#" -eq 0 ]]; then
    echo "Uso: sha256-check <archivo1> [archivo2 ...]" >&2
    exit 1
fi

exec sha256sum "$@"
