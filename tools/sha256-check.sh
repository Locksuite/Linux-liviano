#!/usr/bin/env bash
# Calcula y muestra la huella SHA-256 de uno o más archivos (con diálogo gráfico si hay sesión X11).

set -euo pipefail

if [[ "$#" -eq 0 ]]; then
    echo "Uso: sha256-check <archivo1> [archivo2 ...]" >&2
    exit 1
fi

OUTPUT="$(sha256sum "$@")"

if [[ -n "${DISPLAY:-}" ]] && python3 -c "import tkinter" >/dev/null 2>&1; then
    python3 - "$OUTPUT" <<'PYEOF'
import sys
import tkinter as tk
from tkinter import ttk

text = sys.argv[1]
root = tk.Tk()
root.title("Huella SHA-256")
root.geometry("680x220")

frame = ttk.Frame(root, padding=10)
frame.pack(fill=tk.BOTH, expand=True)

txt = tk.Text(frame, height=6, font=("Monospace", 9), wrap=tk.NONE)
txt.insert("1.0", text)
txt.configure(state=tk.DISABLED)
txt.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

btns = ttk.Frame(frame)
btns.pack(fill=tk.X)

status = tk.StringVar(value="")
ttk.Label(btns, textvariable=status).pack(side=tk.LEFT)

def copy_all():
    root.clipboard_clear()
    root.clipboard_append(text)
    status.set("Copiado al portapapeles.")

ttk.Button(btns, text="Cerrar", command=root.destroy).pack(side=tk.RIGHT)
ttk.Button(btns, text="Copiar SHA-256", command=copy_all).pack(side=tk.RIGHT, padx=(0, 8))
root.mainloop()
PYEOF
else
    printf '%s\n' "$OUTPUT"
fi
