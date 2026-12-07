# Guía para Agentes IA — Creación de Apps en `~/mis-apps/`

Este sistema corre sobre **Debian 13 (`amd64`) con ~2 GB de RAM**. Cualquier programa propio creado aquí debe ser ultra liviano, predecible y **no requerir permisos `root` ni `sudo`**.

## Reglas Obligatorias
1. **PROHIBIDO Electron, Snap, Flatpak o Docker pesado.**
2. **Tecnologías recomendadas (20–60 MB de RAM en uso, 0 MB en reposo):**
   - **Opción A (Escritorio nativo):** Python 3 + `tkinter` (`python3-tk`) o GTK3 (`python3-gi` + `gir1.2-gtk-3.0`).
   - **Opción B (Web local):** Backend mínimo Python (`http.server` / `sqlite3` de stdlib) escuchando **únicamente** en `127.0.0.1` y abierto en `firefox-esr`.
   - **Opción C (CLI / Binario nativo):** Bash, Go o C compilado.
3. **Sin privilegios de administrador:** todo vive dentro de `~/mis-apps/<nombre>/` y los accesos directos se instalan en `~/.local/share/applications/<nombre>.desktop`.
4. **Sin acceso directo a internet no autorizado:** la salida externa está restringida por `nftables` y `squid`. Las apps locales no dependen de CDN externos (todo CSS/JS debe ser local).

## Cómo crear una app nueva en 1 comando
```bash
~/mis-apps/crear-app.sh mi-herramienta --tipo tk
# o para app web local abierta en Firefox:
~/mis-apps/crear-app.sh mi-tablero --tipo web
```

## Cómo transferir proyectos desde otra PC por Wi-Fi local (SFTP)
1. Abrí **Estado del Sistema** en la notebook para ver el comando exacto (`sftp usuario@192.168.x.x`).
2. Copiá tu carpeta al directorio `~/mis-apps/` usando `scp -r` o un cliente SFTP (ej. WinSCP / FileZilla / Thunar).
3. Creá el `.desktop` en `~/.local/share/applications/` apuntando a `/home/<usuario>/mis-apps/<proyecto>/...`.
