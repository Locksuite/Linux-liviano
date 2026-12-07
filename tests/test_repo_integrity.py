#!/usr/bin/env python3
"""Verificación estática de integridad de scripts, JSON, XML, Python y configuraciones."""

from __future__ import annotations

import json
import os
from pathlib import Path
import py_compile
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestRepoIntegrity(unittest.TestCase):
    def test_expected_files_exist(self) -> None:
        required = [
            "install.sh",
            "lib/common.sh",
            "README.md",
            "ARCHIVO_MAESTRO.md",
            "docs/MANUAL_USUARIO.md",
            "panel-whitelist/whitelist_core.py",
            "panel-whitelist/whitelist_manager.py",
            "panel-whitelist/whitelist-manager.desktop",
            "tools/estado_sistema.py",
            "tools/estado-sistema.desktop",
            "tools/sha256-check.sh",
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
        for sh in shell_files:
            with self.subTest(script=str(sh.relative_to(REPO_ROOT))):
                proc = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True, check=False)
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
        self.assertIn("http_access deny all", squid_text)
        self.assertIn("cache deny all", squid_text)
        self.assertIn("/etc/whitelist/domains.txt", squid_text)
        self.assertNotIn("dns_v4_first", squid_text)

    def test_nftables_config_invariants(self) -> None:
        nft_text = (REPO_ROOT / "config/nftables.conf").read_text(encoding="utf-8")
        self.assertEqual(nft_text.count("{"), nft_text.count("}"), "Llaves desbalanceadas en nftables.conf")
        self.assertEqual(nft_text.count("policy drop;"), 3)
        self.assertIn('iif "lo" accept', nft_text)
        self.assertIn('oif "lo" accept', nft_text)
        for port in ("22", "5353", "53317", "51812", "61812"):
            self.assertIn(port, nft_text)

    def test_polkit_policy_invariants(self) -> None:
        polkit_text = (REPO_ROOT / "config/polkit-whitelist-manager.policy").read_text(encoding="utf-8")
        self.assertIn("org.freedesktop.policykit.exec.allow_gui", polkit_text)
        self.assertIn("<allow_active>auth_admin</allow_active>", polkit_text)
        self.assertNotIn("auth_admin_keep", polkit_text)
        self.assertNotIn("<allow_active>yes</allow_active>", polkit_text)


if __name__ == "__main__":
    unittest.main()
