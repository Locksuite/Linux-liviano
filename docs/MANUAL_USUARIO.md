# Manual Rápido de Uso — Linux Liviano (Debian 13)

Esta notebook está configurada para sentirse familiar como Windows, consumir menos de 450 MB de RAM al iniciar y proteger el acceso a internet mediante lista blanca.

---

## 1. Atajos de Teclado (estilo Windows)

| Atajo | Acción |
|---|---|
| `Win` (Super) o `Ctrl + Esc` | Abre el menú **Inicio** con buscador inmediato |
| `Win + U` | Abre el **Centro de Utilidades** (todas las herramientas ordenadas por categoría) |
| `Win + A` | Abre el **Asistente Local Offline** (`0 MB` en reposo) |
| `Win + E` | Abre el explorador de archivos (**Thunar**) |
| `Win + I` | Abre la **Configuración del sistema** |
| `Win + F` | Buscador instantáneo por nombre (**FSearch**) |
| `Win + S` | **Buscador Avanzado** (texto dentro de PDFs/Word y archivos duplicados) |
| `Win + V` | Abre el historial del portapapeles (**Clipman**) |
| `Win + L` | Bloquea la pantalla al instante |
| `Win + D` | Muestra/oculta el escritorio |
| `Win + Flecha Izq / Der` | Acopla la ventana a mitad de pantalla (Aero Snap) |
| `Win + Flecha Arriba / Abajo` | Maximiza o minimiza la ventana actual |
| `Alt + Espacio` o `Win + R` | Lanzador rápido de programas |
| `Win + .` | Selector instantáneo de **Emojis y Símbolos** (`✓`, `→`, `₪`, `€`, etc.) |
| `Win + Shift + T` | **OCR de pantalla:** seleccioná un área y copia el texto al portapapeles |
| `Win + Alt + T` | Activa o desactiva el **Touchpad** al instante |
| `Win + +` | Lupa de pantalla (**xzoom**) |
| `Impr Pant` | Captura de pantalla |
| `Shift + Impr Pant` | Captura de una zona seleccionada |
| `Ctrl + Alt + Supr` o `Ctrl + Shift + Esc` | Administrador de tareas (ver CPU/RAM o cerrar una app trabada) |
| `Alt + Tab` / `Alt + F4` | Cambiar de ventana / Cerrar ventana |

---

## 2. Cómo Habilitar Sitios en la Lista Blanca (Estilo LockSuite)

1. Abrí **Inicio → LockSuite — Gestor de Lista Blanca**.
2. Ingresá la **contraseña secreta de administrador (`root`)**.
3. **Servicios preconfigurados en 1 clic:** en **Aplicaciones** ves tus páginas permitidas en tarjetas limpias estilo Material 3 (con **Abrir Mail si no está abierta la cuenta** para iniciar sesión en Google). Al abrir **⚙ Configuración → Aplicaciones y Dominios** tenés **26 tarjetas listas** (Gmail, Google Drive, Docs, Photos, Meet, Traductor, Zoom, Sefaria, HebrewBooks, AlHaTorah, Kol Halashon, Otzar, Hebcal, MyZmanim, Prog, Mitmachim, Kore, JDN, Emess/אמס, Mercado Pago, ARCA, Mi Argentina, etc.), además de **+ Permitir Dominio**, **+ Bloquear Dominio**, **Copia de Seguridad (.txt)** compatible con LockSuite Windows y la opción de **cambiar la contraseña de administración (`root`)** en **Sistema y Seguridad**. El buscador de Google, Gemini y YouTube siguen bloqueados por el **Bloqueo fijo**.
4. **Agregar un dominio manual:** en **⚙ Configuración → Aplicaciones y Dominios**, tocá **+ Permitir Dominio** (o **+ Bloquear Dominio** para prohibir un sitio), escribí la URL o patrón (`ejemplo.com`, `*.ejemplo.com`, `=www.ejemplo.com`) y elegí el paquete de destino (ej. `Personalizados`).
5. **Si un sitio aprobado carga roto (sin imágenes o estilos):**
   - Abrí **⚙ Configuración → Últimos Dominios Bloqueados**, elegí la ventana **Últimos 30 seg** y tocá **Actualizar**.
   - Verás los dominios bloqueados con una nota explicativa si son publicidad, buscador o CDN necesarios; tocá **✓ Permitir** o **Exacto**.
6. En **⚙ Configuración** podés probar si una URL está permitida o bloqueada, exportar/importar respaldos `.json` o `.txt`, restaurar paquetes de fábrica, cambiar la contraseña `root` y ver el registro de cambios.

---

## 3. Pasar Archivos Sin Cables

- **Quick Share (Android ↔ Notebook):** abrí **Open QuickShare** desde el menú Inicio (no corre en segundo plano para ahorrar RAM). También podés hacer clic derecho sobre cualquier archivo en Thunar → **Enviar por Quick Share**.
- **LocalSend (Android / iPhone / Windows ↔ Notebook):** abrí **LocalSend** desde el menú Inicio en ambos dispositivos conectados al mismo Wi-Fi.
- **Compartir por Wi-Fi y Centro QR (sin instalar apps en el celular):** hacé clic derecho sobre cualquier carpeta o archivo → **Compartir por Wi-Fi (QR)** (o abrí **Inicio → Compartir por Wi-Fi y QR**). Usa los puertos locales `8088–8090` (solo LAN, bloqueados desde internet). Además de compartir por navegador local, permite generar QRs (incluso de red Wi-Fi) y **leer códigos QR** desde la pantalla, una foto o la cámara (`zbar`).
- **Desde otra PC por SSH/SFTP:** abrí **Inicio → Estado del Sistema**, copiá el comando `sftp usuario@IP` y conectate con WinSCP, FileZilla o terminal en la misma red Wi-Fi.

---

## 4. Herramientas Extras de 0 MB en Reposo

- **Configurar Mouse y Touchpad (Inicio → Configurar Mouse y Touchpad):** 5 perfiles rápidos (**Windows Clásico**, **Más Rápido**, **Extra Rápido**, **Precisión / Suave**, **Normal**), deslizador de velocidad `libinput`, perfil plano sin aceleración, desplazamiento de rueda, velocidad de doble clic con caja de prueba, tamaño de cursor, clic al tocar en touchpad y botón para desactivarlo. Guarda la preferencia en `~/.config/linux-liviano/mouse.json` y se aplica sola al iniciar sesión sin consumir RAM en reposo.
- **Centro de Utilidades (`Win + U` o Inicio → Centro de Utilidades):** panel unificado estilo Windows con buscador y categorías para abrir cualquier herramienta sin recordar nombres técnicos.
- **Estado del Sistema:** muestra RAM real, zRAM, disco libre con barras visuales, temperatura de CPU, batería, IP LAN y servicios. Incluye acceso directo a **Salud PC**, **Salud SMART**, **Discos (`gnome-disks`)**, **Info Hardware (`hardinfo2`)**, **Analizar Disco (`baobab`/`ncdu`)** y **Liberar Espacio**.
- **Salud de la PC (Diagnóstico — Inicio → Salud de la PC):** chequeo integral de **0 MB al cerrar** que verifica si la notebook funciona bien, **horas de uso del disco y atributos S.M.A.R.T. estilo CrystalDisk** (con clave `root`, solo lectura, más errores críticos de hardware del arranque), **salud/desgaste de la batería y carga segura** (detecta cargador enchufado descargando, carga estancada, potencia/voltaje anómalo o batería caliente), **temperaturas, ventiladores y frenado térmico (throttling)** del CPU. Permite exportar o copiar un reporte `.txt`.
- **Asistente Local Offline (`Win + A` o Inicio → Asistente Local):** comprensión natural con tolerancia a errores y voseo, seguimiento contextual (`abrir el 1`, `y en documentos`, `ahora pesados`, `y mañana`), autocompletado (`Tab`) e historial (`↑/↓`). Busca archivos (incluidos `.docx`/`.odt`/`.epub`/`.xlsx`/`.pptx` y PDF, con búsqueda difusa y filtros de tamaño/fecha), detecta pesados/carpetas/duplicados, ordena carpetas con **Deshacer**, consulta en vivo la **Lista Blanca LockSuite** (solo lectura), **Calendario Hebreo/Shabat/Velas/Fiestas/Zmanim**, calcula **cuotas/IVA/unidades/fechas**, genera **contraseñas seguras**, lanza **temporizadores**, cambia **teclado Español/Hebreo**, diagnostica **red/zRAM/pendrives**, guarda/busca/borra notas, resume documentos y trae 50+ guías offline.
- **Buscador Avanzado y Duplicados (`Win + S`):** busca texto dentro de PDFs (`pdfgrep`), Word/ODT/EPUB y código (`ripgrep`), filtra por tamaño/extensión (`fdfind`) y envía copias repetidas (`fdupes`) a la **Papelera** con seguridad.
- **Conversor y Herramientas de Archivos (y clic derecho en Thunar):**
  - *Herramientas PDF:* anotar/firmar (**Xournal++**), reordenar/rotar (**PDF Arranger**), unir, comprimir, hacer PDF buscable (**OCRmyPDF**) y proteger/quitar clave (**qpdf**).
  - *Convertir y Limpiar:* convertir entre Word/ODT/EPUB/HTML/Markdown (**Pandoc**), comparar 2 archivos/carpetas (**Meld**), reducir/optimizar fotos (**PIL**, `jpegoptim`, `optipng`), limpiar metadatos privados (**MAT2**), ver EXIF (**ExifTool**), pasar textos Windows-1255/1252 a UTF-8 y verificar **SHA-256** con comparación visual.
- **Productividad y Offline diario:** **Calendario Hebreo y Zmanim** (fecha, Parashá, festividades y horarios solares 100% offline), **Zim** (cuaderno de notas estilo OneNote), **Qalculate!** (calculadora científica y unidades offline), **Gnumeric** (planilla CSV/XLS rápida), **KeePassXC** (contraseñas y códigos 2FA/TOTP offline), **SimpleScreenRecorder** (grabar pantalla), **Escáner (`simple-scan`)**, impresora PDF (`CUPS-PDF`), **SQLite Browser**, **GHex** y **ARandR**.
- **Programas propios en `~/mis-apps/`:** usá `~/mis-apps/crear-app.sh <nombre>` para crear apps livianas en Python Tkinter o web local (`127.0.0.1`) sin permisos `root`. *(Las apps `--tipo web` se abren con terminal para que el servidor local se detenga al cerrarla.)*

---

## 5. Pendrives USB, Discos CD/DVD, Respaldos y Paquetes Sin Internet

- **Pendrives USB y discos externos:** reconoce **FAT32**, **NTFS** (con opciones seguras `windows_names` vía `udisks2`) y **exFAT** y los monta/abre automáticamente en **Thunar** (sin ejecutar scripts automáticos por seguridad). Para desconectar de forma segura hacé clic derecho en el ícono del disco → **Expulsar**.
  - *Si un pendrive NTFS no abre en escritura:* suele ocurrir porque Windows dejó activado el **Inicio rápido** o no lo expulsó bien; podés repararlo como administrador con `ntfsfix -d /dev/sdX1` (reemplazando `sdX1` por la partición real).
  - *Particiones internas:* por seguridad, montar discos fijos internos en Thunar pide la clave `root`.
- **CD y DVD:** los discos de datos (ISO9660 y **UDF** mediante `udftools`) se montan automáticamente al insertarlos y el usuario pertenece a los grupos `cdrom`/`optical` (`eject` disponible). Para grabar CD/DVD está instalado **Xfburn**. Para **CD de audio** (con `libcdio-paranoia`) o **DVD de video**, abrí **Celluloid** (o usá `celluloid cdda://` / `celluloid dvd://`). *Nota:* los DVDs comerciales cifrados con CSS requieren instalar `libdvdcss2` aparte (no viene en los repositorios estándar de Debian).
- **Ahorro de batería y fluidez en HDD:** las tareas pesadas de mantenimiento (`apt-daily`, `fstrim`, `plocate`) corren únicamente conectadas a corriente **AC** con prioridad mínima de CPU/disco (`Nice=19`, `IOSchedulingClass=idle`), `plocate-updatedb.timer` queda desactivado por defecto, `cups-browsed` está desactivado, los discos mecánicos HDD usan el planificador **`bfq`** (sin tocar SSD/NVMe) y `commit=30` en `ext4`, y **TLP** aplica perfil equilibrado sin apagar el disco cada 60 s en batería.
- **Rescate de Archivos y Discos (Inicio → Rescate de Archivos y Discos):** acceso guiado a **Discos (`gnome-disks`)** para formatear USBs o grabar ISOs, **Grsync** para respaldos incrementales a disco externo, **Timeshift** manual y **PhotoRec / TestDisk** para recuperar archivos borrados o particiones (también incluye `ddrescue` y `partclone`).
- **Paquetes Sin Internet (Inicio → Paquetes Sin Internet (.deb)):** permite instalar archivos `.deb` guardados en `~/paquetes-offline/` o generar pedidos `.sig` con **`apt-offline`** para actualizar desde otra PC vía pendrive.
- **En caso de emergencia en el arranque:** si necesitás editar parámetros de **GRUB**, presioná `e` en el menú de arranque e ingresá el usuario `admin` y la contraseña secreta de administrador.
- **Recomendación física adicional:** configurá también una contraseña de supervisor en el BIOS/UEFI de la notebook y desactivá el arranque libre desde USB.

---

## 6. Instalar Linux-liviano en una PC desde el Pendrive (100% Sin Internet)

> **¿Preferís el paso a paso manual desde cero?** Consultá la [Guía Completa de Instalación desde Cero](./GUIA_INSTALACION_DESDE_CERO.md).

Descargá el archivo **`linux-liviano-usb-v*.img.xz`** desde **GitHub Releases** (`https://github.com/Locksuite/Linux-liviano/releases`) y grabalo en un pendrive de **16 GB o más** con **Rufus** (acepta `.img.xz` directo, sin descomprimir). Después podés instalar todo el sistema en cualquier PC/notebook `amd64` sin escribir comandos ni necesitar internet:

1. **Iniciá desde el pendrive** (tecla `F12`, `Esc`, `F9` o `F2` según la marca).
   - *Si la pantalla se ve con rayas o se congela (típico en notebooks viejas con NVIDIA GeForce Go 6100/C51):* elegí en el menú de arranque **«Linux-liviano (Modo Video Seguro - PCs viejas / NVIDIA)»**.
2. Ya en el escritorio, abrí **«Instalar Linux-liviano en esta PC»** desde el **Escritorio** o el menú Inicio e ingresá la clave `root` del pendrive (`linuxliviano` por defecto en el build automático).
3. En la ventana única elegí:
   - **Idioma, región y teclado** (por defecto Argentina / `latam`).
   - **Disco interno destino** (el pendrive queda oculto y protegido automáticamente).
   - **Contraseña secreta de administrador** (se aplica a `root`, Lista Blanca y GRUB).
   - **Modo Video Seguro** (se marca solo si detecta una GPU NVIDIA antigua).
4. Tocá **Instalar en esta PC**, confirmá y esperá a que la barra llegue al **100%**.
5. Hacé clic en **Reiniciar ahora**, retirá el pendrive cuando se apague la pantalla y la PC ya arrancará sola desde el disco interno con todo listo.

---

## 7. Actualizar Linux-liviano sin Reinstalar (GitHub o Pendrive USB)

No hace falta volver a formatear ni reinstalar cuando se agregan mejoras o correcciones al sistema:

- **Desde internet (en 1 clic):**
  1. Abrí **Inicio → Actualizar Linux-liviano** (o desde el **Centro de Utilidades**, `Win + U`) e ingresá tu clave de administrador (`root`).
  2. Tocá **Buscar actualizaciones** para ver la nueva versión y los últimos cambios.
  3. Opcionalmente marcá **Actualizar también paquetes de seguridad de Debian (APT)**.
  4. Tocá **Actualizar ahora** y esperá al **100%**.
- **Sin internet (por pendrive USB):**
  - En una PC con el repo actualizado generá un paquete limpio con:
    `bash tools/linux_liviano_update.sh --export-bundle linux-liviano-update.tar.gz`
  - Guardalo en un pendrive, abrí **Actualizar Linux-liviano** en la PC destino y tocá **Instalar desde USB (.tar.gz / .zip)**.
- **Qué se conserva intacto:** tus archivos personales, tu **lista blanca personalizada** (`config.json` solo suma los presets nuevos sin borrar los tuyos), tus contraseñas (`root` y GRUB), `fstab`, idioma/teclado/zona horaria, luz nocturna, ajustes de mouse y tus apps propias en `~/mis-apps/`. Antes de aplicar nada se guarda respaldo automático en `/var/backups/linux-liviano/pre-update-*` y se validan `squid`, `nftables` y `sshd` con **rollback automático** si algo fallara.


