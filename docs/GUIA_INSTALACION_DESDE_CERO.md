# Guía Completa de Instalación desde Cero (Pendrive Vacío + Otra PC)

Esta guía está pensada para **cualquier persona**, aunque nunca haya instalado Linux. Explica paso a paso qué hacer si tenés un **pendrive vacío** y **otra PC con internet** para preparar e instalar **Linux-liviano** en la computadora destino.

---

## 0. Qué necesitás antes de empezar

- **1 pendrive vacío de al menos 16 GB** (puede ser 16, 32 o 64 GB). **Atención:** todo lo que tenga adentro se va a borrar.
- **Otra PC con internet** (Windows o Linux) para preparar el pendrive una sola vez.
- **La PC destino** (la que querés revivir) debe ser de **64 bits (`amd64`)**. Casi todas las notebooks y PCs fabricadas desde 2008 en adelante lo son.
- **Copia de seguridad** de cualquier archivo personal que quieras conservar de la PC destino, porque al instalar en el disco interno se borra lo que había en ese disco.

---

## 1. Elegí tu camino (resumen rápido)

| Situación | Camino recomendado | Tiempo estimado |
|---|---|---|
| **Ya tenés el archivo `linux-liviano-portable.img`** (actualizado a la versión con instalador offline) | **Camino A:** Grabarlo en el pendrive con Rufus e instalar en 4 clics. | ~5–10 min |
| **Empezás de cero y querés un pendrive instalador 100% offline reutilizable** (para instalar en 1 o varias PCs sin comandos ni internet) | **Camino B (Recomendado):** Fabricar la imagen portable una sola vez con VirtualBox, grabarla al pendrive y usar el asistente gráfico en la PC destino. | ~35–50 min la 1.ª vez; luego ~10 min por PC |
| **No querés usar VirtualBox y solo vas a instalar en 1 PC que sí puede conectarse a internet** | **Camino C:** Grabar Debian 13 Netinst en el pendrive, instalar la base mínima y correr 1 comando (`bash install.sh`). | ~30–40 min |

> **Tip:** Si ya tenés un pendrive o `.img` **viejo** (creado antes del instalador offline), mirá la sección [Cómo actualizar un pendrive existente](#cómo-actualizar-un-pendrive-existente) al final de esta guía en lugar de rehacer todo desde cero.

---

## 2. Camino A — Ya tengo el archivo `linux-liviano-portable.img`

Si ya te pasaron (o ya tenés guardado) el archivo **`linux-liviano-portable.img`** actualizado:

### En Windows (con Rufus)
1. Descargá y abrí **Rufus** (versión portable, no requiere instalación) desde [rufus.ie](https://rufus.ie/).
2. Conectá el pendrive vacío.
3. En **Dispositivo**, elegí tu pendrive *(revisá bien el tamaño para no equivocarte de disco)*.
4. Hacé clic en **SELECCIONAR** y elegí el archivo `linux-liviano-portable.img`.
5. Hacé clic en **EMPEZAR** y aceptá el aviso de que se borrarán los datos del pendrive.
6. Esperá hasta que la barra verde diga **PREPARADO** y cerrá Rufus.

### En Linux (con `dd` o la app Discos)
- **Opción gráfica (más fácil):** abrí **Discos (`gnome-disks`)** → elegí tu pendrive → menú `⋮` → **Restaurar imagen de disco…** → elegí `linux-liviano-portable.img` → **Iniciar restauración**.
- **Opción por terminal:** reemplazá `/dev/sdX` por el disco real de tu pendrive (verificalo antes con `lsblk`):
  ```bash
  sudo dd if=linux-liviano-portable.img of=/dev/sdX bs=4M status=progress conv=fsync
  sync
  ```

Una vez terminado, saltá directo al **[Paso Final: Instalar en la PC destino](#5-paso-final--instalar-en-la-pc-destino-100-offline-4-clics)**.

---

## 3. Camino B (Recomendado) — Fabricar el pendrive instalador 100% offline desde cero

Este camino se hace **una sola vez** en tu PC con internet. El resultado es un **pendrive portable reutilizable** que arranca tanto en PCs viejas (**Legacy BIOS**) como en PCs nuevas (**UEFI con Secure Boot activado**) y trae el botón gráfico **«Instalar Linux-liviano en esta PC»** que funciona **sin internet y sin escribir comandos**.

### Paso B1 — Descargar lo necesario en la PC con internet
1. **VirtualBox** desde [virtualbox.org](https://www.virtualbox.org/).
2. **Debian 13 "Trixie" Netinst (`amd64`)** (archivo `.iso`) desde [debian.org/distrib/netinst](https://www.debian.org/distrib/netinst).
3. **Rufus** (si usás Windows) desde [rufus.ie](https://rufus.ie/).

### Paso B2 — Crear una máquina virtual (VM) en VirtualBox
1. Abrí VirtualBox → **Nueva**:
   - **Nombre:** `Linux-liviano-PortableBuild`
   - **Tipo:** `Linux` / **Versión:** `Debian (64-bit)`
   - **Imagen ISO:** elegí el archivo `debian-13-amd64-netinst.iso` que descargaste.
   - **Marcá «Omitir instalación desatendida»** *(importante para elegir bien las particiones)*.
2. **Hardware:**
   - **Memoria base:** `2048 MB` (2 GB)
   - **Procesadores:** `2` CPUs
   - **Activá EFI:** en la configuración de la VM → **Sistema → Placa base → marcá «Habilitar EFI (solo sistemas operativos especiales)»**.
3. **Disco duro virtual:**
   - Crear un disco virtual nuevo en formato **VDI** (tamaño asignado dinámicamente) de **`12 GB`** *(mínimo `10 GB`; luego al grabarlo en un pendrive de 16/32/64 GB, se expande solo en el primer arranque)*.

### Paso B3 — Instalar Debian 13 mínimo con particionado GPT manual
Iniciá la VM, elegí **Install** (o Graphical install) y seguí los pasos normales (idioma Español, teclado Latinoamérica, usuario y contraseñas):

- **Contraseña de `root` (administrador):** elegí una contraseña fácil de recordar para armar el pendrive *(después, al instalar en cada PC destino, vas a poder definir la contraseña definitiva)*.
- **Usuario común:** crealo con el nombre **`usuario`**.

> **Nota para notebooks muy viejas (2006–2009, ej. Compaq Presario F500 / PhoenixBIOS 4.0):** la imagen oficial de **GitHub Releases** ya viene en formato **MBR (`dos`) + partición EFI `0xEF`** (256 MiB FAT32 desde 1 MiB + `ext4` `0x83` activa) para evitar cuelgues en el POST con GPT Protective MBR (`0xEE`) y seguir arrancando también en PCs modernas con UEFI Secure Boot.
>
> **Paso clave — Particionado de discos (elegir «Manual»):**
> Para el camino manual en VM podés usar **GPT** (`EF02` 2 MB + `EF00` 256 MB + `ext4 /`) o **MBR (`dos`)** (`256 MB` FAT32 tipo `0xEF` desde 1 MiB + `ext4 /` activa) si la PC destino se cuelga con GPT en el POST:
>
> 1. **`2 MB`** — Usar como: **Área de arranque reservada para BIOS** (`EF02` / `bios_grub`). *(Solo necesario en GPT; en MBR queda libre el primer MiB automáticamente.)*
> 2. **`256 MB`** — Usar como: **Partición del sistema EFI** (`EF00` / `0xEF` FAT32, punto de montaje `/boot/efi`).
> 3. **Todo el espacio restante** — Usar como: **Sistema de ficheros ext4 transaccional**, punto de montaje **`/`**.
>
> Confirmá el particionado y aceptá continuar **sin espacio de intercambio (swap)** *(Linux-liviano usa memoria comprimida `zRAM` en su lugar)*.

- **Selección de programas (`tasksel`):**
  - **DESMARCÁ todos los entornos de escritorio** (`Debian desktop environment`, `GNOME`, `Xfce`, etc.).
  - Dejá marcada **únicamente** la opción **`Utilidades estándar del sistema`**.
- Finalizá la instalación y reiniciá la VM (si vuelve a arrancar la ISO, cerrala y quitá la ISO desde VirtualBox → Almacenamiento).

### Paso B4 — Instalar Linux-liviano y convertirlo en imagen portable
Iniciá sesión en la VM (pantalla negra de texto) con el usuario `usuario` y su contraseña. Luego ejecutá estos comandos uno por uno:

```bash
su -
apt-get update && apt-get install -y git ca-certificates
git clone https://github.com/Locksuite/Linux-liviano.git /root/Linux-liviano
cd /root/Linux-liviano
bash install.sh usuario
bash scripts/08-portable-usb.sh
bash tests/verify.sh usuario
systemctl poweroff
```

- Cuando corras `su -`, te pide la contraseña de `root` que creaste en el paso anterior.
- `bash install.sh usuario` descarga y configura todo el sistema liviano (puede tardar 15–25 minutos según tu internet).
- `bash scripts/08-portable-usb.sh` prepara el arranque dual UEFI Secure Boot + BIOS, los firmwares multi-hardware, la auto-expansión del pendrive, el **Modo Video Seguro** y el asistente gráfico **«Instalar Linux-liviano en esta PC»**.
- `bash tests/verify.sh usuario` revisa que todo haya quedado bien (**debe terminar con `0 FAIL`**).
- `systemctl poweroff` apaga la VM de forma segura.

### Paso B5 — Convertir el disco virtual `.vdi` a `.img` y grabarlo en el pendrive
En tu **PC con Windows**, abrí PowerShell o Símbolo del sistema (reemplazá la ruta del `.vdi` por la real de tu VM, que suele estar en `C:\Users\TU_USUARIO\VirtualBox VMs\Linux-liviano-PortableBuild\`):

```powershell
"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" clonemedium disk "C:\ruta\a\tu-disco.vdi" "C:\VMs\linux-liviano-portable.img" --format RAW
```

*(En Linux el comando equivalente es `VBoxManage clonemedium disk ~/VirtualBox\ VMs/Linux-liviano-PortableBuild/Linux-liviano-PortableBuild.vdi ~/linux-liviano-portable.img --format RAW`).*

Una vez creado **`linux-liviano-portable.img`**, grabalo en tu pendrive vacío siguiendo exactamente los pasos de **[Camino A](#2-camino-a--ya-tengo-el-archivo-linux-liviano-portableimg)** (Rufus en Windows o Discos/`dd` en Linux).

¡Listo! Ya tenés tu **pendrive instalador 100% offline** reutilizable para todas las PCs que quieras. Ahora seguí el **[Paso Final](#5-paso-final--instalar-en-la-pc-destino-100-offline-4-clics)**.

---

## 4. Camino C — Alternativa directa sin VirtualBox (1 sola PC con internet)

Si preferís no instalar VirtualBox y la PC destino puede conectarse a internet durante la instalación (por cable Ethernet o anclaje USB del celular):

1. Descargá la ISO oficial **Debian 13 "Trixie" Netinst (`amd64`)** desde [debian.org/distrib/netinst](https://www.debian.org/distrib/netinst).
2. Grabala en el pendrive vacío usando **Rufus** (Windows) o **Discos/`dd`** (Linux).
3. Arrancá la PC destino desde el pendrive (`F12`, `F9`, `Esc` o `F2`) e instalá Debian 13 mínimo:
   - Elegí particionado **Guiado - utilizar todo el disco** (si no te interesa conservar lo que hay).
   - Creá una contraseña fuerte para **`root`** y un usuario cotidiano (ej. `usuario` o `administrador`).
   - En `tasksel`, **desmarcá todos los escritorios** y dejá solo **`Utilidades estándar del sistema`**.
4. Reiniciá, sacá el pendrive, iniciá sesión en la consola con tu usuario y pasá a `root` con `su -`.
5. **Si no tenés cable Ethernet** y usás internet desde tu celular por **anclaje de red USB**:
   ```bash
   ip -br link        # mirá el nombre completo que empieza con enx...
   dhcpcd enx...      # reemplazá enx... por ese nombre exacto
   ```
   *(Si en el instalador no había red, asegurá también los repositorios `trixie main contrib non-free non-free-firmware` en `/etc/apt/sources.list`).*
6. Descargá y ejecutá el instalador:
   ```bash
   apt-get update && apt-get install -y git ca-certificates
   git clone https://github.com/Locksuite/Linux-liviano.git /root/Linux-liviano
   cd /root/Linux-liviano
   bash install.sh TU_USUARIO
   ```
   *(Reemplazá `TU_USUARIO` por el nombre exacto que creaste, por ejemplo `usuario` o `administrador`. Desde la v1.17, el script detecta automáticamente GPUs NVIDIA antiguas y aplica `nouveau.modeset=0`).*
7. Al terminar (`0 FAIL` en `verify.sh`), reiniciá con `systemctl reboot`.

---

## 5. Paso Final — Instalar en la PC destino (100% offline, 4 clics)

Este paso aplica para los **Caminos A y B** (con el pendrive portable listo). No necesitás internet ni escribir ningún comando.

1. **Enchufá el pendrive** en la PC destino apagada, encendela y apretá enseguida la tecla de **menú de arranque** para elegir el **USB** (ver tabla de teclas por marca en la sección 7).
   - > **¿Pantalla con rayas, congelada o en negro?** En el menú de arranque (tenés 4 segundos), elegí con las flechas:
     > **«Linux-liviano (Modo Video Seguro — PCs viejas / NVIDIA)»**
     > *(Necesario en notebooks antiguas como la Compaq Presario F500 con GeForce Go 6100 / C51).*
2. **Ya en el escritorio**, hacé doble clic en **«Instalar Linux-liviano en esta PC»** (en el Escritorio o en el menú Inicio) e ingresá la contraseña **`root` del pendrive**.
3. En la ventana única elegí:
   - **Idioma, región y teclado** (por defecto: Argentina / `latam`).
   - **Disco interno destino** *(tu pendrive se oculta automáticamente para que sea imposible borrarlo por error)*.
   - **Nueva contraseña secreta de administrador** (se aplicará a `root`, al Gestor de Lista Blanca y a GRUB en la PC destino).
   - **Modo Video Seguro** *(se marca solo si el equipo tiene una GPU NVIDIA antigua que lo necesita)*.
4. Hacé clic en **Instalar en esta PC**, confirmá el aviso y esperá a que la barra llegue al **100%**.
5. Hacé clic en **Reiniciar ahora**. Cuando la pantalla se apague, **retirá el pendrive**. La PC ya arrancará sola desde su disco interno con todo instalado y configurado.

---

## 6. Qué hacer después de instalar (1 sola vez)

- **Crear tu primer punto de restauración:** abrí **Inicio → Timeshift** (pide clave `root`) y creá una copia manual en modo RSYNC *(no consume nada en segundo plano)*.
- **Proteger el arranque físico:** entrá al **BIOS/UEFI** de la notebook, poné una contraseña de supervisor y desactivá el arranque libre desde USB (así nadie puede saltear la lista blanca iniciando otro sistema desde un pendrive).
- **Cómo actualizar en el futuro (sin reinstalar):**
  - **Con internet:** **Inicio → Actualizar Linux-liviano** → **Buscar actualizaciones** → **Actualizar ahora**.
  - **Sin internet (por USB):** en una PC con el repo actualizado ejecutá `bash tools/linux_liviano_update.sh --export-bundle linux-liviano-update.tar.gz`, llevalo en un pendrive y elegí **Instalar desde USB (.tar.gz / .zip)**.
  - Tus archivos personales, tu lista blanca, tus contraseñas y tus apps en `~/mis-apps/` **se conservan intactos**.

---

## 7. Preguntas frecuentes y problemas comunes

### ¿Qué tecla abre el menú de arranque (Boot Menu)?
Apretala repetidamente apenas encendés la PC:

| Marca | Tecla de Boot Menu |
|---|---|
| **HP / Compaq** | `F9` o `Esc` |
| **Dell** | `F12` |
| **Lenovo / ThinkPad** | `F12` (o `Fn + F12` / botón Novo) |
| **Acer** | `F12` *(a veces hay que activarlo en BIOS)* |
| **Asus** | `Esc` o `F8` |
| **Toshiba / Samsung / Sony** | `F12` o `Esc` |
| **PC de escritorio (placa madre)** | `F8`, `F11` o `F12` |

### El pendrive no aparece en la lista de discos del instalador
Es intencional: el instalador **oculta y bloquea automáticamente el pendrive desde el que arrancaste** para evitar que te borres el instalador por accidente. Solo muestra discos internos válidos (de al menos 10 GB).

### En la PC destino la pantalla se ve con rayas o se congela al iniciar
Al encender desde el pendrive, elegí la opción de GRUB **«Linux-liviano (Modo Video Seguro — PCs viejas / NVIDIA)»**. Además, dentro del instalador gráfico dejá marcada la casilla **Modo Video Seguro** para que la PC instalada también arranque estable siempre.

### ¿El pendrive sirve también para usarlo como sistema portable sin instalar?
¡Sí! Mientras no ejecutes «Instalar Linux-liviano en esta PC», el pendrive es un sistema completo con persistencia que arranca en distintas PCs (UEFI Secure Boot y BIOS) y guarda tus cambios.

### Cómo actualizar un pendrive existente
Si ya tenés un pendrive viejo (anterior a la v1.17/v1.18) y querés sumarle el instalador gráfico offline, el **Modo Video Seguro** y el **Actualizador** sin rehacer todo desde cero:

1. Iniciá desde ese pendrive en una PC con internet (o abrí la VM `Linux-liviano-PortableBuild`).
2. Abrí una terminal y ejecutá:
   ```bash
   su -
   rm -rf /tmp/Linux-liviano
   git clone https://github.com/Locksuite/Linux-liviano.git /tmp/Linux-liviano
   bash /tmp/Linux-liviano/tools/linux_liviano_update.sh --from-dir /tmp/Linux-liviano
   bash /tmp/Linux-liviano/scripts/08-portable-usb.sh
   ```
3. Apagá normalmente (`systemctl poweroff`). Si lo hiciste en la VM, volvé a convertir el `.vdi` a `.img` y grabalo en el pendrive con Rufus.

---

> Para aprender a usar los atajos tipo Windows, el Gestor de Lista Blanca, el Asistente Local (`Win + A`), USB/CD/DVD y el resto de herramientas, consultá el [Manual de Usuario](./MANUAL_USUARIO.md).
