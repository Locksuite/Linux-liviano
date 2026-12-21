#!/usr/bin/env python3
"""Pruebas unitarias para whitelist_presets, whitelist_core y estado_sistema."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "panel-whitelist"))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import asistente_core  # noqa: E402
import buscador_contenido  # noqa: E402
import calendario_hebreo  # noqa: E402
import centro_utilidades  # noqa: E402
import compartir_wifi  # noqa: E402
import estado_sistema  # noqa: E402
import herramientas_archivos  # noqa: E402
import selector_simbolos  # noqa: E402
import sha256_check  # noqa: E402
import whitelist_core  # noqa: E402
import whitelist_presets  # noqa: E402


class TestWhitelistPresets(unittest.TestCase):
    def test_catalog_structure_and_25_services(self) -> None:
        self.assertEqual(len(whitelist_presets.SERVICE_PRESETS), 25)
        enabled_default = [p.id for p in whitelist_presets.SERVICE_PRESETS if p.enabled_by_default]
        self.assertEqual(
            set(enabled_default),
            {"gmail", "google-chat", "google-drive", "google-photos", "prog", "mitmachim", "mercadopago"},
        )
        for svc in whitelist_presets.SERVICE_PRESETS:
            with self.subTest(service=svc.id):
                self.assertTrue(svc.title)
                self.assertTrue(svc.description)
                self.assertTrue(svc.open_url.startswith("https://"))
                self.assertGreater(len(svc.domains), 0)
                for dom in svc.domains:
                    self.assertTrue(whitelist_core.is_valid_pattern(dom), f"Patrón inválido: {dom}")
                    self.assertNotIn(dom, {"google.com", "googleapis.com", "gstatic.com", "googleusercontent.com"})

    def test_kosher_block_priority(self) -> None:
        cfg = whitelist_core.default_config()
        for blocked_host in (
            "google.com",
            "www.google.com",
            "gemini.google.com",
            "aistudio.google.com",
            "appsgenaiserver-pa.clients6.google.com",
            "us-central1-aiplatform.googleapis.com",
            "example-com.translate.goog",
            "play.mercadolibre.com.ar",
        ):
            with self.subTest(blocked_host=blocked_host):
                self.assertFalse(cfg.is_allowed(blocked_host))
                self.assertTrue(cfg.is_hard_blocked(blocked_host))

        for allowed_host in (
            "mail.google.com",
            "drive.google.com",
            "docs.google.com",
            "photos.google.com",
            "lh3.googleusercontent.com",
            "www.prog.co.il",
            "mitmachim.top",
            "www.mercadopago.com.ar",
            "www.mercadolibre.com",
        ):
            with self.subTest(allowed_host=allowed_host):
                self.assertTrue(cfg.is_allowed(allowed_host))

        # Mercado Libre marketplace sigue bloqueado aunque Mercado Pago esté activo
        self.assertFalse(cfg.is_allowed("www.mercadolibre.com.ar"))
        self.assertFalse(cfg.is_allowed("articulo.mercadolibre.com.ar"))

    def test_explain_blocked_notes_and_ocsp_heuristic(self) -> None:
        self.assertIn("Bloqueo fijo", whitelist_presets.explain_blocked("www.google.com") or "")
        self.assertIn("YouTube", whitelist_presets.explain_blocked("www.youtube.com") or "")
        self.assertIn("Mercado Libre", whitelist_presets.explain_blocked("www.mercadolibre.com.ar") or "")
        self.assertIn("OCSP/CRL", whitelist_presets.explain_blocked("ocsp2.afip.gob.ar") or "")
        self.assertIsNone(whitelist_presets.explain_blocked("desconocido-sitio.org"))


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

    def test_locksuite_pattern_matching_and_validation(self) -> None:
        self.assertTrue(whitelist_core.is_valid_pattern("ejemplo.com"))
        self.assertTrue(whitelist_core.is_valid_pattern("=www.ejemplo.com"))
        self.assertTrue(whitelist_core.is_valid_pattern("*.ejemplo.com"))
        self.assertTrue(whitelist_core.is_valid_pattern("lh*.googleusercontent.com"))
        self.assertTrue(whitelist_core.is_valid_pattern("*-docs.googleusercontent.com"))

        for bad in ("com", "co.il", "com.ar", "a*.co.il", "1.2.3.4", "**.x.com", "a.*.com", "=*.x.com"):
            with self.subTest(bad=bad):
                self.assertFalse(whitelist_core.is_valid_pattern(bad))

        self.assertTrue(whitelist_core.pattern_matches("=kore.co.il", "kore.co.il"))
        self.assertFalse(whitelist_core.pattern_matches("=kore.co.il", "ads.kore.co.il"))
        self.assertTrue(whitelist_core.pattern_matches("*.ejemplo.com", "sub.ejemplo.com"))
        self.assertFalse(whitelist_core.pattern_matches("*.ejemplo.com", "ejemplo.com"))
        self.assertTrue(whitelist_core.pattern_matches("lh*.googleusercontent.com", "lh3.googleusercontent.com"))
        self.assertFalse(whitelist_core.pattern_matches("lh*.googleusercontent.com", "a.lh3.googleusercontent.com"))

        self.assertEqual(
            whitelist_core.normalize_user_input("https://www.Sefaria.org/texts", exact=True),
            "=www.sefaria.org",
        )
        self.assertEqual(
            whitelist_core.normalize_user_input("lh*.googleusercontent.com"),
            "lh*.googleusercontent.com",
        )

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

    def test_compile_squid_files_and_regex_conversion(self) -> None:
        self.assertEqual(whitelist_core.pattern_to_squid_rule("ejemplo.com"), ("dstdomain", ".ejemplo.com"))
        self.assertEqual(whitelist_core.pattern_to_squid_rule("=www.ejemplo.com"), ("dstdomain", "www.ejemplo.com"))
        self.assertEqual(whitelist_core.pattern_to_squid_rule("*.ejemplo.com"), ("dstdom_regex", r"^.+\.ejemplo\.com$"))
        self.assertEqual(
            whitelist_core.pattern_to_squid_rule("lh*.googleusercontent.com"),
            ("dstdom_regex", r"^lh[^.]*\.googleusercontent\.com$"),
        )
        self.assertEqual(
            whitelist_core.pattern_to_squid_rule("*-aiplatform.googleapis.com"),
            ("dstdom_regex", r"^[^.]*-aiplatform\.googleapis\.com$"),
        )

        cfg = whitelist_core.default_config()
        whitelist_core.toggle_pack(cfg, "hebcal", True)  # hebcal.com + prog www.hebcal.com -> deduplicado sin choque
        compiled = whitelist_core.compile_squid_files(cfg)
        self.assertIn(".hebcal.com", compiled["domains.txt"])
        self.assertNotIn("\n.www.hebcal.com\n", compiled["domains.txt"])
        self.assertIn(r"^lh[^.]*\.googleusercontent\.com$", compiled["domains_regex.txt"])
        self.assertIn("\ngoogle.com\n", compiled["blocked_domains.txt"])
        self.assertIn("\n.www.google.com\n", compiled["blocked_domains.txt"])
        self.assertIn(r"^[^.]*-aiplatform\.googleapis\.com$", compiled["blocked_regex.txt"])

        # Verificar que todos los regex compilados son regex válidos
        for fname in ("domains_regex.txt", "blocked_regex.txt"):
            for line in compiled[fname].splitlines():
                if line and not line.startswith("#"):
                    re.compile(line)

        # Con todo desactivado usa sentinels inertes
        empty_cfg = whitelist_core.WhitelistConfig(packs=[])
        empty_compiled = whitelist_core.compile_squid_files(empty_cfg)
        self.assertIn(whitelist_core.PLACEHOLDER_SENTINEL, empty_compiled["domains.txt"])
        self.assertIn(whitelist_core.REGEX_PLACEHOLDER_SENTINEL, empty_compiled["domains_regex.txt"])
        self.assertIn(whitelist_core.PLACEHOLDER_SENTINEL, empty_compiled["blocked_domains.txt"])
        self.assertIn(whitelist_core.REGEX_PLACEHOLDER_SENTINEL, empty_compiled["blocked_regex.txt"])

    def test_preset_sync_and_legacy_migration(self) -> None:
        cfg = whitelist_core.default_config()
        self.assertFalse(whitelist_core.preset_sync(cfg))  # idempotente

        # Remover un dominio de un preset de fábrica se guarda en excluded y se respeta
        removed = whitelist_core.remove_domain_from_config(cfg, "contacts.google.com", pack_key="gmail")
        self.assertEqual(removed, 1)
        self.assertIn("contacts.google.com", whitelist_core.find_pack(cfg, "gmail").excluded)
        whitelist_core.preset_sync(cfg)
        self.assertNotIn("contacts.google.com", whitelist_core.find_pack(cfg, "gmail").domains)

        # Migración desde domains.txt legado sin config.json
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            legacy_dom = tdir / "domains.txt"
            legacy_dom.write_text(".wikipedia.org\nexacto.ejemplo.org\n", encoding="utf-8")
            migrated = whitelist_core.load_config(tdir / "config.json", legacy_domains_path=legacy_dom)
            self.assertTrue(migrated.is_allowed("es.wikipedia.org"))
            self.assertTrue(migrated.is_allowed("exacto.ejemplo.org"))
            self.assertFalse(migrated.is_allowed("sub.exacto.ejemplo.org"))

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

        cfg = whitelist_core.default_config()
        res_ok = whitelist_core.test_domain_against_config("https://mail.google.com/mail/u/0/", cfg)
        self.assertTrue(res_ok["allowed"])
        self.assertFalse(res_ok["hard_blocked"])

        res_block = whitelist_core.test_domain_against_config("https://www.google.com/search?q=hola", cfg)
        self.assertFalse(res_block["allowed"])
        self.assertTrue(res_block["hard_blocked"])

    def test_apply_config_atomically_success_validation_fail_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            wl_dir = tdir / "whitelist"
            cfg_path = wl_dir / "config.json"

            squid_conf = tdir / "squid.conf"
            squid_conf.write_text(
                "\n".join(
                    [
                        f'acl blocklist dstdomain "{wl_dir / "blocked_domains.txt"}"',
                        f'acl blocklist_regex dstdom_regex -i "{wl_dir / "blocked_regex.txt"}"',
                        f'acl whitelist dstdomain "{wl_dir / "domains.txt"}"',
                        f'acl whitelist_regex dstdom_regex -i "{wl_dir / "domains_regex.txt"}"',
                        "http_access deny all",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            audit_log = tdir / "audit.log"

            fake_squid = tdir / "fake_squid.py"
            fake_squid.write_text(
                """import re, sys
from pathlib import Path
conf = Path(sys.argv[4]).read_text(encoding="utf-8")
paths = re.findall(r'"([^"]+)"', conf)
assert len(paths) == 4, f"esperados 4 archivos ACL, recibidos {paths}"
for p in paths:
    txt = Path(p).read_text(encoding="utf-8")
    if "bad-syntax-trigger.invalid" in txt:
        sys.stderr.write("ERROR: bad acl\\n")
        sys.exit(1)
sys.exit(0)
""",
                encoding="utf-8",
            )

            reload_ok = tdir / "reload_ok.py"
            reload_ok.write_text("import sys; sys.exit(0)\n", encoding="utf-8")
            reload_fail = tdir / "reload_fail.py"
            reload_fail.write_text("import sys; sys.stderr.write('reload failed\\n'); sys.exit(1)\n", encoding="utf-8")

            # 1. Camino exitoso inicial
            cfg1 = whitelist_core.default_config()
            whitelist_core.toggle_pack(cfg1, "sefaria", True)
            res = whitelist_core.apply_config_atomically(
                cfg1,
                config_path=cfg_path,
                whitelist_dir=wl_dir,
                squid_conf_path=squid_conf,
                squid_cmd=(sys.executable, str(fake_squid)),
                reload_cmd=(sys.executable, str(reload_ok)),
                audit_log_path=audit_log,
                action_summary="Test OK",
            )
            self.assertGreater(res["active_services"], 7)
            self.assertTrue(cfg_path.exists())
            self.assertTrue((wl_dir / "domains.txt").exists())
            self.assertTrue((wl_dir / "domains_regex.txt").exists())
            self.assertTrue((wl_dir / "blocked_domains.txt").exists())
            self.assertTrue((wl_dir / "blocked_regex.txt").exists())
            self.assertIn("www.sefaria.org", (wl_dir / "domains.txt").read_text(encoding="utf-8"))

            # 2. Fallo de validación squid -k parse: config viva intacta
            cfg2 = whitelist_core.load_config(cfg_path)
            whitelist_core.add_domain_to_pack(cfg2, "bad-syntax-trigger.invalid")
            with self.assertRaises(whitelist_core.WhitelistValidationError):
                whitelist_core.apply_config_atomically(
                    cfg2,
                    config_path=cfg_path,
                    whitelist_dir=wl_dir,
                    squid_conf_path=squid_conf,
                    squid_cmd=(sys.executable, str(fake_squid)),
                    reload_cmd=(sys.executable, str(reload_ok)),
                    audit_log_path=audit_log,
                )
            self.assertNotIn("bad-syntax-trigger.invalid", (wl_dir / "domains.txt").read_text(encoding="utf-8"))

            # 3. Fallo en reload: rollback completo de config.json y ACLs
            cfg3 = whitelist_core.load_config(cfg_path)
            whitelist_core.toggle_pack(cfg3, "hebrewbooks", True)
            with self.assertRaises(whitelist_core.WhitelistApplyError):
                whitelist_core.apply_config_atomically(
                    cfg3,
                    config_path=cfg_path,
                    whitelist_dir=wl_dir,
                    squid_conf_path=squid_conf,
                    squid_cmd=(sys.executable, str(fake_squid)),
                    reload_cmd=(sys.executable, str(reload_fail)),
                    audit_log_path=audit_log,
                )
            reloaded = whitelist_core.load_config(cfg_path)
            self.assertFalse(whitelist_core.find_pack(reloaded, "hebrewbooks").enabled)
            self.assertNotIn("hebrewbooks.org", (wl_dir / "domains.txt").read_text(encoding="utf-8"))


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

    def test_clean_user_caches_and_dir_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            thumbs = home / ".cache" / "thumbnails" / "normal"
            trash = home / ".local" / "share" / "Trash" / "files"
            keep = home / "Documentos"
            thumbs.mkdir(parents=True)
            trash.mkdir(parents=True)
            keep.mkdir(parents=True)
            (thumbs / "a.png").write_bytes(b"x" * 1024)
            (trash / "viejo.txt").write_bytes(b"y" * 2048)
            (keep / "importante.txt").write_bytes(b"z" * 512)

            freed = estado_sistema.clean_user_caches(home)
            self.assertEqual(freed, 3072)
            self.assertFalse((thumbs / "a.png").exists())
            self.assertFalse((trash / "viejo.txt").exists())
            self.assertTrue((keep / "importante.txt").exists())


class TestZeroCpuTools(unittest.TestCase):
    def test_selector_simbolos_filter(self) -> None:
        res_all = selector_simbolos.filter_catalog("")
        self.assertGreaterEqual(len(res_all), 30)
        res_shekel = selector_simbolos.filter_catalog("shekel")
        self.assertEqual(len(res_shekel), 1)
        self.assertEqual(res_shekel[0][0], "₪")
        res_cat = selector_simbolos.filter_catalog("", "Flechas/Mate")
        self.assertTrue(all(item[2] == "Flechas/Mate" for item in res_cat))

    def test_compartir_wifi_build_share_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root_dir = Path(tmp)
            sample = root_dir / "hola mundo.pdf"
            sample.write_bytes(b"%PDF-1.4")

            serve_dir_f, url_f = compartir_wifi.build_share_target(sample, "192.168.1.50", 8088)
            self.assertEqual(serve_dir_f, root_dir.resolve())
            self.assertEqual(url_f, "http://192.168.1.50:8088/hola%20mundo.pdf")

            serve_dir_d, url_d = compartir_wifi.build_share_target(root_dir, "192.168.1.50", 8088)
            self.assertEqual(serve_dir_d, root_dir.resolve())
            self.assertEqual(url_d, "http://192.168.1.50:8088/")

        self.assertTrue(compartir_wifi.is_lan_ip("192.168.1.5"))
        self.assertTrue(compartir_wifi.is_lan_ip("10.0.0.2"))
        self.assertTrue(compartir_wifi.is_lan_ip("127.0.0.1"))
        self.assertFalse(compartir_wifi.is_lan_ip("8.8.8.8"))
        self.assertFalse(compartir_wifi.is_lan_ip("1.1.1.1"))

        wifi_payload = compartir_wifi.build_wifi_qr_payload("MiRed", "Clave123")
        self.assertEqual(wifi_payload, "WIFI:T:WPA;S:MiRed;P:Clave123;;")
        ok_qr, _msg_qr = compartir_wifi.decode_qr_image(Path("/no-existe-qr.png"))
        self.assertFalse(ok_qr)

    def test_compartir_wifi_http_single_file_isolation(self) -> None:
        from functools import partial
        import threading
        import urllib.error
        import urllib.request

        with tempfile.TemporaryDirectory() as tmp:
            root_dir = Path(tmp)
            shared = root_dir / "permitido.txt"
            sibling = root_dir / "privado.txt"
            hidden = root_dir / ".secreto"
            shared.write_text("contenido-ok", encoding="utf-8")
            sibling.write_text("no-compartido", encoding="utf-8")
            hidden.write_text("clave", encoding="utf-8")

            handler = partial(compartir_wifi.RestrictedShareHandler, directory=str(root_dir), single_file=shared)
            srv = compartir_wifi.ReusableTCPServer(("127.0.0.1", 0), handler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with opener.open(f"http://127.0.0.1:{port}/permitido.txt", timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.read().decode("utf-8"), "contenido-ok")

                for forbidden in ("/", "/privado.txt", "/.secreto"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        opener.open(f"http://127.0.0.1:{port}{forbidden}", timeout=3)
                    self.assertEqual(ctx.exception.code, 403)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_sha256_check_and_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "archivo.bin"
            sample.write_bytes(b"hola mundo")
            digest = sha256_check.compute_sha256(sample)
            self.assertEqual(len(digest), 64)
            self.assertEqual(sha256_check.compare_hash(digest, digest.upper() + "  archivo.bin"), "match")
            self.assertEqual(sha256_check.compare_hash(digest, "0" * 64), "mismatch")
            self.assertEqual(sha256_check.compare_hash(digest, "   "), "empty")

    def test_buscador_contenido_office_duplicates_and_trash(self) -> None:
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            root_dir = Path(tmp)
            docx_file = root_dir / "informe.docx"
            with zipfile.ZipFile(docx_file, "w") as zf:
                zf.writestr("word/document.xml", "<w:p><w:t>Presupuesto anual aprobado 2027</w:t></w:p>")

            txt1 = root_dir / "nota1.txt"
            txt2 = root_dir / "nota1_copia.txt"
            txt1.write_text("contenido identico para deduplicar", encoding="utf-8")
            txt2.write_text("contenido identico para deduplicar", encoding="utf-8")

            hits = buscador_contenido.search_content(root_dir, "presupuesto", scope="office")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0].path.name, "informe.docx")

            by_name = buscador_contenido.search_by_name(root_dir, name_query="nota1", ext_filter=".txt")
            self.assertEqual(len(by_name), 2)

            dups = buscador_contenido.find_duplicates(root_dir, min_kb=0)
            self.assertEqual(len(dups), 1)
            self.assertEqual(len(dups[0].paths), 2)

            # También probar búsqueda DOCX desde asistente_core
            a = asistente_core.LocalAssistant(home_dir=root_dir)
            r_docx = a.handle("busca donde dice presupuesto")
            self.assertEqual(r_docx.intent, "files_content")
            self.assertEqual(r_docx.items[0]["title"], "informe.docx")

    def test_herramientas_archivos_encoding_and_unique_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "hebreo.txt"
            # "שלום" en Windows-1255 (cp1255)
            p.write_bytes("שלום".encode("cp1255"))
            ok, _msg, out = herramientas_archivos.convert_text_encoding(p, "cp1255_utf8")
            self.assertTrue(ok)
            assert out is not None
            self.assertEqual(out.read_text(encoding="utf-8"), "שלום")

            crlf = Path(tmp) / "win.txt"
            crlf.write_bytes(b"linea1\r\nlinea2\r\n")
            ok2, _msg2, out2 = herramientas_archivos.convert_text_encoding(crlf, "dos2unix")
            self.assertTrue(ok2)
            assert out2 is not None
            self.assertEqual(out2.read_bytes(), b"linea1\nlinea2\n")

    def test_calendario_hebreo_and_zmanim(self) -> None:
        from datetime import date

        # Fechas verificadas para 5787
        rh = calendario_hebreo.gregorian_to_hebrew(date(2026, 9, 12))
        self.assertEqual((rh.year, rh.month, rh.day), (5787, 7, 1))
        self.assertEqual(calendario_hebreo.hebrew_to_gregorian(rh), date(2026, 9, 12))

        chanukah = calendario_hebreo.gregorian_to_hebrew(date(2026, 12, 7))
        self.assertEqual((chanukah.year, chanukah.month, chanukah.day), (5787, 9, 27))
        self.assertIn("Jánuca (Día 3)", calendario_hebreo.get_jewish_holidays(date(2026, 12, 7)))
        self.assertEqual(calendario_hebreo.get_parasha_for_shabbat(date(2026, 12, 12)), "Miketz")

        pesach = calendario_hebreo.gregorian_to_hebrew(date(2027, 4, 22))
        self.assertEqual((pesach.year, pesach.month, pesach.day), (5787, 1, 15))
        self.assertIn("Pésaj (Día 1)", calendario_hebreo.get_jewish_holidays(date(2027, 4, 22)))

        zmanim = dict(calendario_hebreo.compute_zmanim_list(date(2026, 12, 7), -34.6037, -58.3816, -3.0, 18))
        self.assertIn("Netz HaJamá (Salida del sol)", zmanim)
        self.assertIn("Shkiá (Puesta del sol)", zmanim)
        self.assertNotEqual(zmanim["Shkiá (Puesta del sol)"], "--:--")

        # DST en resolve_tz_hours (Buenos Aires constante -3.0; Jerusalén +2 invierno / +3 verano si tzdata disponible)
        self.assertEqual(calendario_hebreo.resolve_tz_hours("Buenos Aires, AR", date(2026, 7, 15), -3.0), -3.0)
        if calendario_hebreo.ZoneInfo is not None:
            try:
                calendario_hebreo.ZoneInfo("Asia/Jerusalem")
                self.assertEqual(calendario_hebreo.resolve_tz_hours("Jerusalén, IL", date(2026, 1, 15), 2.0), 2.0)
                self.assertEqual(calendario_hebreo.resolve_tz_hours("Jerusalén, IL", date(2026, 7, 15), 2.0), 3.0)
            except Exception:
                pass

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "calendario_hebreo.py"), "--cli", "--date", "2026-12-07"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("27 de Kislev de 5787", proc.stdout)

    def test_centro_utilidades_catalog_and_cli(self) -> None:
        self.assertGreaterEqual(len(centro_utilidades.TOOL_CATALOG), 20)
        qr_hits = centro_utilidades.filter_tools("qr")
        self.assertTrue(any(it.id == "compartir-wifi" for it in qr_hits))
        pdf_hits = centro_utilidades.filter_tools("", "PDF y Documentos")
        self.assertTrue(all(it.category == "PDF y Documentos" for it in pdf_hits))

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "centro_utilidades.py"), "--list"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("Calendario Hebreo", proc.stdout)


class TestAsistenteLocal(unittest.TestCase):
    def test_calc_percentages_and_unit_conversions(self) -> None:
        a = asistente_core.LocalAssistant()
        r_pct = a.handle("15% de 48000")
        self.assertEqual(r_pct.intent, "calc")
        self.assertIn("7.200", r_pct.summary)

        r_conv = a.handle("1.5 gb a mb")
        self.assertEqual(r_conv.intent, "calc")
        self.assertIn("1536", r_conv.summary)

        r_math = a.handle("cuanto es (100 + 50) * 3")
        self.assertEqual(r_math.intent, "calc")
        self.assertIn("450", r_math.summary)

    def test_file_search_heavy_duplicates_and_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desc = home / "Descargas"
            docs = home / "Documentos"
            desc.mkdir()
            docs.mkdir()

            f1 = desc / "factura_luz.pdf"
            f2 = desc / "copia_factura.pdf"
            f3 = desc / "video_grande.mp4"
            f4 = docs / "contrato_alquiler.txt"

            f1.write_bytes(b"ABCD" * 50)
            f2.write_bytes(b"ABCD" * 50)  # duplicado exacto de f1
            f3.write_bytes(b"Z" * 10000)
            f4.write_text("Contrato de alquiler departamento centro 2026\n", encoding="utf-8")

            a = asistente_core.LocalAssistant(home_dir=home)

            res_pdf = a.handle("busca pdfs en descargas")
            self.assertEqual(res_pdf.intent, "files_search")
            self.assertEqual(len(res_pdf.items), 2)

            res_heavy = a.handle("archivos mas pesados")
            self.assertEqual(res_heavy.intent, "files_heavy")
            self.assertTrue(res_heavy.items[0]["title"].startswith("video_grande.mp4"))

            res_dup = a.handle("archivos duplicados en descargas")
            self.assertEqual(res_dup.intent, "files_duplicates")
            self.assertEqual(len(res_dup.items), 1)

            res_txt = a.handle("busca donde dice alquiler en documentos")
            self.assertEqual(res_txt.intent, "files_content")
            self.assertEqual(len(res_txt.items), 1)
            self.assertEqual(res_txt.items[0]["title"], "contrato_alquiler.txt")

    def test_organize_preview_apply_and_undo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desc = home / "Descargas"
            desc.mkdir()
            (desc / "manual.pdf").write_bytes(b"%PDF")
            (desc / "foto.png").write_bytes(b"PNG")
            (desc / ".oculto").write_text("no tocar", encoding="utf-8")

            a = asistente_core.LocalAssistant(home_dir=home)
            res = a.handle("ordena descargas por tipo")
            self.assertEqual(res.intent, "organize_preview")
            self.assertIsNotNone(res.organize_plan)
            assert res.organize_plan is not None
            self.assertEqual(len(res.organize_plan.moves), 2)
            # Vista previa no movió nada aún
            self.assertTrue((desc / "manual.pdf").exists())

            undo_file = asistente_core.default_undo_path(home)
            moved, errs = asistente_core.apply_organize_plan(res.organize_plan, undo_path=undo_file)
            self.assertEqual(moved, 2)
            self.assertEqual(errs, [])
            self.assertTrue((desc / "Documentos" / "manual.pdf").is_file())
            self.assertTrue((desc / "Imagenes" / "foto.png").is_file())
            self.assertTrue((desc / ".oculto").is_file())

            restored, undo_errs = asistente_core.undo_last_organize(undo_path=undo_file)
            self.assertEqual(restored, 2)
            self.assertEqual(undo_errs, [])
            self.assertTrue((desc / "manual.pdf").is_file())
            self.assertTrue((desc / "foto.png").is_file())
            self.assertFalse((desc / "Documentos").exists())

    def test_notes_summarize_and_kb_help(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            a = asistente_core.LocalAssistant(home_dir=home)

            r_note = a.handle("anota comprar pilas para el mouse")
            self.assertEqual(r_note.intent, "note_add")
            r_list = a.handle("ver mis notas")
            self.assertEqual(r_list.intent, "note_list")
            self.assertIn("comprar pilas para el mouse", r_list.items[0]["title"])

            doc = home / "articulo.txt"
            doc.write_text(
                "Debian es un sistema operativo libre muy estable para computadoras antiguas. "
                "XFCE consume poca memoria RAM y mantiene una interfaz familiar como Windows. "
                "El uso de zRAM comprime páginas en memoria para evitar bloqueos con 2 GB. "
                "Squid y nftables protegen la navegación mediante lista blanca sin evasión. "
                "Los usuarios pueden crear programas livianos propios en Python dentro de su carpeta.",
                encoding="utf-8",
            )
            r_sum = a.handle(f"resumir {doc}")
            self.assertEqual(r_sum.intent, "summarize")
            self.assertGreaterEqual(len(r_sum.items), 3)

            r_help = a.handle("como saco texto de una imagen")
            self.assertEqual(r_help.intent, "kb_help")
            self.assertTrue(any("ocr-captura" in str(act.payload) for act in r_help.actions))

    def test_cli_query_runs_cleanly(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "asistente_local.py"), "--query", "ver atajos"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("Win + A", proc.stdout)

    def test_assistant_thread_safety_new_intents_and_docx_summary(self) -> None:
        import threading
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            docx = home / "informe.docx"
            with zipfile.ZipFile(docx, "w") as zf:
                zf.writestr(
                    "word/document.xml",
                    "<w:p><w:t>Linux liviano funciona rapido en equipos con poca memoria RAM. "
                    "El sistema utiliza compresion zRAM para evitar bloqueos diarios. "
                    "La lista blanca con Squid y nftables protege la navegacion web.</w:t></w:p>",
                )

            a = asistente_core.LocalAssistant(home_dir=home)
            results: list[asistente_core.AssistantResult] = []
            errors: list[Exception] = []

            def worker() -> None:
                try:
                    results.append(a.handle("como saco texto de una imagen", execute_side_effects=False))
                except Exception as exc:
                    errors.append(exc)

            t = threading.Thread(target=worker)
            t.start()
            t.join(timeout=5)
            self.assertEqual(errors, [], f"Error en hilo secundario SQLite: {errors}")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].intent, "kb_help")

            r_open = a.handle("abrir calculadora")
            self.assertEqual(r_open.intent, "open_app")
            self.assertTrue(any("qalculate" in str(act.payload) for act in r_open.actions))

            r_wifi = a.handle("apagar wifi")
            self.assertEqual(r_wifi.intent, "wifi_control")
            self.assertTrue(any(act.payload.get("action") == "wifi_off" for act in r_wifi.actions))

            r_bright = a.handle("subir brillo")
            self.assertEqual(r_bright.intent, "brightness")

            r_wl = a.handle("pagina bloqueada lista blanca")
            self.assertEqual(r_wl.intent, "kb_help")
            self.assertTrue(any("pkexec" in str(act.payload.get("cmd", [])) for act in r_wl.actions))

            r_heb_today = a.handle("que fecha hebrea es hoy")
            self.assertEqual(r_heb_today.intent, "hebrew_today")
            self.assertIn("Parashá", r_heb_today.summary)

            r_docx_sum = a.handle(f"resumir {docx}")
            self.assertEqual(r_docx_sum.intent, "summarize")
            self.assertGreaterEqual(len(r_docx_sum.items), 1)

    def test_appearance_clean_and_ui_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            thumbs = home / ".cache" / "thumbnails"
            thumbs.mkdir(parents=True)
            (thumbs / "img.png").write_bytes(b"12345")

            a = asistente_core.LocalAssistant(home_dir=home)
            self.assertEqual(a.handle("modo oscuro").intent, "theme_dark")
            self.assertEqual(a.handle("letra muy chica").intent, "text_scale")
            self.assertEqual(a.handle("limpiar temporales").intent, "clean_user")
            self.assertEqual(asistente_core.clean_user_caches_safe(home), 5)

            r_cdn = a.handle("una pagina carga rota sin fotos")
            self.assertEqual(r_cdn.intent, "kb_help")
            self.assertTrue(any("whitelist-manager" in str(act.payload) for act in r_cdn.actions))

            r_heb = a.handle("cuando es shabat o zmanim calendario hebreo")
            self.assertEqual(r_heb.intent, "kb_help")
            self.assertTrue(any("calendario-hebreo" in str(act.payload) for act in r_heb.actions))

        import asistente_local
        import tkinter as tk
        try:
            app = asistente_local.AssistantWindow(initial_query="15% de 48000")
        except tk.TclError:
            self.skipTest("Sin entorno gráfico disponible para Tk.")
        app.root.after(250, app.close)
        app.run()

    def test_assistant_v2_voseo_typos_and_anti_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desc = home / "Descargas"
            desc.mkdir()
            (desc / "factura.pdf").write_bytes(b"%PDF")
            a = asistente_core.LocalAssistant(home_dir=home)

            # Voseo y typos
            r_app = a.handle("abrime la calculadora")
            self.assertEqual(r_app.intent, "open_app")
            self.assertTrue(any("qalculate" in str(act.payload) for act in r_app.actions))

            r_wifi = a.handle("wiffi apagar")
            self.assertEqual(r_wifi.intent, "wifi_control")
            self.assertEqual(r_wifi.actions[0].payload.get("action"), "wifi_off")

            r_slow = a.handle("la compu se tildo")
            self.assertEqual(r_slow.intent, "diagnose")

            r_imp = a.handle("imprecsora no anda")
            self.assertEqual(r_imp.intent, "kb_help")
            self.assertIn("impresor", (r_imp.title + " " + r_imp.summary).lower())

            r_pfd = a.handle("buscame pfd en descargas")
            self.assertEqual(r_pfd.intent, "files_search")
            self.assertEqual(len(r_pfd.items), 1)

            # Regresión anti-colisiones
            r_annot = a.handle("anotar en un pdf")
            self.assertNotEqual(r_annot.intent, "note_add")
            self.assertEqual(r_annot.intent, "file_tool_action")

            r_usb = a.handle("memoria usb conectada")
            self.assertNotEqual(r_usb.intent, "diagnose")
            self.assertEqual(r_usb.intent, "drives")

            r_dark_screen = a.handle("pantalla muy oscura")
            self.assertNotEqual(r_dark_screen.intent, "theme_dark")
            self.assertEqual(r_dark_screen.intent, "brightness")

            r_txt_files = a.handle("buscar archivos de texto")
            self.assertNotEqual(r_txt_files.intent, "text_scale")
            self.assertEqual(r_txt_files.intent, "files_search")

            r_note = a.handle("anota comprar pilas para el mouse")
            self.assertEqual(r_note.intent, "note_add")

    def test_assistant_v2_context_followups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desc = home / "Descargas"
            docs = home / "Documentos"
            desc.mkdir()
            docs.mkdir()
            (desc / "presupuesto_desc.pdf").write_bytes(b"%PDF")
            (docs / "contrato_doc.pdf").write_bytes(b"%PDF")
            (docs / "resumen_doc.txt").write_text(
                "Debian es estable en equipos antiguos con poca memoria. "
                "XFCE consume poca RAM y ofrece barra estilo Windows. "
                "zRAM ayuda a mantener fluidez diaria sin bloqueos.",
                encoding="utf-8",
            )

            a = asistente_core.LocalAssistant(home_dir=home)
            r1 = a.handle("busca pdfs en descargas")
            self.assertEqual(r1.intent, "files_search")
            self.assertEqual(len(r1.items), 1)

            r2 = a.handle("y en documentos")
            self.assertEqual(r2.intent, "files_search")
            self.assertTrue(any("contrato_doc.pdf" in it["title"] for it in r2.items))

            r_pick = a.handle("abrir el 1")
            self.assertEqual(r_pick.intent, "context_pick")

            r_dup = a.handle("ahora duplicados")
            self.assertEqual(r_dup.intent, "files_duplicates")

            a.handle("busca txt en documentos")
            r_sum_pick = a.handle("resumir el 1")
            self.assertEqual(r_sum_pick.intent, "summarize")

    def test_assistant_v2_calc_finance_units_and_dates(self) -> None:
        a = asistente_core.LocalAssistant()
        self.assertIn("96", a.handle("12 por 8").summary)
        self.assertIn("125", a.handle("500 dividido 4").summary)
        self.assertIn("12", a.handle("raiz cuadrada de 144").summary)
        self.assertIn("20.000", a.handle("120000 en 6 cuotas").summary)
        self.assertIn("12.100", a.handle("iva de 10000").summary)
        self.assertIn("10.000", a.handle("sacar iva de 12100").summary)
        self.assertIn("28.000", a.handle("descuento 20% de 35000").summary)
        self.assertIn("25,4", a.handle("10 pulgadas a cm").summary.replace(".", ","))
        self.assertEqual(a.handle("2 libras a kg").intent, "calc")
        self.assertEqual(a.handle("100 km/h a m/s").intent, "calc")
        self.assertEqual(a.handle("cuantos dias hay entre 01/01/2026 y 11/01/2026").intent, "calc")
        self.assertIn("10 día(s)", a.handle("cuantos dias hay entre 01/01/2026 y 11/01/2026").summary)
        self.assertEqual(a.handle("que fecha es en 10 dias").intent, "calc")

    def test_assistant_v2_hebrew_and_locksuite_live(self) -> None:
        a = asistente_core.LocalAssistant()
        r_velas = a.handle("hora de velas")
        self.assertEqual(r_velas.intent, "hebrew_zmanim")
        self.assertIn("Velas", r_velas.summary)

        r_zman = a.handle("zmanim hoy")
        self.assertEqual(r_zman.intent, "hebrew_zmanim")
        self.assertGreaterEqual(len(r_zman.items), 5)

        r_pesaj = a.handle("cuando es pesaj")
        self.assertEqual(r_pesaj.intent, "hebrew_holiday")
        self.assertIn("Pésaj", r_pesaj.summary)

        r_conv = a.handle("que fecha hebrea es 15/05/2027")
        self.assertEqual(r_conv.intent, "hebrew_convert")
        self.assertIn("5787", r_conv.summary)

        # Lista blanca LockSuite en vivo (usando carpeta temporal de ACLs)
        with tempfile.TemporaryDirectory() as tmp:
            wl_dir = Path(tmp)
            (wl_dir / "domains.txt").write_text(".sefaria.org\n", encoding="utf-8")
            (wl_dir / "domains_regex.txt").write_text("", encoding="utf-8")
            (wl_dir / "blocked_domains.txt").write_text(".youtube.com\n", encoding="utf-8")
            (wl_dir / "blocked_regex.txt").write_text("", encoding="utf-8")

            r_ok = asistente_core.inspect_whitelist_query("puedo entrar a sefaria.org?", whitelist_dir=wl_dir)
            assert r_ok is not None
            self.assertEqual(r_ok.intent, "whitelist_check")
            self.assertIn("PERMITIDO", r_ok.summary)

            r_blk = asistente_core.inspect_whitelist_query("por que se bloquea youtube.com?", whitelist_dir=wl_dir)
            assert r_blk is not None
            self.assertEqual(r_blk.intent, "whitelist_check")
            self.assertIn("BLOQUEADO", r_blk.summary)

            r_list = asistente_core.inspect_whitelist_query("que paginas estan permitidas", whitelist_dir=wl_dir)
            assert r_list is not None
            self.assertEqual(r_list.intent, "whitelist_list")
            self.assertGreaterEqual(len(r_list.items), 20)

        # Vía LocalAssistant.handle()
        self.assertEqual(a.handle("puedo entrar a sefaria.org?").intent, "whitelist_check")
        self.assertEqual(a.handle("esta permitido zoom?").intent, "whitelist_check")
        self.assertEqual(a.handle("por que se bloquea youtube.com?").intent, "whitelist_check")

    def test_assistant_v2_new_utilities_and_office_search(self) -> None:
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            docs = home / "Documentos"
            sub = docs / "Proyecto"
            sub.mkdir(parents=True)

            # .xlsx y .pptx sintéticos
            xlsx = docs / "gastos.xlsx"
            with zipfile.ZipFile(xlsx, "w") as zf:
                zf.writestr("xl/sharedStrings.xml", "<sst><si><t>Honorarios Marzo</t></si></sst>")
            pptx = docs / "charla.pptx"
            with zipfile.ZipFile(pptx, "w") as zf:
                zf.writestr("ppt/slides/slide1.xml", "<p:sld><a:t>Energia solar en escuelas</a:t></p:sld>")

            # Archivo para búsqueda difusa y resumen por nombre
            (sub / "presupuesto_final.txt").write_text(
                "El presupuesto anual contempla equipos de bajo consumo. "
                "Se prioriza mantenimiento sencillo y respaldo mensual. "
                "Las herramientas libres permiten trabajar sin licencias costosas.",
                encoding="utf-8",
            )

            a = asistente_core.LocalAssistant(home_dir=home)
            self.assertGreaterEqual(len(a.kb.entries), 50)

            r_xlsx = a.handle("busca donde dice honorarios en documentos")
            self.assertEqual(r_xlsx.intent, "files_content")
            self.assertEqual(r_xlsx.items[0]["title"], "gastos.xlsx")

            r_pptx = a.handle("busca donde dice solar en documentos")
            self.assertEqual(r_pptx.intent, "files_content")
            self.assertEqual(r_pptx.items[0]["title"], "charla.pptx")

            r_fuzzy = a.handle("busca presupesto en documentos")
            self.assertEqual(r_fuzzy.intent, "files_search")
            self.assertTrue(any("presupuesto_final.txt" in it["title"] for it in r_fuzzy.items))

            r_sum_name = a.handle("resumir presupuesto_final")
            self.assertEqual(r_sum_name.intent, "summarize")
            self.assertIn("Temas:", r_sum_name.summary)

            r_sizes = a.handle("carpetas mas pesadas en documentos")
            self.assertEqual(r_sizes.intent, "folder_sizes")
            self.assertGreaterEqual(len(r_sizes.items), 1)

            r_pw = a.handle("generar contrasena segura")
            self.assertEqual(r_pw.intent, "password_gen")
            self.assertEqual(len(r_pw.items), 3)

            r_timer = a.handle("temporizador 10 min sacar el pan")
            self.assertEqual(r_timer.intent, "timer")
            self.assertEqual(r_timer.actions[0].payload.get("seconds"), 600)

            r_wc = a.handle("contar palabras: hola mundo linux liviano")
            self.assertEqual(r_wc.intent, "text_tool")
            self.assertIn("4 palabra(s)", r_wc.summary)

            r_up = a.handle("pasar a mayusculas: hola mundo")
            self.assertEqual(r_up.intent, "text_tool")
            self.assertEqual(r_up.summary, "HOLA MUNDO")

            # Notas: agregar, buscar y borrar
            a.handle("anota revisar factura de gas")
            a.handle("anota comprar cuaderno azul")
            r_ns = a.handle("buscar en mis notas gas")
            self.assertEqual(r_ns.intent, "note_list")
            self.assertEqual(len(r_ns.items), 1)
            ok_del, _msg = asistente_core.delete_quick_note(1, home)
            self.assertTrue(ok_del)
            self.assertEqual(len(asistente_core.read_quick_notes(home)), 1)

            r_kbd = a.handle("teclado hebreo")
            self.assertEqual(r_kbd.intent, "keyboard_layout")
            self.assertEqual(r_kbd.actions[0].payload.get("layout"), "latam,il")

            r_net = a.handle("diagnostico de red")
            self.assertEqual(r_net.intent, "network_diagnose")
            self.assertGreaterEqual(len(r_net.items), 3)

            r_lock = a.handle("bloquear pantalla")
            self.assertEqual(r_lock.intent, "power_session")

            r_dir = a.handle("abrir descargas")
            self.assertEqual(r_dir.intent, "open_app")
            self.assertEqual(r_dir.actions[0].kind, "open_folder")

            # CLI --json
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "tools" / "asistente_local.py"), "--query", "15% de 48000", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn('"intent": "calc"', proc.stdout)

    def test_config_mouse_helpers_and_assistant_intent(self) -> None:
        import config_mouse

        xinput_sample = "\n".join(
            [
                "⎡ Virtual core pointer                    \tid=2\t[master pointer  (3)]",
                "⎜   ↳ Virtual core XTEST pointer          \tid=4\t[slave  pointer  (2)]",
                "⎜   ↳ Logitech USB Optical Mouse          \tid=9\t[slave  pointer  (2)]",
                "⎜   ↳ ELAN0501:00 Touchpad                \tid=12\t[slave  pointer  (2)]",
                "⎜   ↳ Power Button                        \tid=6\t[slave  pointer  (2)]",
            ]
        )
        devs = config_mouse.parse_xinput_pointers(xinput_sample)
        self.assertEqual([d["id"] for d in devs], [9, 12])
        self.assertFalse(devs[0]["is_touchpad"])
        self.assertTrue(devs[1]["is_touchpad"])

        props_sample = (
            "Device 'Logitech USB Optical Mouse':\n"
            "\tlibinput Accel Speed (291): 0.150000\n"
            "\tlibinput Accel Profile Enabled (294): 0, 1, 0\n"
        )
        props = config_mouse.parse_available_props(props_sample)
        self.assertIn("libinput Accel Speed", props)
        self.assertEqual(config_mouse.parse_prop_values_count(props_sample, "libinput Accel Profile Enabled"), 3)

        bad = config_mouse.MouseSettings(speed=5.0, profile="bogus", scroll_distance=99, double_click_ms=10, cursor_size=99).clamp()
        self.assertEqual(bad.speed, 1.0)
        self.assertEqual(bad.profile, "flat")
        self.assertEqual(bad.scroll_distance, 50)
        self.assertEqual(bad.double_click_ms, 250)
        self.assertEqual(bad.cursor_size, 24)
        self.assertEqual(config_mouse.speed_label(0.0), "Normal (0%)")
        self.assertEqual(config_mouse.speed_label(0.25), "Más rápido (+25%)")
        self.assertEqual(config_mouse.speed_label(-0.2), "Más lento (-20%)")

        with tempfile.TemporaryDirectory() as tmp:
            cfg_p = Path(tmp) / "mouse.json"
            auto_p = Path(tmp) / "mouse-config-apply.desktop"
            saved = config_mouse.MouseSettings(speed=0.55, profile="adaptive", double_click_ms=350, cursor_size=32)
            config_mouse.save_settings(saved, cfg_p)
            loaded = config_mouse.load_settings(cfg_p)
            self.assertEqual((loaded.speed, loaded.profile, loaded.double_click_ms, loaded.cursor_size), (0.55, "adaptive", 350, 32))
            config_mouse.ensure_autostart_entry(auto_p)
            auto_txt = auto_p.read_text(encoding="utf-8")
            self.assertIn("config-mouse --apply", auto_txt)
            self.assertIn("StartupNotify=false", auto_txt)

        a = asistente_core.LocalAssistant()
        r_mouse = a.handle("mejorar sensibilidad del mouse")
        self.assertEqual(r_mouse.intent, "mouse_config")
        self.assertTrue(any("config-mouse" in str(act.payload) for act in r_mouse.actions))

    def test_attach_scrollbars_helper(self) -> None:
        import tkinter as tk
        from tkinter import ttk
        import ui_theme

        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin entorno gráfico disponible para Tk.")
        try:
            root.withdraw()
            txt = tk.Text(root, width=20, height=4, wrap=tk.NONE)
            frame_txt = ui_theme.attach_scrollbars(root, txt, horizontal=True)
            frame_txt.pack(fill=tk.BOTH, expand=True)
            self.assertTrue(txt.cget("yscrollcommand"))
            self.assertTrue(txt.cget("xscrollcommand"))

            tree = ttk.Treeview(root, columns=("a",), show="headings")
            frame_tree = ui_theme.attach_scrollbars(root, tree)
            frame_tree.pack(fill=tk.BOTH, expand=True)
            self.assertTrue(tree.cget("yscrollcommand"))
            self.assertEqual(len(frame_txt.winfo_children()), 2)  # vsb + hsb
            self.assertEqual(len(frame_tree.winfo_children()), 1)  # vsb
        finally:
            root.destroy()

    def test_all_zero_cpu_guis_render_cleanly(self) -> None:
        import tkinter as tk

        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError:
            self.skipTest("Sin entorno gráfico disponible para Tk.")

        smoke_script = """
import gc, sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
import estado_sistema, compartir_wifi, selector_simbolos, sha256_check
import buscador_contenido, herramientas_archivos, calendario_hebreo
import rescate_discos, paquetes_offline, centro_utilidades, asistente_local, config_mouse

orig_mainloop = tk.Tk.mainloop
def _auto_close(win, n=0):
    win.update()
    win.after(120, win.destroy)
    orig_mainloop(win, n)
tk.Tk.mainloop = _auto_close

for name, fn in [
    ('estado_sistema', estado_sistema.launch_gui),
    ('compartir_wifi', compartir_wifi.launch_gui),
    ('selector_simbolos', selector_simbolos.launch_picker),
    ('sha256_check', lambda: sha256_check.launch_gui([])),
    ('buscador_contenido', buscador_contenido.launch_gui),
    ('herramientas_archivos', herramientas_archivos.launch_gui),
    ('calendario_hebreo', calendario_hebreo.launch_gui),
    ('rescate_discos', rescate_discos.launch_gui),
    ('paquetes_offline', paquetes_offline.launch_gui),
    ('centro_utilidades', centro_utilidades.launch_gui),
    ('config_mouse', config_mouse.launch_gui),
    ('asistente_local', lambda: asistente_local.AssistantWindow(initial_query='ver atajos').run()),
]:
    rc = fn()
    assert rc == 0, f'{name} rc={rc}'
    gc.collect()
"""
        proc = subprocess.run(
            [sys.executable, "-c", smoke_script, str(REPO_ROOT / "tools")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
