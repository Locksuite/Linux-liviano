# Manual Rápido de Uso — Linux Liviano (Debian 13)

Esta notebook está configurada para sentirse familiar como Windows, consumir menos de 450 MB de RAM al iniciar y proteger el acceso a internet mediante lista blanca.

---

## 1. Atajos de Teclado (estilo Windows)

| Atajo | Acción |
|---|---|
| `Win` (Super) o `Ctrl + Esc` | Abre el menú **Inicio** con buscador inmediato |
| `Win + A` | Abre el **Asistente Local Offline** (0 MB en reposo) |
| `Win + E` | Abre el explorador de archivos (**Thunar**) |
| `Win + V` | Abre el historial del portapapeles (**Clipman**) |
| `Win + L` | Bloquea la pantalla al instante |
| `Win + D` | Muestra/oculta el escritorio |
| `Win + Flecha Izq / Der` | Acopla la ventana a mitad de pantalla (Aero Snap) |
| `Win + Flecha Arriba / Abajo` | Maximiza o minimiza la ventana actual |
| `Alt + Espacio` o `Win + R` | Lanzador rápido de programas |
| `Win + F` | Buscador instantáneo de archivos en toda la PC (**FSearch**) |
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
3. **Servicios preconfigurados en 1 clic:** en la sección **📋 Lista Blanca** tenés 25 tarjetas listas (Gmail, Google Drive, Docs, Photos, Meet, Traductor, Zoom, Sefaria, HebrewBooks, AlHaTorah, Kol Halashon, Otzar, Hebcal, MyZmanim, Prog, Mitmachim, Kore, JDN, Mercado Pago, ARCA, Mi Argentina, etc.). Tocá **Permitir ...** (y luego **Abrir ↗** para entrar directo sin pasar por portadas bloqueadas) o **Bloquear ...** según necesites. El buscador de Google y Gemini siguen bloqueados por el **Bloqueo fijo**.
4. **Agregar un dominio manual:** tocá **+ Agregar Dominio**, escribí la URL o patrón (`ejemplo.com`, `*.ejemplo.com`, `=www.ejemplo.com`) y elegí el paquete de destino (ej. `Personalizados`).
5. **Si un sitio aprobado carga roto (sin imágenes o estilos):**
   - Abrí **🔍 Bloqueados Recientes**, elegí la ventana **Últimos 30 seg** y tocá **Actualizar registro**.
   - Verás los dominios bloqueados con una nota explicativa si son publicidad, buscador o CDN necesarios; tocá **✓ Permitir** o **Exacto**.
6. En **⚙️ Configuración** podés probar si una URL está permitida o bloqueada, exportar/importar respaldos `.json` o `.txt`, restaurar paquetes de fábrica y ver el registro de cambios.

---

## 3. Pasar Archivos Sin Cables

- **Quick Share (Android ↔ Notebook):** abrí **Open QuickShare** desde el menú Inicio (no corre en segundo plano para ahorrar RAM). También podés hacer clic derecho sobre cualquier archivo en Thunar → **Enviar por Quick Share**.
- **LocalSend (Android / iPhone / Windows ↔ Notebook):** abrí **LocalSend** desde el menú Inicio en ambos dispositivos conectados al mismo Wi-Fi.
- **Compartir por Wi-Fi con QR (sin instalar apps en el celular):** hacé clic derecho sobre cualquier carpeta o archivo → **Compartir por Wi-Fi (QR)** (o abrí **Inicio → Compartir por Wi-Fi y QR**). Se abre solo mientras la ventana está abierta y permite también generar códigos QR offline.
- **Desde otra PC por SSH/SFTP:** abrí **Inicio → Estado del Sistema**, copiá el comando `sftp usuario@IP` y conectate con WinSCP, FileZilla o terminal en la misma red Wi-Fi.

---

## 4. Herramientas Extras de 0 MB en Reposo

- **Estado del Sistema:** muestra RAM real, compresión zRAM, disco libre, temperatura de CPU, batería, IP LAN y el semáforo de servicios. Incluye botones bajo demanda para **Salud SMART** (ver estado del disco con clave `root`), **Analizar Disco** (`baobab`/`ncdu`) y **Liberar Espacio** (miniaturas, papelera y caché APT).
- **Asistente Local Offline (`Win + A` o Inicio → Asistente Local):** ayuda interactiva sin internet ni consumo en reposo (`0 MB` cerrado, `~20 MB` en uso). Busca archivos por nombre/fecha/contenido, detecta archivos pesados y duplicados, ordena carpetas con vista previa y botón **Deshacer**, cambia a modo oscuro/claro o letra grande en XFCE, diagnostica por qué la PC está lenta, hace cálculos/conversiones, guarda notas rápidas y genera resúmenes extractivos de TXT/PDF.
- **Clic derecho en Thunar:** *Abrir terminal aquí*, *Buscar archivos aquí (Catfish)*, *Copiar ruta*, *Enviar por Quick Share*, *Calcular huella SHA-256*, *Extraer texto (OCR) al portapapeles*, *Unir PDFs seleccionados*, *Comprimir PDF (liviano)*, *Redimensionar / convertir imagen*, *Extraer audio de video (MP3)*, *Comprimir video para enviar* y *Compartir por Wi-Fi (QR)*.
- **PDFs, libros, escáner y contraseñas offline:** **PDF Arranger** (unir/dividir/rotar páginas PDF sin internet), **Escáner de Documentos (`simple-scan`)**, impresora virtual **PDF (`CUPS-PDF`)**, visor `.djvu` / `.epub`, **KeePassXC** (gestor de contraseñas offline), **Cuentagotas (`gcolor3`)**, **Probar Cámara Web** y **ARandR** (proyector o segundo monitor).
- **Programas propios en `~/mis-apps/`:** usá `~/mis-apps/crear-app.sh <nombre>` para crear apps livianas en Python Tkinter o web local (`127.0.0.1`) sin permisos `root`.

---

## 5. Respaldos y Recuperación

- **Antes de un cambio grande:** abrí **Timeshift** desde el menú Inicio (pedirá contraseña `root`) y tocá **Crear** para guardar un punto de restauración manual en modo RSYNC. No hace copias automáticas para no gastar RAM ni llenar el disco.
- **En caso de emergencia en el arranque:** si necesitás editar parámetros de **GRUB**, presioná `e` en el menú de arranque e ingresá el usuario `admin` y la contraseña secreta de administrador.
- **Recomendación física adicional:** configurá también una contraseña de supervisor en el BIOS/UEFI de la notebook y desactivá el arranque libre desde USB.
