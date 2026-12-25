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

import actualizar_sistema_core  # noqa: E402
import asistente_core  # noqa: E402
import buscador_contenido  # noqa: E402
import calendario_hebreo  # noqa: E402
import centro_utilidades  # noqa: E402
import chequeo_salud  # noqa: E402
import compartir_wifi  # noqa: E402
import estado_sistema  # noqa: E402
import herramientas_archivos  # noqa: E402
import instalar_en_disco_core  # noqa: E402
import selector_simbolos  # noqa: E402
import sha256_check  # noqa: E402
import whitelist_core  # noqa: E402
import whitelist_presets  # noqa: E402


class TestWhitelistPresets(unittest.TestCase):
    def test_catalog_structure_and_26_services(self) -> None:
        self.assertEqual(len(whitelist_presets.SERVICE_PRESETS), 26)
        ids = {p.id for p in whitelist_presets.SERVICE_PRESETS}
        self.assertIn("emess", ids)
        enabled_default = [p.id for p in whitelist_presets.SERVICE_PRESETS if p.enabled_by_default]
        self.assertEqual(
            set(enabled_default),
            {"gmail", "google-chat", "google-drive", "google-photos", "prog", "mitmachim", "mercadopago"},
        )
        for chat_dom in (
            "chat.usercontent.google.com",
            "drive-thirdparty.googleusercontent.com",
            "lh*.google.com",
            "video-downloads.googleusercontent.com",
        ):
            self.assertIn(chat_dom, whitelist_presets.CHAT_DOMAINS)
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
            "www.youtube.com",
            "youtu.be",
            "rr1.googlevideo.com",
            "encrypted-tbn0.gstatic.com",
            "tenor.googleapis.com",
            "firebasestorage.googleapis.com",
        ):
            with self.subTest(blocked_host=blocked_host):
                self.assertFalse(cfg.is_allowed(blocked_host))
                self.assertTrue(cfg.is_hard_blocked(blocked_host))

        for allowed_host in (
            "mail.google.com",
            "drive.google.com",
            "docs.google.com",
            "photos.google.com",
            "chat.usercontent.google.com",
            "lh3.googleusercontent.com",
            "accounts.youtube.com",
            "www.gstatic.com",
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
        self.assertIn("Bloqueo fijo", whitelist_presets.explain_blocked("www.youtube.com") or "")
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

    def test_add_blocked_domain_and_reserved_names(self) -> None:
        cfg = whitelist_core.default_config()
        reserved = {n.lower() for n in whitelist_core.reserved_pack_names(cfg)}
        self.assertIn("gmail", reserved)
        self.assertIn(whitelist_presets.CUSTOM_BLOCKED_PACK_NAME.lower(), reserved)

        pack, added = whitelist_core.add_blocked_domain(cfg, "sitio-bloqueado.example")
        self.assertTrue(added)
        self.assertTrue(pack.blocks)
        self.assertFalse(pack.built_in)
        self.assertFalse(cfg.is_allowed("www.sitio-bloqueado.example"))
        self.assertTrue(cfg.is_hard_blocked("www.sitio-bloqueado.example"))

        _, added_dup = whitelist_core.add_blocked_domain(cfg, "sitio-bloqueado.example")
        self.assertFalse(added_dup)

    def test_backup_txt_roundtrip_and_windows_compat(self) -> None:
        cfg = whitelist_core.default_config()
        whitelist_core.toggle_pack(cfg, "emess", True)
        whitelist_core.toggle_pack(cfg, "sefaria", True)
        whitelist_core.add_domain_to_pack(cfg, "mi-escuela.edu.ar", pack_name="Colegio")
        whitelist_core.add_blocked_domain(cfg, "distraccion.example")
        whitelist_core.remove_domain_from_config(cfg, "contacts.google.com", pack_key="gmail")

        exported = whitelist_core.export_domains_backup_txt(cfg)
        self.assertIn("[PAQUETES_PERMITIDOS_ACTIVOS]", exported)
        self.assertIn("[DOMINIOS_PROHIBIDOS]", exported)
        self.assertIn("emess | Emess (אמס)", exported)
        self.assertIn("distraccion.example", exported)

        imp = whitelist_core.import_domains_backup_txt(exported)
        self.assertTrue(imp["success"])
        self.assertTrue(imp["is_full_backup"])
        rcfg = imp["config"]
        self.assertTrue(whitelist_core.find_pack(rcfg, "emess").enabled)
        self.assertTrue(whitelist_core.find_pack(rcfg, "sefaria").enabled)
        self.assertTrue(rcfg.is_allowed("www.mi-escuela.edu.ar"))
        self.assertTrue(rcfg.is_hard_blocked("distraccion.example"))
        self.assertNotIn("contacts.google.com", whitelist_core.find_pack(rcfg, "gmail").domains)

        # Backup estilo Windows con [OPCIONES] que Linux debe ignorar limpiamente
        win_txt = "\n".join(
            [
                "[OPCIONES]",
                "AllowLocalNetwork=true",
                "EnabledExtensions=ublock-origin-lite",
                "[PAQUETES_PERMITIDOS_ACTIVOS]",
                "gmail | Gmail",
                "emess | Emess (אמס)",
                "[PAQUETES_PERMITIDOS_DESACTIVADOS]",
                "prog | prog.co.il",
                "[DOMINIOS_PROHIBIDOS]",
                "www.google.com",
                "Bloqueados personalizados | red-social.example | ACTIVO",
            ]
        )
        imp_win = whitelist_core.import_domains_backup_txt(win_txt)
        self.assertTrue(imp_win["success"])
        wcfg = imp_win["config"]
        self.assertTrue(whitelist_core.find_pack(wcfg, "emess").enabled)
        self.assertFalse(whitelist_core.find_pack(wcfg, "prog").enabled)
        self.assertTrue(wcfg.is_hard_blocked("www.red-social.example"))

        # Lista simple [PERMITIDOS] / [PROHIBIDOS]
        simple_txt = "[PERMITIDOS]\nwikipedia.org\n[PROHIBIDOS]\nmalo.example\n"
        imp_simple = whitelist_core.import_domains_backup_txt(simple_txt, current_config=cfg)
        self.assertTrue(imp_simple["success"])
        self.assertFalse(imp_simple["is_full_backup"])
        self.assertTrue(imp_simple["config"].is_allowed("es.wikipedia.org"))
        self.assertTrue(imp_simple["config"].is_hard_blocked("malo.example"))

    def test_root_password_verify_and_change_mocked(self) -> None:
        import ctypes

        libcrypt = ctypes.CDLL("libcrypt.so.1")
        libcrypt.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        libcrypt.crypt.restype = ctypes.c_char_p
        hashed = libcrypt.crypt(b"ClaveInicial123", b"$y$j9T$abcdefghijklmnop$").decode("ascii")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            shadow = tdir / "shadow"
            shadow.write_text(f"root:{hashed}:19000:0:99999:7:::\n", encoding="utf-8")
            audit_log = tdir / "audit.log"
            captured = tdir / "chpasswd_in.txt"
            fake_chpasswd = tdir / "fake_chpasswd.py"
            fake_chpasswd.write_text(
                f"import sys\nfrom pathlib import Path\nPath({str(captured)!r}).write_text(sys.stdin.read(), encoding='utf-8')\n",
                encoding="utf-8",
            )

            ok, err = whitelist_core.verify_root_password("ClaveInicial123", shadow_path=shadow)
            self.assertTrue(ok, msg=err)
            bad_ok, _ = whitelist_core.verify_root_password("incorrecta", shadow_path=shadow)
            self.assertFalse(bad_ok)

            short_ok, _ = whitelist_core.change_root_password(
                "ClaveInicial123", "123", shadow_path=shadow, chpasswd_cmd=(sys.executable, str(fake_chpasswd)), audit_log_path=audit_log
            )
            self.assertFalse(short_ok)

            wrong_ok, _ = whitelist_core.change_root_password(
                "malaclave", "NuevaClave456", shadow_path=shadow, chpasswd_cmd=(sys.executable, str(fake_chpasswd)), audit_log_path=audit_log
            )
            self.assertFalse(wrong_ok)

            chg_ok, chg_err = whitelist_core.change_root_password(
                "ClaveInicial123",
                "NuevaClave456",
                shadow_path=shadow,
                chpasswd_cmd=(sys.executable, str(fake_chpasswd)),
                audit_log_path=audit_log,
            )
            self.assertTrue(chg_ok, msg=chg_err)
            self.assertEqual(captured.read_text(encoding="utf-8"), "root:NuevaClave456\n")
            audit_txt = audit_log.read_text(encoding="utf-8")
            self.assertIn("actualizada", audit_txt)
            self.assertNotIn("NuevaClave456", audit_txt)
            self.assertNotIn("ClaveInicial123", audit_txt)

            # Cuenta bloqueada con passwd -l (!prefijo sobre hash yescrypt)
            shadow.write_text(f"root:!{hashed}:20000:0:99999:7:::\n", encoding="utf-8")
            locked_ok, locked_err = whitelist_core.verify_root_password("ClaveInicial123", shadow_path=shadow)
            self.assertFalse(locked_ok)
            self.assertIn("bloqueada", (locked_err or "").lower())

    def test_reset_factory_preserves_custom_blocked_packs(self) -> None:
        cfg = whitelist_core.default_config()
        whitelist_core.add_domain_to_pack(cfg, "mi-sitio.org")
        whitelist_core.add_blocked_domain(cfg, "mi-bloqueo.org")
        fresh = whitelist_core.reset_factory_presets(cfg, keep_custom=True)
        self.assertTrue(fresh.is_allowed("mi-sitio.org"))
        self.assertTrue(fresh.is_hard_blocked("mi-bloqueo.org"))

    def test_add_domain_to_pack_rejects_custom_blocked_pack_name(self) -> None:
        cfg = whitelist_core.default_config()
        pack, added = whitelist_core.add_domain_to_pack(
            cfg, "ejemplo.org", pack_name=whitelist_presets.CUSTOM_BLOCKED_PACK_NAME
        )
        self.assertTrue(added)
        self.assertEqual(pack.name, whitelist_presets.CUSTOM_PACK_NAME)
        self.assertFalse(pack.blocks)

    def test_import_backup_txt_strips_inline_comment_after_pipe(self) -> None:
        txt = (
            "[DOMINIOS_PERMITIDOS_PERSONALIZADOS]\n"
            "Mi Pack #1 | ejemplo.org | INACTIVO # comentario\n"
            "Bloqueados personalizados | intento.org | ACTIVO\n"
        )
        res = whitelist_core.import_domains_backup_txt(txt)
        self.assertTrue(res["success"])
        pack = next(p for p in res["config"].packs if p.name == "Mi Pack #1")
        self.assertFalse(pack.enabled)
        self.assertIn("ejemplo.org", pack.domains)
        # Intentar colar "Bloqueados personalizados" en permitidos no duplica el paquete de bloqueo
        self.assertTrue(res["config"].is_allowed("intento.org"))
        dup_blocks = [p for p in res["config"].packs if p.name == whitelist_presets.CUSTOM_BLOCKED_PACK_NAME]
        self.assertEqual(len(dup_blocks), 0)

    def test_whitelist_manager_m3_ui_smoke(self) -> None:
        import tkinter as tk

        try:
            probe = tk.Tk()
            probe.destroy()
        except tk.TclError:
            self.skipTest("Sin entorno gráfico disponible para Tk.")

        smoke = """
import sys, tkinter as tk
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import whitelist_core as wc
import whitelist_manager as wm

root = tk.Tk()
app = wm.WhitelistManagerApp(
    root=root,
    config_path=Path('/tmp/nonexistent_locksuite_cfg.json'),
    access_log_path=Path('/tmp/nonexistent_squid_access.log'),
    demo_mode=True,
    explicit_demo=True,
)
root.update()
assert app.current_view == 'Aplicaciones'
app.switch_view('Ayuda')
root.update()
app._on_open_settings()
root.update()
assert app.current_view == 'Admin'
assert app.gear_btn._badge_text == 'Admin'
for tab in ('Lista', 'Recientes', 'Respaldo', 'Sistema'):
    app.switch_admin_tab(tab)
    root.update()

# press_bg sigue a hover_bg cuando no se especifica explícitamente
btn = wm.M3PillButton(root, 'Cancelar', bg='#FFFFFF', fg='#1F1F1F', hover_bg='#F0F4F9')
assert btn._press_bg == '#F0F4F9'
btn.set_style(hover_bg='#E3E8F0')
assert btn._press_bg == '#E3E8F0'
btn.destroy()

# Búsqueda por título de preset mantiene dominios visibles al expandir
app.expanded_packs.add('emess')
app.pack_search_var.set('אמס — Emess')
app._render_packs_list()
root.update()
assert len(app.packs_container.winfo_children()) == 1
def _collect_texts(w):
    out = []
    try:
        t = w.cget('text')
        if t:
            out.append(str(t))
    except Exception:
        pass
    for ch in w.winfo_children():
        out.extend(_collect_texts(ch))
    return out
emess_texts = _collect_texts(app.packs_container)
assert any('emess' in t.lower() and '.co.il' in t.lower() for t in emess_texts), emess_texts

# Rollback en memoria si falla _persist_and_apply
orig_persist = app._persist_and_apply
app._persist_and_apply = lambda _summary: False
try:
    ok = app._run_transactional_change(lambda: (wc.add_blocked_domain(app.config, 'rollback-test.org'), 'test')[1])
    assert ok is False
    assert not app.config.is_hard_blocked('rollback-test.org')
finally:
    app._persist_and_apply = orig_persist

# Font cache compartido por raíz Tk
assert len(getattr(root, '_locksuite_font_cache', {})) > 0

dlg_add = wm._AddDomainDialog(root, ['Personalizados'], ['Gmail'], default_block=True)
root.update()
dlg_add.destroy()
dlg_pw = wm._ChangeRootPasswordDialog(root, demo_mode=True)
root.update()
dlg_pw.destroy()
app._on_lock_admin()
assert app.current_view == 'Aplicaciones'
assert app.gear_btn._badge_text == ''
root.destroy()
"""
        proc = subprocess.run(
            [sys.executable, "-c", smoke, str(REPO_ROOT / "panel-whitelist")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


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
import estado_sistema, chequeo_salud, compartir_wifi, selector_simbolos, sha256_check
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
    ('chequeo_salud', chequeo_salud.launch_gui),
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


class TestChequeoSalud(unittest.TestCase):
    def test_format_power_on_hours(self) -> None:
        self.assertEqual(chequeo_salud.format_power_on_hours(None), "No reportado")
        self.assertIn("< 1 día", chequeo_salud.format_power_on_hours(5))
        self.assertIn("500 h", chequeo_salud.format_power_on_hours(500))
        txt = chequeo_salud.format_power_on_hours(14320)
        self.assertIn("14.320 h", txt)
        self.assertIn("1 año", txt)

    def test_smart_sata_healthy_caution_and_bad(self) -> None:
        healthy = chequeo_salud.parse_smart_disk_entry(
            {
                "device": "/dev/sda",
                "mode": "auto",
                "smart": {
                    "model_name": "ST500LT012",
                    "serial_number": "ABC123",
                    "rotation_rate": 5400,
                    "user_capacity": {"bytes": 500107862016},
                    "smart_status": {"passed": True},
                    "power_on_time": {"hours": 8400},
                    "power_cycle_count": 1200,
                    "temperature": {"current": 34},
                    "ata_smart_attributes": {
                        "table": [
                            {"id": 5, "name": "Reallocated_Sector_Ct", "value": 100, "worst": 100, "thresh": 10, "raw": {"value": 0, "string": "0"}},
                            {"id": 197, "name": "Current_Pending_Sector", "value": 100, "worst": 100, "thresh": 0, "raw": {"value": 0, "string": "0"}},
                        ]
                    },
                },
            }
        )
        self.assertEqual(healthy.status, "ok")
        self.assertEqual(healthy.status_text, "Bueno")
        self.assertEqual(healthy.power_on_hours, 8400)
        self.assertEqual(healthy.power_cycles, 1200)
        self.assertEqual(healthy.temp_c, 34)
        self.assertIn("5.400 RPM", healthy.disk_type)

        caution = chequeo_salud.parse_smart_disk_entry(
            {
                "device": "/dev/sda",
                "smart": {
                    "model_name": "WD3200",
                    "rotation_rate": 5400,
                    "smart_status": {"passed": True},
                    "power_on_time": {"hours": 32500},
                    "ata_smart_attributes": {
                        "table": [
                            {"id": 5, "name": "Reallocated_Sector_Ct", "value": 98, "worst": 98, "thresh": 10, "raw": {"value": 4, "string": "4"}},
                        ]
                    },
                },
            }
        )
        self.assertEqual(caution.status, "warn")
        self.assertEqual(caution.status_text, "Precaución")
        self.assertTrue(any("reasignados" in f for f in caution.findings))

        bad = chequeo_salud.parse_smart_disk_entry(
            {
                "device": "/dev/sda",
                "smart": {
                    "model_name": "OLD_HDD",
                    "smart_status": {"passed": False},
                    "ata_smart_attributes": {
                        "table": [
                            {"id": 198, "name": "Offline_Uncorrectable", "value": 50, "worst": 50, "thresh": 0, "raw": {"value": 12, "string": "12"}},
                        ]
                    },
                },
            }
        )
        self.assertEqual(bad.status, "bad")
        self.assertEqual(bad.status_text, "Malo")

    def test_smart_sata_day_hour_fallback(self) -> None:
        rep = chequeo_salud.parse_smart_disk_entry(
            {
                "device": "/dev/sda",
                "smart": {
                    "model_name": "TEST_HDD",
                    "smart_status": {"passed": True},
                    "ata_smart_attributes": {
                        "table": [
                            {"id": 9, "name": "Power_On_Hours", "value": 90, "worst": 90, "thresh": 0, "raw": {"value": 10, "string": "10d+5h+00m"}},
                        ]
                    },
                },
            }
        )
        self.assertEqual(rep.power_on_hours, 245)

    def test_smart_nvme_health_and_tbw(self) -> None:
        nvme = chequeo_salud.parse_smart_disk_entry(
            {
                "device": "/dev/nvme0n1",
                "smart": {
                    "model_name": "SAMSUNG MZVLQ",
                    "device": {"protocol": "NVMe"},
                    "smart_status": {"passed": True},
                    "nvme_smart_health_information_log": {
                        "critical_warning": 0,
                        "temperature": 39,
                        "available_spare": 100,
                        "available_spare_threshold": 10,
                        "percentage_used": 12,
                        "data_units_read": 20_000_000,
                        "data_units_written": 15_000_000,
                        "power_cycles": 450,
                        "power_on_hours": 1850,
                        "unsafe_shutdowns": 9,
                        "media_errors": 0,
                    },
                },
            }
        )
        self.assertEqual(nvme.status, "ok")
        self.assertEqual(nvme.disk_type, "NVMe SSD")
        self.assertEqual(nvme.health_pct, 88)
        self.assertEqual(nvme.power_on_hours, 1850)
        self.assertAlmostEqual(nvme.tb_written or 0.0, 7.68, places=2)

    def test_battery_and_charging_safety_scenarios(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ps = Path(tmp)
            ac = ps / "ACAD"
            bat = ps / "BAT0"
            ac.mkdir()
            bat.mkdir()

            def write_attrs(folder: Path, mapping: dict[str, str]) -> None:
                for k, v in mapping.items():
                    (folder / k).write_text(v + "\n", encoding="utf-8")

            # 1) Normal Li-ion charging (12.6V on 11.1V nominal = 1.135x MUST be safe!)
            write_attrs(ac, {"type": "Mains", "online": "1"})
            write_attrs(
                bat,
                {
                    "type": "Battery",
                    "present": "1",
                    "status": "Charging",
                    "capacity": "55",
                    "energy_now": "20000000",
                    "energy_full": "36000000",
                    "energy_full_design": "40000000",
                    "power_now": "22000000",
                    "voltage_now": "12600000",
                    "voltage_min_design": "11100000",
                    "temp": "335",
                    "cycle_count": "180",
                    "health": "Good",
                },
            )
            ac_on, _names, bats = chequeo_salud.read_ac_and_batteries(ps)
            self.assertTrue(ac_on)
            self.assertEqual(len(bats), 1)
            self.assertEqual(bats[0].safety_status, "ok")
            self.assertEqual(bats[0].health_pct, 90.0)
            self.assertEqual(bats[0].temp_c, 33.5)
            self.assertIsNotNone(bats[0].eta_hours)

            # 2) Charger plugged in, yet discharging -> CRITICAL alert
            write_attrs(bat, {"status": "Discharging", "capacity": "40", "power_now": "14000000"})
            _ac_on, _names, bats2 = chequeo_salud.read_ac_and_batteries(ps)
            self.assertEqual(bats2[0].safety_status, "bad")
            self.assertTrue(any("descargándose" in f for f in bats2[0].safety_findings))

            # 3) Overheating battery + overvoltage -> CRITICAL alert
            write_attrs(bat, {"status": "Charging", "temp": "520", "voltage_now": "14500000"})
            _ac_on, _names, bats3 = chequeo_salud.read_ac_and_batteries(ps)
            self.assertEqual(bats3[0].safety_status, "bad")
            self.assertTrue(any("52.0°C" in f for f in bats3[0].safety_findings))
            self.assertTrue(any("Voltaje anormalmente alto" in f for f in bats3[0].safety_findings))

            # 4) Stuck charging without threshold -> WARN; with threshold -> OK
            write_attrs(bat, {"status": "Not charging", "capacity": "60", "temp": "320", "voltage_now": "11800000"})
            _ac_on, _names, bats4 = chequeo_salud.read_ac_and_batteries(ps)
            self.assertEqual(bats4[0].safety_status, "warn")
            write_attrs(bat, {"charge_control_end_threshold": "60"})
            _ac_on, _names, bats5 = chequeo_salud.read_ac_and_batteries(ps)
            self.assertEqual(bats5[0].safety_status, "ok")

    def test_thermals_fans_throttling_and_hw_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hw = root / "hwmon"
            hw0 = hw / "hwmon0"
            hw0.mkdir(parents=True)
            (hw0 / "name").write_text("coretemp\n", encoding="utf-8")
            (hw0 / "temp1_label").write_text("Package id 0\n", encoding="utf-8")
            (hw0 / "temp1_input").write_text("81000\n", encoding="utf-8")
            (hw0 / "temp1_crit").write_text("100000\n", encoding="utf-8")
            (hw0 / "fan1_input").write_text("0\n", encoding="utf-8")

            cpu_sys = root / "cpu"
            c0 = cpu_sys / "cpu0"
            (c0 / "thermal_throttle").mkdir(parents=True)
            (c0 / "cpufreq").mkdir(parents=True)
            (c0 / "cpufreq" / "scaling_governor").write_text("powersave\n", encoding="utf-8")
            (c0 / "thermal_throttle" / "package_throttle_count").write_text("7\n", encoding="utf-8")
            c1 = cpu_sys / "cpu1"
            (c1 / "thermal_throttle").mkdir(parents=True)
            (c1 / "thermal_throttle" / "package_throttle_count").write_text("7\n", encoding="utf-8")

            rep = chequeo_salud.build_health_report(
                hwmon_dir=hw,
                thermal_dir=root / "thermal",
                power_supply_dir=root / "ps",
                block_dir=root / "block",
                cpu_sys_dir=cpu_sys,
                check_services=False,
                hw_errors=chequeo_salud.analyze_hw_errors(
                    {
                        "source": "journalctl",
                        "lines": [
                            "kernel: blk_update_request: I/O error, dev sda, sector 1234",
                            "bluetoothd: harmless notice",
                        ],
                    }
                ),
            )
            self.assertEqual(rep.overall_status, "bad")
            # Package throttle count uses max (7), not sum (14)
            self.assertEqual(rep.cpu.pkg_throttle_count, 7)
            self.assertTrue(any("0 RPM" in c.detail for c in rep.checks))
            self.assertTrue(rep.hw_errors and len(rep.hw_errors.findings) == 1)

    def test_cli_and_json_modes(self) -> None:
        proc_cli = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "chequeo_salud.py"), "--cli"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_cli.returncode, 0, msg=proc_cli.stderr)
        self.assertIn("Veredicto", proc_cli.stdout)
        self.assertIn("Salud de la PC", proc_cli.stdout)

        import json

        proc_json = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "chequeo_salud.py"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_json.returncode, 0, msg=proc_json.stderr)
        payload = json.loads(proc_json.stdout)
        self.assertIn("overall_status", payload)
        self.assertIn("checks", payload)
        self.assertIn("batteries", payload)


class TestOfflineDiskInstaller(unittest.TestCase):
    def test_parse_lsblk_disks_filters_boot_usb_small_and_virtual(self) -> None:
        import json

        sample = json.dumps(
            {
                "blockdevices": [
                    {
                        "name": "sda",
                        "path": "/dev/sda",
                        "size": 160 * 1024 ** 3,
                        "model": "Hitachi HTS542516",
                        "tran": "sata",
                        "rm": False,
                        "rota": True,
                        "type": "disk",
                        "hotplug": False,
                    },
                    {
                        "name": "sdb",
                        "path": "/dev/sdb",
                        "size": 32 * 1024 ** 3,
                        "model": "Pendrive USB",
                        "tran": "usb",
                        "rm": True,
                        "rota": False,
                        "type": "disk",
                        "hotplug": True,
                    },
                    {
                        "name": "sdc",
                        "path": "/dev/sdc",
                        "size": 64 * 1024 ** 3,
                        "model": "Boot Disk",
                        "tran": "sata",
                        "rm": False,
                        "rota": False,
                        "type": "disk",
                        "hotplug": False,
                    },
                    {
                        "name": "nvme0n1",
                        "path": "/dev/nvme0n1",
                        "size": 256 * 1024 ** 3,
                        "model": "WD Blue SN570",
                        "tran": "nvme",
                        "rm": False,
                        "rota": False,
                        "type": "disk",
                        "hotplug": False,
                    },
                    {
                        "name": "sdd",
                        "path": "/dev/sdd",
                        "size": 4 * 1024 ** 3,
                        "model": "Tiny",
                        "tran": "sata",
                        "rm": False,
                        "rota": False,
                        "type": "disk",
                        "hotplug": False,
                    },
                    {
                        "name": "loop0",
                        "path": "/dev/loop0",
                        "size": 20 * 1024 ** 3,
                        "model": "",
                        "tran": None,
                        "rm": False,
                        "rota": False,
                        "type": "loop",
                        "hotplug": False,
                    },
                    {
                        "name": "zram0",
                        "path": "/dev/zram0",
                        "size": 20 * 1024 ** 3,
                        "model": "",
                        "tran": None,
                        "rm": False,
                        "rota": False,
                        "type": "disk",
                        "hotplug": False,
                    },
                ]
            }
        )

        disks = instalar_en_disco_core.parse_lsblk_disks(sample, boot_disk="/dev/sdc", include_removable=False)
        self.assertEqual([d.path for d in disks], ["/dev/nvme0n1", "/dev/sda"])
        self.assertEqual(disks[0].media_type, "SSD/NVMe")
        self.assertEqual(disks[1].media_type, "HDD")

        disks_with_usb = instalar_en_disco_core.parse_lsblk_disks(sample, boot_disk="/dev/sdc", include_removable=True)
        self.assertEqual([d.path for d in disks_with_usb], ["/dev/nvme0n1", "/dev/sda", "/dev/sdb"])

    def test_partition_path_and_nvidia_detection(self) -> None:
        self.assertEqual(instalar_en_disco_core.partition_path_for("/dev/sda", 3), "/dev/sda3")
        self.assertEqual(instalar_en_disco_core.partition_path_for("/dev/nvme0n1", 2), "/dev/nvme0n1p2")
        self.assertEqual(instalar_en_disco_core.partition_path_for("/dev/mmcblk0", 1), "/dev/mmcblk0p1")

        flag_c51, reason_c51 = instalar_en_disco_core.detect_legacy_nvidia_gpu(
            lspci_text="00:05.0 VGA compatible controller [0300]: NVIDIA Corporation C51 [GeForce Go 6100] [10de:0247] (rev a2)",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz root=UUID=123 ro quiet",
        )
        self.assertTrue(flag_c51)
        self.assertIn("NVIDIA", reason_c51)

        flag_cmd, _ = instalar_en_disco_core.detect_legacy_nvidia_gpu(
            lspci_text="",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz quiet nouveau.modeset=0",
        )
        self.assertTrue(flag_cmd)

        flag_intel, _ = instalar_en_disco_core.detect_legacy_nvidia_gpu(
            lspci_text="00:02.0 VGA compatible controller: Intel Corporation HD Graphics 4000 (rev 09)",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz ro quiet",
        )
        self.assertFalse(flag_intel)

        rec_c51, param_c51, _ = instalar_en_disco_core.detect_safe_video_recommendation(
            lspci_text="00:05.0 VGA compatible controller: NVIDIA Corporation C51 [GeForce Go 6100] [10de:0247]",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz quiet nomodeset",
        )
        self.assertTrue(rec_c51)
        self.assertEqual(param_c51, "nomodeset nouveau.modeset=0")

        rec_nouveau_cmd, param_nouveau_cmd, _ = instalar_en_disco_core.detect_safe_video_recommendation(
            lspci_text="",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz quiet nouveau.modeset=0",
        )
        self.assertTrue(rec_nouveau_cmd)
        self.assertEqual(param_nouveau_cmd, "nomodeset nouveau.modeset=0")

        rec_nomodeset, param_nomodeset, _ = instalar_en_disco_core.detect_safe_video_recommendation(
            lspci_text="00:02.0 VGA compatible controller: Intel Corporation Iris Xe",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz quiet nomodeset",
        )
        self.assertTrue(rec_nomodeset)
        self.assertEqual(param_nomodeset, "nomodeset")

        rec_modern, _, _ = instalar_en_disco_core.detect_safe_video_recommendation(
            lspci_text="01:00.0 VGA compatible controller: NVIDIA Corporation GA107 [GeForce RTX 3050] (rev a1)",
            cmdline_text="BOOT_IMAGE=/boot/vmlinuz ro quiet",
        )
        self.assertFalse(rec_modern)

    def test_validations_fstab_and_command_hides_password(self) -> None:
        ok, _ = instalar_en_disco_core.validate_admin_password("clave123", "clave123")
        self.assertTrue(ok)
        self.assertFalse(instalar_en_disco_core.validate_admin_password("123", "123")[0])
        self.assertFalse(instalar_en_disco_core.validate_admin_password("clave1", "clave2")[0])
        self.assertFalse(instalar_en_disco_core.validate_admin_password("clave\n1", "clave\n1")[0])

        disk = instalar_en_disco_core.DiskInfo(
            path="/dev/sda",
            name="sda",
            size_bytes=160 * 1024 ** 3,
            model="Hitachi",
            transport="sata",
            removable=False,
            rotational=True,
        )
        self.assertTrue(instalar_en_disco_core.validate_target_disk("/dev/sda", "/dev/sdb", [disk])[0])
        self.assertFalse(instalar_en_disco_core.validate_target_disk("/dev/sda", "/dev/sda", [disk])[0])
        self.assertFalse(instalar_en_disco_core.validate_target_disk("/dev/sda;rm", "/dev/sdb", [disk])[0])

        fstab = instalar_en_disco_core.generate_target_fstab("ROOT-1234", "ESP-5678")
        self.assertIn("UUID=ROOT-1234\t/\text4\tnoatime,commit=30,errors=remount-ro", fstab)
        self.assertIn("UUID=ESP-5678\t/boot/efi\tvfat\tumask=0077,nofail", fstab)

        preset = instalar_en_disco_core.get_region_preset("ar")
        cmd = instalar_en_disco_core.build_install_command(
            "/usr/local/sbin/linux-liviano-install-disk.sh",
            "/dev/sda",
            preset,
            "administrador",
            safe_video=True,
            dry_run=True,
            safe_video_param="nomodeset nouveau.modeset=0",
        )
        self.assertIn("--safe-video", cmd)
        self.assertIn("1", cmd)
        self.assertIn("--safe-video-param", cmd)
        self.assertIn("nomodeset nouveau.modeset=0", cmd)
        self.assertIn("--dry-run", cmd)
        self.assertNotIn("MiSuperClaveSecreta", " ".join(cmd))

    def test_backend_dry_run_via_stdin(self) -> None:
        backend = REPO_ROOT / "tools" / "linux_liviano_install_disk.sh"
        proc = subprocess.run(
            [
                "bash",
                str(backend),
                "--disk",
                "/dev/sda",
                "--locale",
                "es_AR.UTF-8",
                "--timezone",
                "America/Argentina/Buenos_Aires",
                "--kbd",
                "latam",
                "--lat",
                "-34.60",
                "--lon",
                "-58.38",
                "--user",
                "administrador",
                "--safe-video",
                "1",
                "--safe-video-param",
                "nomodeset nouveau.modeset=0",
                "--dry-run",
            ],
            input="MiClaveSecreta99\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("PROGRESS:100:", proc.stdout)
        self.assertIn("safe_video=1", proc.stdout)
        self.assertIn("safe_video_param=nomodeset nouveau.modeset=0", proc.stdout)
        self.assertIn("pt=", proc.stdout)
        self.assertNotIn("MiClaveSecreta99", proc.stdout)
        self.assertNotIn("MiClaveSecreta99", proc.stderr)

        proc_bad = subprocess.run(
            [
                "bash",
                str(backend),
                "--disk",
                "/dev/sda",
                "--safe-video",
                "1",
                "--safe-video-param",
                "invalid=1",
                "--dry-run",
            ],
            input="MiClaveSecreta99\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc_bad.returncode, 0)

        for pt_mode in ("mbr", "gpt"):
            proc_pt = subprocess.run(
                [
                    "bash",
                    str(backend),
                    "--disk",
                    "/dev/sda",
                    "--partition-table",
                    pt_mode,
                    "--dry-run",
                ],
                input="MiClaveSecreta99\n",
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_pt.returncode, 0, msg=proc_pt.stderr)
            self.assertIn(f"pt={pt_mode}", proc_pt.stdout)

    def test_installer_gui_smoke(self) -> None:
        import os

        if not os.environ.get("DISPLAY"):
            self.skipTest("Sin DISPLAY para smoke test Tkinter")
        import tkinter as tk
        import instalar_en_disco

        root = tk.Tk()
        try:
            app = instalar_en_disco.InstallerApp(root, dry_run=True)
            root.update_idletasks()
            root.update()
            self.assertEqual(str(app.region_combo.cget("state")), "readonly")
            self.assertIn("Argentina", app.region_var.get())
            self.assertGreater(root.winfo_width(), 400)
            self.assertGreater(root.winfo_height(), 300)
        finally:
            root.destroy()


class TestSystemUpdater(unittest.TestCase):
    def test_semver_compare_and_validation(self) -> None:
        self.assertEqual(actualizar_sistema_core.parse_semver("1.18.0"), (1, 18, 0))
        self.assertEqual(actualizar_sistema_core.parse_semver("v2.1"), (2, 1, 0))

        self.assertTrue(actualizar_sistema_core.validate_repo_and_branch("Locksuite/Linux-liviano", "main")[0])
        self.assertFalse(actualizar_sistema_core.validate_repo_and_branch("../evil/repo", "main")[0])
        self.assertFalse(actualizar_sistema_core.validate_repo_and_branch("owner/repo", "../bad")[0])

        inst = actualizar_sistema_core.InstalledVersion(version="1.18.0", commit="abcdef1")
        rem_newer = actualizar_sistema_core.RemoteReleaseInfo(
            version="1.19.0", commit="1234567", tarball_url="https://example.invalid/a.tar.gz"
        )
        self.assertTrue(actualizar_sistema_core.compare_versions(inst, rem_newer)[0])

        rem_same_ver_new_sha = actualizar_sistema_core.RemoteReleaseInfo(
            version="1.18.0", commit="9999999", tarball_url="https://example.invalid/b.tar.gz"
        )
        self.assertTrue(actualizar_sistema_core.compare_versions(inst, rem_same_ver_new_sha)[0])

        rem_same = actualizar_sistema_core.RemoteReleaseInfo(
            version="1.18.0", commit="abcdef123456", tarball_url="https://example.invalid/c.tar.gz"
        )
        self.assertFalse(actualizar_sistema_core.compare_versions(inst, rem_same)[0])

    def test_safe_extract_archive_blocks_traversal_and_symlinks(self) -> None:
        import io
        import tarfile
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)

            # Valid tar.gz
            ok_tar = tdir / "ok.tar.gz"
            with tarfile.open(ok_tar, "w:gz") as tf:
                data = b"1.18.0\n"
                info = tarfile.TarInfo("Linux-liviano-main/VERSION")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            extracted = actualizar_sistema_core.safe_extract_archive(ok_tar, tdir / "out_ok")
            self.assertEqual((extracted / "VERSION").read_text(encoding="utf-8").strip(), "1.18.0")

            # Valid zip
            ok_zip = tdir / "ok.zip"
            with zipfile.ZipFile(ok_zip, "w") as zf:
                zf.writestr("Linux-liviano-main/VERSION", "1.18.0\n")
            extracted_z = actualizar_sistema_core.safe_extract_archive(ok_zip, tdir / "out_zip")
            self.assertEqual((extracted_z / "VERSION").read_text(encoding="utf-8").strip(), "1.18.0")

            # Traversal tar
            evil_tar = tdir / "evil.tar.gz"
            with tarfile.open(evil_tar, "w:gz") as tf:
                data = b"pwn"
                info = tarfile.TarInfo("../evil.txt")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            with self.assertRaises(ValueError):
                actualizar_sistema_core.safe_extract_archive(evil_tar, tdir / "out_evil")

            # Symlink escape tar
            sym_tar = tdir / "sym.tar.gz"
            with tarfile.open(sym_tar, "w:gz") as tf:
                info = tarfile.TarInfo("pkg/escape")
                info.type = tarfile.SYMTYPE
                info.linkname = "../../etc/passwd"
                tf.addfile(info)
            with self.assertRaises(ValueError):
                actualizar_sistema_core.safe_extract_archive(sym_tar, tdir / "out_sym")

            # Traversal zip
            evil_zip = tdir / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../escape.txt", "pwn")
            with self.assertRaises(ValueError):
                actualizar_sistema_core.safe_extract_archive(evil_zip, tdir / "out_evil_zip")

    def test_bundle_roundtrip_and_backend_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "linux-liviano-update.tar.gz"
            actualizar_sistema_core.create_offline_bundle(REPO_ROOT, bundle)
            self.assertTrue(bundle.is_file())
            self.assertGreater(bundle.stat().st_size, 10_000)

            extracted = actualizar_sistema_core.safe_extract_archive(bundle, Path(tmp) / "ext")
            ok, err = actualizar_sistema_core.validate_update_tree(extracted)
            self.assertTrue(ok, msg=err)

            backend = REPO_ROOT / "tools" / "linux_liviano_update.sh"
            proc_dir = subprocess.run(
                ["bash", str(backend), "--from-dir", str(REPO_ROOT), "--dry-run"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_dir.returncode, 0, msg=proc_dir.stderr)
            self.assertIn("PROGRESS:100:", proc_dir.stdout)
            self.assertIn("DRY_RUN", proc_dir.stdout)

            proc_arc = subprocess.run(
                ["bash", str(backend), "--from-archive", str(bundle), "--dry-run"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_arc.returncode, 0, msg=proc_arc.stderr)
            self.assertIn("PROGRESS:100:", proc_arc.stdout)
            expected_ver = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
            self.assertIn(f"new_version={expected_ver}", proc_arc.stdout)

    def test_updater_gui_smoke(self) -> None:
        import os

        if not os.environ.get("DISPLAY"):
            self.skipTest("Sin DISPLAY para smoke test Tkinter")
        import tkinter as tk
        import actualizar_sistema

        root = tk.Tk()
        try:
            app = actualizar_sistema.UpdaterApp(root, dry_run=True)
            root.update_idletasks()
            root.update()
            self.assertIn("Versión instalada:", app.current_ver_var.get())
            self.assertGreater(root.winfo_width(), 400)
            self.assertGreater(root.winfo_height(), 300)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
