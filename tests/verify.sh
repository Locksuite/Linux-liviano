#!/usr/bin/env bash
# Fase 8: Verificación automática integral de Linux-liviano (Debian 13 amd64).

set -euo pipefail
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"

if [[ "$#" -lt 1 ]]; then
    echo "Uso: bash tests/verify.sh <usuario> [--allowed-domain ejemplo.org]" >&2
    exit 1
fi

TARGET_USER="$1"
shift
ALLOWED_DOMAIN=""

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --allowed-domain)
            ALLOWED_DOMAIN="${2:-}"
            shift 2
            ;;
        *)
            echo "Opción desconocida: $1" >&2
            exit 1
            ;;
    esac
done

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

pass() {
    printf '[PASS] %s\n' "$*"
    PASS_COUNT=$((PASS_COUNT + 1))
}

warn() {
    printf '[WARN] %s\n' "$*"
    WARN_COUNT=$((WARN_COUNT + 1))
}

fail() {
    printf '[FAIL] %s\n' "$*" >&2
    FAIL_COUNT=$((FAIL_COUNT + 1))
}

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    echo "Error: tests/verify.sh debe ejecutarse como root para inspeccionar GRUB, Squid y probar red como '$TARGET_USER'." >&2
    exit 1
fi

if ! id "$TARGET_USER" >/dev/null 2>&1; then
    echo "Error: el usuario '$TARGET_USER' no existe." >&2
    exit 1
fi

echo "=== 1. Memoria, zRAM, Energía y Parches ==="
if command -v zramctl >/dev/null 2>&1 && zramctl --output ALGORITHM --noheadings 2>/dev/null | grep -qi "zstd"; then
    pass "zRAM activo con compresión zstd"
else
    fail "zRAM con zstd no está activo"
fi

for svc in earlyoom tlp unattended-upgrades systemd-timesyncd; do
    if systemctl is-active --quiet "$svc"; then
        pass "Servicio activo: $svc"
    else
        fail "Servicio inactivo: $svc"
    fi
done

if systemctl is-enabled --quiet fstrim.timer 2>/dev/null; then
    pass "fstrim.timer habilitado"
else
    warn "fstrim.timer no está habilitado"
fi

if [[ -f /etc/systemd/journald.conf.d/10-lowspace.conf ]]; then
    pass "Límite de journald configurado (10-lowspace.conf)"
else
    fail "Falta /etc/systemd/journald.conf.d/10-lowspace.conf"
fi

if [[ -r /sys/kernel/mm/lru_gen/enabled ]]; then
    pass "MGLRU soportado por el kernel ($(cat /sys/kernel/mm/lru_gen/enabled))"
else
    warn "MGLRU no expuesto en /sys/kernel/mm/lru_gen/enabled"
fi

if [[ -f /etc/udev/rules.d/60-linux-liviano-ioscheduler.rules ]]; then
    pass "Regla udev I/O scheduler 'bfq' instalada para HDDs"
else
    warn "Falta /etc/udev/rules.d/60-linux-liviano-ioscheduler.rules"
fi

if command -v lsblk >/dev/null 2>&1; then
    while read -r blk_name blk_rota blk_rm blk_type; do
        [[ "$blk_name" =~ ^sd[a-z]$ && "$blk_rota" == "1" && "$blk_rm" == "0" && "$blk_type" == "disk" ]] || continue
        if [[ -r "/sys/block/${blk_name}/queue/scheduler" ]]; then
            blk_sched="$(cat "/sys/block/${blk_name}/queue/scheduler")"
            if grep -q '\[bfq\]' <<<"$blk_sched"; then
                pass "HDD /dev/${blk_name} usando planificador I/O bfq"
            else
                warn "HDD /dev/${blk_name} no usa bfq (actual: ${blk_sched})"
            fi
        fi
    done < <(lsblk -dno NAME,ROTA,RM,TYPE 2>/dev/null || true)
fi

if [[ -f /etc/tlp.d/10-notebook-liviana.conf ]] \
    && grep -q '^DISK_SPINDOWN_TIMEOUT_ON_BAT="0 0"$' /etc/tlp.d/10-notebook-liviana.conf \
    && grep -q '^AHCI_RUNTIME_PM_ON_BAT=on$' /etc/tlp.d/10-notebook-liviana.conf; then
    pass "TLP evita spindown/runtime PM agresivo en batería (SPINDOWN=\"0 0\", AHCI_RUNTIME_PM_ON_BAT=on)"
else
    warn "TLP podría apagar HDD en batería (revisar DISK_SPINDOWN_TIMEOUT_ON_BAT y AHCI_RUNTIME_PM_ON_BAT)"
fi

if [[ -f /etc/systemd/system/apt-daily.service.d/10-ac-only.conf ]] && grep -q '^IOSchedulingClass=idle$' /etc/systemd/system/apt-daily.service.d/10-ac-only.conf; then
    pass "Tareas pesadas en AC corren con IOSchedulingClass=idle"
else
    warn "Falta IOSchedulingClass=idle en drop-in de apt-daily.service"
fi

if [[ -r /proc/swaps ]] && command -v lsblk >/dev/null 2>&1; then
    while read -r sw_dev _; do
        [[ "$sw_dev" == /* && "$sw_dev" != /dev/zram* ]] || continue
        sw_src="$sw_dev"
        if [[ ! -b "$sw_src" && -e "$sw_src" ]] && command -v df >/dev/null 2>&1; then
            sw_src="$(df -P "$sw_src" 2>/dev/null | awk 'NR==2 {print $1}' || true)"
        fi
        [[ -n "$sw_src" && -b "$sw_src" ]] || continue
        if lsblk -s -no TYPE,ROTA,RM "$sw_src" 2>/dev/null | awk '$1 == "disk" && $2 == "1" && $3 == "0" {found=1} END {exit !found}'; then
            warn "Swap física activa en HDD (${sw_dev}); zRAM tiene prioridad 100, pero vigilá presión de RAM"
        fi
    done < <(tail -n +2 /proc/swaps)
fi

RAM_USED_MB="$(free -m | awk '/^Mem:/ {print $3}')"
if [[ -n "$RAM_USED_MB" ]]; then
    if [[ "$RAM_USED_MB" -le 480 ]]; then
        pass "RAM usada en reposo: ${RAM_USED_MB} MB (<= 480 MB)"
    elif pgrep -u "$TARGET_USER" -f 'firefox|textmaker|planmaker' >/dev/null 2>&1; then
        warn "RAM usada actual: ${RAM_USED_MB} MB (hay navegador/ofimática abiertos; cerralos y reiniciá para medir reposo)"
    elif [[ "$RAM_USED_MB" -le 650 ]]; then
        warn "RAM usada actual: ${RAM_USED_MB} MB (objetivo en reposo puro <= 480 MB)"
    else
        fail "RAM usada demasiado alta: ${RAM_USED_MB} MB (> 650 MB)"
    fi
fi

echo ""
echo "=== 2. Privilegios y Seguridad de Arranque (GRUB) ==="
USER_GROUPS="$(id -nG "$TARGET_USER")"
for bad_grp in sudo adm wheel; do
    if echo "$USER_GROUPS" | tr ' ' '\n' | grep -qx "$bad_grp"; then
        fail "El usuario '$TARGET_USER' pertenece al grupo privilegiado '$bad_grp'"
    else
        pass "El usuario '$TARGET_USER' NO pertenece a '$bad_grp'"
    fi
done

if [[ -f /boot/grub/grub.cfg ]]; then
    GRUB_MODE="$(stat -c '%a' /boot/grub/grub.cfg)"
    if [[ "$GRUB_MODE" == "600" ]]; then
        pass "/boot/grub/grub.cfg con permisos 600"
    else
        fail "/boot/grub/grub.cfg tiene permisos $GRUB_MODE (esperado: 600)"
    fi

    grep -q 'superusers="admin"' /boot/grub/grub.cfg && pass "GRUB define superusers=\"admin\"" || fail "Falta superusers=\"admin\" en grub.cfg"
    grep -q 'password_pbkdf2' /boot/grub/grub.cfg && pass "GRUB contiene password_pbkdf2" || fail "Falta password_pbkdf2 en grub.cfg"
    grep -q -- '--unrestricted' /boot/grub/grub.cfg && pass "GRUB tiene --unrestricted en entradas normales" || fail "Falta --unrestricted en grub.cfg"
    if grep -qi 'recovery mode' /boot/grub/grub.cfg; then
        fail "Se encontró entrada 'recovery mode' en grub.cfg"
    else
        pass "Sin entradas de recovery mode en grub.cfg"
    fi
else
    fail "No se encontró /boot/grub/grub.cfg"
fi

if [[ -f /etc/grub.d/40_custom && "$(stat -c '%a' /etc/grub.d/40_custom)" == "700" ]]; then
    pass "/etc/grub.d/40_custom con permisos 700"
else
    fail "/etc/grub.d/40_custom ausente o con permisos distintos de 700"
fi

echo ""
echo "=== 3. Políticas de Firefox ESR ==="
POLICY_FILE="/etc/firefox/policies/policies.json"
if [[ -f "$POLICY_FILE" ]] && python3 -m json.tool "$POLICY_FILE" >/dev/null 2>&1; then
    pass "policies.json existe y es JSON válido"
    if python3 - "$POLICY_FILE" <<'PYEOF'
import json, sys, zipfile
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["policies"]
assert data["Proxy"]["Locked"] is True
assert data["Proxy"]["HTTPProxy"] == "127.0.0.1:3128"
assert data["DNSOverHTTPS"]["Enabled"] is False
assert data["DNSOverHTTPS"]["Locked"] is True
assert data.get("BlockAboutConfig") is True
assert data["ExtensionSettings"]["*"]["installation_mode"] == "blocked"
for ext_id in ("uBlock0@raymondhill.net", "{c2c003ee-bd69-42a2-b0e9-6f34222cb046}"):
    url = data["ExtensionSettings"][ext_id]["install_url"]
    if url.startswith("file://"):
        xpi = Path(url[len("file://"):])
        assert xpi.is_file() and zipfile.is_zipfile(xpi), f"XPI inválido: {xpi}"
PYEOF
    then
        pass "Políticas de Proxy, DoH y extensiones XPI validadas"
    else
        fail "Fallo al validar reglas internas o archivos .xpi de policies.json"
    fi
else
    fail "Falta o es inválido $POLICY_FILE"
fi

echo ""
echo "=== 4. Pruebas de Red Anti-Evasión como '$TARGET_USER' ==="
for wl_file in config.json domains.txt domains_regex.txt blocked_domains.txt blocked_regex.txt; do
    if [[ -f "/etc/whitelist/${wl_file}" ]]; then
        pass "Archivo LockSuite presente: /etc/whitelist/${wl_file}"
    else
        fail "Falta /etc/whitelist/${wl_file}"
    fi
done

if [[ -z "$ALLOWED_DOMAIN" && -f /etc/whitelist/domains.txt ]]; then
    if grep -qxF '.mail.google.com' /etc/whitelist/domains.txt; then
        ALLOWED_DOMAIN="mail.google.com"
    elif grep -qxF '.prog.co.il' /etc/whitelist/domains.txt; then
        ALLOWED_DOMAIN="www.prog.co.il"
    else
        first_rule="$(awk '!/^[[:space:]]*#/ && NF {print $1; exit}' /etc/whitelist/domains.txt || true)"
        first_rule="${first_rule#.}"
        if [[ -n "$first_rule" && "$first_rule" != "whitelist-placeholder.invalid" ]]; then
            ALLOWED_DOMAIN="$first_rule"
        fi
    fi
fi
ALLOWED_DOMAIN="${ALLOWED_DOMAIN:-mail.google.com}"

if su -s /bin/bash -c "curl -sI --max-time 5 https://example.com >/dev/null 2>&1" "$TARGET_USER"; then
    fail "Salida directa HTTPS sin proxy funcionó para '$TARGET_USER' (debe fallar)"
else
    pass "Salida directa HTTPS sin proxy bloqueada por nftables"
fi

if su -s /bin/bash -c "curl -sI --max-time 5 https://1.1.1.1 >/dev/null 2>&1" "$TARGET_USER"; then
    fail "Salida directa por IP (1.1.1.1) funcionó para '$TARGET_USER' (debe fallar)"
else
    pass "Salida directa por IP (1.1.1.1) bloqueada por nftables"
fi

DENIED_CODE="$(su -s /bin/bash -c "curl -x http://127.0.0.1:3128 -s -o /dev/null -w '%{http_connect}' --max-time 8 https://dominio-no-permitido-test.invalid || true" "$TARGET_USER")"
if [[ "$DENIED_CODE" == "403" ]]; then
    pass "Dominio fuera de lista blanca devolvió HTTP 403 vía Squid"
else
    fail "Dominio fuera de lista blanca devolvió '$DENIED_CODE' (esperado: 403)"
fi

KOSHER_BLOCK_CODE="$(su -s /bin/bash -c "curl -x http://127.0.0.1:3128 -s -o /dev/null -w '%{http_connect}' --max-time 8 https://www.google.com || true" "$TARGET_USER")"
if [[ "$KOSHER_BLOCK_CODE" == "403" ]]; then
    pass "Bloqueo fijo Kosher activo: www.google.com devolvió HTTP 403 vía Squid"
else
    fail "Bloqueo fijo Kosher falló para www.google.com: devolvió '$KOSHER_BLOCK_CODE' (esperado: 403)"
fi

ALLOWED_CODE="$(su -s /bin/bash -c "curl -x http://127.0.0.1:3128 -s -o /dev/null -w '%{http_code}' --max-time 12 https://${ALLOWED_DOMAIN} || true" "$TARGET_USER")"
if [[ "$ALLOWED_CODE" =~ ^(200|301|302|307|308)$ ]]; then
    pass "Dominio permitido (${ALLOWED_DOMAIN}) devolvió HTTP ${ALLOWED_CODE} vía Squid"
else
    warn "Dominio permitido (${ALLOWED_DOMAIN}) devolvió '${ALLOWED_CODE}' (verificá conexión a internet o que el dominio esté en whitelist)"
fi

GW_IP="$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}' || true)"
if [[ -n "$GW_IP" ]]; then
    if su -s /bin/bash -c "ping -c 1 -W 2 '$GW_IP' >/dev/null 2>&1" "$TARGET_USER"; then
        pass "Ping al gateway LAN ($GW_IP) operativo para '$TARGET_USER'"
    else
        fail "Ping al gateway LAN ($GW_IP) falló para '$TARGET_USER'"
    fi
else
    warn "No hay gateway predeterminado en tabla de rutas para probar ping LAN"
fi

SSHD_DUMP="$(sshd -T 2>/dev/null || true)"
if grep -qi '^permitrootlogin no$' <<<"$SSHD_DUMP" && grep -qiE "^allowusers[[:space:]]+(.*[[:space:]])?${TARGET_USER}([[:space:]]|$)" <<<"$SSHD_DUMP" && grep -qi '^allowtcpforwarding no$' <<<"$SSHD_DUMP"; then
    pass "sshd restringido: PermitRootLogin no, AllowTcpForwarding no y AllowUsers incluye '$TARGET_USER'"
else
    fail "sshd no cumple PermitRootLogin no / AllowTcpForwarding no / AllowUsers $TARGET_USER"
fi

if [[ -f /etc/logrotate.d/squid && ! -f /etc/logrotate.d/squid-whitelist ]]; then
    pass "logrotate de Squid unificado sin duplicados (/etc/logrotate.d/squid)"
else
    warn "Verificá /etc/logrotate.d/squid (posible duplicado squid-whitelist)"
fi

echo ""
echo "=== 5. Hardware, Aplicaciones y Herramientas de 0 MB ==="
for svc in cups avahi-daemon NetworkManager ssh squid nftables; do
    if systemctl is-active --quiet "$svc"; then
        pass "Servicio activo: $svc"
    else
        fail "Servicio inactivo: $svc"
    fi
done

if ls /sys/class/bluetooth/hci* >/dev/null 2>&1; then
    if systemctl is-active --quiet bluetooth; then
        pass "Servicio activo: bluetooth"
    else
        fail "Servicio inactivo: bluetooth (hay adaptador Bluetooth presente)"
    fi
else
    pass "Sin hardware Bluetooth detectado (bluetooth.service omitido por systemd)"
fi

for bin in redshift fsearch geany mousepad timeshift galculator xclip whitelist-manager estado-sistema chequeo-salud sha256-check \
    selector-simbolos ocr-captura accion-archivo compartir-wifi toggle-touchpad config-mouse probar-camara linux-liviano-maint asistente-local \
    centro-utilidades buscador-contenido herramientas-archivos calendario-hebreo rescate-discos paquetes-offline actualizar-sistema \
    tesseract qrencode zbarimg ffmpeg pdfunite gs ncdu smartctl eject fsck.vfat \
    rg fdfind pdfgrep fzf fdupes dos2unix pandoc exiftool qpdf rsync htop inxi testdisk photorec; do
    if command -v "$bin" >/dev/null 2>&1; then
        pass "Ejecutable presente: $bin"
    else
        fail "Ejecutable faltante: $bin"
    fi
done

if id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx 'plugdev'; then
    pass "Usuario '$TARGET_USER' en grupo plugdev (USB/pendrives)"
else
    fail "Usuario '$TARGET_USER' fuera del grupo plugdev"
fi

if id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx 'cdrom'; then
    pass "Usuario '$TARGET_USER' en grupo cdrom (CD/DVD)"
else
    warn "Usuario '$TARGET_USER' fuera del grupo cdrom"
fi

if [[ -x /usr/libexec/udisks2/udisksd ]] || systemctl list-unit-files udisks2.service >/dev/null 2>&1; then
    pass "udisks2 disponible para montaje automático USB/CD/DVD"
else
    fail "udisks2 no disponible"
fi

if [[ -f /etc/udisks2/mount_options.conf ]] && grep -q 'windows_names' /etc/udisks2/mount_options.conf; then
    pass "udisks2 configurado con opciones NTFS seguras (windows_names)"
else
    warn "Falta /etc/udisks2/mount_options.conf (opciones NTFS para pendrives)"
fi

if systemctl is-active --quiet cups-browsed 2>/dev/null; then
    warn "cups-browsed está activo (consume RAM y wakeups mDNS innecesarios)"
else
    pass "cups-browsed desactivado (ahorro de RAM y batería)"
fi

if systemctl is-enabled --quiet plocate-updatedb.timer 2>/dev/null; then
    warn "plocate-updatedb.timer habilitado (puede despertar HDDs 5400 rpm diariamente)"
else
    pass "plocate-updatedb.timer desactivado (evita thrashing de disco)"
fi

if [[ -f /etc/X11/xorg.conf.d/31-mouse.conf ]]; then
    pass "Configuración libinput de mouse presente (31-mouse.conf)"
else
    fail "Falta /etc/X11/xorg.conf.d/31-mouse.conf"
fi

if grep -qs 'smart_size\.enabled", false' /etc/firefox/defaults/pref/*.js /usr/lib/firefox-esr/defaults/pref/*.js 2>/dev/null; then
    pass "Firefox ESR desactiva smart_size para respetar tope de caché de 64 MB"
else
    warn "No se detectó browser.cache.disk.smart_size.enabled=false en preferencias de Firefox"
fi

if command -v mkudffs >/dev/null 2>&1 || command -v udffsck >/dev/null 2>&1; then
    pass "udftools disponible para CD/DVD UDF"
else
    warn "udftools no detectado (necesario para DVD UDF)"
fi

for opt_bin in pdfarranger baobab keepassxc simple-scan arandr xzoom \
    meld gnumeric sqlitebrowser ghex xournalpp qalculate-gtk zim ocrmypdf mat2 \
    simplescreenrecorder gnome-disks grsync hardinfo2 hdate apt-offline; do
    if command -v "$opt_bin" >/dev/null 2>&1; then
        pass "Utilidad opcional presente: $opt_bin"
    else
        warn "Utilidad opcional no detectada: $opt_bin"
    fi
done

USER_HOME_DIR="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
LXPOLKIT_AUTOSTART="${USER_HOME_DIR}/.config/autostart/lxpolkit.desktop"
if [[ -f "$LXPOLKIT_AUTOSTART" ]] \
    && grep -q '^X-XFCE-Autostart-Override=true$' "$LXPOLKIT_AUTOSTART" \
    && grep -q '^NotShowIn=$' "$LXPOLKIT_AUTOSTART"; then
    pass "Agente Polkit gráfico (lxpolkit) configurado en autostart XFCE con override"
else
    fail "Falta o está incompleto ${LXPOLKIT_AUTOSTART} (requiere NotShowIn= y X-XFCE-Autostart-Override=true en XFCE 4.20)"
fi
if pgrep -u "$TARGET_USER" -x xfce4-session >/dev/null 2>&1; then
    if pgrep -u "$TARGET_USER" -x lxpolkit >/dev/null 2>&1; then
        pass "Proceso lxpolkit activo en la sesión XFCE de '${TARGET_USER}'"
    else
        fail "xfce4-session está activo pero lxpolkit NO está corriendo para '${TARGET_USER}'"
    fi
fi

if [[ -f "${USER_HOME_DIR}/.config/autostart/mouse-config-apply.desktop" ]]; then
    pass "Autostart oneshot de mouse configurado"
else
    warn "Falta ${USER_HOME_DIR}/.config/autostart/mouse-config-apply.desktop"
fi

for xf_file in thunar.xml thunar-volman.xml xfwm4.xml xsettings.xml; do
    if [[ -f "${USER_HOME_DIR}/.config/xfce4/xfconf/xfce-perchannel-xml/${xf_file}" ]]; then
        pass "Perfil XFCE presente: ${xf_file}"
    else
        warn "Falta ${xf_file} en perfil XFCE de ${TARGET_USER}"
    fi
done

if grep -qs 'mousewheel_rollup.*false' "${USER_HOME_DIR}/.config/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml"; then
    pass "xfwm4 desactiva mousewheel_rollup (ergonomía Windows)"
else
    warn "xfwm4 no tiene mousewheel_rollup=false"
fi

if command -v xdg-user-dirs-update >/dev/null 2>&1; then
    pass "xdg-user-dirs disponible (carpetas estándar en español)"
else
    warn "Falta xdg-user-dirs"
fi

if [[ -f "${USER_HOME_DIR}/.config/qalculate/qalculate-gtk.cfg" ]] && grep -q 'fetch_exchange_rates_at_startup=0' "${USER_HOME_DIR}/.config/qalculate/qalculate-gtk.cfg"; then
    pass "Qalculate configurado 100% offline (sin buscar tasas al abrir)"
else
    warn "Falta configuración offline de Qalculate en ${USER_HOME_DIR}/.config/qalculate/qalculate-gtk.cfg"
fi

if systemctl is-active --quiet smartd 2>/dev/null; then
    fail "El daemon smartd está corriendo en segundo plano (debe estar desactivado para usar 0% CPU)"
else
    pass "smartd desactivado (S.M.A.R.T. solo bajo demanda)"
fi

if [[ -f /etc/xdg/tumbler/tumbler.rc ]] && grep -q 'Disabled=true' /etc/xdg/tumbler/tumbler.rc; then
    pass "tumbler.rc configurado para evitar picos de CPU en Thunar"
else
    warn "Falta /etc/xdg/tumbler/tumbler.rc optimizado"
fi

if [[ -f /etc/mpv/mpv.conf ]] && grep -q 'profile=fast' /etc/mpv/mpv.conf; then
    pass "/etc/mpv/mpv.conf optimizado para CPU antiguo"
else
    warn "Falta /etc/mpv/mpv.conf optimizado"
fi

if [[ -f /usr/share/icons/hicolor/scalable/apps/asistente-local.svg && -f /usr/share/applications/asistente-local.desktop && -f /usr/local/lib/linux-liviano/asistente_kb.py && -f /usr/local/lib/linux-liviano/asistente_core.py ]]; then
    pass "Asistente Local instalado con base de conocimiento, ícono y acceso en menú Inicio"
else
    fail "Falta módulo (asistente_kb/core), ícono o .desktop del Asistente Local"
fi

if dpkg-query -W -f='${Status}' softmaker-freeoffice-2024 2>/dev/null | grep -q "install ok installed"; then
    pass "SoftMaker FreeOffice 2024 instalado"
else
    warn "SoftMaker FreeOffice 2024 no detectado vía dpkg"
fi

if command -v rquickshare >/dev/null 2>&1 || dpkg-query -W -f='${Status}' open-quickshare 2>/dev/null | grep -q "install ok installed"; then
    pass "open-quickshare instalado"
else
    warn "open-quickshare no detectado"
fi

if command -v localsend_app >/dev/null 2>&1 || command -v localsend >/dev/null 2>&1 || dpkg-query -W -f='${Status}' localsend 2>/dev/null | grep -q "install ok installed"; then
    pass "LocalSend instalado"
else
    warn "LocalSend no detectado"
fi

for polkit_file in \
    /usr/share/polkit-1/actions/org.local.whitelist-manager.policy \
    /usr/share/polkit-1/actions/org.local.linux-liviano-maint.policy \
    /usr/share/polkit-1/actions/org.local.linux-liviano-updater.policy; do
    if [[ -f "$polkit_file" ]] && grep -q 'org.freedesktop.policykit.exec.allow_gui' "$polkit_file" && grep -q '<allow_active>auth_admin</allow_active>' "$polkit_file"; then
        pass "Política Polkit válida (allow_gui + auth_admin): $(basename "$polkit_file")"
    else
        fail "Política Polkit inválida o faltante: $polkit_file"
    fi
done

if [[ -x /usr/local/bin/actualizar-sistema && -x /usr/local/sbin/linux-liviano-update.sh && -f /etc/linux-liviano/version.json ]]; then
    pass "Actualizador in-place instalado (actualizar-sistema + backend + version.json)"
else
    warn "Falta algún componente del actualizador in-place o /etc/linux-liviano/version.json"
fi

if [[ -f /etc/timeshift/timeshift.json ]] && python3 - /etc/timeshift/timeshift.json <<'PYEOF'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for k in ("schedule_monthly", "schedule_weekly", "schedule_daily", "schedule_hourly", "schedule_boot"):
    assert d.get(k) == "false", f"{k}={d.get(k)}"
PYEOF
then
    pass "Timeshift configurado en modo estrictamente manual"
else
    fail "Timeshift tiene horarios automáticos o falta /etc/timeshift/timeshift.json"
fi

echo ""
echo "============================================================"
printf 'Resumen verify.sh: %d PASS | %d WARN | %d FAIL\n' "$PASS_COUNT" "$WARN_COUNT" "$FAIL_COUNT"
echo "============================================================"

if [[ "$FAIL_COUNT" -gt 0 ]]; then
    exit 1
fi
exit 0
