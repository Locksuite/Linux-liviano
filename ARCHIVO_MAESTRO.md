# ARCHIVO MAESTRO — Proyecto `Linux-liviano` (Debian 13 `amd64`)

> **PROTOCOLO OBLIGATORIO PARA EL AGENTE IA EN CADA SESIÓN (WEB Y PC)**
> Cuando el usuario escriba **`"lee el archivo maestro"`** (u otra instrucción de continuidad), hacé esto en orden:
> 1. **SINCRONIZAR AL INICIAR:** verificá `git status` y ejecutá `git pull` para traer la última versión desde GitHub (`Locksuite/Linux-liviano`).
> 2. **LEER CONTEXTO COMPLETO:** leé este `ARCHIVO_MAESTRO.md` de principio a fin. Toda la intención original de `OS Liviano para PC Vieja.pdf` y `plan_completo_sistema_ligero_debian_13.md` ya está destilada acá.
> 3. **UBICAR EL PRÓXIMO PASO:** mirá la sección **6. Checklist Vivo y Próximos Pasos** y la última entrada de la **9. Bitácora de Sesiones**. Si el usuario solo dijo `"lee el archivo maestro"`, resumile brevemente dónde quedamos y proponé ejecutar el siguiente paso concreto.
> 4. **RESPETAR GUARDRAILS:** cumplí sin excepción la sección **7. Reglas Obligatorias (Guardrails)**.
> 5. **CERRAR Y SINCRONIZAR AL FINALIZAR (OBLIGATORIO):**
>    - Si hubo cambios de código, ejecutá `python3 -m unittest discover -s tests -v` y confirmá 100% PASS.
>    - Actualizá este `ARCHIVO_MAESTRO.md` (Checklist + nueva entrada en Bitácora de Sesiones + Próximos Pasos).
>    - Ejecutá `git add .`, `git commit -m "Sesión N: ..."` y **`git push`** a `origin main` para que Web y PC queden siempre sincronizados.

---

## 1. Visión y Origen Exacto del Proyecto (Contexto del Usuario)

Este proyecto nació de la conversación guardada en el repo como [`OS Liviano para PC Vieja.pdf`](./OS%20Liviano%20para%20PC%20Vieja.pdf) y su plan derivado `plan_completo_sistema_ligero_debian_13.md`.

### Qué busca exactamente el usuario
Revivir una **notebook muy vieja y lenta** (procesador débil, ~2 GB de RAM) creando un sistema a medida que:
1. **Sea realmente fluido y sin bugs:** en lugar de compilar un SO desde cero (Linux From Scratch) ni fabricar una `.iso` propia pesada de mantener (arranque dual BIOS/UEFI, `squashfs`, regenerar GB en cada ajuste), se apoya en piezas estándar ultratesteadas de **Debian 13 "Trixie" Netinst (`amd64`)** + un repositorio reproducible de scripts (`bash install.sh <usuario>`). *(Si a futuro hiciera falta instalarlo en muchas PCs sin tocar teclado, se podrá sumar un `preseed.cfg` oficial al pendrive de Debian).*
2. **Tenga restricción de internet por lista blanca imposible de evadir, pero con experiencia de UN SOLO USUARIO:**
   - El usuario quería una sola cuenta para el día a día y que únicamente la lista blanca pidiera contraseña aparte.
   - Como un usuario con `sudo` siempre podría desactivar el firewall, el diseño real usa **una única cuenta visible con auto-login** (hace todo lo cotidiano: Wi-Fi, Bluetooth, impresoras, brillo/volumen, USB/celulares, programar y correr sus propias apps IA en `~/mis-apps/`) y mantiene la cuenta `root` **oculta únicamente como contraseña secreta** solicitada por `pkexec` (`lxpolkit`) al abrir el **Gestor de Lista Blanca**, Timeshift o cambios de sistema.
3. **Resuelva el problema real de CDNs en sitios modernos:** muchos sitios (ej. `wikipedia.org`) cargan fotos/estilos desde dominios secundarios (`upload.wikimedia.org`). Por eso el Gestor gráfico de Lista Blanca incluye la pestaña **Bloqueados recientemente** leyendo `/var/log/squid/access.log` con filtro rápido de ventana (**Últimos 30 seg**, **Últimos 5 min**, **Última hora**, **Todo**) para aprobar CDNs faltantes con 1 clic.
4. **Sea lo más rápido posible para 64 bits y se sienta familiar como Windows:**
   - **Firefox ESR** (en vez de Chrome): reparte mejor la carga en CPUs viejos de pocos núcleos, permite `uBlock Origin` completo + `Auto Tab Discard` y soporta políticas bloqueadas en `/etc/firefox/policies/policies.json`.
   - **SoftMaker FreeOffice 2024 (`amd64`)** (en vez de LibreOffice u OnlyOffice): el más liviano en 2 GB (~150–250 MB en uso, ~280 MB en disco), el que abre más rápido y el más parecido visualmente a Microsoft Word/Excel/PowerPoint.
   - **Escritorio XFCE minimalista estilo Windows:** barra inferior única (38 px), menú Inicio (Whisker Menu con buscador), bandeja con Wi-Fi/volumen/batería/impresora/Bluetooth/reloj, teclas Fn operativas y atajos idénticos a Windows.
5. **Incluya todas las funciones de notebook y las 14 utilidades extra livianas aprobadas** (sin molestar ni agregar carteles ni consumir RAM apreciable).
6. **Permita crear programas propios con agentes IA de forma fácil y estable** dentro de `~/mis-apps/` sin `root`, prohibiendo Electron/Snap/Flatpak pesados.

### Chequeo obligatorio de hardware antes de instalar en la notebook real
- **Confirmar que el procesador de la notebook real sea 64 bits (`amd64`):** SoftMaker FreeOffice 2024 y `open-quickshare` requieren 64 bits. Casi todas las notebooks con 2 GB de RAM desde 2008 en adelante son `amd64`.
- *(Contingencia si la notebook real resultara ser 32 bits puros `i386`: adaptar Fase 3 reemplazando SoftMaker FreeOffice por LibreOffice y omitiendo `open-quickshare`/LocalSend `amd64`).*

---

## 2. Presupuesto de RAM Objetivo (64 bits)

| Capa | Software Principal | RAM aprox. reposo |
|---|---|---|
| Base, memoria y energía | Debian 13 Netinst + `non-free-firmware` + `systemd-zram-generator` (`zstd`, 100% RAM) + `earlyoom` + `tlp` + `unattended-upgrades` | ~120 MB |
| Escritorio estilo Windows | `xfce4` mínimo + `lightdm` (auto-login) + `light-locker` + `whiskermenu` + `clipman` + `systemload` + `redshift` + `lxpolkit` | ~195–230 MB |
| Hardware y conectividad | `xfce4-power-manager`, `NetworkManager`, `pipewire`, `cups`, `avahi-daemon`, `bluez`/`blueman`, `sshd` (LAN) | ~40–50 MB |
| Seguridad y lista blanca | `squid` + `nftables` + `GRUB` PBKDF2 + Panel Python (`pkexec`) | ~25–35 MB |
| Apps bajo demanda | Firefox ESR, FreeOffice 2024, Thunar, FSearch, Catfish, Quick Share, LocalSend, Timeshift, Estado del Sistema | 0 MB en reposo |
| **Total estimado en reposo** | **Medir con `free -m` después de cada fase** | **~380–435 MB** |

---

## 3. Las 14 Funciones Extra Aprobadas + Mejoras de 0 MB Agregadas

### Las 14 funciones aprobadas explícitamente en la conversación original (todas implementadas)
1. Historial del portapapeles `Win + V` (`xfce4-clipman-plugin`).
2. Capturas rápidas `Impr Pant` / `Shift + Impr Pant` (`xfce4-screenshooter`).
3. Luz nocturna automática 100% offline (`redshift` con `location-provider=manual`).
4. Monitor mini de RAM y CPU en la barra (`xfce4-systemload-plugin`).
5. Ahorro de batería y menor temperatura (`TLP`).
6. Pendrives Windows (`ntfs-3g`, `exfatprogs`) y celulares Android por USB (`gvfs-backends` / MTP).
7. Editores livianos de texto/código tipo Notepad++ (`mousepad` y `geany`).
8. Editor de imágenes básico tipo Paint (`mtpaint`, con fallback automático a `drawing`).
9. Lanzador rápido tipo Spotlight (`Alt + Espacio` / `Win + R` con `xfce4-appfinder --collapsed`).
10. Puntos de restauración manuales (`timeshift` en modo RSYNC estrictamente manual, 0 crons).
11. Parches de seguridad silenciosos (`unattended-upgrades`, solo seguridad, sin reinicio forzado).
12. Protección anti-evasión en arranque (`GRUB` con clave PBKDF2, `--unrestricted` en boot normal y sin recovery).
13. Bloqueo rápido de pantalla (`Win + L` con `light-locker`) y cierre forzado (`Ctrl + Alt + Supr` / `Ctrl + Shift + Esc`).
14. Transferencia directa desde otra PC por Wi-Fi local (`openssh-server` SSH/SFTP solo LAN).

### Mejoras extra agregadas con 0 MB de RAM en reposo
- Multi-Gen LRU (`config/tmpfiles-mglru.conf`) para kernel Debian 13 (6.12+).
- Límite de `journald` (`config/journald-lowspace.conf`: 16 MB en RAM / 50 MB en disco).
- Instalación automática de microcódigo (`intel-microcode` o `amd64-microcode`) según CPU.
- `NetworkManager` sin sondeos externos (`20-no-connectivity-check.conf`, evita ícono `?` falso bajo lista blanca).
- Bluetooth apagado al arranque (`AutoEnable=false`) hasta activarlo manualmente.
- Touchpad `libinput` configurado (`30-touchpad.conf`: tapping, scroll 2 dedos, desactivar al escribir).
- Firefox ESR optimizado para 2 GB (`firefox-lowram.js`: `general.smoothScroll=false`, `media.autoplay.default=5`, `browser.ml.chat.enabled=false`, fuentes compatibles con Office `carlito`/`caladea`/`liberation`).
- Página de bloqueo de Squid amigable en español (`squid-error-blocked.html`) y `logrotate`.
- En el Gestor de Lista Blanca: filtro de ventana rápida (**Últimos 30 seg** / 5 min / 1 hora / Todo), perfiles rápidos en 1 clic (Wikipedia, GitHub, ChatGPT, Claude, Google Docs, etc.), probador de dominios, exportar/importar `.txt` y validación atómica con rollback.
- App `Estado del Sistema` (`tools/estado_sistema.py`, GUI y `--cli`) con RAM, zRAM, disco, temperatura, batería, servicios, botón para copiar `sftp usuario@IP` y acciones bajo demanda **Salud SMART**, **Analizar Disco** y **Liberar Espacio** (`tools/linux_liviano_maint.sh` vía `pkexec`).
- Utilidades extra de **0% CPU en reposo** agregadas en Sesión 4:
  - PDFs offline: `pdfarranger`, `poppler-utils`, `ghostscript` y lectura `.djvu`/`.epub` (`qpdfview-djvu-plugin`, `fbreader`/`mupdf`) + diccionarios offline `hunspell-es`/`hunspell-en-us`/`hunspell-he`.
  - OCR offline al portapapeles (`Win + Shift + T` y Thunar): `tools/ocr_captura.sh` (`tesseract-ocr` + `tesseract-ocr-spa`/`eng`/`heb`).
  - Selector de Emojis y Símbolos (`Win + .`): `tools/selector_simbolos.py`.
  - Contraseñas offline (`keepassxc`), códigos QR offline (`qrencode`) y compartir carpeta/archivo por Wi-Fi con QR (`tools/compartir_wifi.py`, puerto LAN `8088` en `nftables.conf`).
  - Escáner de documentos (`simple-scan`, `sane-utils` con `saned` apagado), impresora virtual PDF (`printer-driver-cups-pdf`), analizadores de espacio (`baobab`, `ncdu`), salud S.M.A.R.T. bajo demanda (`smartmontools` con `smartd` deshabilitado), proyector (`arandr`), cuentagotas (`gcolor3`/`xcolor`), lupa (`xzoom`, `Win + +`), toggle rápido del touchpad (`tools/toggle_touchpad.sh`, `Win + Alt + T`) y prueba de cámara web (`tools/probar_camara.sh` con `mpv`).
  - Acciones rápidas de imagen/audio/video/PDF en Thunar (`tools/accion_archivo.sh` con `python3-pil`, `ffmpeg`, `pdfunite`, `gs`) y menú contextual extendido en `uca.xml`.
  - Ajustes que reducen CPU/I/O sin procesos adicionales: `systemload` cada `3000 ms`, `noatime` en `/etc/fstab`, `config/tumbler.rc` (desactiva miniaturas de video/ODF/RAW que disparan CPU) y `config/mpv.conf` (`profile=fast`).
- Calculadora liviana (`galculator`), verificador `sha256-check`, generador de apps `~/mis-apps/crear-app.sh` y manual rápido (`docs/MANUAL_USUARIO.md`).

---

## 4. Plan de Implementación (Fases 0 a 8)

- **Fase 0 — Entorno de pruebas seguro (VM):** VM `x86_64` (VirtualBox o QEMU/KVM) con **2048 MB de RAM exactos**, **2 núcleos CPU** y **30 GB** de disco dinámico. Instalar Debian 13 Netinst mínimo (en `tasksel` desmarcar todos los escritorios y dejar solo *Utilidades estándar del sistema*). Guardar **Snapshot `00-debian-limpio`** y un segundo **Snapshot `05-pre-seguridad`** justo antes de Fase 6.
- **Fase 1 (`scripts/01-base-energia.sh`):** Repos `main contrib non-free non-free-firmware` (DEB822 y `sources.list`, deshabilitando `cdrom:`), zRAM `zstd`, `sysctl`, MGLRU, `journald` limitado, `earlyoom`, `tlp`, microcódigo, `unattended-upgrades` solo seguridad y `fstrim.timer`.
- **Fase 2 (`scripts/02-escritorio-windows.sh`):** Xorg, LightDM auto-login, `light-locker`, XFCE mínimo sin compositor, barra inferior 38 px, Whisker Menu, atajos Windows (incluyendo Aero Snap `Win+Flechas`), `redshift` manual offline, touchpad, teclado X11, `galculator`, `sha256-check` y manual rápido.
- **Fase 3 (`scripts/03-apps-productividad.sh`):** Firefox ESR + `/etc/firefox/policies/policies.json` + `.xpi` offline (`uBlock Origin`, `Auto Tab Discard`) + `firefox-lowram.js`, SoftMaker FreeOffice 2024 (`amd64`), fuentes compatibles con Office, Thunar + `7zip`/`7zip-rar`/`unrar-free` + `ntfs-3g`/`exfatprogs`/`gvfs`, multimedia (`mpv`, `celluloid`, `viewnior`, `qpdfview`), editores (`mousepad`, `geany`, `mtpaint`/`drawing`) y búsqueda (`plocate`, `fsearch`, `catfish`).
- **Fase 4 (`scripts/04-hardware-conectividad.sh`):** Energía/brillo, NetworkManager sin connectivity check, PipeWire, CUPS + Avahi/mDNS, Bluetooth (`AutoEnable=false`), `open-quickshare` (puerto LAN `51812`, sin autostart), `LocalSend` (puerto `53317`, sin autostart), `openssh-server` solo LAN y grupos de hardware del usuario estándar (sin `sudo`/`adm`/`wheel`).
- **Fase 5 (`scripts/05-dev-ia-respaldos.sh`):** Python 3 (`venv`, `pip`, `tk`, `gi`/GTK3), `git`, `~/mis-apps/` con `GUIA_IA.md`, `crear-app.sh` y `ejemplo-notas`, `timeshift` estrictamente manual y `estado-sistema`.
- **Fase 6 (`scripts/06-seguridad-whitelist.sh` — SIEMPRE AL FINAL):** Squid local (`127.0.0.1:3128`, sin caché en disco, error HTML español, `logrotate` y ACLs `blocklist`/`blocklist_regex`/`whitelist`/`whitelist_regex` compiladas desde `/etc/whitelist/config.json` con `whitelist_core.py --sync-files`), `nftables` estricto (LAN libre + multicast LocalSend `224.0.0.167:53317` + Quick Share `51812`/`61812` + salida solo para UIDs de sistema resueltos dinámicamente), Polkit solo `root` y protección `GRUB` PBKDF2 + `--unrestricted` + `GRUB_DISABLE_RECOVERY="true"`.
- **Fase 7 (`scripts/07-panel-whitelist.sh`):** Instalación del Gestor Gráfico de Lista Blanca estilo LockSuite Windows (`whitelist_presets.py` + `whitelist_core.py` + `whitelist_manager.py`) en `/usr/local/lib/whitelist-panel/`, lanzador `/usr/local/bin/whitelist-manager`, política Polkit con `allow_gui=true` + `auth_admin` y acceso directo en menú Inicio.
- **Fase 8 (`tests/verify.sh`):** Verificación automática de RAM, zRAM, servicios, grupos, GRUB, `policies.json`, pruebas agresivas de red anti-evasión como el usuario estándar, SSH LAN y herramientas instaladas.

---

## 5. Estado del Repositorio (Todo lo implementado hasta hoy)

- **Orquestación y base:** `install.sh` (con medición automática de `free -m` tras cada fase), `lib/common.sh`, `.gitignore`, `README.md`, `ARCHIVO_MAESTRO.md`, `OS Liviano para PC Vieja.pdf`.
- **Configuraciones (`config/`):** `zram-generator.conf`, `sysctl-lowram.conf`, `tmpfiles-mglru.conf`, `journald-lowspace.conf`, `earlyoom.default`, `tlp-notebook.conf`, `unattended-upgrades.conf`, `20auto-upgrades`, `nm-no-connectivity.conf`, `bluetooth-no-autoenable.conf`, `xorg-touchpad.conf`, `redshift.conf`, `firefox-policies.json`, `firefox-lowram.js`, `tumbler.rc`, `mpv.conf`, `qalculate-offline.cfg`, `squid.conf`, `squid-error-blocked.html`, `squid-logrotate.conf`, `nftables.conf`, `sshd-lan-only.conf`, `whitelist-initial.txt`, `polkit-root-only.rules`, `polkit-whitelist-manager.policy`, `polkit-linux-liviano-maint.policy`, `timeshift-manual.json` y `xfce-windows-profile/` (`xfconf/*.xml`, `panel/whiskermenu-1.rc`, `thunar/uca.xml`).
- **Scripts de instalación (`scripts/`):** `01-base-energia.sh` a `07-panel-whitelist.sh`, más `08-portable-usb.sh` (pendrive portable dual-boot UEFI Secure Boot + BIOS, firmware multi-hardware y auto-expansión `linux-liviano-growroot.service`).
- **Panel de Lista Blanca (`panel-whitelist/`):** `whitelist_presets.py` (catálogo curado portado de LockSuite Windows: 25 tarjetas de 1 clic + 5 paquetes de infraestructura/bloqueo fijo Kosher + notas explicativas para bloqueados recientes), `whitelist_core.py` (motor `DomainMatcher` con `=host`/`*.x.com`/`lh*.x.com`, config v2 `/etc/whitelist/config.json`, `preset_sync`, compilación a 4 archivos ACL nativos Squid `domains.txt`, `domains_regex.txt`, `blocked_domains.txt`, `blocked_regex.txt` con validación atómica y rollback), `whitelist_manager.py` (UI Tkinter estilo LockSuite Windows de 0 MB en reposo con sidebar oscura, 5 vistas y tarjetas de 1 clic + `Abrir ↗`) y `whitelist-manager.desktop`.
- **Herramientas 0 MB (`tools/`):** `ui_theme.py` (tema compartido Windows 11 / LockSuite), `centro_utilidades.py` (`Win + U`), `asistente_core.py` + `asistente_local.py` + `asistente-local.svg` (`Win + A`), `buscador_contenido.py` (`Win + S`, `rg`/`pdfgrep`/`fdfind`/`fdupes`/DOCX), `herramientas_archivos.py` (`pandoc`/`qpdf`/`ocrmypdf`/`mat2`/`exiftool`/`meld`/`dos2unix`), `calendario_hebreo.py` (Calendario Hebreo y Zmanim 100% offline), `rescate_discos.py`, `paquetes_offline.py`, `estado_sistema.py` (GUI + `--cli` + barras visuales + SMART/Discos/Hardware/Analizar/Limpiar), `linux_liviano_maint.sh` (`pkexec`), `selector_simbolos.py` (`Win + .`), `ocr_captura.sh`, `compartir_wifi.py` (Wi-Fi + crear/leer QR `zbar`), `accion_archivo.sh`, `toggle_touchpad.sh`, `probar_camara.sh`, `sha256_check.py` + `sha256-check.sh` y sus `.desktop`.
- **Plantillas IA y docs (`templates/`, `docs/`):** `GUIA_IA.md`, `crear-app.sh`, `ejemplo-notas/*`, `MANUAL_USUARIO.md`.
- **Pruebas (`tests/`):** `verify.sh`, `test_panel.py`, `test_repo_integrity.py`.

---

## 6. Checklist Vivo y Próximos Pasos

### Completado
- [x] Diseñar arquitectura completa y capturar todas las decisiones de `OS Liviano para PC Vieja.pdf` y `plan_completo_sistema_ligero_debian_13.md`.
- [x] Implementar repositorio modular completo (Fases `01` a `07`, `install.sh`, `tests/verify.sh`, herramientas de 0 MB en reposo).
- [x] Rediseñar Gestor de Lista Blanca estilo **LockSuite Windows** con las 25 páginas preconfiguradas de 1 clic (`whitelist_presets.py`), bloqueo fijo Kosher prioritario en Squid (`blocklist`/`blocklist_regex`) y patrones `=host`/`*.x.com`/`lh*.x.com`.
- [x] Agregar las 14 utilidades extra de **0% CPU en reposo** (PDF Arranger/unir/comprimir, OCR pantalla/archivo, selector `Win + .`, KeePassXC, compartir Wi-Fi con QR, escáner `simple-scan`, impresora PDF, acciones imagen/audio/video en Thunar, lupa/color, `.djvu`/`.epub`/`hunspell`, S.M.A.R.T. bajo demanda, `baobab`/`ncdu` + limpieza, cámara `mpv`, toggle touchpad + `arandr`) y los 4 ajustes anti-CPU/I/O (`systemload` 3s, Firefox scroll/autoplay, `tumbler.rc`, `noatime` + `mpv.conf`).
- [x] Verificar suite local (`python3 -m unittest discover -s tests -v`: 39/39 OK) y smoke test de todas las GUIs Tkinter + `--sync-files`.
- [x] Implementar **Asistente Local Offline (`Win + A`)** de 0 MB en reposo (`asistente_core.py` + `asistente_local.py` + ícono SVG estilo Gemini en Menú Inicio).
- [x] Agregar utilidades seguras de búsqueda, edición, rescate y uso offline (sin riesgos ⚠️, sin Kiwix, sin diccionarios ni manuales) + unificar UI/UX estilo Windows en todas las herramientas (`ui_theme.py`, `centro_utilidades.py`, `buscador_contenido.py`, `herramientas_archivos.py`, `calendario_hebreo.py`, `rescate_discos.py`, `paquetes_offline.py` y mejoras a `estado_sistema.py`, `compartir_wifi.py`, `selector_simbolos.py`, `sha256_check.py`).
- [x] Auditoría integral pre-VM y correcciones críticas (`.gitattributes` LF, bug `toggle-touchpad.desktop`, `lightdm` sin `--now`, `lxpolkit.desktop` en autostart XFCE, `logrotate` sin duplicados, `Firefox` `BlockAboutConfig` + bloqueo de extensiones + marcadores permitidos, `sshd` sin forwarding, `Squid` `to_localhost`, aislamiento estricto LAN/archivo en `compartir_wifi.py`, fix crash multi-hilo SQLite y nuevos intents en Asistente Local, `StartupNotify=false`, `uca.xml` `sh -c`, Zmanim con DST y pulido Windows XFCE).
- [x] Mantener sincronizado en GitHub (`Locksuite/Linux-liviano`).

### Próximos pasos inmediatos (orden de ejecución)
- [x] **Paso siguiente 1 — Vincular PC local:** repositorio clonado/vinculado en `d:\linux ligero` (`Locksuite/Linux-liviano`).
- [x] **Paso siguiente 2 — Crear VM de pruebas (Fase 0):** VM `Linux-liviano-Debian13` creada en VirtualBox (`2048 MB` RAM, 2 CPUs, 30 GB dinámico, `debian-13.8.0-amd64-netinst.iso`), instalación mínima sin escritorio y Snapshot `00-debian-limpio` creado.
- [x] **Paso siguiente 3 — Ejecutar instalación en la VM:** Fases `01` a `05` ejecutadas (`313` → `362` → `382` → `389` → `412` MB), Snapshot `05-pre-seguridad` creado, Fases `06` y `07` ejecutadas y `bash tests/verify.sh usuario` pasando (`94 PASS | 26 WARN | 0 FAIL`).
- [ ] **Paso siguiente 4 — Pruebas interactivas en la VM / Pendrive Portable (GUI/usuario):**
  - *(Ya disponible como imagen portable lista para grabar con Rufus: `C:\VMs\linux-liviano-portable.img` + `C:\VMs\rufus-4.16p.exe`)*. Probar fluidez en escritorio con 3–4 pestañas en Firefox ESR + atajos Windows (`Win`, `Win+E`, `Win+V`, `Win+L`, `Win+Flechas`, `Alt+Espacio`, `Impr Pant`, `Win+A`, `Win+U`, `Win+S`, `Win+.`).
  - Abrir el Gestor de Lista Blanca desde el menú Inicio (comprobar pedido de contraseña `root` vía `pkexec`), probar **Bloqueados recientemente** (**Últimos 30 seg**), activar un servicio y verificar acceso inmediato en Firefox.
  - Probar reinicio en GRUB (arranca solo al escritorio sin clave, pide `admin` + clave al presionar `e` o `c`).
- [ ] **Paso siguiente 5 — Depuración adicional (si surge algo en pruebas GUI):** re-validar `install.sh` desde `00-debian-limpio` tras cualquier ajuste. *(Nota: en la VM bajo proxy SSL corporativo local fallaron las descargas HTTPS de `curl` a GitHub/AMO/SoftMaker; en la red destino o importando el certificado del proxy se instalan normalmente).*
- [ ] **Paso siguiente 6 — Notebook real:** confirmar CPU 64 bits (`amd64`), respaldar archivos viejos, instalar Debian 13 Netinst + `bash install.sh <usuario>`, verificar teclas Fn, crear primer snapshot manual en **Timeshift** y poner contraseña de supervisor en BIOS/UEFI bloqueando boot libre desde USB.
- [ ] *(Opcional a futuro)* Crear `preseed.cfg` si el usuario decide instalarlo desatendido en múltiples PCs.

---

## 7. Reglas Obligatorias (Guardrails)

1. **Prohibido Electron, Snap y Flatpak pesados:** jamás instalar `snapd` ni crear apps propias en Electron. Toda app propia debe usar Python (`Tkinter`/`GTK3`), Go/C o web local servida en `127.0.0.1` sobre Firefox.
2. **Scripts idempotentes y estrictos:** todo script Bash inicia con `set -euo pipefail`, verifica si algo ya existe y puede re-ejecutarse sin duplicar configuraciones.
3. **Validar siempre antes de aplicar cambios críticos:** nunca recargar/aplicar `squid`, `nftables`, `sshd` ni `grub` sin correr antes `squid -k parse`, `nft -c -f`, `sshd -t` o `grub-script-check`.
4. **Nunca cortar servicios vitales ni LAN:** `nftables` preserva siempre `lo`, `established,related`, LAN RFC1918/link-local, DHCP, mDNS, SSH LAN, Quick Share, LocalSend y la salida de los UIDs del sistema (`root`, `proxy`, `_apt`, `systemd-timesync`).
5. **Ruta real de políticas de Firefox ESR en Debian:** siempre `/etc/firefox/policies/policies.json` (nunca `/etc/firefox-esr/policies/`).
6. **Redshift 100% offline:** siempre `location-provider=manual` en `redshift.conf`.
7. **GRUB seguro pero sin trabar el encendido normal:** siempre `--unrestricted` en entradas normales, `GRUB_DISABLE_RECOVERY="true"`, backups fuera de `/etc/grub.d/`, `40_custom` con `0700` y `grub.cfg` con `0600`.
8. **Timeshift estrictamente manual:** todos los `schedule_*` en `"false"` y sin crons automáticos.
9. **Separación real de privilegios:** el usuario cotidiano jamás tiene `sudo`, `adm`, `wheel` ni `NOPASSWD`. Toda acción administrativa pide contraseña `root` vía `pkexec`.
10. **Repositorios estables únicamente:** Debian 13 (`trixie`) estable + SoftMaker FreeOffice oficial + `.deb` oficiales de `open-quickshare` y `LocalSend`. No mezclar `testing` ni `sid`.
11. **Presupuesto estricto de RAM:** no agregar servicios en segundo plano sin justificación; medir `free -m` después de cada fase; toda función nueva debe consumir 0 MB en reposo.
12. **Pruebas obligatorias tras cambios:** ejecutar `python3 -m unittest discover -s tests -v` antes de cerrar cualquier sesión con cambios de código.
13. **Sincronización automática Web ↔ PC vía GitHub (autorizada por el usuario):** al iniciar cada sesión ejecutar `git pull`; al finalizar cada sesión actualizar `ARCHIVO_MAESTRO.md`, hacer `git commit` y `git push` a `origin main`.

---

## 8. Protocolo de Sincronización Web ↔ PC Local

El repositorio central es **`https://github.com/Locksuite/Linux-liviano`**.

- **Configuración única en la PC:** clonar/vincular el repositorio en la carpeta local una sola vez.
- **En TODAS las sesiones (tanto en Web como en PC):** el usuario solo escribe **`"lee el archivo maestro"`**.
  - Al empezar, el agente corre `git pull` y lee `ARCHIVO_MAESTRO.md`.
  - Al terminar, el agente corre pruebas, actualiza `ARCHIVO_MAESTRO.md` y ejecuta `git add .`, `git commit` y `git push`.

---

## 9. Bitácora de Sesiones

### Sesión 1 — 2026-12-06 (Web)
- **Resumen:** Lectura de `plan_completo_sistema_ligero_debian_13.md`, auditoría de paquetes/URLs reales de Debian 13 `trixie`, implementación completa del repositorio modular (fases `01` a `07`, `install.sh`, `lib/common.sh`, configs, perfil XFCE estilo Windows, panel gráfico de lista blanca con núcleo atómico + rollback, herramientas de 0 MB en reposo, plantillas IA, manual de usuario y `tests/verify.sh`).
- **Verificación:** `python3 -m unittest discover -s tests -v` (17/17 OK) y `python3 tools/estado_sistema.py --cli` (OK).
- **Git:** Creación de `ARCHIVO_MAESTRO.md`, commit inicial (`79afcef`) y push a `origin main`.

### Sesión 2 — 2026-12-06 (Web)
- **Resumen:** Lectura completa de `OS Liviano para PC Vieja.pdf` (conversación original con Gemini, 9 páginas) subida al repo por el usuario. Alineación 100% con su visión original:
  - Agregado filtro rápido de ventana temporal (**Últimos 30 seg**, **Últimos 5 min**, **Última hora**, **Todo**) en `panel-whitelist/whitelist_core.py` y `whitelist_manager.py` para detectar y aprobar CDNs bloqueados en el acto (tal como se definió en la conversación).
  - Agregada medición automática de RAM (`free -m`) al final de cada fase en `install.sh` (Guardrail #8 del PDF).
  - Actualizado `ARCHIVO_MAESTRO.md` integrando toda la visión original, las 14 funciones aprobadas, el chequeo previo de 64 vs 32 bits, la opción futura de `preseed.cfg`, la guía clara de qué hacer en cada sesión y la bitácora.
- **Verificación:** `python3 -m unittest discover -s tests -v` (17/17 OK incluyendo prueba de ventana de 30 segundos).

### Sesión 3 — 2026-12-07 (PC)
- **Resumen:** Rediseño completo del sistema de Lista Blanca inspirado en `C:\Locksuite windows`:
  - Creado `panel-whitelist/whitelist_presets.py` con el catálogo curado de LockSuite Windows: **25 tarjetas de servicios de 1 clic** (7 activos por defecto: Gmail, Google Chat, Google Drive, Google Fotos, prog.co.il, mitmachim.top, Mercado Pago; 18 listos para activar en 1 clic: Google Docs, Keep, Calendar, Contacts, Meet, Traductor, Zoom, Sefaria, HebrewBooks, AlHaTorah, Kol Halashon, Otzar HaHochma, Hebcal, MyZmanim, kore.co.il, jdn.co.il, ARCA, Mi Argentina), **5 paquetes de infraestructura/bloqueo** (`system`, `kosher-block`, `firefox-certs`, `web-commons`, `captcha`) y notas explicativas (`explain_blocked`) para Bloqueados Recientes.
  - Actualizado `panel-whitelist/whitelist_core.py` con motor `DomainMatcher` (`=host`, `*.x.com`, `lh*.x.com`), configuración v2 (`/etc/whitelist/config.json`) con `preset_sync` y compilación a 4 archivos ACL nativos de Squid (`domains.txt`, `domains_regex.txt`, `blocked_domains.txt`, `blocked_regex.txt`) con validación atómica y rollback.
  - Rediseñado `panel-whitelist/whitelist_manager.py` en Tkinter puro (0 MB en reposo) con la estética exacta de LockSuite Windows (sidebar `#0F172A`, 5 vistas: Estado, Lista Blanca con grilla de 3 columnas + botón `Abrir ↗` bajando privilegios al usuario de escritorio, Bloqueados Recientes con notas y filtros, Configuración y Ayuda/FAQ).
  - Actualizados `config/squid.conf` (prioridad absoluta de `blocklist`/`blocklist_regex` sobre `whitelist`/`whitelist_regex`), `config/whitelist-initial.txt`, `scripts/06-seguridad-whitelist.sh`, `scripts/07-panel-whitelist.sh`, `tests/verify.sh` y `docs/MANUAL_USUARIO.md`.
- **Verificación:** `python -m unittest discover -s tests -v` (23/23 OK incluyendo `bash -n` en todos los `.sh`), `whitelist_core.py --sync-files` y smoke test completo de UI Tkinter.

### Sesión 4 — 2026-12-07 (PC)
- **Resumen:** Implementación completa de **14 utilidades extra de 0% CPU en reposo** y **4 ajustes que reducen CPU/I/O**:
  - **Ajustes de bajo CPU/I/O:** `xfce4-panel.xml` (`systemload` cada `3000 ms`), `config/firefox-lowram.js` (`general.smoothScroll=false`, `media.autoplay.default=5`), `config/tumbler.rc` (desactiva miniaturas pesadas de video/RAW/ODF en Thunar), `config/mpv.conf` (`profile=fast`, `hwdec=auto-safe`) y `optimize_fstab_noatime` en `scripts/01-base-energia.sh` validado con `findmnt --verify`.
  - **Nuevas herramientas en `tools/` (0 MB en reposo):** `selector_simbolos.py` (`Win + .`), `ocr_captura.sh` (`Win + Shift + T` y clic derecho en Thunar con `tesseract-ocr`), `compartir_wifi.py` (servidor LAN solo lectura + QR offline con `qrencode` en puerto `8088` habilitado en `config/nftables.conf`), `accion_archivo.sh` (unir/comprimir PDFs, redimensionar/convertir imágenes, extraer audio y comprimir video desde Thunar `uca.xml`), `toggle_touchpad.sh` (`Win + Alt + T`), `probar_camara.sh` (`mpv`) y `linux_liviano_maint.sh` + `config/polkit-linux-liviano-maint.policy` (`auth_admin`).
  - **Ampliación de `tools/estado_sistema.py`:** botones bajo demanda para **Salud SMART** (`smartmontools` con `smartd` deshabilitado/enmascarado), **Analizar Disco** (`baobab`/`ncdu`) y **Liberar Espacio** (miniaturas, papelera y caché APT con `pkexec`).
  - **Paquetes y perfiles actualizados:** `pdfarranger`, `poppler-utils`, `ghostscript`, `qpdfview-djvu-plugin`, `fbreader`/`mupdf`, `hunspell-es`/`en-us`/`he`, `keepassxc` (sin autostart), `simple-scan`, `sane-utils` (`saned` deshabilitado), `printer-driver-cups-pdf`, `arandr`, `xzoom`, `gcolor3`/`xcolor`, `ffmpeg`, `python3-pil`, `docs/MANUAL_USUARIO.md` y `tests/verify.sh`.
- **Verificación:** `python -m unittest discover -s tests -v` (27/27 OK incluyendo `bash -n`, compilación Python, invariantes XML/JSON/Polkit/Squid/nftables y pruebas unitarias de herramientas nuevas).

### Sesión 5 — 2026-12-07 (PC)
- **Resumen:** Diseño e implementación completa del **Asistente Local Offline Extraligero** (`0 MB` en reposo, `~18–30 MB` en uso, sin LLM pesado):
  - **Motor puro (`tools/asistente_core.py`):** intérprete NLU en español con normalización y coincidencia difusa, búsqueda inteligente de archivos (nombre, fecha, extensión, pesados, duplicados por tamaño + SHA-256 y contenido en texto/PDF vía `pdftotext`), organizador seguro de carpetas (por tipo, fotos por año/mes, archivo +30 días) siempre con vista previa y **Deshacer** (`~/.local/share/linux-liviano/asistente_undo.json`), limpiador seguro de caché de usuario, ajustes de apariencia XFCE (`xfconf-query` para modo oscuro/claro, escala/DPI, barra autohide y `redshift`), diagnóstico de RAM/temperatura/top procesos vía `/proc`, controles rápidos de hardware, base de conocimiento indexada en `SQLite FTS5` sobre `MANUAL_USUARIO.md` + recetas con lanzadores directos, calculadora/conversiones seguras (`ast`), notas rápidas (`~/Documentos/Notas_rapidas.txt`), corrector `hunspell` y resumen extractivo de TXT/PDF.
  - **Interfaz y acceso directo (`tools/asistente_local.py`, `tools/asistente-local.svg`, `tools/asistente-local.desktop`):** ventana Tkinter minimalista con logo estrella estilo Gemini en `Canvas`, 8 chips rápidos, consultas en hilo secundario, modo CLI `--query`, ícono SVG vectorial instalado en `/usr/share/icons/hicolor/scalable/apps/asistente-local.svg`, favorito en `whiskermenu-1.rc` y atajo global **`Win + A`** en `xfce4-keyboard-shortcuts.xml`.
  - **Integración y pruebas:** actualizado `scripts/02-escritorio-windows.sh` (incluyendo `librsvg2-common` y `gtk-update-icon-cache`), `docs/MANUAL_USUARIO.md`, `README.md`, `tests/verify.sh`, `tests/test_repo_integrity.py` y `tests/test_panel.py` (6 nuevas pruebas unitarias + CLI + smoke test UI Tkinter).
- **Verificación:** `python -m unittest discover -s tests -v` (33/33 OK) y smoke test de ventana Tkinter OK.

### Sesión 6 — 2026-12-07 (PC)
- **Resumen:** Incorporación integral de utilidades seguras de **0% CPU en reposo** y **rediseño UI/UX estilo Windows** en todas las herramientas del sistema (excluyendo explícitamente ítems con riesgo ⚠️ como `recoll`, cambios en `plocate`/`memtest86+`, y excluyendo `kiwix`, diccionarios y manuales):
  - **Tema compartido (`tools/ui_theme.py`) y mejoras UI/UX de herramientas existentes:** rediseño visual uniforme (cabecera `#0F172A`, tarjetas blancas, barras de progreso, botones planos) en `estado_sistema.py` (con reporte SMART scrollable y accesos a Discos/Hardware), `compartir_wifi.py` (con nueva pestaña **Leer QR** vía `zbar-tools` y asistente QR de red Wi-Fi), `selector_simbolos.py` (estilo `Win + .` con más símbolos y scroll fluido), `sha256_check.py` (verificador visual con comparación instantánea de huella), y mejoras en `asistente_local.py` + `asistente_core.py` (búsqueda en `.docx`/`.odt`/`.epub` y recetas de las nuevas apps).
  - **Nuevas herramientas GUI (0 MB en reposo):** `centro_utilidades.py` (`Win + U`, panel estilo Panel de Control Windows con buscador y categorías), `buscador_contenido.py` (`Win + S`, GUI para `ripgrep`/`pdfgrep`/`fdfind`/`fdupes`/DOCX con envío seguro de duplicados a Papelera), `herramientas_archivos.py` (GUI para `pandoc`, `qpdf`, `ocrmypdf`, `mat2`, `exiftool`, `dos2unix`/`recode`, `jpegoptim`/`optipng`, `meld`), `calendario_hebreo.py` (Calendario Hebreo, Parashá, festividades y Zmanim solares NOAA 100% offline), `rescate_discos.py` (`gnome-disks`, `grsync`, `timeshift`, `hardinfo2`, `photorec`/`testdisk`) y `paquetes_offline.py` (`apt-offline` + `.deb` locales en `~/paquetes-offline/`).
  - **Paquetes y perfil XFCE:** actualizados `scripts/02`..`05` (`ripgrep`, `fd-find`, `pdfgrep`, `fzf`, `fdupes`, `dos2unix`, `convmv`, `recode`, `rename`, `pandoc`, `meld`, `gnumeric`, `sqlitebrowser`, `ghex`, `micro`, `libimage-exiftool-perl`, `mat2`, `qpdf`, `ocrmypdf`, `xournalpp`, `imagemagick`, `optipng`, `jpegoptim`, `trash-cli`, `qalculate-gtk` con `config/qalculate-offline.cfg`, `zim`, `zbar-tools`, `simplescreenrecorder`, `hdate`, `testdisk`, `gddrescue`, `partclone`, `gnome-disk-utility`, `rsync`, `grsync`, `htop`, `hardinfo2`, `inxi`, `cryptsetup`, `dpkg-dev`, `apt-offline`), `whiskermenu-1.rc`, `xfce4-keyboard-shortcuts.xml` y `thunar/uca.xml` (organizado con submenús *Herramientas PDF* y *Convertir y Limpiar*).
- **Verificación:** `python -m unittest discover -s tests -v` (39/39 OK, incluyendo smoke test en vivo de todas las 11 GUIs Tkinter y verificación de exclusión de paquetes prohibidos).
### Sesión 7 — 2026-12-07 (PC)
- **Resumen:** Auditoría integral línea por línea del repositorio completo (instalación, arranque, seguridad anti-evasión, compartir Wi-Fi QR, rendimiento/batería, experiencia Windows XFCE, herramientas GUI y Asistente Local Offline):
  - **Arranque e instalación limpia:** agregado `.gitattributes` y normalizados todos los archivos a LF (`\n`); corregido bug bloqueante `toggle_touchpad.desktop` → `toggle-touchpad.desktop` en `scripts/02-escritorio-windows.sh`; cambiado `enable_service_now lightdm.service` a `systemctl enable lightdm.service` para evitar que X11 interrumpa la instalación en medio de Fase 2; garantizado `lxpolkit.desktop` en `~/.config/autostart` y `/etc/skel` para que `pkexec` siempre pida clave gráfica `root`; eliminado `apt-listchanges` y `hplip` con `--no-install-recommends`; agregados `pipewire-alsa`, `xdg-user-dirs`, `fonts-noto-color-emoji`, `fonts-dejavu-core` y `helpers.rc`; replicados lanzadores y configuraciones en `/etc/skel`.
  - **Seguridad y lista blanca anti-evasión:** endurecido `config/firefox-policies.json` (`BlockAboutConfig`, `DisableFirefoxAccounts`, `ExtensionSettings["*"]: blocked`, `FirefoxHome.Search: false` y `ManagedBookmarks` con los 7 sitios activos); agregado `to_localhost` en `config/squid.conf`, `AllowTcpForwarding no`/`GatewayPorts no`/`PermitTunnel no` en `config/sshd-lan-only.conf` y corregido `/etc/logrotate.d/squid` para evitar duplicados con el paquete de Debian; corregido `compartir_wifi.py` (`RestrictedShareHandler` con validación de IP LAN `is_lan_ip()`, bloqueo de dotfiles/symlinks y aislamiento estricto de archivo único sin listar carpeta contenedora, bloqueo de puerto distinto a 8088 si está ocupado y lectura de cámara en hilo separado).
  - **Rendimiento, batería y UX Windows:** ajustados `earlyoom.default` (`-r 3600`, protege `pipewire`/`wireplumber`/`NetworkManager`/`lxpolkit` y prioriza pestañas `Isolated Web Co`/`Web Content`), `sysctl-lowram.conf` (`vm.dirty_background_bytes`/`vm.dirty_bytes` anti-congelamiento en USB/HDD), `tlp-notebook.conf` (`CPU_ENERGY_PERF_POLICY`, `SATA_LINKPWR`, `NMI_WATCHDOG=0`), `xfce4-power-manager.xml` (sin doble ícono de batería + DPMS/brillo en batería), nuevo `xfce4-desktop.xml` (iconos Equipo/Papelera/USB), `uca.xml` (`sh -c` para copiar ruta con pipe), `StartupNotify=false` en las 11 apps Tkinter, `whiskermenu-1.rc` (`search-actions=2`), soporte DST (`zoneinfo`) en `calendario_hebreo.py`, cálculo SHA-256 en hilo separado y mejoras en `herramientas_archivos.py`, `paquetes_offline.py`, `rescate_discos.py`, `whitelist_manager.py` (cache + debounce en Bloqueados Recientes).
  - **Asistente Local Offline (`Win + A`):** corregido crash multi-hilo SQLite (`check_same_thread=False` + `threading.Lock`), corregido lanzamiento de Lista Blanca con `pkexec` en `asistente_local.py`, resumen de `.docx`/`.odt`/`.epub`, soporte `wifi_control`/`brightness`/`open_app` ("abrir ..."), fecha hebrea/Zmanim viva en respuestas e impresoras/escáner en base de conocimiento.
- **Verificación:** `python -m unittest discover -s tests -v` (44/44 OK, incluyendo no-CRLF, validación de referencias `install_file`, invariantes de seguridad/UX, concurrencia SQLite y aislamiento HTTP de `compartir_wifi.py`) y pruebas CLI de `estado_sistema.py`, `calendario_hebreo.py`, `asistente_local.py` y `whitelist_core.py`.
- **Pendiente para Sesión 8:** Comenzar **Fase 0** (VM de pruebas Debian 13 con 2048 MB de RAM) y correr `install.sh` + `tests/verify.sh` para validar y depurar en vivo.

### Sesión 8 — 2026-12-07 (PC)
- **Resumen:** Creación de la VM de pruebas **Fase 0** en VirtualBox (`Linux-liviano-Debian13`, `2048 MB` RAM, 2 CPUs, 30 GB VDI, `debian-13.8.0-amd64-netinst.iso`) con instalación desatendida mínima (`standard` + `openssh-server`, `usuario` sin `sudo`), snapshots **`00-debian-limpio`** y **`05-pre-seguridad`**, y ejecución completa de las **Fases 01 a 07** + **`tests/verify.sh`** con depuración de bugs reales detectados en vivo:
  - **Bug crítico en `config/squid.conf`:** `http_access deny to_localhost` antes de `blocklist`/`whitelist` forzaba una resolución DNS (con timeout de ~30 s) antes de rechazar dominios bloqueados o no permitidos. Reordenado para evaluar `!localnet`, `!Safe_ports`, `CONNECT !SSL_ports`, `blocklist`, `blocklist_regex` y `!whitelist !whitelist_regex` antes de `to_localhost`, bajando los bloqueos `403` de `30 s` a **`0,25 s`** sin perder protección anti-SSRF.
  - **Fix de `$PATH` en `lib/common.sh` y `tests/verify.sh`:** agregado `/usr/local/sbin:/usr/sbin:/sbin` al `PATH` para que `sshd`, `zramctl`, `smartctl` y herramientas administrativas funcionen incluso al escalar con `su -c` sin guion (`-`).
  - **Manejo limpio de red en `scripts/04-hardware-conectividad.sh`:** captura de respuesta vacía/inválida en `install_github_deb` para evitar `JSONDecodeError` si `curl` falla, y desactivación del autostart residente de `print-applet.desktop` y `blueman.desktop` (~100 MB menos de RAM en reposo, manteniendo Impresoras y Bluetooth disponibles desde el menú Inicio).
  - **Correcciones en `tests/verify.sh`:** uso de `%{http_connect}` para validar HTTP `403` de Squid en túneles `CONNECT` HTTPS, lectura de `sshd -T` en variable para evitar `SIGPIPE` (`141`) con `set -o pipefail`, tolerancia a ausencia de hardware Bluetooth (`/sys/class/bluetooth/hci*`) y umbral de RAM en reposo (`<= 480 MB` PASS / `<= 650 MB` WARN; medido en reposo tras reset: **463 MB** usados / **1510 MB** disponibles).
- **Verificación:**
  - En VM Debian 13: `bash tests/verify.sh usuario` → **`94 PASS | 26 WARN | 0 FAIL`** (exit `0`).
  - En local: `python -m unittest discover -s tests -v` → **44/44 OK**.
- **Pendiente para Sesión 9:** Pruebas interactivas en la GUI de la VM (Firefox ESR, Gestor de Lista Blanca vía `pkexec`, atajos Windows, Asistente Local `Win + A`, GRUB) y posterior despliegue en la notebook real.

### Sesión 9 — 2026-12-07 (PC)
- **Resumen:** Creación de imagen portable USB persistente completa (`C:\VMs\linux-liviano-portable.img`, `9.5 GB` RAW auto-expandible) con arranque dual **UEFI Secure Boot ON + Legacy BIOS** y descarga offline de todos los paquetes externos bloqueados previamente en la VM (`SoftMaker FreeOffice 2024`, `uBlock Origin`, `Auto Tab Discard`, `LocalSend`, `open-quickshare`):
  - **Nuevo script `scripts/08-portable-usb.sh`:** configuración portable GPT (`EF02 bios_grub` + `EF00 ESP`, `pmbr_boot`), instalación dual `grub-pc-bin` + `grub-efi-amd64-signed` + `shim-signed` removible (`BOOTX64.EFI`, `grubx64.efi`, `mmx64.efi` firmados, sin `fbx64.efi`/`BOOTX64.CSV` para evitar loops o escritura NVRAM en equipos anfitriones), firmwares multi-hardware (`intel-microcode`, `amd64-microcode`, `firmware-iwlwifi`, `firmware-sof-signed`, `firmware-intel-graphics`, `firmware-amd-graphics`, `firmware-realtek`, `firmware-atheros`), `fstab` por UUID (`noatime,commit=60`, sin swap), `initramfs` con módulos USB, `journald` volátil y servicio de primer arranque `linux-liviano-growroot.service` (`growpart` + `resize2fs`) para expandir automáticamente la raíz al tamaño completo del pendrive.
  - **Fixes reales detectados durante la compilación:**
    - `lib/common.sh`: forzado `LC_ALL=C apt-cache policy` en `apt_pkg_available()` (bajo locale `es_AR.UTF-8` `apt-cache` imprimía `Candidato:` en vez de `Candidate:`, omitiendo paquetes opcionales).
    - `scripts/03-apps-productividad.sh` y `scripts/04-hardware-conectividad.sh`: soporte idempotente para `.xpi` y `.deb` pre-instalados offline (`FreeOffice`, `open-quickshare`, `LocalSend`).
- **Verificación:**
  - En imagen portable (`Linux-liviano-PortableBuild`): `bash tests/verify.sh usuario` → **`117 PASS | 3 WARN | 0 FAIL`** (RAM en reposo: **460 MB**; PASS explícito en `FreeOffice 2024`, `open-quickshare`, `LocalSend`, extensiones `.xpi`, Squid y nftables).
  - Pruebas reales de arranque sobre snapshot limpio: **UEFI con Microsoft Secure Boot activado** (OpenSSH + escritorio XFCE verificados por captura) y **Legacy BIOS** (OpenSSH + escritorio XFCE verificados por captura).
  - En local: `python -m unittest discover -s tests -v` → **44/44 OK**.
- **Pendiente para Sesión 10:** Probar el pendrive flasheado en la PC real vía `F12` (pruebas interactivas GUI, Wi-Fi/audio/atajos/Lista Blanca) y posterior despliegue en la notebook real.
