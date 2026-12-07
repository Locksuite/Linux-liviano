# Manual Rápido de Uso — Linux Liviano (Debian 13)

Esta notebook está configurada para sentirse familiar como Windows, consumir menos de 450 MB de RAM al iniciar y proteger el acceso a internet mediante lista blanca.

---

## 1. Atajos de Teclado (estilo Windows)

| Atajo | Acción |
|---|---|
| `Win` (Super) o `Ctrl + Esc` | Abre el menú **Inicio** con buscador inmediato |
| `Win + E` | Abre el explorador de archivos (**Thunar**) |
| `Win + V` | Abre el historial del portapapeles (**Clipman**) |
| `Win + L` | Bloquea la pantalla al instante |
| `Win + D` | Muestra/oculta el escritorio |
| `Win + Flecha Izq / Der` | Acopla la ventana a mitad de pantalla (Aero Snap) |
| `Win + Flecha Arriba / Abajo` | Maximiza o minimiza la ventana actual |
| `Alt + Espacio` o `Win + R` | Lanzador rápido de programas |
| `Win + F` | Buscador instantáneo de archivos en toda la PC (**FSearch**) |
| `Impr Pant` | Captura de pantalla |
| `Shift + Impr Pant` | Captura de una zona seleccionada |
| `Ctrl + Alt + Supr` o `Ctrl + Shift + Esc` | Administrador de tareas (ver CPU/RAM o cerrar una app trabada) |
| `Alt + Tab` / `Alt + F4` | Cambiar de ventana / Cerrar ventana |

---

## 2. Cómo Habilitar Sitios en la Lista Blanca

1. Abrí **Inicio → Gestor de Lista Blanca**.
2. Ingresá la **contraseña secreta de administrador (`root`)**.
3. Para agregar un sitio nuevo:
   - En la pestaña **1. Dominios permitidos**, escribí el dominio (ej. `wikipedia.org`) dejando tildado **Incluir subdominios** y tocá **Agregar** → **Guardar y aplicar cambios**.
4. Si un sitio aprobado carga roto (sin imágenes o estilos):
   - Abrí la pestaña **2. Bloqueados recientemente** y tocá **Actualizar registro**.
   - Ahí aparecen los subdominios o CDNs que Squid bloqueó en los últimos intentos.
   - Seleccionalos y tocá **Permitir (.dominio + subdominios) y aplicar**.
5. En la pestaña **3. Perfiles, Pruebas y Respaldo** tenés botones de 1 clic para paquetes populares (Wikipedia, GitHub, ChatGPT, Claude, Google Docs, etc.) y exportación de respaldo.

---

## 3. Pasar Archivos Sin Cables

- **Quick Share (Android ↔ Notebook):** abrí **Open QuickShare** desde el menú Inicio (no corre en segundo plano para ahorrar RAM). También podés hacer clic derecho sobre cualquier archivo en Thunar → **Enviar por Quick Share**.
- **LocalSend (Android / iPhone / Windows ↔ Notebook):** abrí **LocalSend** desde el menú Inicio en ambos dispositivos conectados al mismo Wi-Fi.
- **Desde otra PC por SSH/SFTP:** abrí **Inicio → Estado del Sistema**, copiá el comando `sftp usuario@IP` y conectate con WinSCP, FileZilla o terminal en la misma red Wi-Fi.

---

## 4. Herramientas Extras de 0 MB en Reposo

- **Estado del Sistema:** muestra RAM real, compresión zRAM, disco libre, temperatura de CPU, batería, IP LAN y el semáforo de servicios.
- **Clic derecho en Thunar:** *Abrir terminal aquí*, *Buscar archivos aquí (Catfish)*, *Copiar ruta*, *Enviar por Quick Share* y *Calcular huella SHA-256*.
- **Programas propios en `~/mis-apps/`:** usá `~/mis-apps/crear-app.sh <nombre>` para crear apps livianas en Python Tkinter o web local (`127.0.0.1`) sin permisos `root`.

---

## 5. Respaldos y Recuperación

- **Antes de un cambio grande:** abrí **Timeshift** desde el menú Inicio (pedirá contraseña `root`) y tocá **Crear** para guardar un punto de restauración manual en modo RSYNC. No hace copias automáticas para no gastar RAM ni llenar el disco.
- **En caso de emergencia en el arranque:** si necesitás editar parámetros de **GRUB**, presioná `e` en el menú de arranque e ingresá el usuario `admin` y la contraseña secreta de administrador.
- **Recomendación física adicional:** configurá también una contraseña de supervisor en el BIOS/UEFI de la notebook y desactivá el arranque libre desde USB.
