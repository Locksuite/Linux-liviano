# Linux Liviano — Debian 13 (`amd64`) Personalizado

Sistema operativo modular y reproducible sobre **Debian 13 "Trixie" Netinst (`amd64`)** diseñado para notebooks antiguas de 64 bits con procesador modesto y **~2 GB de RAM**.

## Características Principales

- **Consumo objetivo en reposo < 430 MB de RAM:** XFCE mínimo sin compositor de sombras (`xfwm4`), `systemd-zram-generator` (`zstd` al 100% de la RAM), `earlyoom` priorizando pestañas de navegador, `tlp` térmico/energético silencioso y `unattended-upgrades` únicamente para parches de seguridad.
- **Experiencia de un solo usuario tipo Windows:** inicio de sesión automático en cuenta estándar (sin `sudo`), barra inferior única de 38 px, Whisker Menu, atajos espejo (`Win`, `Win+U`, `Win+A`, `Win+E`, `Win+S`, `Win+F`, `Win+V`, `Win+L`, `Win+Flechas`, `Alt+Espacio`, `Impr Pant`, `Ctrl+Alt+Supr`).
- **Lista blanca de internet imposible de evadir desde la sesión diaria:**
  - `squid` local (`127.0.0.1:3128`) con caché en disco desactivada y página de bloqueo amigable en español.
  - `nftables` con política `drop` de salida externa para el usuario estándar (bloquea DNS externo, DoT, QUIC UDP/443 e IPs directas), manteniendo libre la red LAN (impresoras CUPS/Avahi, SSH/SFTP, LocalSend, Quick Share).
  - `firefox-esr` con políticas bloqueadas en `/etc/firefox/policies/policies.json` (`Proxy` bloqueado, `DNSOverHTTPS` desactivado, `uBlock Origin` y `Auto Tab Discard` pre-descargados offline).
  - `GRUB` con `superusers="admin"`, `password_pbkdf2`, `GRUB_DISABLE_RECOVERY="true"` y `--unrestricted` en entradas normales (arranca directo al escritorio pero pide clave al editar `e`/`c`).
  - **Gestor de Lista Blanca** en Python Tkinter lanzado por `pkexec` (`lxpolkit`) con pestaña de dominios permitidos, visor de bloqueados recientes (`TCP_DENIED`), perfiles en 1 clic, importación/exportación y validación atómica con rollback.
- **Productividad, hardware y desarrollo IA sin bloatware:** SoftMaker FreeOffice 2024 (`amd64`), Thunar + NTFS/exFAT/MTP, `qpdfview`, `viewnior`, `celluloid`/`mpv`, `mousepad`, `geany`, `mtpaint`/`drawing`, `fsearch`/`catfish`/`plocate`, `open-quickshare`, `LocalSend`, `openssh-server` solo LAN, `timeshift` estrictamente manual y entorno `~/mis-apps/`.

## Mejoras Adicionales de 0 MB de RAM en Reposo

- **Multi-Gen LRU (`tmpfiles-mglru.conf`):** activa MGLRU en el kernel Debian 13 (6.12+) para reducir tildes bajo presión de RAM.
- **Tope de `journald` (`10-lowspace.conf`):** limita logs en `/run/log/journal` a 16 MB en RAM y 50 MB en disco.
- **Microcódigo CPU automático:** instala `intel-microcode` o `amd64-microcode` según el procesador detectado.
- **NetworkManager sin sondeos externos (`20-no-connectivity-check.conf`):** evita el ícono `?` falso en Wi-Fi bajo lista blanca.
- **Bluetooth apagado al inicio (`AutoEnable=false`):** 0 consumo de radio/batería hasta activarlo manualmente.
- **Touchpad listo en Xorg (`30-touchpad.conf`):** tapping, scroll con dos dedos y desactivación al escribir.
- **Firefox ESR optimizado para 2 GB:** fuentes compatibles con MS Office (`carlito`/`caladea`/`liberation`), `browser.ml.chat.enabled=false` (sin barra lateral de IA local pesada) y 2 procesos de contenido.
- **Estado del Sistema (`estado-sistema`):** app Tkinter/CLI bajo demanda con RAM, zRAM, temperatura, batería, servicios, botón para copiar `sftp usuario@IP`, salud S.M.A.R.T., analizador de espacio y limpiador seguro.
- **Utilidades de 0% CPU en reposo y UI/UX estilo Windows:** **Centro de Utilidades (`Win + U`)**, **Asistente Local Offline (`Win + A`)**, **Buscador Avanzado (`Win + S`)** sobre `ripgrep`/`pdfgrep`/`fdfind`/`fdupes`/DOCX/ODT, **Conversor y Herramientas de Archivos** (`pandoc`, `qpdf`, `ocrmypdf`, `xournalpp`, `meld`, `mat2`, `exiftool`, `dos2unix`/`recode`, `jpegoptim`/`optipng`), **Calendario Hebreo y Zmanim offline**, **Centro Wi-Fi y Lector/Creador QR** (`qrencode` + `zbar-tools`), **Rescate y Discos** (`gnome-disks`, `grsync`, `testdisk`/`photorec`, `gddrescue`, `partclone`, `hardinfo2`), **Paquetes Sin Internet** (`apt-offline` + `.deb`), **Zim**, **Qalculate!** offline, **Gnumeric**, **SimpleScreenRecorder**, **KeePassXC** (2FA/TOTP), selector `Win + .`, OCR (`Win + Shift + T`), `pdfarranger`, escáner (`simple-scan`), impresora PDF, `tumbler.rc` optimizado y `noatime` en disco.

---

## Estructura del Repositorio

```text
Linux-liviano/
├── install.sh                    # Orquestador principal (fases 01 a 07 + verify)
├── lib/common.sh                 # Utilidades compartidas (logs, backups, apt)
├── config/                       # Plantillas de sistema y perfil XFCE estilo Windows
├── scripts/                      # Fases modulares 01 a 07 (idempotentes)
├── panel-whitelist/              # Gestor gráfico Python + núcleo atómico Squid
├── tools/                        # Herramientas de 0 MB en reposo (estado-sistema, sha256-check)
├── templates/mis-apps/           # Guía IA, generador crear-app.sh y app ejemplo Tkinter
├── docs/
│   ├── GUIA_INSTALACION_DESDE_CERO.md # Guía paso a paso (pendrive vacío + otra PC)
│   └── MANUAL_USUARIO.md         # Guía rápida para el usuario final
└── tests/                        # verify.sh (post-instalación) + pruebas unitarias locales
```

---

## Instalación Rápida (Pendrive Vacío + Otra PC)

Si empezás de cero con un pendrive vacío y otra PC con internet, seguí la **[Guía Completa de Instalación desde Cero](docs/GUIA_INSTALACION_DESDE_CERO.md)** (incluye crear el pendrive portable 100% offline con instalador gráfico, grabar con Rufus, instalar en 4 clics y Modo Video Seguro para PCs viejas).

## Prueba Segura en Máquina Virtual (Recomendado)

1. Crear una VM `x86_64` con **2048 MB de RAM**, **2 núcleos CPU** y **30 GB** de disco.
2. Instalar **Debian 13 Netinst (`amd64`)** oficial. En `tasksel`, **desmarcar todo entorno de escritorio** y dejar solo *Utilidades estándar del sistema*.
3. Definir contraseña fuerte para `root` y crear un usuario estándar (ej. `usuario`).
4. Guardar Snapshot `00-debian-limpio`.
5. Iniciar sesión como `root` (`su -`), copiar el repositorio y ejecutar las fases o el instalador:
   ```bash
   # Opcional: ejecutar fases 01..05, tomar Snapshot 05-pre-seguridad, y luego correr 06..07
   bash install.sh usuario
   ```
6. Al reiniciar, verificar el sistema completo como `root`:
   ```bash
   bash tests/verify.sh usuario
   ```

## Pruebas Automáticas del Repositorio (en cualquier entorno)

```bash
python3 -m unittest discover -s tests -v
python3 tools/estado_sistema.py --cli
```
