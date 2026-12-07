# ARCHIVO MAESTRO — Proyecto `Linux-liviano` (Debian 13 `amd64`)

> **INSTRUCCIÓN PARA EL AGENTE IA AL INICIAR Y TERMINAR CADA SESIÓN (WEB Y PC):**
> 1. **AL INICIAR:** ejecutá `git pull` (verificando antes `git status`) para traer los últimos cambios de GitHub, y luego leé este archivo completo antes de proponer o modificar cualquier cosa.
> 2. Respetá estrictamente la sección **6. Reglas Obligatorias (Guardrails)**.
> 3. **AL FINALIZAR CADA SESIÓN (OBLIGATORIO):**
>    - Ejecutá `python3 -m unittest discover -s tests -v` (si hubo cambios de código).
>    - Actualizá este archivo (`ARCHIVO_MAESTRO.md`): Bitácora de Sesiones, Checklist y Próximos Pasos.
>    - Hacé `git add .`, `git commit` con resumen claro y **`git push`** a `origin main` para que Web y PC queden siempre sincronizados en GitHub.

---

## 1. Idea y Objetivo del Proyecto

Construir un **sistema operativo ligero, reproducible y a medida** para una **notebook vieja de 64 bits (`amd64`) con procesador débil y ~2 GB de RAM**, usando **Debian 13 "Trixie" (instalación mínima Netinst)** como base y un conjunto de **scripts modulares** (sin compilar un sistema desde cero ni mantener una `.iso` personalizada).

### Pilares del Sistema
1. **Fluidez real en ~2 GB de RAM y CPU modesto:**
   - Consumo objetivo en reposo **< 430 MB de RAM** (recién encendida).
   - Compresión de memoria en RAM con `systemd-zram-generator` (`zstd`, 100% de la RAM física → ~3–3,5 GB útiles), prevención de congelamientos con `earlyoom` y control térmico/energético silencioso con `TLP`.
2. **Restricción de internet por lista blanca a nivel sistema (imposible de evadir desde la sesión diaria):**
   - Acceso exclusivo a dominios autorizados explícitamente en `/etc/whitelist/domains.txt` vía proxy local `squid` (`127.0.0.1:3128`).
   - Bloqueo total de evasión con `nftables` (bloqueo de salida directa por IP, DNS externo, DoH, DoT, QUIC UDP/443), manteniendo libre la **red local (LAN)** (impresoras, SSH/SFTP, Quick Share, LocalSend).
   - Protección del arranque con contraseña PBKDF2 en `GRUB` (`superusers="admin"`, `GRUB_DISABLE_RECOVERY="true"`), pero con `--unrestricted` en la entrada normal para que **arranque directo al escritorio sin pedir clave**, bloqueando solo `e` (editar kernel) y `c` (consola GRUB).
   - **Experiencia de un solo usuario:** inicio de sesión automático en cuenta estándar cotidiana (**sin `sudo`**). Solo el Gestor de Lista Blanca, Timeshift y tareas administrativas piden la **contraseña secreta aparte (`root`)** vía `pkexec` (`lxpolkit`).
3. **Navegación web fluida y controlada:**
   - **Firefox ESR** con políticas bloqueadas por sistema en `/etc/firefox/policies/policies.json`, proxy forzado, DoH desactivado, y extensiones **uBlock Origin** y **Auto Tab Discard** pre-descargadas offline.
4. **Productividad, ofimática y archivos tipo Windows:**
   - **SoftMaker FreeOffice 2024 (`amd64`)** (compatible con Word, Excel, PowerPoint y liviano).
   - **Thunar** con soporte `.zip`/`.rar`/`.7z`, discos Windows (`NTFS`/`exFAT`), celulares Android por USB (`MTP`), visor de fotos (`viewnior`), PDF (`qpdfview`), video (`celluloid`/`mpv`), editores (`mousepad`, `geany`, `mtpaint`/`drawing`) y buscador instantáneo (`fsearch`, `catfish`, `plocate`).
5. **Estética y comodidad tipo Windows + hardware completo de notebook:**
   - XFCE mínimo sin compositor de sombras, barra inferior única (38 px), Whisker Menu (Inicio), atajos espejo (`Win`, `Win+E`, `Win+V`, `Win+L`, `Win+D`, `Win+Flechas`, `Alt+Espacio`, `Win+F`, `Impr Pant`, `Ctrl+Alt+Supr`).
   - Brillo, batería, luz nocturna **100% offline** (`redshift` manual), Wi-Fi, PipeWire audio, impresoras universales (`CUPS` + `avahi-daemon`), Bluetooth, **Quick Share** (`open-quickshare`), **LocalSend**, **SSH/SFTP solo LAN** y parches de seguridad silenciosos (`unattended-upgrades`).
6. **Entorno listo para crear apps propias con IA + respaldos manuales:**
   - Carpeta `~/mis-apps/` con guía para agentes IA, generador `crear-app.sh` (Tkinter / web local `127.0.0.1`) y app de ejemplo, sin requerir `root` y prohibiendo Electron/Snap/Flatpak.
   - **Timeshift** en modo RSYNC **estrictamente manual** (0 MB RAM en reposo, sin snapshots automáticos).

---

## 2. Presupuesto de RAM Objetivo (64 bits)

| Capa | Software Principal | RAM aprox. reposo |
|---|---|---|
| Base, memoria y energía | Debian 13 Netinst + `zram-generator` (`zstd`) + `earlyoom` + `tlp` + `unattended-upgrades` | ~120 MB |
| Escritorio estilo Windows | `xfce4` mínimo + `lightdm` (auto-login) + `light-locker` + `whiskermenu` + `clipman` + `systemload` + `redshift` + `lxpolkit` | ~195–230 MB |
| Hardware y conectividad | `xfce4-power-manager`, `NetworkManager`, `pipewire`, `cups`, `avahi`, `bluez`/`blueman`, `sshd` (LAN) | ~40–50 MB |
| Seguridad y lista blanca | `squid` + `nftables` + `GRUB` PBKDF2 + Panel Python (`pkexec`) | ~25–35 MB |
| Apps bajo demanda | Firefox ESR, FreeOffice 2024, Thunar, FSearch, Quick Share, LocalSend, Timeshift, Estado del Sistema | 0 MB en reposo |
| **Total estimado en reposo** | | **~380–435 MB** |

---

## 3. Plan Inicial (Fases 0 a 8)

- **Fase 0 — Entorno de pruebas seguro (VM):** VM `x86_64`, **2048 MB RAM exactos**, 2 CPU, 30 GB disco. Instalar Debian 13 Netinst mínimo (sin entorno de escritorio en `tasksel`), guardar Snapshot `00-debian-limpio` y luego Snapshot `05-pre-seguridad` antes de Fase 6.
- **Fase 1 (`scripts/01-base-energia.sh`):** Repositorios `main contrib non-free non-free-firmware`, zRAM `zstd`, `sysctl`, MGLRU, `journald` limitado, `earlyoom`, `tlp`, microcódigo CPU, `unattended-upgrades` solo seguridad y `fstrim.timer`.
- **Fase 2 (`scripts/02-escritorio-windows.sh`):** Xorg, LightDM con auto-login, `light-locker`, XFCE mínimo sin compositor, barra inferior 38 px, Whisker Menu, atajos Windows, `redshift` offline manual, touchpad `libinput`, teclado X11, `galculator`, `sha256-check` y manual rápido.
- **Fase 3 (`scripts/03-apps-productividad.sh`):** Firefox ESR + `policies.json` bloqueado + `.xpi` offline (`uBlock Origin`, `Auto Tab Discard`) + ajustes `firefox-lowram.js`, SoftMaker FreeOffice 2024 (`amd64`), fuentes compatibles con Office, Thunar + archivadores (`7zip`/`7zip-rar`/`unrar-free`) + `ntfs-3g`/`exfatprogs`/`gvfs`, multimedia (`mpv`, `celluloid`, `viewnior`, `qpdfview`), editores (`mousepad`, `geany`, `mtpaint`/`drawing`) y búsqueda (`plocate`, `fsearch`, `catfish`).
- **Fase 4 (`scripts/04-hardware-conectividad.sh`):** Energía/brillo, NetworkManager (sin connectivity check), PipeWire, CUPS + Avahi/mDNS, Bluetooth (`AutoEnable=false`), `open-quickshare` (puerto LAN `51812`), `LocalSend` (puerto `53317`), `openssh-server` solo LAN y grupos de hardware del usuario estándar (sin `sudo`/`adm`/`wheel`).
- **Fase 5 (`scripts/05-dev-ia-respaldos.sh`):** Python 3 (`venv`, `pip`, `tk`, `gi`/GTK3), `git`, carpeta `~/mis-apps/` con `GUIA_IA.md`, `crear-app.sh` y `ejemplo-notas`, `timeshift` estrictamente manual y app `estado-sistema`.
- **Fase 6 (`scripts/06-seguridad-whitelist.sh` — SIEMPRE AL FINAL):** Squid local (`127.0.0.1:3128`, sin caché en disco, página de bloqueo en español, `logrotate`), `nftables` estricto (LAN libre, salida externa solo para UIDs de sistema), regla Polkit solo `root` y protección `GRUB` PBKDF2 + `--unrestricted` + `GRUB_DISABLE_RECOVERY="true"`.
- **Fase 7 (`scripts/07-panel-whitelist.sh`):** Instalación del Gestor Gráfico de Lista Blanca (`whitelist_core.py` + `whitelist_manager.py`) en `/usr/local/lib/whitelist-panel/`, lanzador `/usr/local/bin/whitelist-manager`, política Polkit con `allow_gui=true` + `auth_admin` y acceso directo en menú Inicio.
- **Fase 8 (`tests/verify.sh`):** Verificación automática de RAM, zRAM, servicios, grupos, GRUB, `policies.json`, pruebas de red anti-evasión como el usuario estándar, SSH LAN y herramientas instaladas.

---

## 4. Todo lo que ya se hizo (Estado del Repositorio)

### Archivos creados en `Locksuite/Linux-liviano`
- **Orquestación y base:** `install.sh`, `lib/common.sh`, `.gitignore`, `README.md`, `ARCHIVO_MAESTRO.md`.
- **Configuraciones (`config/`):**
  - `zram-generator.conf`, `sysctl-lowram.conf`, `tmpfiles-mglru.conf`, `journald-lowspace.conf`, `earlyoom.default`, `tlp-notebook.conf`, `unattended-upgrades.conf`, `20auto-upgrades`.
  - `nm-no-connectivity.conf`, `bluetooth-no-autoenable.conf`, `xorg-touchpad.conf`, `redshift.conf`.
  - `firefox-policies.json`, `firefox-lowram.js`.
  - `squid.conf`, `squid-error-blocked.html`, `squid-logrotate.conf`, `nftables.conf`, `sshd-lan-only.conf`, `whitelist-initial.txt`.
  - `polkit-root-only.rules`, `polkit-whitelist-manager.policy`, `timeshift-manual.json`.
  - `xfce-windows-profile/` (`xfconf/*.xml`, `panel/whiskermenu-1.rc`, `thunar/uca.xml`).
- **Scripts de instalación (`scripts/`):** `01-base-energia.sh` a `07-panel-whitelist.sh` (todos con `set -euo pipefail`, idempotentes y con validadores antes de aplicar).
- **Panel de Lista Blanca (`panel-whitelist/`):** `whitelist_core.py`, `whitelist_manager.py`, `whitelist-manager.desktop`.
- **Herramientas 0 MB reposo (`tools/`):** `estado_sistema.py` (GUI + `--cli`), `estado-sistema.desktop`, `sha256-check.sh`.
- **Plantillas IA y documentación (`templates/`, `docs/`):** `templates/mis-apps/GUIA_IA.md`, `crear-app.sh`, `ejemplo-notas/notas.py`, `ejemplo-notas.desktop`, `docs/MANUAL_USUARIO.md`.
- **Pruebas (`tests/`):** `verify.sh` (post-instalación en Debian 13), `test_panel.py` (pruebas unitarias) y `test_repo_integrity.py` (sintaxis `bash -n`, JSON, XML, Python compile e invariantes de seguridad).

### Correcciones técnicas aplicadas para Debian 13 (`trixie`)
1. Extensiones de Firefox pre-descargadas offline en `/usr/local/share/firefox-extensions/*.xpi` y referenciadas por `file://` en `/etc/firefox/policies/policies.json`.
2. Detección exacta de paquetes Trixie (`7zip` + `7zip-rar`, fallback `mtpaint` → `drawing`) y nombres de assets reales en GitHub (`open-quickshare_.*_x86_64.deb`, `LocalSend-.*-linux-x86-64.deb`).
3. Resolución dinámica de UIDs de sistema en `nftables.conf` + soporte multicast de LocalSend (`224.0.0.167:53317`) y puertos de Quick Share (`51812` / `61812`).
4. Consolidación automática de dominios solapados en `whitelist_core.py` (evita error de Squid con `.dominio.com` + `sub.dominio.com`), marcador inerte cuando la lista queda vacía y rollback automático si falla `systemctl reload squid`.
5. Política Polkit con `org.freedesktop.policykit.exec.allow_gui=true` y `auth_admin` (sin cacheo `auth_admin_keep`).
6. Backups de GRUB siempre en `/var/backups/linux-liviano/` (nunca dentro de `/etc/grub.d/`).
7. Desactivación automática de líneas `deb cdrom:` en `/etc/apt/sources.list` y soporte DEB822 (`/etc/apt/sources.list.d/debian.sources`).

### Funciones nuevas agregadas (0 MB de RAM en reposo)
- Multi-Gen LRU (`MGLRU`), tope de `journald` (16 MB RAM / 50 MB disco), microcódigo Intel/AMD automático, NetworkManager sin sondeos externos, Bluetooth apagado al inicio (`AutoEnable=false`), touchpad `libinput`, Firefox `browser.ml.chat.enabled=false` + fuentes compatibles con Office, página de bloqueo Squid en español, perfiles rápidos y probador de dominios en el Gestor de Lista Blanca, app `Estado del Sistema` con botón para copiar `sftp usuario@IP`, `galculator`, `sha256-check`, acciones contextuales en Thunar y generador `crear-app.sh`.

---

## 5. Estado Actual y Próximos Pasos (Checklist Vivo)

- [x] Implementar repositorio completo (Fases 01 a 07 + Fase 8 `verify.sh` + herramientas 0 MB).
- [x] Verificar suite local (`python3 -m unittest discover -s tests -v`: 17/17 tests OK) y `estado_sistema.py --cli`.
- [x] Crear `ARCHIVO_MAESTRO.md` como memoria persistente entre sesiones.
- [x] Hacer commit inicial y push al repositorio GitHub `Locksuite/Linux-liviano`.
- [ ] Vincular/clonar `Locksuite/Linux-liviano` en la carpeta local de la PC (una sola vez).
- [ ] Probar flujo completo (`install.sh` + `tests/verify.sh`) en VM Debian 13 `amd64` con 2048 MB de RAM (Snapshots `00-debian-limpio` y `05-pre-seguridad`).
- [ ] Confirmar en la VM: RAM en reposo < 450 MB, fluidez con 3–4 pestañas Firefox + FreeOffice, atajos Windows, SFTP LAN, Gestor de Lista Blanca (pide clave `root`, agrega dominio y habilita al instante), GRUB (`--unrestricted` en boot normal y clave al presionar `e`/`c`).
- [ ] Corregir cualquier detalle detectado en la prueba real de la VM.
- [ ] Respaldar datos viejos de la notebook real, instalar Debian 13 Netinst + `install.sh`, crear primer snapshot manual en **Timeshift** y poner contraseña de supervisor en BIOS/UEFI.

---

## 6. Reglas Obligatorias (Guardrails)

1. **Prohibido Electron, Snap y Flatpak pesados:** jamás instalar `snapd` ni crear apps propias en Electron. Toda app propia debe usar Python (`Tkinter`/`GTK3`), Go/C o web local servida en `127.0.0.1`.
2. **Scripts idempotentes y estrictos:** todo script Bash inicia con `set -euo pipefail`, puede ejecutarse más de una vez sin duplicar configuraciones y registra progreso claramente.
3. **Validar siempre antes de aplicar cambios críticos:** nunca recargar/aplicar `squid`, `nftables`, `sshd` ni `grub` sin correr antes `squid -k parse`, `nft -c -f`, `sshd -t` o `grub-script-check`.
4. **Nunca cortar servicios vitales ni LAN:** `nftables` preserva siempre `lo`, `established,related`, LAN RFC1918/link-local, DHCP, mDNS, SSH LAN, Quick Share, LocalSend y la salida de los UIDs del sistema (`root`, `proxy`, `_apt`, `systemd-timesync`).
5. **Ruta real de políticas de Firefox ESR en Debian:** siempre `/etc/firefox/policies/policies.json` (nunca `/etc/firefox-esr/`).
6. **Redshift 100% offline:** siempre `location-provider=manual` en `redshift.conf`.
7. **GRUB seguro pero sin trabar el encendido normal:** siempre `--unrestricted` en entradas normales, `GRUB_DISABLE_RECOVERY="true"` y `40_custom` con `0700` + `grub.cfg` con `0600`.
8. **Timeshift estrictamente manual:** todos los `schedule_*` en `"false"` y sin crons automáticos.
9. **Separación real de privilegios:** el usuario cotidiano jamás tiene `sudo`, `adm`, `wheel` ni reglas `NOPASSWD`. Toda acción administrativa pide clave `root` vía `pkexec`.
10. **Repositorios estables únicamente:** Debian 13 (`trixie`) estable + SoftMaker FreeOffice oficial + `.deb` oficiales de `open-quickshare` y `LocalSend`. No mezclar `testing` ni `sid`.
11. **Presupuesto 0 MB para funciones nuevas:** cualquier función nueva debe ser configuración de kernel/sistema sin daemons extra o herramienta bajo demanda (0 MB en reposo).
12. **Pruebas obligatorias tras cambios:** ejecutar `python3 -m unittest discover -s tests -v` antes de cerrar cualquier sesión con cambios de código.
13. **Sincronización automática Web ↔ PC vía GitHub (autorizada por el usuario):** al iniciar cualquier sesión (en Web o en PC), el agente ejecuta `git pull`. Al finalizar cada sesión, el agente actualiza `ARCHIVO_MAESTRO.md`, hace `git commit` y sube todo a GitHub con `git push`.
14. **Actualización obligatoria de este archivo:** al terminar cada sesión, actualizar `ARCHIVO_MAESTRO.md` (Checklist + Bitácora de Sesiones) antes del `git commit` y `git push`.

---

## 7. Protocolo de Sincronización Web ↔ PC Local

El repositorio central es **`https://github.com/Locksuite/Linux-liviano`**.

- **Configuración única en la PC:** clonar/vincular el repositorio en la carpeta local una sola vez.
- **En TODAS las sesiones (tanto en Web como en PC):** el usuario simplemente escribe **`"lee el archivo maestro"`**.
  - El agente ejecuta `git pull` automáticamente al comenzar para traer lo último de GitHub.
  - Al terminar la sesión, el agente actualiza `ARCHIVO_MAESTRO.md`, corre las pruebas y ejecuta `git add .`, `git commit` y `git push` para subir todo a GitHub automáticamente.

---

## 8. Bitácora de Sesiones

### Sesión 1 — 2026-12-06 (Web)
- **Resumen:** Lectura del plan inicial (`plan_completo_sistema_ligero_debian_13.md`), auditoría de paquetes/URLs reales de Debian 13 `trixie`, implementación completa del repositorio modular (fases `01` a `07`, `install.sh`, `lib/common.sh`, configs, perfil XFCE estilo Windows, panel gráfico de lista blanca con núcleo atómico + rollback, herramientas de 0 MB en reposo, plantillas IA, manual de usuario y `tests/verify.sh`).
- **Verificación:** `python3 -m unittest discover -s tests -v` (17/17 OK) y `python3 tools/estado_sistema.py --cli` (OK).
- **Documentación y Git:** Creación de `ARCHIVO_MAESTRO.md` con el plan, lo realizado, reglas y protocolo automático de sincronización (`git pull` al iniciar, actualizar + `commit` + `push` al terminar). Commit inicial y push a `Locksuite/Linux-liviano` (`main`).
- **Pendiente para Sesión 2:** Vincular la carpeta local en PC (una sola vez) y hacer la primera prueba end-to-end en VM Debian 13 con 2 GB de RAM.
