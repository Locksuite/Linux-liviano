#!/usr/bin/env python3
"""Verificación estática de integridad de scripts, JSON, XML, Python y configuraciones."""

from __future__ import annotations

import json
import os
from pathlib import Path
import py_compile
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent


def _find_working_bash() -> str | None:
    candidates: list[str] = []
    if os.name == "nt":
        git_exe = shutil.which("git")
        if git_exe:
            git_root = Path(git_exe).resolve().parent.parent
            candidates.extend(
                [
                    str(git_root / "bin" / "bash.exe"),
                    str(git_root / "usr" / "bin" / "bash.exe"),
                ]
            )
        candidates.extend(
            [
                r"C:\Program Files\Git\bin\bash.exe",
                r"C:\Program Files\Git\usr\bin\bash.exe",
            ]
        )
    which_bash = shutil.which("bash")
    if which_bash:
        candidates.append(which_bash)

    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand in seen or not Path(cand).exists():
            continue
        seen.add(cand)
        proc = subprocess.run(
            [cand, "-c", "true"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode == 0:
            return cand
    return None


class TestRepoIntegrity(unittest.TestCase):
    def test_expected_files_exist(self) -> None:
        required = [
            "install.sh",
            "lib/common.sh",
            ".gitattributes",
            "README.md",
            "ARCHIVO_MAESTRO.md",
            "docs/MANUAL_USUARIO.md",
            "config/xfce-windows-profile/xfconf/xfce4-desktop.xml",
            "config/xfce-windows-profile/xfconf/thunar.xml",
            "config/xfce-windows-profile/xfconf/thunar-volman.xml",
            "config/xorg-mouse.conf",
            "config/udev-io-scheduler.rules",
            "config/udisks2-mount-options.conf",
            "panel-whitelist/whitelist_presets.py",
            "panel-whitelist/whitelist_core.py",
            "panel-whitelist/whitelist_manager.py",
            "panel-whitelist/whitelist-manager.desktop",
            "config/tumbler.rc",
            "config/mpv.conf",
            "config/qalculate-offline.cfg",
            "config/polkit-linux-liviano-maint.policy",
            "config/polkit-linux-liviano-installer.policy",
            "config/polkit-linux-liviano-updater.policy",
            "VERSION",
            "scripts/build-usb-image.sh",
            ".github/workflows/build-usb-image.yml",
            "tools/ui_theme.py",
            "tools/config_mouse.py",
            "tools/config-mouse.desktop",
            "tools/estado_sistema.py",
            "tools/estado-sistema.desktop",
            "tools/chequeo_salud.py",
            "tools/chequeo-salud.desktop",
            "tools/instalar_en_disco_core.py",
            "tools/instalar_en_disco.py",
            "tools/instalar-en-disco.desktop",
            "tools/linux_liviano_install_disk.sh",
            "tools/actualizar_sistema_core.py",
            "tools/actualizar_sistema.py",
            "tools/actualizar-sistema.desktop",
            "tools/linux_liviano_update.sh",
            "tools/sha256_check.py",
            "tools/sha256-check.sh",
            "tools/sha256-check.desktop",
            "tools/selector_simbolos.py",
            "tools/selector-simbolos.desktop",
            "tools/ocr_captura.sh",
            "tools/ocr-captura.desktop",
            "tools/compartir_wifi.py",
            "tools/compartir-wifi.desktop",
            "tools/accion_archivo.sh",
            "tools/toggle_touchpad.sh",
            "tools/toggle-touchpad.desktop",
            "tools/probar_camara.sh",
            "tools/probar-camara.desktop",
            "tools/linux_liviano_maint.sh",
            "tools/asistente_kb.py",
            "tools/asistente_core.py",
            "tools/asistente_local.py",
            "tools/asistente-local.svg",
            "tools/asistente-local.desktop",
            "tools/buscador_contenido.py",
            "tools/buscador-contenido.desktop",
            "tools/herramientas_archivos.py",
            "tools/herramientas-archivos.desktop",
            "tools/calendario_hebreo.py",
            "tools/calendario-hebreo.desktop",
            "tools/rescate_discos.py",
            "tools/rescate-discos.desktop",
            "tools/paquetes_offline.py",
            "tools/paquetes-offline.desktop",
            "tools/centro_utilidades.py",
            "tools/centro-utilidades.desktop",
            "templates/mis-apps/GUIA_IA.md",
            "templates/mis-apps/crear-app.sh",
            "templates/mis-apps/ejemplo-notas/notas.py",
            "templates/mis-apps/ejemplo-notas/ejemplo-notas.desktop",
            "tests/verify.sh",
        ]
        for rel in required:
            with self.subTest(rel=rel):
                self.assertTrue((REPO_ROOT / rel).is_file(), f"Falta archivo: {rel}")

    def test_shell_scripts_syntax_strict_mode_and_executable(self) -> None:
        shell_files = sorted(REPO_ROOT.rglob("*.sh"))
        self.assertGreaterEqual(len(shell_files), 10)
        bash_bin = _find_working_bash()
        self.assertIsNotNone(bash_bin, "No se encontró un ejecutable bash funcional para correr `bash -n`.")

        for sh in shell_files:
            with self.subTest(script=str(sh.relative_to(REPO_ROOT))):
                proc = subprocess.run(
                    [bash_bin, "-n", str(sh)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, msg=f"bash -n falló en {sh}: {proc.stderr}")

                text = sh.read_text(encoding="utf-8")
                self.assertIn("set -euo pipefail", text, f"Falta 'set -euo pipefail' en {sh}")

                if sh.name != "common.sh":
                    self.assertTrue(os.access(sh, os.X_OK), f"Falta permiso +x en {sh}")

    def test_json_files_valid(self) -> None:
        json_files = sorted(REPO_ROOT.rglob("*.json"))
        self.assertGreaterEqual(len(json_files), 2)
        for jf in json_files:
            with self.subTest(json_file=str(jf.relative_to(REPO_ROOT))):
                data = json.loads(jf.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)

        ff = json.loads((REPO_ROOT / "config/firefox-policies.json").read_text(encoding="utf-8"))
        policies = ff["policies"]
        self.assertTrue(policies["Proxy"]["Locked"])
        self.assertEqual(policies["Proxy"]["HTTPProxy"], "127.0.0.1:3128")
        self.assertFalse(policies["DNSOverHTTPS"]["Enabled"])
        self.assertTrue(policies["DNSOverHTTPS"]["Locked"])
        self.assertTrue(policies["BlockAboutConfig"])
        self.assertEqual(policies["ExtensionSettings"]["*"]["installation_mode"], "blocked")
        self.assertIn("uBlock0@raymondhill.net", policies["ExtensionSettings"])
        self.assertIn("{c2c003ee-bd69-42a2-b0e9-6f34222cb046}", policies["ExtensionSettings"])

        ts = json.loads((REPO_ROOT / "config/timeshift-manual.json").read_text(encoding="utf-8"))
        for key in ("schedule_monthly", "schedule_weekly", "schedule_daily", "schedule_hourly", "schedule_boot"):
            self.assertEqual(ts[key], "false")

    def test_xml_and_policy_files_valid(self) -> None:
        xml_files = sorted(list(REPO_ROOT.rglob("*.xml")) + list(REPO_ROOT.rglob("*.policy")))
        self.assertGreaterEqual(len(xml_files), 8)
        for xf in xml_files:
            with self.subTest(xml_file=str(xf.relative_to(REPO_ROOT))):
                ET.parse(xf)

    def test_python_files_compile(self) -> None:
        py_files = sorted(REPO_ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 5)
        for pf in py_files:
            with self.subTest(py_file=str(pf.relative_to(REPO_ROOT))):
                py_compile.compile(str(pf), doraise=True)

    def test_squid_config_invariants(self) -> None:
        squid_text = (REPO_ROOT / "config/squid.conf").read_text(encoding="utf-8")
        self.assertIn("127.0.0.1:3128", squid_text)
        self.assertIn("http_access deny to_localhost", squid_text)
        self.assertIn("http_access deny all", squid_text)
        self.assertIn("cache deny all", squid_text)
        self.assertNotIn("dns_v4_first", squid_text)

        for expected in (
            "/etc/whitelist/blocked_domains.txt",
            "/etc/whitelist/blocked_regex.txt",
            "/etc/whitelist/domains.txt",
            "/etc/whitelist/domains_regex.txt",
            "acl blocklist dstdomain",
            "acl blocklist_regex dstdom_regex -i",
            "acl whitelist dstdomain",
            "acl whitelist_regex dstdom_regex -i",
        ):
            self.assertIn(expected, squid_text)

        deny_block_pos = squid_text.index("http_access deny localnet blocklist")
        deny_block_rx_pos = squid_text.index("http_access deny localnet blocklist_regex")
        allow_wl_pos = squid_text.index("http_access allow localnet whitelist")
        allow_wl_rx_pos = squid_text.index("http_access allow localnet whitelist_regex")
        deny_all_pos = squid_text.index("http_access deny all")

        self.assertLess(deny_block_pos, allow_wl_pos)
        self.assertLess(deny_block_rx_pos, allow_wl_pos)
        self.assertLess(allow_wl_pos, deny_all_pos)
        self.assertLess(allow_wl_rx_pos, deny_all_pos)

    def test_nftables_config_invariants(self) -> None:
        nft_text = (REPO_ROOT / "config/nftables.conf").read_text(encoding="utf-8")
        self.assertEqual(nft_text.count("{"), nft_text.count("}"), "Llaves desbalanceadas en nftables.conf")
        self.assertEqual(nft_text.count("policy drop;"), 3)
        self.assertIn('iif "lo" accept', nft_text)
        self.assertIn('oif "lo" accept', nft_text)
        for port in ("22", "5353", "8088-8090", "53317", "51812", "61812"):
            self.assertIn(port, nft_text)

    def test_polkit_policy_invariants(self) -> None:
        for rel in (
            "config/polkit-whitelist-manager.policy",
            "config/polkit-linux-liviano-maint.policy",
            "config/polkit-linux-liviano-installer.policy",
            "config/polkit-linux-liviano-updater.policy",
        ):
            with self.subTest(policy=rel):
                polkit_text = (REPO_ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("org.freedesktop.policykit.exec.allow_gui", polkit_text)
                self.assertIn("<allow_active>auth_admin</allow_active>", polkit_text)
                self.assertNotIn("auth_admin_keep", polkit_text)
                self.assertNotIn("<allow_active>yes</allow_active>", polkit_text)

    def test_lowcpu_configs_invariants(self) -> None:
        panel_text = (REPO_ROOT / "config/xfce-windows-profile/xfconf/xfce4-panel.xml").read_text(encoding="utf-8")
        self.assertNotIn('value="systemload"', panel_text)
        self.assertNotIn('name="expand" type="bool" value="true"', panel_text)
        self.assertIn('value="showdesktop"', panel_text)

        ff_js = (REPO_ROOT / "config/firefox-lowram.js").read_text(encoding="utf-8")
        self.assertIn('pref("general.smoothScroll", false);', ff_js)
        self.assertIn('pref("media.autoplay.default", 5);', ff_js)
        self.assertIn('pref("extensions.pocket.enabled", false);', ff_js)

        earlyoom_txt = (REPO_ROOT / "config/earlyoom.default").read_text(encoding="utf-8")
        for protected in ("dbus-daemon", "xfce4-session", "xfdesktop", "Thunar"):
            self.assertIn(protected, earlyoom_txt)

        tumbler_rc = (REPO_ROOT / "config/tumbler.rc").read_text(encoding="utf-8")
        self.assertIn("[FFmpegThumbnailer]\nDisabled=true", tumbler_rc)

        mpv_conf = (REPO_ROOT / "config/mpv.conf").read_text(encoding="utf-8")
        self.assertIn("profile=fast", mpv_conf)

        ET.parse(REPO_ROOT / "tools/asistente-local.svg")
        whisker_text = (REPO_ROOT / "config/xfce-windows-profile/panel/whiskermenu-1.rc").read_text(encoding="utf-8")
        self.assertIn("centro-utilidades.desktop", whisker_text)
        self.assertIn("asistente-local.desktop", whisker_text)
        shortcuts_text = (REPO_ROOT / "config/xfce-windows-profile/xfconf/xfce4-keyboard-shortcuts.xml").read_text(encoding="utf-8")
        self.assertIn("&lt;Super&gt;a", shortcuts_text)
        self.assertIn("/usr/local/bin/asistente-local", shortcuts_text)
        self.assertIn("&lt;Super&gt;u", shortcuts_text)
        self.assertIn("/usr/local/bin/centro-utilidades", shortcuts_text)
        self.assertIn("&lt;Super&gt;s", shortcuts_text)
        self.assertIn("/usr/local/bin/buscador-contenido", shortcuts_text)

        uca_text = (REPO_ROOT / "config/xfce-windows-profile/thunar/uca.xml").read_text(encoding="utf-8")
        self.assertIn("<submenu>Herramientas PDF</submenu>", uca_text)
        self.assertIn("<submenu>Convertir y Limpiar</submenu>", uca_text)

        qalc_cfg = (REPO_ROOT / "config/qalculate-offline.cfg").read_text(encoding="utf-8")
        self.assertIn("fetch_exchange_rates_at_startup=0", qalc_cfg)

        # Verificar que paquetes excluidos / marcados con advertencia NO se instalen
        scripts_blob = "\n".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "scripts").glob("*.sh"))
        for excluded in ("recoll", "memtest86+", "kiwix-tools", "goldendict", "manpages-es"):
            self.assertNotIn(excluded, scripts_blob)

    def test_no_crlf_in_scripts_and_configs(self) -> None:
        exts = {".sh", ".py", ".conf", ".cfg", ".xml", ".json", ".desktop", ".policy", ".rules", ".rc", ".js", ".html"}
        for path in sorted(REPO_ROOT.rglob("*")):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix.lower() in exts or path.name == "20auto-upgrades":
                with self.subTest(file=str(path.relative_to(REPO_ROOT))):
                    self.assertNotIn(b"\r\n", path.read_bytes(), f"CRLF detectado en {path}")

    def test_install_file_references_exist(self) -> None:
        pattern = re.compile(r'install_file\s+"\$\{REPO_ROOT\}/([^"$]+)"')
        for sh in sorted((REPO_ROOT / "scripts").glob("*.sh")):
            text = sh.read_text(encoding="utf-8")
            for rel in pattern.findall(text):
                with self.subTest(script=sh.name, ref=rel):
                    self.assertTrue((REPO_ROOT / rel).is_file(), f"{sh.name} referencia archivo inexistente: {rel}")

    def test_security_and_windows_ux_invariants(self) -> None:
        sshd_txt = (REPO_ROOT / "config/sshd-lan-only.conf").read_text(encoding="utf-8")
        self.assertIn("AllowTcpForwarding no", sshd_txt)
        self.assertIn("GatewayPorts no", sshd_txt)

        pm_txt = (REPO_ROOT / "config/xfce-windows-profile/xfconf/xfce4-power-manager.xml").read_text(encoding="utf-8")
        self.assertIn('<property name="show-tray-icon" type="bool" value="false"/>', pm_txt)

        uca_txt = (REPO_ROOT / "config/xfce-windows-profile/thunar/uca.xml").read_text(encoding="utf-8")
        self.assertIn("sh -c", uca_txt)
        self.assertNotIn("<command>printf '%s' %f | xclip", uca_txt)

        whisker_txt = (REPO_ROOT / "config/xfce-windows-profile/panel/whiskermenu-1.rc").read_text(encoding="utf-8")
        self.assertIn("search-actions=2", whisker_txt)

        for desk in (
            "tools/asistente-local.desktop",
            "tools/actualizar-sistema.desktop",
            "tools/buscador-contenido.desktop",
            "tools/calendario-hebreo.desktop",
            "tools/centro-utilidades.desktop",
            "tools/chequeo-salud.desktop",
            "tools/compartir-wifi.desktop",
            "tools/config-mouse.desktop",
            "tools/estado-sistema.desktop",
            "tools/herramientas-archivos.desktop",
            "tools/instalar-en-disco.desktop",
            "tools/paquetes-offline.desktop",
            "tools/rescate-discos.desktop",
            "tools/sha256-check.desktop",
            "panel-whitelist/whitelist-manager.desktop",
        ):
            with self.subTest(desktop=desk):
                self.assertIn("StartupNotify=false", (REPO_ROOT / desk).read_text(encoding="utf-8"))

        phase02 = (REPO_ROOT / "scripts/02-escritorio-windows.sh").read_text(encoding="utf-8")
        self.assertNotIn("enable_service_now lightdm.service", phase02)
        self.assertIn("systemctl enable lightdm.service", phase02)
        self.assertIn("lxpolkit.desktop", phase02)
        self.assertIn("X-XFCE-Autostart-Override=true", phase02)
        self.assertIn("NotShowIn=", phase02)
        self.assertIn("libglib2.0-bin", phase02)
        self.assertIn("31-mouse.conf", phase02)
        self.assertIn("config-mouse", phase02)
        self.assertIn("asistente_kb.py", phase02)

        phase01 = (REPO_ROOT / "scripts/01-base-energia.sh").read_text(encoding="utf-8")
        self.assertIn("ConditionACPower=true", phase01)
        self.assertIn("thermald", phase01)
        self.assertIn("mesa-va-drivers", phase01)

        phase03 = (REPO_ROOT / "scripts/03-apps-productividad.sh").read_text(encoding="utf-8")
        self.assertIn("dosfstools", phase03)
        self.assertIn("eject", phase03)
        self.assertIn("udftools", phase03)
        self.assertIn("xfburn", phase03)
        self.assertIn("udisks2-mount-options.conf", phase03)
        self.assertIn("/usr/lib/firefox-esr/defaults/pref/99-linux-liviano.js", phase03)
        self.assertNotIn("/etc/firefox-esr/firefox-esr.js", phase03)
        self.assertIn("disable --now plocate-updatedb.timer", phase03)
        self.assertNotIn("enable_service_now plocate-updatedb.timer", phase03)

        phase04 = (REPO_ROOT / "scripts/04-hardware-conectividad.sh").read_text(encoding="utf-8")
        self.assertIn("cdrom", phase04)
        self.assertIn("disable --now saned.socket saned.service cups-browsed.service", phase04)
        self.assertNotIn("cups cups-browsed", phase04)

        phase08 = (REPO_ROOT / "scripts/08-portable-usb.sh").read_text(encoding="utf-8")
        self.assertNotIn("sgdisk -t 1:EF02", phase08)
        self.assertNotIn("sgdisk -t 2:EF00", phase08)
        self.assertIn("sgdisk -t \"${bios_part}:EF02\"", phase08)
        self.assertIn("sgdisk -t \"${esp_part}:EF00\"", phase08)

        crear_app = (REPO_ROOT / "templates/mis-apps/crear-app.sh").read_text(encoding="utf-8")
        self.assertIn('TERMINAL_MODE="true"', crear_app)
        self.assertIn("Terminal=${TERMINAL_MODE}", crear_app)

        xfwm4_txt = (REPO_ROOT / "config/xfce-windows-profile/xfconf/xfwm4.xml").read_text(encoding="utf-8")
        self.assertIn('name="mousewheel_rollup" type="bool" value="false"', xfwm4_txt)

        ff_js_txt = (REPO_ROOT / "config/firefox-lowram.js").read_text(encoding="utf-8")
        self.assertIn('pref("browser.cache.disk.smart_size.enabled", false);', ff_js_txt)

        phase06 = (REPO_ROOT / "scripts/06-seguridad-whitelist.sh").read_text(encoding="utf-8")
        self.assertNotIn("install_file \"${REPO_ROOT}/config/squid-logrotate.conf\" /etc/logrotate.d/squid-whitelist", phase06)
        self.assertIn("/etc/logrotate.d/squid", phase06)

    def test_hdd_optimizations_invariants(self) -> None:
        udev_txt = (REPO_ROOT / "config/udev-io-scheduler.rules").read_text(encoding="utf-8")
        self.assertIn('ATTR{queue/rotational}=="1"', udev_txt)
        self.assertIn('ATTR{removable}=="0"', udev_txt)
        self.assertIn('KERNEL=="sd[a-z]"', udev_txt)
        self.assertIn('ATTR{queue/scheduler}="bfq"', udev_txt)

        tlp_txt = (REPO_ROOT / "config/tlp-notebook.conf").read_text(encoding="utf-8")
        self.assertIn('DISK_APM_LEVEL_ON_BAT="192 192"', tlp_txt)
        self.assertIn('DISK_SPINDOWN_TIMEOUT_ON_BAT="0 0"', tlp_txt)
        self.assertIn("AHCI_RUNTIME_PM_ON_BAT=on", tlp_txt)

        phase01 = (REPO_ROOT / "scripts/01-base-energia.sh").read_text(encoding="utf-8")
        self.assertIn("60-linux-liviano-ioscheduler.rules", phase01)
        self.assertIn("configure_hdd_io_scheduler", phase01)
        self.assertIn("--property-match=DEVTYPE=disk", phase01)
        self.assertIn("warn_hdd_swap_if_present", phase01)
        self.assertIn("lsblk -s -no TYPE,ROTA,RM", phase01)
        self.assertIn('opts.append("commit=30")', phase01)
        self.assertIn('if parts[2] == "ext4"', phase01)
        self.assertIn("Nice=19", phase01)
        self.assertIn("IOSchedulingClass=idle", phase01)

        verify_txt = (REPO_ROOT / "tests/verify.sh").read_text(encoding="utf-8")
        self.assertIn("AHCI_RUNTIME_PM_ON_BAT=on", verify_txt)
        self.assertIn("lsblk -s -no TYPE,ROTA,RM", verify_txt)

    def test_chequeo_salud_invariants(self) -> None:
        phase05 = (REPO_ROOT / "scripts/05-dev-ia-respaldos.sh").read_text(encoding="utf-8")
        self.assertIn("tools/chequeo_salud.py", phase05)
        self.assertIn("/usr/local/bin/chequeo-salud", phase05)
        self.assertIn("tools/chequeo-salud.desktop", phase05)

        maint_txt = (REPO_ROOT / "tools/linux_liviano_maint.sh").read_text(encoding="utf-8")
        self.assertIn("smart-full|hw-errors|health-full", maint_txt)
        self.assertIn("VALID_DEV_RE", maint_txt)
        self.assertNotIn("smartctl -t ", maint_txt)

        verify_txt = (REPO_ROOT / "tests/verify.sh").read_text(encoding="utf-8")
        self.assertIn("chequeo-salud", verify_txt)

        cs_txt = (REPO_ROOT / "tools/chequeo_salud.py").read_text(encoding="utf-8")
        self.assertNotIn("smartctl -t ", cs_txt)
        self.assertIn("linux-liviano-maint", cs_txt)

    def test_offline_usb_installer_invariants(self) -> None:
        phase08 = (REPO_ROOT / "scripts/08-portable-usb.sh").read_text(encoding="utf-8")
        self.assertIn("rsync", phase08)
        self.assertIn("install_offline_disk_installer", phase08)
        self.assertIn("install_safe_video_grub_entry", phase08)
        self.assertIn("15_linux_liviano_safe_video", phase08)
        self.assertIn("nouveau.modeset=0", phase08)
        self.assertIn("nomodeset nouveau.modeset=0", phase08)
        self.assertIn("linux-liviano-trust-desktop", phase08)
        self.assertIn("metadata::xfce-exe-checksum", phase08)
        self.assertIn("GRUB_TIMEOUT=4", phase08)
        self.assertIn("update-desktop-database", phase08)
        self.assertIn("tools/ui_theme.py", phase08)
        self.assertNotIn("Modo Video Seguro — PCs viejas", phase08)

        backend = (REPO_ROOT / "tools/linux_liviano_install_disk.sh").read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", backend)
        self.assertIn("detect_boot_disk", backend)
        self.assertIn("chpasswd", backend)
        self.assertIn("40_custom", backend)
        self.assertIn("commit=30", backend)
        self.assertIn("nouveau.modeset=0", backend)
        self.assertIn("nomodeset nouveau.modeset=0", backend)
        self.assertIn("--exclude=/usr/local/bin/linux-liviano-trust-desktop", backend)
        self.assertIn("GRUB_DISABLE_OS_PROBER", backend)
        self.assertIn("timeshift.json", backend)
        self.assertIn("machine-id", backend)
        self.assertIn("-ne 24", backend)
        self.assertIn("findmnt --verify", backend)
        self.assertIn("update-desktop-database", backend)
        self.assertIn("--safe-video-param", backend)
        self.assertIn("--partition-table", backend)
        self.assertIn("label: dos", backend)

        self.assertIn("insmod part_msdos", phase08)

        phase01 = (REPO_ROOT / "scripts/01-base-energia.sh").read_text(encoding="utf-8")
        self.assertIn("configure_legacy_nvidia_safe_video", phase01)
        self.assertIn("nouveau.modeset=0", phase01)
        self.assertIn("nomodeset", phase01)

        desktop = (REPO_ROOT / "tools/instalar-en-disco.desktop").read_text(encoding="utf-8")
        self.assertIn("Exec=pkexec /usr/local/bin/instalar-en-disco", desktop)
        self.assertIn("StartupNotify=false", desktop)

    def test_system_updater_invariants(self) -> None:
        ver_txt = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(ver_txt, r"^\d+\.\d+\.\d+$")

        phase05 = (REPO_ROOT / "scripts/05-dev-ia-respaldos.sh").read_text(encoding="utf-8")
        self.assertIn("actualizar_sistema_core.py", phase05)
        self.assertIn("/usr/local/bin/actualizar-sistema", phase05)
        self.assertIn("/usr/local/sbin/linux-liviano-update.sh", phase05)
        self.assertIn("polkit-linux-liviano-updater.policy", phase05)
        self.assertIn("/etc/linux-liviano/version.json", phase05)

        upd_sh = (REPO_ROOT / "tools/linux_liviano_update.sh").read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", upd_sh)
        self.assertIn("--noproxy", upd_sh)
        self.assertIn("squid -k parse", upd_sh)
        self.assertIn("nft -c -f", upd_sh)
        self.assertIn("sshd -t", upd_sh)
        self.assertIn("pre-update-", upd_sh)
        self.assertIn("restore_file_from_backup", upd_sh)
        self.assertIn("lxpolkit.desktop", upd_sh)
        self.assertIn("X-XFCE-Autostart-Override=true", upd_sh)
        self.assertIn("repair_legacy_nvidia_grub_cmdline", upd_sh)
        self.assertNotIn("/etc/grub.d/40_custom", upd_sh)
        self.assertNotIn("chpasswd", upd_sh)

        cu_txt = (REPO_ROOT / "tools/centro_utilidades.py").read_text(encoding="utf-8")
        self.assertIn("actualizar-sistema", cu_txt)

        kb_txt = (REPO_ROOT / "tools/asistente_kb.py").read_text(encoding="utf-8")
        self.assertIn("ts_update_system", kb_txt)

        verify_txt = (REPO_ROOT / "tests/verify.sh").read_text(encoding="utf-8")
        self.assertIn("actualizar-sistema", verify_txt)
        self.assertIn("org.local.linux-liviano-updater.policy", verify_txt)
        self.assertIn("X-XFCE-Autostart-Override=true", verify_txt)

    def test_usb_image_builder_invariants(self) -> None:
        builder = (REPO_ROOT / "scripts/build-usb-image.sh").read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", builder)
        self.assertIn("policy-rc.d", builder)
        self.assertIn("rm -f /usr/sbin/policy-rc.d", builder)
        self.assertIn("grub-script-check", builder)
        self.assertIn("squid -k parse", builder)
        self.assertIn("nft -c -f", builder)
        self.assertIn("e2fsck -fn", builder)
        self.assertIn("fsck.vfat -n", builder)
        self.assertIn("-snapshot", builder)
        self.assertIn("PORTABLE_TARGET_DISK", builder)
        self.assertIn("label: dos", builder)
        self.assertIn("type=ef", builder)
        self.assertIn("bootable", builder)
        self.assertIn("sfdisk --verify", builder)
        self.assertIn("verify_qemu_live_session", builder)
        self.assertIn("Registered Authentication Agent", builder)

        phase08 = (REPO_ROOT / "scripts/08-portable-usb.sh").read_text(encoding="utf-8")
        self.assertIn("DISK_PTTYPE", phase08)
        self.assertIn("fdisk", phase08)
        self.assertIn("sfdisk --no-reread", phase08)

        phase06 = (REPO_ROOT / "scripts/06-seguridad-whitelist.sh").read_text(encoding="utf-8")
        self.assertIn("[[ -d /run/systemd/system ]]", phase06)

        phase04 = (REPO_ROOT / "scripts/04-hardware-conectividad.sh").read_text(encoding="utf-8")
        self.assertIn("GITHUB_TOKEN", phase04)
        self.assertIn("/run/sshd", phase04)
        self.assertIn('if [[ -z "$dl_url" ]]; then', phase04)
        self.assertIn('curl -fsSL --retry 3', phase04)

        wf = (REPO_ROOT / ".github/workflows/build-usb-image.yml").read_text(encoding="utf-8")
        self.assertIn("contents: write", wf)
        self.assertIn("build-usb-image.sh", wf)
        self.assertIn("gh release", wf)
        self.assertIn("debootstrap", wf)
        self.assertIn("fdisk", wf)
        self.assertIn("sshpass", wf)


if __name__ == "__main__":
    unittest.main()
