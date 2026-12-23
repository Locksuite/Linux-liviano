# Bitácora de Instalación en PC Real — Compaq Presario F500

> [!IMPORTANT]
> **ESTADO: EN PROGRESO (pendiente de actualización final).**
> Este archivo documenta todo lo realizado desde que terminó la instalación base de Debian 13 en la notebook real, los problemas encontrados y cómo se fueron solucionando.
> **OBLIGATORIO:** una vez que la instalación de `Linux-liviano` finalice con éxito, **actualizar este archivo** completando la sección 4 (resultado de `tests/verify.sh`, consumo real de RAM con `free -m`, verificación gráfica con `nouveau.modeset=0`, Wi-Fi, Timeshift y bloqueo de BIOS/UEFI) y también actualizar [ARCHIVO_MAESTRO.md](../ARCHIVO_MAESTRO.md).

---

## 1. Datos del equipo y estado base

| Campo | Valor |
|---|---|
| **Notebook** | Compaq Presario F500 (`x86_64` / `amd64`) |
| **Placa de video** | `NVIDIA Corporation C51 [GeForce Go 6100] (rev a2)` (`00:05.0`) |
| **Sistema base instalado** | Debian GNU/Linux 13 "Trixie" (`Linux 6.12.122+deb13-amd64`), instalación mínima sin entorno de escritorio |
| **Usuario cotidiano** | `administrador` *(quedará con auto-login y sin `sudo`; `root` queda con contraseña secreta para administración)* |
| **Red disponible durante la instalación** | Sin cable Ethernet; internet provisto por celular vía **Anclaje de red USB** |

> **Contexto previo (durante el instalador de Debian):**
> Al no haber cable Ethernet, la autoconfiguración DHCP falló en el instalador de Debian Netinst. Se avanzó seleccionando **"No configurar la red en este momento"** para completar la instalación base mínima sin escritorio.

---

## 2. Cronología de lo realizado y soluciones aplicadas

### Paso 1 — Acceso inicial en consola (`tty1`)
- Se inició sesión como `administrador` en `tty1` y se pasó a superusuario con:
  ```bash
  su -
  ```

### Paso 2 — Problema 1: Sin internet al iniciar
- **Síntoma:** `ping -c 2 deb.debian.org` devolvió `Fallo temporal en la resolución del nombre`.
- **Causa:**
  - La instalación mínima de Debian no incluye NetworkManager, por lo que al conectar el celular por USB no levantaba la red automáticamente.
  - Aparecieron errores de puerto/descriptor USB en consola (`usb 1-2: device descriptor read/64, error -32` y `usb 1-1: device descriptor read/64, error -32`).
  - Al consultar `ip -br link`, la interfaz USB del celular (`enx369ae1b86491`, y tras reconectar `enx960fefd97790`) aparecía en estado `DOWN`.
  - Además, la tecla `Tab` no autocompletaba el nombre de la interfaz en la consola mínima (solo emitía sonido).
- **Solución:**
  - Se verificó con `ip -br link` el nombre completo de la interfaz USB del celular (`enx960fefd97790`).
  - Se ejecutó directamente:
    ```bash
    dhcpcd enx960fefd97790
    ```
  - Obtuvo concesión DHCP (`192.168.204.116`, puerta de enlace `192.168.204.195`) y quedó con conexión a internet activa. *(Los avisos `ps_bpf_recvmsg: Invalid argument` de `dhcpcd` no impidieron obtener IP).*

### Paso 3 — Problema 2: Repositorios no configurados y ejecución de `install.sh`
- **Causa:** como Debian se instaló sin red, no estaban configurados los repositorios en línea de Debian 13.
- **Solución:**
  1. Se creó `/etc/apt/sources.list` con los repositorios oficiales de Debian 13 (`trixie`):
     ```bash
     cat << EOF > /etc/apt/sources.list
     deb http://deb.debian.org/debian trixie main contrib non-free non-free-firmware
     deb http://deb.debian.org/debian trixie-updates main contrib non-free non-free-firmware
     deb http://security.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
     EOF
     ```
  2. Se instalaron `git` y `ca-certificates`:
     ```bash
     apt-get update && apt-get install -y git ca-certificates
     ```
  3. Se clonó el repositorio en `/root/Linux-liviano`:
     ```bash
     git clone https://github.com/Locksuite/Linux-liviano.git /root/Linux-liviano
     ```
- **Detalle menor:** al intentar correr `install.sh administrador` sin `bash` delante devolvió `-bash: install.sh: orden no encontrada`.
  - **Solución:** ejecutar `bash install.sh administrador` dentro de `/root/Linux-liviano`.

### Paso 4 — Problema 3: Pantalla con rayas y congelamiento total en Fase 1 (`01-base-energia.sh`)
- **Síntoma:** al iniciar la Fase 1, la pantalla se llenó de rayas blancas horizontales y el equipo se congeló completamente (`Ctrl + Alt + F2` no cambió de consola, no había LED de `Bloq Mayús` ni actividad visible de disco, solo la luz celeste fija de encendido).
- **Diagnóstico (tras apagado forzado manteniendo el botón de encendido 5 segundos y reinicio):**
  - Se revisó el log con `tail -n 20 /var/log/linux-liviano-install.log`:
    - El script recién había comenzado la **Fase 1 (`01-base-energia.sh`)**, había respaldado `/etc/apt/sources.list`, actualizado índices APT y estaba iniciando la instalación de:
      `curl wget ca-certificates gnupg zstd jq systemd-zram-generator earlyoom tlp smartmontools unattended-upgrades systemd-timesyncd firmware-linux-free`.
    - El sistema base de Debian **no se dañó**.
  - Se identificó la GPU con `lspci | grep -iE "vga|3d"`:
    - **`00:05.0 VGA compatible controller: NVIDIA Corporation C51 [GeForce Go 6100] (rev a2)`**.
  - Esta GPU antigua suele colgarse en kernels Linux modernos debido al controlador `nouveau` con KMS (*Kernel Mode Setting*).
- **Solución definida (lista para aplicar):**
  1. Reparar cualquier paquete que haya quedado a mitad de configurar:
     ```bash
     dpkg --configure -a
     ```
  2. Desactivar KMS de `nouveau` en GRUB:
     ```bash
     sed -i 's/GRUB_CMDLINE_LINUX_DEFAULT="quiet"/GRUB_CMDLINE_LINUX_DEFAULT="quiet nouveau.modeset=0"/' /etc/default/grub
     update-grub
     ```
  3. Reiniciar para que el arranque ya tome `nouveau.modeset=0`:
     ```bash
     systemctl reboot
     ```

---

## 3. En qué estamos ahora (Estado actual y próximos pasos)

### Ya completado
- [x] Debian 13 "Trixie" (`amd64`) mínimo instalado en la Compaq Presario F500.
- [x] Identificada forma de conectar internet por USB del celular (`ip -br link` + `dhcpcd enx...`).
- [x] Repositorios oficiales `trixie` (`main contrib non-free non-free-firmware`) cargados en `/etc/apt/sources.list`.
- [x] `git` y `ca-certificates` instalados, repositorio `Locksuite/Linux-liviano` clonado en `/root/Linux-liviano`.
- [x] Causa del congelamiento con rayas identificada: GPU **NVIDIA GeForce Go 6100 (C51)** + `nouveau`.

### Pendiente (en orden de ejecución)
- [ ] **Aplicar fix de video y reiniciar:** correr `dpkg --configure -a`, agregar `nouveau.modeset=0` en `/etc/default/grub`, correr `update-grub` y ejecutar `systemctl reboot`.
- [ ] **Reconectar internet del celular:** iniciar sesión como `administrador`, pasar a `root` (`su -`), revisar `ip -br link` y ejecutar `dhcpcd enx...` (con el nombre completo que muestre tras reiniciar).
- [ ] **Retomar la instalación completa:** *(el `git pull` previo actualiza el clon local para incluir también las mejoras de las Sesiones 11–16)*
  ```bash
  cd /root/Linux-liviano
  git pull
  bash install.sh administrador
  ```
- [ ] **Verificar resultado:** confirmar que `tests/verify.sh` termine con `0 FAIL`, reiniciar con `systemctl reboot` y comprobar:
  - Escritorio XFCE fluido y sin rayas/congelamientos (con `nouveau.modeset=0`).
  - Red Wi-Fi y teclas `Fn` (brillo/volumen).
  - Gestor de Lista Blanca pidiendo clave `root` vía `pkexec`.
  - Crear el primer snapshot manual limpio en **Timeshift**.
  - Configurar contraseña de supervisor en **BIOS/UEFI** y bloquear el arranque libre por USB.
- [ ] **Actualizar este archivo y [ARCHIVO_MAESTRO.md](../ARCHIVO_MAESTRO.md)** con los resultados finales una vez completada la instalación con éxito.

---

## 4. Cierre tras instalación exitosa *(PENDIENTE DE COMPLETAR)*

> Completar esta sección cuando la instalación termine correctamente y se haya verificado el escritorio.

- **Fecha de finalización:** _(pendiente)_
- **Resultado de `bash tests/verify.sh administrador`:** _(ej. X PASS | Y WARN | 0 FAIL)_
- **Consumo de RAM en reposo (`free -m`):** _(pendiente)_
- **Estabilidad de video con `nouveau.modeset=0`:** _(pendiente)_
- **Resolución de pantalla y fluidez en XFCE / Firefox ESR:** _(pendiente)_
- **Wi-Fi / Bluetooth / Audio / Teclas Fn / Touchpad:** _(pendiente)_
- **Gestor de Lista Blanca (`pkexec` + `Bloqueados recientemente`):** _(pendiente)_
- **Primer snapshot manual en Timeshift creado:** _(sí / no)_
- **Contraseña de supervisor en BIOS/UEFI y bloqueo de boot USB:** _(sí / no)_
- **Notas o ajustes adicionales necesarios en el repo:** _(pendiente — por ejemplo, evaluar si conviene documentar `nouveau.modeset=0` para GPUs NVIDIA C51/GeForce Go 6100 o verificar si `install.sh` necesita algún ajuste)_
