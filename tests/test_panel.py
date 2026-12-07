#!/usr/bin/env python3
"""Pruebas unitarias para whitelist_core y estado_sistema."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "panel-whitelist"))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import estado_sistema  # noqa: E402
import whitelist_core  # noqa: E402


class TestWhitelistCore(unittest.TestCase):
    def test_normalize_domain_valid_inputs(self) -> None:
        self.assertEqual(whitelist_core.normalize_domain("Wikipedia.ORG"), ".wikipedia.org")
        self.assertEqual(
            whitelist_core.normalize_domain("https://ES.Wikipedia.org/wiki/Debian"),
            ".es.wikipedia.org",
        )
        self.assertEqual(
            whitelist_core.normalize_domain("docs.python.org:443", include_subdomains=False),
            "docs.python.org",
        )
        self.assertEqual(
            whitelist_core.normalize_domain(".github.com.", include_subdomains=True),
            ".github.com",
        )

    def test_normalize_domain_rejects_invalid_and_ips(self) -> None:
        for bad in (
            "",
            "   ",
            "1.1.1.1",
            "https://192.168.1.10:8080/admin",
            "[2001:4860:4860::8888]",
            "*.wikipedia.org",
            "sitio con espacios.com",
            "solo_etiqueta",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    whitelist_core.normalize_domain(bad)

    def test_deduplicate_and_prune_squid_overlaps(self) -> None:
        raw = [
            ".google.com",
            "google.com",
            "www.google.com",
            ".docs.google.com",
            "github.com",
            ".wikipedia.org",
            ".WIKIPEDIA.ORG",
        ]
        kept, pruned = whitelist_core.deduplicate_and_prune(raw)
        self.assertEqual(kept, ["github.com", ".google.com", ".wikipedia.org"])
        self.assertEqual(pruned, [".docs.google.com", "google.com", "www.google.com"])

    def test_empty_whitelist_sentinel_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "domains.txt"
            p.write_text(whitelist_core.format_whitelist([]), encoding="utf-8")
            raw = p.read_text(encoding="utf-8")
            self.assertIn(whitelist_core.PLACEHOLDER_SENTINEL, raw)
            self.assertEqual(whitelist_core.read_whitelist(p), [])

    def test_parse_squid_denied_log(self) -> None:
        sample = "\n".join(
            [
                "1700000100.123 1 127.0.0.1 TCP_DENIED/403 3900 CONNECT cdn.bloqueado.org:443 - HIER_NONE/- text/html",
                "1700000200.456 2 127.0.0.1 TCP_TUNNEL/200 1234 CONNECT es.wikipedia.org:443 - HIER_DIRECT/1.2.3.4 -",
                "1700000300.789 1 127.0.0.1 TCP_DENIED/403 3900 GET http://static.bloqueado.org/a.css - HIER_NONE/- text/html",
                "1700000400.000 1 127.0.0.1 TCP_DENIED/403 3900 CONNECT cdn.bloqueado.org:443 - HIER_NONE/- text/html",
                "1700000500.000 1 127.0.0.1 TCP_DENIED/403 3900 CONNECT 8.8.8.8:443 - HIER_NONE/- text/html",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "access.log"
            log_path.write_text(sample, encoding="utf-8")

            denied = whitelist_core.parse_squid_denied_log(log_path)
            self.assertEqual([d.domain for d in denied], ["cdn.bloqueado.org", "static.bloqueado.org"])
            self.assertEqual(denied[0].count, 2)
            self.assertEqual(denied[0].last_method, "CONNECT")
            self.assertEqual(denied[1].count, 1)
            self.assertEqual(denied[1].last_method, "GET")

            denied_with_ip = whitelist_core.parse_squid_denied_log(log_path, include_ips=True)
            self.assertEqual(denied_with_ip[0].domain, "8.8.8.8")
            self.assertTrue(denied_with_ip[0].is_ip)

            denied_last_30s = whitelist_core.parse_squid_denied_log(
                log_path, since_seconds=30, now=1700000420.0
            )
            self.assertEqual([d.domain for d in denied_last_30s], ["cdn.bloqueado.org"])
            self.assertEqual(denied_last_30s[0].count, 1)

    def test_domain_match_tester(self) -> None:
        rules = [".wikipedia.org", "docs.python.org"]
        self.assertEqual(whitelist_core.test_domain_against_list("https://es.wikipedia.org/wiki/A", rules), (True, ".wikipedia.org"))
        self.assertEqual(whitelist_core.test_domain_against_list("wikipedia.org", rules), (True, ".wikipedia.org"))
        self.assertEqual(whitelist_core.test_domain_against_list("docs.python.org", rules), (True, "docs.python.org"))
        self.assertEqual(whitelist_core.test_domain_against_list("pypi.org", rules), (False, None))

    def test_apply_whitelist_atomically_success_validation_fail_and_reload_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            domains_path = tdir / "domains.txt"
            domains_path.write_text(".initial.org\n", encoding="utf-8")

            squid_conf = tdir / "squid.conf"
            squid_conf.write_text(
                f'acl whitelist dstdomain "{domains_path}"\nhttp_access deny all\n',
                encoding="utf-8",
            )
            audit_log = tdir / "audit.log"

            fake_squid = tdir / "fake_squid.sh"
            fake_squid.write_text(
                """#!/usr/bin/env bash
set -euo pipefail
conf="$4"
dom_file="$(sed -n 's/.*dstdomain "\\([^"]*\\)".*/\\1/p' "$conf" | head -n 1)"
test -f "$dom_file"
if grep -qi "bad_syntax_trigger" "$dom_file"; then
    echo "ERROR: bad acl" >&2
    exit 1
fi
exit 0
""",
                encoding="utf-8",
            )
            fake_squid.chmod(0o755)

            reload_ok = tdir / "reload_ok.sh"
            reload_ok.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            reload_ok.chmod(0o755)

            reload_fail = tdir / "reload_fail.sh"
            reload_fail.write_text("#!/usr/bin/env bash\necho 'reload failed' >&2\nexit 1\n", encoding="utf-8")
            reload_fail.chmod(0o755)

            # 1. Camino exitoso
            res = whitelist_core.apply_whitelist_atomically(
                [".wikipedia.org", "wikipedia.org", ".rae.es"],
                domains_path=domains_path,
                squid_conf_path=squid_conf,
                squid_bin=str(fake_squid),
                reload_cmd=(str(reload_ok),),
                audit_log_path=audit_log,
                action_summary="Test OK",
            )
            self.assertEqual(res["entries"], [".rae.es", ".wikipedia.org"])
            self.assertEqual(whitelist_core.read_whitelist(domains_path), [".rae.es", ".wikipedia.org"])
            self.assertTrue(audit_log.exists())

            # 2. Fallo de validación squid -k parse: archivo vivo intacto
            with self.assertRaises(whitelist_core.WhitelistValidationError):
                whitelist_core.apply_whitelist_atomically(
                    ["BAD_SYNTAX_TRIGGER"],
                    domains_path=domains_path,
                    squid_conf_path=squid_conf,
                    squid_bin=str(fake_squid),
                    reload_cmd=(str(reload_ok),),
                    audit_log_path=audit_log,
                )
            self.assertEqual(whitelist_core.read_whitelist(domains_path), [".rae.es", ".wikipedia.org"])

            # 3. Fallo en reload: rollback automático al estado previo (.bak)
            with self.assertRaises(whitelist_core.WhitelistApplyError):
                whitelist_core.apply_whitelist_atomically(
                    [".nuevo.org"],
                    domains_path=domains_path,
                    squid_conf_path=squid_conf,
                    squid_bin=str(fake_squid),
                    reload_cmd=(str(reload_fail),),
                    audit_log_path=audit_log,
                )
            self.assertEqual(whitelist_core.read_whitelist(domains_path), [".rae.es", ".wikipedia.org"])


class TestEstadoSistema(unittest.TestCase):
    def test_cli_runs_cleanly(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "estado_sistema.py"), "--cli"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("RAM real", proc.stdout)
        self.assertIn("Comando SFTP", proc.stdout)

    def test_collect_snapshot_types(self) -> None:
        snap = estado_sistema.collect_snapshot()
        self.assertGreaterEqual(snap.ram_total_mb, 0)
        self.assertGreater(snap.disk_total_gb, 0)
        self.assertTrue(snap.sftp_cmd.startswith("sftp "))


if __name__ == "__main__":
    unittest.main()
