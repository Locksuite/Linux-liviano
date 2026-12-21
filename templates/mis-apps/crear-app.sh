#!/usr/bin/env bash
# Genera una app liviana en ~/mis-apps/<nombre>/ y la registra en el menú Inicio sin requerir root.

set -euo pipefail

usage() {
    cat <<'EOF'
Uso: crear-app.sh <nombre-app> [--tipo tk|web] [--titulo "Nombre Visible"]
Ejemplo:
  ./crear-app.sh calculadora-gastos --tipo tk --titulo "Gastos Mensuales"
EOF
}

if [[ "$#" -lt 1 ]]; then
    usage
    exit 1
fi

APP_NAME="$1"
shift

if [[ ! "$APP_NAME" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]]; then
    echo "Error: nombre inválido '$APP_NAME'. Usá solo letras, números, '-' y '_'." >&2
    exit 1
fi

APP_TYPE="tk"
APP_TITLE="$APP_NAME"

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --tipo)
            APP_TYPE="${2:-}"
            shift 2
            ;;
        --titulo)
            APP_TITLE="${2:-}"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Opción desconocida: $1" >&2
            usage
            exit 1
            ;;
    esac
done

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${BASE_DIR}/${APP_NAME}"
DESKTOP_DIR="${HOME}/.local/share/applications"

if [[ -e "$APP_DIR" ]]; then
    echo "Error: ya existe '${APP_DIR}'." >&2
    exit 1
fi

mkdir -p "$APP_DIR" "$DESKTOP_DIR"

case "$APP_TYPE" in
    tk)
        cat > "${APP_DIR}/app.py" <<PYEOF
#!/usr/bin/env python3
import tkinter as tk
from tkinter import ttk

def main() -> None:
    root = tk.Tk()
    root.title("${APP_TITLE}")
    root.geometry("480x320")

    frame = ttk.Frame(root, padding=16)
    frame.pack(fill=tk.BOTH, expand=True)

    ttk.Label(frame, text="${APP_TITLE}", font=("Sans", 13, "bold")).pack(anchor=tk.W)
    ttk.Label(
        frame,
        text="App Tkinter liviana lista para editar en:\n${APP_DIR}/app.py",
    ).pack(anchor=tk.W, pady=(8, 16))
    ttk.Button(frame, text="Cerrar", command=root.destroy).pack(anchor=tk.E)
    root.mainloop()

if __name__ == "__main__":
    main()
PYEOF
        chmod +x "${APP_DIR}/app.py"
        EXEC_CMD="/usr/bin/python3 ${APP_DIR}/app.py"
        ;;
    web)
        cat > "${APP_DIR}/server.py" <<PYEOF
#!/usr/bin/env python3
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading

WEB_DIR = Path(__file__).resolve().parent / "static"

def main() -> None:
    handler = partial(SimpleHTTPRequestHandler, directory=str(WEB_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    threading.Timer(0.4, lambda: subprocess.Popen(["firefox-esr", url])).start()
    print(f"Sirviendo ${APP_TITLE} en {url} (Ctrl+C para cerrar)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
PYEOF
        mkdir -p "${APP_DIR}/static"
        cat > "${APP_DIR}/static/index.html" <<HTMLEOF
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>${APP_TITLE}</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 16px; }
  </style>
</head>
<body>
  <h1>${APP_TITLE}</h1>
  <p>Aplicación web local servida desde <code>127.0.0.1</code> sin dependencias externas.</p>
</body>
</html>
HTMLEOF
        chmod +x "${APP_DIR}/server.py"
        EXEC_CMD="/usr/bin/python3 ${APP_DIR}/server.py"
        ;;
    *)
        echo "Error: --tipo debe ser 'tk' o 'web' (recibido: '$APP_TYPE')." >&2
        rmdir "$APP_DIR" 2>/dev/null || true
        exit 1
        ;;
esac

TERMINAL_MODE="false"
if [[ "$APP_TYPE" == "web" ]]; then
    TERMINAL_MODE="true"
fi

cat > "${DESKTOP_DIR}/${APP_NAME}.desktop" <<DESKTOPEOF
[Desktop Entry]
Version=1.0
Type=Application
Name=${APP_TITLE}
Comment=Aplicación personal creada en ~/mis-apps/${APP_NAME}
Exec=${EXEC_CMD}
Icon=applications-development
Terminal=${TERMINAL_MODE}
Categories=Utility;
DESKTOPEOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "App creada en: ${APP_DIR}"
echo "Acceso directo en menú Inicio: ${DESKTOP_DIR}/${APP_NAME}.desktop"
