#!/usr/bin/env python3
"""Núcleo de gestión de lista blanca Squid con catálogo LockSuite (stdlib únicamente)."""

from __future__ import annotations

import argparse
from collections import deque
import ctypes
import ctypes.util
from dataclasses import dataclass, field
from datetime import datetime
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Iterable, Sequence
from urllib.parse import urlparse
import webbrowser

try:
    import grp
    import pwd
except ImportError:  # pragma: no cover (Windows)
    grp = None  # type: ignore[assignment]
    pwd = None  # type: ignore[assignment]

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from whitelist_presets import (  # noqa: E402
    CATALOG,
    CATALOG_BY_ID,
    CUSTOM_BLOCKED_PACK_NAME,
    CUSTOM_PACK_NAME,
    ID_KOSHER_BLOCK,
    SERVICE_PRESETS,
    PresetDefinition,
    covers_kosher_blocked_sites,
    explain_blocked,
    find_preset,
    is_kosher_blocked,
    looks_like_certificate_infrastructure,
)

PLACEHOLDER_SENTINEL = ".whitelist-placeholder.invalid"
REGEX_PLACEHOLDER_SENTINEL = r"^whitelist-placeholder\.invalid$"

DEFAULT_WHITELIST_DIR = Path("/etc/whitelist")
DEFAULT_CONFIG_PATH = DEFAULT_WHITELIST_DIR / "config.json"
DEFAULT_DOMAINS_PATH = DEFAULT_WHITELIST_DIR / "domains.txt"
DEFAULT_DOMAINS_REGEX_PATH = DEFAULT_WHITELIST_DIR / "domains_regex.txt"
DEFAULT_BLOCKED_DOMAINS_PATH = DEFAULT_WHITELIST_DIR / "blocked_domains.txt"
DEFAULT_BLOCKED_REGEX_PATH = DEFAULT_WHITELIST_DIR / "blocked_regex.txt"

DEFAULT_SQUID_CONF_PATH = Path("/etc/squid/squid.conf")
DEFAULT_SQUID_BIN = "/usr/sbin/squid"
DEFAULT_ACCESS_LOG_PATH = Path("/var/log/squid/access.log")
DEFAULT_AUDIT_LOG_PATH = Path("/var/log/whitelist-manager.log")

CURRENT_CONFIG_VERSION = 2

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)

KNOWN_MULTI_PART_PUBLIC_SUFFIXES: frozenset[str] = frozenset(
    {
        # Israel
        "co.il", "org.il", "net.il", "ac.il", "gov.il", "muni.il", "idf.il", "k12.il", "edu.il",
        # Argentina
        "com.ar", "gob.ar", "gov.ar", "net.ar", "org.ar", "edu.ar", "int.ar", "mil.ar",
        # UK
        "co.uk", "org.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk", "sch.uk", "ac.uk", "gov.uk", "mod.uk", "nhs.uk",
        # Brasil
        "com.br", "net.br", "org.br", "gov.br", "edu.br", "art.br", "bio.br", "blog.br",
        # México
        "com.mx", "org.mx", "edu.mx", "gob.mx", "net.mx",
        # España
        "com.es", "org.es", "gob.es", "nom.es", "edu.es",
        # Latinoamérica / Caribe
        "com.co", "org.co", "gov.co", "edu.co",
        "com.cl", "gob.cl",
        "com.pe", "org.pe", "gob.pe", "edu.pe",
        "com.uy", "org.uy", "gub.uy", "edu.uy",
        "com.ve", "com.ec", "com.py", "com.bo", "com.pa", "com.do",
        "com.gt", "com.sv", "com.hn", "com.ni", "com.cr", "com.pr",
        # Australia / NZ / Sudáfrica
        "com.au", "net.au", "org.au", "edu.au", "gov.au", "asn.au", "id.au",
        "co.nz", "net.nz", "org.nz", "govt.nz", "ac.nz", "school.nz",
        "co.za", "org.za", "gov.za", "net.za", "ac.za", "edu.za",
        # Asia / Otros
        "co.jp", "ne.jp", "or.jp", "go.jp", "ac.jp", "ed.jp",
        "co.kr", "or.kr", "go.kr", "ac.kr",
        "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn",
        "com.tr", "org.tr", "gov.tr", "edu.tr",
        "com.sg", "org.sg", "gov.sg", "edu.sg",
        "com.hk", "org.hk", "gov.hk", "edu.hk",
        "com.tw", "org.tw", "gov.tw", "edu.tw",
        "co.in", "net.in", "org.in", "gov.in", "ac.in", "edu.in", "res.in",
        "com.ua", "org.ua", "net.ua", "edu.ua", "gov.ua",
    }
)


class WhitelistError(Exception):
    """Error base de lista blanca."""


class WhitelistValidationError(WhitelistError):
    """La configuración candidata no pasó la validación de Squid."""


class WhitelistApplyError(WhitelistError):
    """Error al recargar Squid luego de aplicar la lista."""


@dataclass(frozen=True)
class DeniedEntry:
    domain: str
    count: int
    last_timestamp: float
    last_seen: str
    last_method: str
    is_ip: bool = False


@dataclass
class DomainPack:
    name: str
    enabled: bool = True
    built_in: bool = False
    blocks: bool = False
    domains: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    id: str | None = None

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {
            "name": self.name,
            "enabled": self.enabled,
            "builtIn": self.built_in,
            "blocks": self.blocks,
            "domains": list(self.domains),
            "excluded": list(self.excluded),
        }
        if self.id is not None:
            data["id"] = self.id
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> DomainPack:
        pack_id = raw.get("id")
        return cls(
            id=str(pack_id) if pack_id is not None and str(pack_id).strip() else None,
            name=str(raw.get("name") or ""),
            enabled=bool(raw.get("enabled", True)),
            built_in=bool(raw.get("builtIn", False)),
            blocks=bool(raw.get("blocks", False)),
            domains=[str(d) for d in (raw.get("domains") or []) if d is not None],
            excluded=[str(d) for d in (raw.get("excluded") or []) if d is not None],
        )


@dataclass
class WhitelistConfig:
    version: int = CURRENT_CONFIG_VERSION
    packs: list[DomainPack] = field(default_factory=list)

    def active_patterns(self) -> list[str]:
        return _flatten_packs(self.packs, lambda p: p.enabled and not p.blocks)

    def active_block_patterns(self) -> list[str]:
        return _flatten_packs(self.packs, lambda p: p.enabled and p.blocks)

    def is_hard_blocked(self, host: str | None) -> bool:
        return matches_any(self.active_block_patterns(), host)

    def is_allowed(self, host: str | None) -> bool:
        return is_host_allowed(self.active_patterns(), host, self.active_block_patterns())

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "packs": [p.to_dict() for p in self.packs],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str) -> WhitelistConfig:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("El JSON de configuración debe ser un objeto.")
        packs_raw = raw.get("packs") or []
        packs = [DomainPack.from_dict(item) for item in packs_raw if isinstance(item, dict)]
        return cls(
            version=int(raw.get("version") or CURRENT_CONFIG_VERSION),
            packs=packs,
        )


def _flatten_packs(packs: Iterable[DomainPack], predicate) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for pack in packs:
        if not predicate(pack):
            continue
        for dom in pack.domains:
            clean = dom.strip().lower()
            if clean and clean not in seen:
                seen.add(clean)
                result.append(clean)
    return result


# Re-exportar compatibilidad con PRESETS dict para callers existentes si los hubiera
PRESETS: dict[str, dict[str, object]] = {
    p.id: {
        "label": p.title or p.name,
        "description": p.description,
        "domains": list(p.domains),
    }
    for p in SERVICE_PRESETS
}


def is_root() -> bool:
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None:
        return False
    return bool(geteuid() == 0)


def is_ip_literal(host: str) -> bool:
    clean = host.strip().strip("[]")
    try:
        ipaddress.ip_address(clean)
        return True
    except ValueError:
        return False


def normalize_host(host: str | None) -> str:
    if not host:
        return ""
    h = host.strip().lower()
    if h.endswith("."):
        h = h[:-1]
    return h


def _glob_match(glob: str, text: str) -> bool:
    g = 0
    t = 0
    star = -1
    mark = 0
    while t < len(text):
        if g < len(glob) and glob[g] == "*":
            star = g
            g += 1
            mark = t
        elif g < len(glob) and glob[g] == text[t]:
            g += 1
            t += 1
        elif star >= 0:
            g = star + 1
            mark += 1
            t = mark
        else:
            return False
    while g < len(glob) and glob[g] == "*":
        g += 1
    return g == len(glob)


def _label_glob_matches(pattern: str, host: str) -> bool:
    p_dot = pattern.find(".")
    h_dot = host.find(".")
    if p_dot <= 0 or h_dot <= 0:
        return False
    p_rest = pattern[p_dot + 1 :]
    if "*" in p_rest:
        return False
    if host[h_dot + 1 :] != p_rest:
        return False
    return _glob_match(pattern[:p_dot], host[:h_dot])


def _matches_normalized_host(pattern: str, host: str) -> bool:
    p = pattern.strip().lower()
    if p.endswith("."):
        p = p[:-1]
    if not p:
        return False

    if p.startswith("="):
        exact_target = p[1:]
        return bool(exact_target) and "*" not in exact_target and host == exact_target

    subdomains_only = False
    if p.startswith("*."):
        subdomains_only = True
        p = p[2:]
    elif p.startswith("."):
        p = p[1:]

    if not p:
        return False

    if "*" in p:
        return (not subdomains_only) and _label_glob_matches(p, host)

    if host == p:
        return not subdomains_only

    return host.endswith("." + p)


def pattern_matches(pattern: str | None, host: str | None) -> bool:
    if not pattern:
        return False
    h = normalize_host(host)
    if not h:
        return False
    return _matches_normalized_host(pattern, h)


def matches_any(patterns: Iterable[str] | None, host: str | None) -> bool:
    if patterns is None:
        return False
    h = normalize_host(host)
    if not h:
        return False
    for pat in patterns:
        if pat and _matches_normalized_host(pat, h):
            return True
    return False


def is_host_allowed(
    whitelist: Iterable[str],
    host: str | None,
    blocklist: Iterable[str] | None = None,
) -> bool:
    return matches_any(whitelist, host) and not matches_any(blocklist, host)


def is_valid_pattern(pattern: str | None) -> bool:
    if not pattern or not pattern.strip():
        return False

    raw = pattern.strip().lower()
    if raw.endswith("."):
        raw = raw[:-1]

    exact = False
    prefixed = False
    if raw.startswith("="):
        exact = True
        p = raw[1:]
    elif raw.startswith("*."):
        prefixed = True
        p = raw[2:]
    elif raw.startswith("."):
        prefixed = True
        p = raw[1:]
    else:
        p = raw

    if not p or p == PLACEHOLDER_SENTINEL.lstrip("."):
        return False

    if p in KNOWN_MULTI_PART_PUBLIC_SUFFIXES:
        return False

    labels = p.split(".")
    if len(labels) < 2:
        return False

    for idx, label in enumerate(labels):
        if not label:
            return False

        has_star = "*" in label
        if has_star:
            if idx != 0 or exact or prefixed:
                return False
            if not label.replace("*", ""):
                return False
            if len(labels) < 3:
                return False
            suffix = ".".join(labels[1:])
            if suffix in KNOWN_MULTI_PART_PUBLIC_SUFFIXES:
                return False

        for ch in label:
            ok = ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch == "-" or (has_star and ch == "*")
            if not ok:
                return False

        if label[0] == "-" or label[-1] == "-":
            return False

    if labels[-1].isdigit():
        return False
    if all(lbl.isdigit() for lbl in labels):
        return False

    return True


def _strip_url_to_host(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise ValueError("Ingresá un dominio o URL válido (no puede estar vacío).")

    if any(ch.isspace() for ch in text):
        raise ValueError("El dominio no puede contener espacios.")

    if "*" in text:
        raise ValueError("No uses asteriscos (*). Marcá 'Incluir subdominios' para usar formato .dominio.com.")

    if "://" in text:
        parsed = urlparse(text)
        host = parsed.hostname or ""
    elif "/" in text or "?" in text or "#" in text:
        parsed = urlparse("http://" + text.lstrip("."))
        host = parsed.hostname or ""
    else:
        host = text

    if host.startswith("[") and "]" in host:
        host = host[1 : host.index("]")]
    elif host.count(":") == 1:
        host_part, port_part = host.split(":", 1)
        if port_part.isdigit():
            host = host_part

    host = host.strip().strip(".").lower()
    if not host:
        raise ValueError("No se pudo extraer un nombre de dominio válido.")
    return host


def normalize_domain(raw: str, include_subdomains: bool = True) -> str:
    """Normaliza una entrada de usuario (dominio o URL) al formato Squid dstdomain clásico."""
    had_leading_dot = raw.strip().startswith(".")
    host = _strip_url_to_host(raw)

    if is_ip_literal(host):
        raise ValueError(
            f"'{host}' es una dirección IP. Por seguridad la lista blanca solo acepta nombres de dominio."
        )

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError(f"Dominio con caracteres inválidos: '{host}'.") from exc

    if not _DOMAIN_RE.match(ascii_host):
        raise ValueError(
            f"Formato de dominio inválido: '{raw.strip()}'. Ejemplo válido: wikipedia.org"
        )

    if ascii_host == PLACEHOLDER_SENTINEL.lstrip("."):
        raise ValueError("Dominio reservado del sistema.")

    use_wildcard = bool(include_subdomains)
    return f".{ascii_host}" if use_wildcard else ascii_host


def normalize_user_input(
    raw: str,
    exact: bool = False,
    include_subdomains: bool = True,
) -> str:
    """Normaliza una URL o patrón LockSuite (=host, *.host, lh*.host, host) para guardar en config.json."""
    text = raw.strip()
    if not text:
        raise ValueError("Ingresá un dominio, URL o patrón válido (no puede estar vacío).")
    if any(ch.isspace() for ch in text):
        raise ValueError("La entrada no puede contener espacios.")

    # Patrón explícito LockSuite sin esquema URL
    if "://" not in text and "/" not in text and "?" not in text and "#" not in text:
        candidate = text.lower().rstrip(".")
        if candidate.startswith("=") or candidate.startswith("*.") or "*" in candidate:
            if not is_valid_pattern(candidate):
                raise ValueError(
                    f"Patrón inválido o demasiado amplio: '{text}'. "
                    "Ejemplos válidos: ejemplo.com, *.ejemplo.com, =www.ejemplo.com, lh*.ejemplo.com"
                )
            return candidate

    host = _strip_url_to_host(text)
    if is_ip_literal(host):
        raise ValueError(
            f"'{host}' es una dirección IP. Por seguridad la lista blanca solo acepta nombres de dominio."
        )

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError(f"Dominio con caracteres inválidos: '{host}'.") from exc

    if not is_valid_pattern(ascii_host):
        raise ValueError(
            f"Dominio inválido o demasiado amplio: '{text}'. Ejemplo válido: wikipedia.org"
        )

    if exact or not include_subdomains:
        return f"={ascii_host}"
    return ascii_host


def deduplicate_and_prune(entries: Iterable[str]) -> tuple[list[str], list[str]]:
    """Elimina duplicados y entradas redundantes que chocan con .dominio.com en Squid."""
    unique: list[str] = []
    seen: set[str] = set()
    for raw in entries:
        item = raw.strip().lower()
        if not item or item == PLACEHOLDER_SENTINEL:
            continue
        if item not in seen:
            seen.add(item)
            unique.append(item)

    wildcards = {item[1:] for item in unique if item.startswith(".")}
    kept: list[str] = []
    pruned: list[str] = []

    for item in unique:
        bare = item[1:] if item.startswith(".") else item
        covered_by_broader = False
        for w in wildcards:
            if item.startswith("."):
                if bare != w and bare.endswith("." + w):
                    covered_by_broader = True
                    break
            else:
                if bare == w or bare.endswith("." + w):
                    covered_by_broader = True
                    break
        if covered_by_broader:
            pruned.append(item)
        else:
            kept.append(item)

    kept.sort(key=lambda s: (s.lstrip("."), 0 if s.startswith(".") else 1))
    pruned.sort(key=lambda s: s.lstrip("."))
    return kept, pruned


def read_whitelist(path: str | Path = DEFAULT_DOMAINS_PATH) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    entries: list[str] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        clean = line.split("#", 1)[0].strip().lower()
        if not clean or clean == PLACEHOLDER_SENTINEL:
            continue
        entries.append(clean)
    cleaned, _ = deduplicate_and_prune(entries)
    return cleaned


def format_whitelist(entries: Iterable[str]) -> str:
    cleaned, _ = deduplicate_and_prune(entries)
    header = [
        "# /etc/whitelist/domains.txt",
        "# Lista blanca administrada por LockSuite Linux (Gestor de Lista Blanca).",
        "# .dominio.com permite dominio.com y todos sus subdominios; dominio.com solo exacto.",
        "",
    ]
    if not cleaned:
        body = [
            "# Lista vacía temporal: marcador inerte para mantener sintaxis válida de Squid",
            PLACEHOLDER_SENTINEL,
        ]
    else:
        body = cleaned
    return "\n".join(header + body) + "\n"


def format_regex_list(patterns: Iterable[str], title: str) -> str:
    seen: set[str] = set()
    ordered: list[str] = []
    for pat in patterns:
        p = pat.strip()
        if not p or p == REGEX_PLACEHOLDER_SENTINEL or p in seen:
            continue
        seen.add(p)
        ordered.append(p)
    ordered.sort()

    header = [
        f"# {title}",
        "# Expresiones regulares POSIX ERE compiladas por LockSuite Linux.",
        "",
    ]
    if not ordered:
        body = [
            "# Lista vacía temporal: marcador inerte para mantener sintaxis válida de Squid",
            REGEX_PLACEHOLDER_SENTINEL,
        ]
    else:
        body = ordered
    return "\n".join(header + body) + "\n"


def _escape_ere_domain(text: str) -> str:
    """Escapa puntos para POSIX ERE sin escapes inválidos en guiones."""
    return text.replace(".", r"\.")


def pattern_to_squid_rule(pattern: str) -> tuple[str, str]:
    """Convierte un patrón LockSuite a ('dstdomain', valor) o ('dstdom_regex', regex_ere)."""
    p = pattern.strip().lower().rstrip(".")
    if not is_valid_pattern(p):
        raise ValueError(f"Patrón inválido para Squid: '{pattern}'")

    if p.startswith("="):
        return "dstdomain", p[1:]

    if p.startswith("*."):
        base = _escape_ere_domain(p[2:])
        return "dstdom_regex", rf"^.+\.{base}$"

    if p.startswith("."):
        return "dstdomain", p

    if "*" in p:
        first_label, rest = p.split(".", 1)
        first_ere = first_label.replace("*", r"[^.]*")
        rest_ere = _escape_ere_domain(rest)
        return "dstdom_regex", rf"^{first_ere}\.{rest_ere}$"

    return "dstdomain", f".{p}"


def compile_squid_files(config: WhitelistConfig) -> dict[str, str]:
    """Compila WhitelistConfig a los 4 archivos ACL nativos de Squid."""
    allow_dst: list[str] = []
    allow_rx: list[str] = []
    block_dst: list[str] = []
    block_rx: list[str] = []

    for pat in config.active_patterns():
        if not is_valid_pattern(pat):
            continue
        kind, rule = pattern_to_squid_rule(pat)
        if kind == "dstdomain":
            allow_dst.append(rule)
        else:
            allow_rx.append(rule)

    for pat in config.active_block_patterns():
        if not is_valid_pattern(pat):
            continue
        kind, rule = pattern_to_squid_rule(pat)
        if kind == "dstdomain":
            block_dst.append(rule)
        else:
            block_rx.append(rule)

    return {
        "domains.txt": format_whitelist(allow_dst),
        "domains_regex.txt": format_regex_list(allow_rx, "/etc/whitelist/domains_regex.txt"),
        "blocked_domains.txt": format_whitelist(block_dst),
        "blocked_regex.txt": format_regex_list(block_rx, "/etc/whitelist/blocked_regex.txt"),
    }


def _preset_to_pack(preset: PresetDefinition, enabled: bool) -> DomainPack:
    return DomainPack(
        id=preset.id,
        name=preset.name,
        enabled=enabled,
        built_in=True,
        blocks=preset.blocks,
        domains=list(preset.domains),
        excluded=[],
    )


def default_config() -> WhitelistConfig:
    return WhitelistConfig(
        version=CURRENT_CONFIG_VERSION,
        packs=[_preset_to_pack(p, p.enabled_by_default) for p in CATALOG],
    )


def _same_name(a: str | None, b: str | None) -> bool:
    return (a or "").strip().lower() == (b or "").strip().lower()


def _unique_pack_name(cfg: WhitelistConfig, base_name: str) -> str:
    name = base_name
    n = 2
    existing = {p.name.strip().lower() for p in cfg.packs}
    while name.strip().lower() in existing:
        name = f"{base_name} {n}"
        n += 1
    return name


def _move_extras_to_custom(
    cfg: WhitelistConfig, extras: list[str], enabled: bool, source_name: str
) -> None:
    if not extras:
        return

    if enabled:
        target = next(
            (
                p
                for p in cfg.packs
                if p.id is None
                and not p.built_in
                and not p.blocks
                and p.enabled
                and _same_name(p.name, CUSTOM_PACK_NAME)
            ),
            None,
        )
        if target is None:
            taken = any(_same_name(p.name, CUSTOM_PACK_NAME) for p in cfg.packs)
            base = f"{CUSTOM_PACK_NAME} (migrados)" if taken else CUSTOM_PACK_NAME
            target = DomainPack(name=_unique_pack_name(cfg, base), enabled=True)
            cfg.packs.append(target)
    else:
        base = f"{source_name} (dominios agregados)"
        target = next(
            (
                p
                for p in cfg.packs
                if p.id is None
                and not p.built_in
                and not p.blocks
                and not p.enabled
                and _same_name(p.name, base)
            ),
            None,
        )
        if target is None:
            target = DomainPack(name=_unique_pack_name(cfg, base), enabled=False)
            cfg.packs.append(target)

    existing = {normalize_host(d) for d in target.domains}
    for d in extras:
        if d.lower() not in existing:
            target.domains.append(d)
            existing.add(d.lower())


def _insert_in_catalog_order(cfg: WhitelistConfig, pack: DomainPack) -> None:
    cat_order = {p.id: idx for idx, p in enumerate(CATALOG)}
    cat_idx = cat_order.get(pack.id or "", -1)
    insert_at = 0
    for i, existing in enumerate(cfg.packs):
        ci = cat_order.get(existing.id or "", -1)
        if ci >= 0 and ci < cat_idx:
            insert_at = i + 1
    cfg.packs.insert(insert_at, pack)


def preset_sync(cfg: WhitelistConfig) -> bool:
    """Sincroniza WhitelistConfig con CATALOG respetando excluded y paquetes del usuario."""
    changed = False

    seen_ids: set[str] = set()
    deduped_packs: list[DomainPack] = []
    for pack in cfg.packs:
        if pack.id is not None:
            key = pack.id.lower()
            if key in seen_ids:
                changed = True
                continue
            seen_ids.add(key)
        deduped_packs.append(pack)
    cfg.packs = deduped_packs

    by_id: dict[str, DomainPack] = {
        p.id.lower(): p for p in cfg.packs if p.id is not None
    }

    for preset in CATALOG:
        pack = by_id.get(preset.id.lower())
        if pack is None:
            new_pack = _preset_to_pack(preset, preset.enabled_by_default if not by_id else preset.enabled_on_upgrade)
            _insert_in_catalog_order(cfg, new_pack)
            by_id[preset.id.lower()] = new_pack
            changed = True
            continue

        if not pack.built_in:
            pack.built_in = True
            changed = True
        if pack.blocks != preset.blocks:
            pack.blocks = preset.blocks
            changed = True
        if pack.name != preset.name:
            pack.name = preset.name
            changed = True

        catalog_list = [d.strip().lower() for d in preset.domains if d.strip()]
        catalog_set = set(catalog_list)
        legacy_set = {d.strip().lower() for d in preset.legacy_domains if d.strip()}

        excluded: list[str] = []
        seen_ex: set[str] = set()
        for raw_ex in pack.excluded:
            ex = raw_ex.strip().lower()
            if ex in catalog_set and ex not in seen_ex:
                excluded.append(ex)
                seen_ex.add(ex)
        if excluded != pack.excluded:
            pack.excluded = excluded
            changed = True
        excluded_set = set(excluded)

        extras: list[str] = []
        seen_ext: set[str] = set()
        for raw_dom in pack.domains:
            dom = raw_dom.strip().lower()
            if dom and dom not in catalog_set and dom not in legacy_set and dom not in seen_ext:
                extras.append(dom)
                seen_ext.add(dom)

        desired = [d for d in catalog_list if d not in excluded_set]
        if preset.blocks and extras:
            desired.extend(extras)
            extras = []

        if desired != pack.domains:
            pack.domains = desired
            changed = True

        if extras:
            _move_extras_to_custom(cfg, extras, pack.enabled, pack.name)
            changed = True

    for preset in CATALOG:
        for pack in list(cfg.packs):
            if pack.id is None and _same_name(pack.name, preset.name):
                pack.name = _unique_pack_name(cfg, f"{preset.name} (personalizado)")
                changed = True

    if cfg.version != CURRENT_CONFIG_VERSION:
        cfg.version = CURRENT_CONFIG_VERSION
        changed = True

    return changed


def _import_legacy_domains_to_custom(cfg: WhitelistConfig, legacy_domains_path: Path) -> bool:
    if not legacy_domains_path.exists():
        return False

    raw_lines: list[str] = []
    for line in legacy_domains_path.read_text(encoding="utf-8", errors="replace").splitlines():
        clean = line.split("#", 1)[0].strip().lower()
        if not clean or clean == PLACEHOLDER_SENTINEL:
            continue
        if clean.startswith("."):
            candidate = clean[1:]
        else:
            candidate = f"={clean}"
        if is_valid_pattern(candidate):
            raw_lines.append(candidate)

    if not raw_lines:
        return False

    # Evita duplicar dominios ya cubiertos exactamente por presets activos por defecto
    active = {p.lower() for p in cfg.active_patterns()}
    extras = [d for d in raw_lines if d not in active and d.lstrip("=") not in active]
    if not extras:
        return False

    _move_extras_to_custom(cfg, extras, enabled=True, source_name=CUSTOM_PACK_NAME)
    return True


def load_config(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    legacy_domains_path: str | Path | None = DEFAULT_DOMAINS_PATH,
) -> WhitelistConfig:
    cfg_file = Path(config_path)
    if cfg_file.exists():
        cfg = WhitelistConfig.from_json(cfg_file.read_text(encoding="utf-8", errors="replace"))
        preset_sync(cfg)
        return cfg

    cfg = default_config()
    if legacy_domains_path is not None:
        _import_legacy_domains_to_custom(cfg, Path(legacy_domains_path))
    return cfg


def custom_pack_names(cfg: WhitelistConfig) -> list[str]:
    names = [
        p.name
        for p in cfg.packs
        if not p.built_in and not p.blocks and p.name.strip()
    ]
    if not any(_same_name(n, CUSTOM_PACK_NAME) for n in names):
        names.insert(0, CUSTOM_PACK_NAME)
    return names


def find_pack(cfg: WhitelistConfig, key: str) -> DomainPack | None:
    needle = key.strip().lower()
    for p in cfg.packs:
        if p.id and p.id.lower() == needle:
            return p
    for p in cfg.packs:
        if p.name.strip().lower() == needle:
            return p
    return None


def toggle_pack(cfg: WhitelistConfig, pack_key: str, enabled: bool | None = None) -> DomainPack:
    pack = find_pack(cfg, pack_key)
    if pack is None:
        raise WhitelistError(f"No se encontró el paquete '{pack_key}'.")
    pack.enabled = (not pack.enabled) if enabled is None else bool(enabled)
    return pack


def add_domain_to_pack(
    cfg: WhitelistConfig,
    pattern: str,
    pack_name: str = CUSTOM_PACK_NAME,
) -> tuple[DomainPack, bool]:
    clean = pattern.strip().lower().rstrip(".")
    if not is_valid_pattern(clean):
        raise ValueError(f"Patrón de dominio inválido: '{pattern}'.")

    target_name = pack_name.strip() or CUSTOM_PACK_NAME
    reserved = {n.lower() for n in reserved_pack_names(cfg)}
    if target_name.lower() in reserved:
        target_name = CUSTOM_PACK_NAME

    pack = next(
        (
            p
            for p in cfg.packs
            if not p.built_in and not p.blocks and _same_name(p.name, target_name)
        ),
        None,
    )
    if pack is None:
        pack = DomainPack(name=target_name, enabled=True, built_in=False, blocks=False)
        cfg.packs.append(pack)

    if any(d.strip().lower() == clean for d in pack.domains):
        return pack, False

    pack.domains.append(clean)
    pack.enabled = True
    return pack, True


def reserved_pack_names(cfg: WhitelistConfig) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for p in CATALOG:
        for val in (p.name, p.id):
            if val and val.strip().lower() not in seen:
                seen.add(val.strip().lower())
                names.append(val.strip())
    if CUSTOM_BLOCKED_PACK_NAME.lower() not in seen:
        seen.add(CUSTOM_BLOCKED_PACK_NAME.lower())
        names.append(CUSTOM_BLOCKED_PACK_NAME)
    for pack in cfg.packs:
        if (pack.built_in or pack.blocks) and pack.name.strip():
            key = pack.name.strip().lower()
            if key not in seen:
                seen.add(key)
                names.append(pack.name.strip())
    return names


def add_blocked_domain(
    cfg: WhitelistConfig,
    pattern: str,
    pack_name: str = CUSTOM_BLOCKED_PACK_NAME,
    enabled: bool = True,
) -> tuple[DomainPack, bool]:
    """Agrega un dominio/patrón a un paquete de bloqueo personalizado (prioridad en Squid)."""
    clean = pattern.strip().lower().rstrip(".")
    if not is_valid_pattern(clean):
        raise ValueError(f"Patrón de dominio inválido: '{pattern}'.")

    target_name = pack_name.strip() or CUSTOM_BLOCKED_PACK_NAME
    pack = next(
        (
            p
            for p in cfg.packs
            if not p.built_in and p.blocks and _same_name(p.name, target_name)
        ),
        None,
    )
    if pack is None:
        pack = DomainPack(name=target_name, enabled=enabled, built_in=False, blocks=True)
        cfg.packs.append(pack)

    if any(d.strip().lower() == clean for d in pack.domains):
        return pack, False

    pack.domains.append(clean)
    if enabled:
        pack.enabled = True
    return pack, True


def remove_domain_from_config(cfg: WhitelistConfig, pattern: str, pack_key: str | None = None) -> int:
    target = pattern.strip().lower().rstrip(".")
    removed_count = 0
    packs = [find_pack(cfg, pack_key)] if pack_key else list(cfg.packs)

    for pack in packs:
        if pack is None:
            continue
        before = len(pack.domains)
        pack.domains = [d for d in pack.domains if d.strip().lower().rstrip(".") != target]
        diff = before - len(pack.domains)
        if diff > 0:
            removed_count += diff
            if pack.built_in and not pack.blocks and target not in {e.lower() for e in pack.excluded}:
                pack.excluded.append(target)

    return removed_count


def reset_factory_presets(cfg: WhitelistConfig, keep_custom: bool = True) -> WhitelistConfig:
    fresh = default_config()
    if keep_custom:
        for pack in cfg.packs:
            if not pack.built_in:
                fresh.packs.append(
                    DomainPack(
                        id=None,
                        name=pack.name,
                        enabled=pack.enabled,
                        built_in=False,
                        blocks=pack.blocks,
                        domains=list(pack.domains),
                        excluded=[],
                    )
                )
    return fresh


# ------------------------------------------------------------------
# Copia de seguridad .txt compatible con LockSuite Windows
# ------------------------------------------------------------------
_SEC_OPTIONS = "OPCIONES"
_SEC_ACTIVE = "PAQUETES_PERMITIDOS_ACTIVOS"
_SEC_DISABLED = "PAQUETES_PERMITIDOS_DESACTIVADOS"
_SEC_BLOCK_PACKS = "PAQUETES_BLOQUEO"
_SEC_CUSTOM_ALLOW = "DOMINIOS_PERMITIDOS_PERSONALIZADOS"
_SEC_EXCLUDED = "DOMINIOS_EXCLUIDOS_DE_PAQUETES"
_SEC_PROHIBITED = "DOMINIOS_PROHIBIDOS"
_SEC_ALL_SUMMARY = "RESUMEN_TODOS_LOS_DOMINIOS_PERMITIDOS"
_SEC_SIMPLE_ALLOW = "PERMITIDOS"
_SEC_SIMPLE_BLOCK = "PROHIBIDOS"
_SEC_SIMPLE_BLOCK_ALT = "BLOQUEADOS"


def _strip_backup_comment(line: str, preserve_hash_before_pipe: bool = False) -> str:
    stripped = line.lstrip()
    if stripped.startswith("#"):
        return ""
    if preserve_hash_before_pipe and "|" in line:
        head, tail = line.split("|", 1)
        return f"{head}|{tail.split('#', 1)[0]}"
    return line.split("#", 1)[0]


def _parse_custom_backup_line(line: str, default_pack: str) -> tuple[str, str, bool, bool]:
    if "|" not in line:
        return default_pack, line.strip(), True, False
    parts = [p.strip() for p in line.split("|")]
    pack_name = parts[0] or default_pack
    domain_raw = parts[1] if len(parts) >= 2 else ""
    enabled = True
    if len(parts) >= 3 and parts[2].upper() == "INACTIVO":
        enabled = False
    return pack_name, domain_raw, enabled, True


def export_domains_backup_txt(cfg: WhitelistConfig, timestamp: datetime | None = None) -> str:
    """Exporta la configuración completa en el formato .txt legible de LockSuite."""
    ts = timestamp or datetime.now()
    lines = [
        "# LockSuite Linux - Copia de seguridad de dominios (permitidos y prohibidos)",
        f"# Fecha: {ts.strftime('%Y-%m-%d %H:%M:%S')}",
        "# Formato: 1",
        "#",
        "# Sintaxis de patrones:",
        "#   ejemplo.com      -> permite/bloquea ejemplo.com y todos sus subdominios",
        "#   =ejemplo.com     -> solo el host exacto ejemplo.com",
        "#   lh*.ejemplo.com  -> comodín dentro de la primera etiqueta",
        "#",
        "# Compatible con copias de seguridad .txt de LockSuite Windows.",
        "",
        f"[{_SEC_ACTIVE}]",
        "# Paquetes de fábrica habilitados:",
    ]
    built_in_allow = [p for p in cfg.packs if p.built_in and not p.blocks]
    for p in built_in_allow:
        if p.enabled:
            lines.append(f"{p.id or p.name} | {p.name}")

    lines.extend(["", f"[{_SEC_DISABLED}]", "# Paquetes de fábrica desactivados:"])
    for p in built_in_allow:
        if not p.enabled:
            lines.append(f"{p.id or p.name} | {p.name}")

    lines.extend(["", f"[{_SEC_BLOCK_PACKS}]", "# Paquetes de bloqueo fijo:"])
    for p in cfg.packs:
        if p.built_in and p.blocks:
            lines.append(f"{p.id or p.name} | {p.name} | {'ACTIVO' if p.enabled else 'INACTIVO'}")

    lines.extend(["", f"[{_SEC_CUSTOM_ALLOW}]", "# Dominios permitidos personalizados:"])
    for p in cfg.packs:
        if not p.built_in and not p.blocks:
            state = "ACTIVO" if p.enabled else "INACTIVO"
            safe_name = p.name.replace("|", "-")
            for d in p.domains:
                if d.strip():
                    lines.append(f"{safe_name} | {d.strip()} | {state}")

    lines.extend(["", f"[{_SEC_EXCLUDED}]", "# Dominios de fábrica quitados manualmente de un paquete:"])
    for p in cfg.packs:
        if p.built_in:
            for d in p.excluded:
                if d.strip():
                    lines.append(f"{p.id or p.name} | {d.strip()}")

    kosher_defaults = {
        d.strip().lower() for d in (CATALOG_BY_ID.get(ID_KOSHER_BLOCK).domains if ID_KOSHER_BLOCK in CATALOG_BY_ID else ())
    }
    lines.extend(["", f"[{_SEC_PROHIBITED}]", "# Dominios PROHIBIDOS (bloqueo fijo kosher + bloqueos personalizados):"])
    for p in cfg.packs:
        if p.blocks:
            lines.append(f"# --- {p.name} ({'ACTIVO' if p.enabled else 'INACTIVO'}) ---")
            safe_name = p.name.replace("|", "-")
            for d in p.domains:
                clean = d.strip()
                if not clean:
                    continue
                if p.built_in:
                    if not p.enabled and clean.lower() not in kosher_defaults:
                        lines.append(f"{safe_name} | {clean} | INACTIVO")
                    else:
                        lines.append(clean)
                else:
                    lines.append(f"{safe_name} | {clean} | {'ACTIVO' if p.enabled else 'INACTIVO'}")

    lines.extend(["", f"[{_SEC_ALL_SUMMARY}]", "# Inventario completo de todos los dominios PERMITIDOS actualmente:"])
    for p in cfg.packs:
        if p.enabled and not p.blocks:
            suffix = f" ({p.id})" if p.id else ""
            lines.append(f"# --- {p.name}{suffix} ---")
            for d in p.domains:
                if d.strip():
                    lines.append(d.strip())

    return "\n".join(lines) + "\n"


def _find_builtin_pack(cfg: WhitelistConfig, key: str) -> DomainPack | None:
    needle = key.strip().lower()
    for p in cfg.packs:
        if p.built_in and ((p.id and p.id.lower() == needle) or _same_name(p.name, key)):
            return p
    return None


def _ensure_custom_pack(cfg: WhitelistConfig, name: str, blocks: bool, enabled: bool) -> DomainPack:
    for p in cfg.packs:
        if not p.built_in and p.blocks == blocks and _same_name(p.name, name):
            if enabled:
                p.enabled = True
            return p
    pack = DomainPack(name=name, enabled=enabled, built_in=False, blocks=blocks)
    cfg.packs.append(pack)
    return pack


def import_domains_backup_txt(
    content: str,
    current_config: WhitelistConfig | None = None,
    replace_custom_in_simple_mode: bool = False,
) -> dict[str, object]:
    """Importa respaldos .txt de LockSuite (Windows/Linux) o listas simples [PERMITIDOS]/[PROHIBIDOS]."""
    if not content or not content.strip():
        return {"success": False, "error": "El archivo está vacío."}

    raw_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    structured_headers = {
        f"[{_SEC_ACTIVE}]",
        f"[{_SEC_DISABLED}]",
        f"[{_SEC_BLOCK_PACKS}]",
        f"[{_SEC_CUSTOM_ALLOW}]",
        f"[{_SEC_EXCLUDED}]",
        f"[{_SEC_ALL_SUMMARY}]",
    }
    is_full = any(_strip_backup_comment(ln).strip().upper() in structured_headers for ln in raw_lines)
    invalid: list[str] = []

    if is_full:
        cfg = default_config()
        has_real_allow = any(
            _strip_backup_comment(ln).strip().upper() in {f"[{_SEC_ACTIVE}]", f"[{_SEC_DISABLED}]", f"[{_SEC_CUSTOM_ALLOW}]"}
            for ln in raw_lines
        )
        kosher_defaults = {
            d.strip().lower() for d in (CATALOG_BY_ID.get(ID_KOSHER_BLOCK).domains if ID_KOSHER_BLOCK in CATALOG_BY_ID else ())
        }
        section = ""
        applied = False
        summary_candidates: list[str] = []

        for raw_ln in raw_lines:
            preserve_hash = section in {_SEC_CUSTOM_ALLOW, _SEC_PROHIBITED}
            line = _strip_backup_comment(raw_ln, preserve_hash_before_pipe=preserve_hash).strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]") and len(line) > 2:
                section = line[1:-1].strip().upper()
                continue

            if section == _SEC_OPTIONS:
                # Opciones exclusivas de Windows (DNS/SNI/extensiones) se ignoran en Linux sin error
                continue
            if section == _SEC_ACTIVE:
                pack = _find_builtin_pack(cfg, line.split("|", 1)[0].strip())
                if pack is not None and not pack.blocks:
                    pack.enabled = True
                    applied = True
            elif section == _SEC_DISABLED:
                pack = _find_builtin_pack(cfg, line.split("|", 1)[0].strip())
                if pack is not None and not pack.blocks:
                    pack.enabled = False
                    applied = True
            elif section == _SEC_BLOCK_PACKS:
                parts = [p.strip() for p in line.split("|")]
                pack = _find_builtin_pack(cfg, parts[0])
                if pack is not None and pack.blocks:
                    pack.enabled = not (len(parts) >= 3 and parts[2].upper() == "INACTIVO")
                    applied = True
            elif section == _SEC_EXCLUDED:
                parts = [p.strip() for p in line.split("|")]
                if len(parts) >= 2:
                    dom = parts[1].lower().rstrip(".")
                    if not is_valid_pattern(dom):
                        if parts[1]:
                            invalid.append(parts[1])
                        continue
                    pack = _find_builtin_pack(cfg, parts[0])
                    if pack is not None and dom not in {x.lower() for x in pack.excluded}:
                        pack.excluded.append(dom)
                        applied = True
            elif section == _SEC_CUSTOM_ALLOW:
                pack_name, dom_raw, enabled, _has_sep = _parse_custom_backup_line(line, CUSTOM_PACK_NAME)
                try:
                    dom = normalize_user_input(dom_raw)
                except ValueError:
                    if dom_raw:
                        invalid.append(dom_raw)
                    continue
                if pack_name.strip().lower() in {n.lower() for n in reserved_pack_names(cfg)}:
                    pack_name = CUSTOM_PACK_NAME
                target = _ensure_custom_pack(cfg, pack_name, blocks=False, enabled=enabled)
                if dom.lower() not in {x.lower() for x in target.domains}:
                    target.domains.append(dom)
                applied = True
            elif section == _SEC_PROHIBITED:
                pack_name, dom_raw, enabled, has_sep = _parse_custom_backup_line(line, CUSTOM_BLOCKED_PACK_NAME)
                try:
                    dom = normalize_user_input(dom_raw)
                except ValueError:
                    if dom_raw:
                        invalid.append(dom_raw)
                    continue
                kosher_pack = _find_builtin_pack(cfg, ID_KOSHER_BLOCK)
                if not has_sep:
                    if dom.lower() in kosher_defaults:
                        continue
                    if kosher_pack and dom.lower() in {x.lower() for x in kosher_pack.domains}:
                        continue
                else:
                    b_match = _find_builtin_pack(cfg, pack_name)
                    if b_match is not None and b_match.blocks:
                        if not b_match.enabled or enabled:
                            if dom.lower() not in {x.lower() for x in b_match.domains}:
                                b_match.domains.append(dom)
                            applied = True
                            continue
                        inactive_target = _ensure_custom_pack(
                            cfg, f"{CUSTOM_BLOCKED_PACK_NAME} (inactivos)", blocks=True, enabled=False
                        )
                        if dom.lower() not in {x.lower() for x in inactive_target.domains}:
                            inactive_target.domains.append(dom)
                        applied = True
                        continue
                    if _find_builtin_pack(cfg, pack_name) is not None:
                        pack_name = CUSTOM_BLOCKED_PACK_NAME
                target = _ensure_custom_pack(cfg, pack_name, blocks=True, enabled=enabled)
                if dom.lower() not in {x.lower() for x in target.domains}:
                    target.domains.append(dom)
                applied = True
            elif section == _SEC_ALL_SUMMARY and not has_real_allow:
                try:
                    dom = normalize_user_input(line)
                except ValueError:
                    invalid.append(line)
                    continue
                summary_candidates.append(dom)
                applied = True

        if not applied:
            return {
                "success": False,
                "is_full_backup": True,
                "invalid": invalid,
                "error": "No se encontraron paquetes ni dominios válidos en el respaldo.",
            }

        preset_sync(cfg)
        if not has_real_allow and summary_candidates:
            active_pats = cfg.active_patterns()
            for dom in summary_candidates:
                probe = dom.lstrip("=")
                if probe.startswith("*."):
                    probe = "sub." + probe[2:]
                if not matches_any(active_pats, probe):
                    add_domain_to_pack(cfg, dom, CUSTOM_PACK_NAME)
    else:
        if current_config is not None:
            cfg = WhitelistConfig.from_json(current_config.to_json())
        else:
            cfg = default_config()
        if replace_custom_in_simple_mode:
            cfg.packs = [p for p in cfg.packs if p.built_in]

        mode = _SEC_SIMPLE_ALLOW
        added_any = False
        for raw_ln in raw_lines:
            line = _strip_backup_comment(raw_ln).strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]") and len(line) > 2:
                tag = line[1:-1].strip().upper()
                if tag in {_SEC_SIMPLE_BLOCK, _SEC_SIMPLE_BLOCK_ALT}:
                    mode = _SEC_SIMPLE_BLOCK
                elif tag == _SEC_SIMPLE_ALLOW:
                    mode = _SEC_SIMPLE_ALLOW
                continue
            try:
                dom = normalize_user_input(line)
            except ValueError:
                invalid.append(line)
                continue
            if mode == _SEC_SIMPLE_BLOCK:
                add_blocked_domain(cfg, dom, CUSTOM_BLOCKED_PACK_NAME)
            else:
                add_domain_to_pack(cfg, dom, CUSTOM_PACK_NAME)
            added_any = True

        if not added_any:
            return {
                "success": False,
                "is_full_backup": False,
                "invalid": invalid,
                "error": "No se encontraron dominios válidos en el archivo.",
            }

    enabled_packs_count = sum(1 for p in cfg.packs if p.enabled and not p.blocks)
    return {
        "success": True,
        "config": cfg,
        "is_full_backup": is_full,
        "enabled_packs": enabled_packs_count,
        "allow_count": len(cfg.active_patterns()),
        "block_count": len(cfg.active_block_patterns()),
        "invalid": invalid,
    }


# ------------------------------------------------------------------
# Contraseña de administración (usuario root del sistema)
# ------------------------------------------------------------------
MIN_ROOT_PASSWORD_LENGTH = 6


def _crypt_verify(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña contra un hash /etc/shadow (incl. yescrypt $y$ en Debian 13)."""
    lib_name = ctypes.util.find_library("crypt") or "libcrypt.so.1"
    libcrypt = ctypes.CDLL(lib_name)
    libcrypt.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    libcrypt.crypt.restype = ctypes.c_char_p
    pw_bytes = password.encode("utf-8")
    hash_bytes = stored_hash.encode("utf-8")
    computed = libcrypt.crypt(pw_bytes, hash_bytes)
    if not computed:
        return False
    return hmac.compare_digest(computed, hash_bytes)


def _read_root_shadow_hash(shadow_path: Path = Path("/etc/shadow")) -> tuple[str | None, str | None]:
    try:
        content = shadow_path.read_text(encoding="utf-8", errors="replace")
    except PermissionError:
        return None, "Se necesitan permisos de administrador (root) para leer la contraseña del sistema."
    except OSError as exc:
        return None, f"No se pudo leer {shadow_path}: {exc}"

    for line in content.splitlines():
        if line.startswith("root:"):
            parts = line.split(":")
            if len(parts) >= 2:
                return parts[1], None
    return None, "No se encontró la entrada del usuario root."


def verify_root_password(
    password: str,
    shadow_path: Path = Path("/etc/shadow"),
) -> tuple[bool, str | None]:
    """Comprueba si `password` coincide con la contraseña actual de `root`."""
    if not password:
        return False, "Ingresá la contraseña de administración."
    if any(ch in password for ch in ("\x00", "\n", "\r")):
        return False, "La contraseña contiene caracteres inválidos."

    stored_hash, err = _read_root_shadow_hash(shadow_path)
    if err is not None:
        return False, err
    if not stored_hash or stored_hash.startswith(("!", "*")):
        return False, "La cuenta root está bloqueada o no tiene una contraseña local habilitada."

    try:
        ok = _crypt_verify(password, stored_hash)
    except OSError as exc:
        return False, f"No se pudo inicializar libcrypt para verificar la contraseña: {exc}"

    if not ok:
        return False, "La contraseña de administración (root) es incorrecta."
    return True, None


def change_root_password(
    current_password: str,
    new_password: str,
    *,
    shadow_path: Path = Path("/etc/shadow"),
    chpasswd_cmd: Sequence[str] = ("/usr/sbin/chpasswd",),
    audit_log_path: str | Path = DEFAULT_AUDIT_LOG_PATH,
) -> tuple[bool, str | None]:
    """Cambia la contraseña del usuario `root` mediante `chpasswd` (siempre por stdin, nunca en argv)."""
    if not new_password or len(new_password) < MIN_ROOT_PASSWORD_LENGTH:
        return False, f"La nueva contraseña debe tener al menos {MIN_ROOT_PASSWORD_LENGTH} caracteres."
    if any(ch in new_password for ch in ("\x00", "\n", "\r")):
        return False, "La nueva contraseña no puede contener saltos de línea ni caracteres nulos."

    ok, err = verify_root_password(current_password, shadow_path=shadow_path)
    if not ok:
        return False, err

    try:
        proc = subprocess.run(
            list(chpasswd_cmd),
            input=f"root:{new_password}\n",
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return False, f"No se pudo ejecutar chpasswd: {exc}"

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "Error desconocido").strip()
        return False, f"No se pudo actualizar la contraseña de root: {detail}"

    _append_audit_log(Path(audit_log_path), "Contraseña de administración (root) actualizada desde LockSuite.")
    return True, None


def test_domain_against_list(domain_or_url: str, entries: Iterable[str]) -> tuple[bool, str | None]:
    """Evalúa si un dominio o URL coincide con alguna regla Squid clásica dstdomain."""
    host = normalize_domain(domain_or_url, include_subdomains=False)
    for rule in entries:
        r = rule.strip().lower()
        if not r or r == PLACEHOLDER_SENTINEL:
            continue
        if r.startswith("."):
            base = r[1:]
            if host == base or host.endswith("." + base):
                return True, r
        else:
            if host == r:
                return True, r
    return False, None


def test_domain_against_config(domain_or_url: str, cfg: WhitelistConfig) -> dict[str, object]:
    """Evalúa un dominio o URL contra WhitelistConfig (bloqueo fijo prioritario + paquetes activos)."""
    host = normalize_user_input(domain_or_url, exact=True).lstrip("=")

    for pack in cfg.packs:
        if pack.enabled and pack.blocks:
            for rule in pack.domains:
                if pattern_matches(rule, host):
                    return {
                        "host": host,
                        "allowed": False,
                        "hard_blocked": True,
                        "matched_rule": rule,
                        "matched_pack": pack.name,
                    }

    for pack in cfg.packs:
        if pack.enabled and not pack.blocks:
            for rule in pack.domains:
                if pattern_matches(rule, host):
                    return {
                        "host": host,
                        "allowed": True,
                        "hard_blocked": False,
                        "matched_rule": rule,
                        "matched_pack": pack.name,
                    }

    return {
        "host": host,
        "allowed": False,
        "hard_blocked": False,
        "matched_rule": None,
        "matched_pack": None,
    }


def _ensure_proxy_perms(path: Path) -> None:
    os.chmod(path, 0o640)
    if is_root() and grp is not None and hasattr(os, "chown"):
        try:
            proxy_gid = grp.getgrnam("proxy").gr_gid
            os.chown(path, 0, proxy_gid)
        except KeyError:
            os.chown(path, 0, 0)


def _append_audit_log(audit_log_path: Path, message: str) -> None:
    try:
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        getuid = getattr(os, "getuid", lambda: 0)
        uid = os.environ.get("PKEXEC_UID", str(getuid()))
        with audit_log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] [uid={uid}] {message}\n")
    except OSError:
        pass


def _build_squid_parse_cmd(squid_cmd: str | Sequence[str], conf_path: Path) -> list[str]:
    if isinstance(squid_cmd, (str, Path)):
        base = [str(squid_cmd)]
    else:
        base = [str(part) for part in squid_cmd]
    return [*base, "-k", "parse", "-f", str(conf_path)]


def apply_config_atomically(
    config: WhitelistConfig,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    whitelist_dir: str | Path | None = None,
    squid_conf_path: str | Path = DEFAULT_SQUID_CONF_PATH,
    squid_cmd: str | Sequence[str] = DEFAULT_SQUID_BIN,
    reload_cmd: Sequence[str] = ("systemctl", "reload", "squid"),
    audit_log_path: str | Path = DEFAULT_AUDIT_LOG_PATH,
    action_summary: str = "Actualización de lista blanca",
) -> dict[str, object]:
    """Compila los 4 archivos Squid, valida con `squid -k parse`, guarda config.json y recarga con rollback."""
    cfg_file = Path(config_path)
    wl_dir = Path(whitelist_dir) if whitelist_dir is not None else cfg_file.parent
    squid_conf = Path(squid_conf_path)
    audit_file = Path(audit_log_path)

    if not squid_conf.exists():
        raise WhitelistValidationError(f"No existe el archivo de configuración de Squid: {squid_conf}")

    compiled = compile_squid_files(config)
    config_json = config.to_json()

    live_targets: dict[Path, str] = {
        wl_dir / fname: content for fname, content in compiled.items()
    }
    live_targets[cfg_file] = config_json

    tmp_acl_paths: dict[str, Path] = {}
    tmp_conf_path: Path | None = None
    tmp_stage_paths: list[Path] = []
    backups: list[tuple[Path, Path | None]] = []

    try:
        for fname, content in compiled.items():
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", delete=False, prefix=f"wl_{fname}_", suffix=".txt"
            ) as tf:
                tf.write(content)
                p = Path(tf.name)
            os.chmod(p, 0o644)
            tmp_acl_paths[fname] = p

        conf_text = squid_conf.read_text(encoding="utf-8", errors="replace")
        candidate_conf = conf_text
        for fname, tmp_path in tmp_acl_paths.items():
            for ref in (str(wl_dir / fname), f"/etc/whitelist/{fname}"):
                if ref in candidate_conf:
                    candidate_conf = candidate_conf.replace(ref, str(tmp_path))

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False, prefix="squid_cand_", suffix=".conf"
        ) as tf_conf:
            tf_conf.write(candidate_conf)
            tmp_conf_path = Path(tf_conf.name)

        proc = subprocess.run(
            _build_squid_parse_cmd(squid_cmd, tmp_conf_path),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "Error desconocido").strip()
            raise WhitelistValidationError(
                f"La configuración candidata falló la validación de Squid (`squid -k parse`):\n{detail}"
            )

        wl_dir.mkdir(parents=True, exist_ok=True)
        cfg_file.parent.mkdir(parents=True, exist_ok=True)

        # 1. Crear backups antes de escribir cualquier archivo vivo
        for target in live_targets:
            if target.exists():
                bak = target.with_name(target.name + ".bak")
                shutil.copy2(target, bak)
                _ensure_proxy_perms(bak)
                backups.append((target, bak))
            else:
                backups.append((target, None))

        # 2. Escribir temporales en el directorio destino y reemplazar atómicamente
        def _restore_backups() -> None:
            for target, bak in backups:
                if bak is not None and bak.exists():
                    try:
                        shutil.copy2(bak, target)
                        _ensure_proxy_perms(target)
                    except OSError:
                        pass
                elif bak is None and target.exists():
                    try:
                        target.unlink()
                    except OSError:
                        pass

        try:
            for target, content in live_targets.items():
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=str(target.parent),
                    delete=False,
                    prefix=f".{target.name}.",
                    suffix=".tmp",
                ) as tf_live:
                    tf_live.write(content)
                    tmp_live = Path(tf_live.name)
                    tmp_stage_paths.append(tmp_live)
                _ensure_proxy_perms(tmp_live)
                os.replace(tmp_live, target)
                tmp_stage_paths.remove(tmp_live)
        except OSError as exc:
            _restore_backups()
            raise WhitelistApplyError(f"Error al escribir archivos de lista blanca (estado revertido): {exc}") from exc

        # 3. Recargar Squid (con rollback completo si falla)
        reload_proc = subprocess.run(
            list(reload_cmd),
            capture_output=True,
            text=True,
            check=False,
        )
        if reload_proc.returncode != 0:
            detail = (reload_proc.stderr or reload_proc.stdout or "Fallo al recargar Squid").strip()
            _restore_backups()
            subprocess.run(list(reload_cmd), capture_output=True, text=True, check=False)
            raise WhitelistApplyError(
                f"Se revirtió al estado anterior porque Squid no pudo recargarse:\n{detail}"
            )

        active_services = sum(1 for p in config.packs if p.id and (p.id in CATALOG_BY_ID) and CATALOG_BY_ID[p.id].is_service and p.enabled)
        _append_audit_log(
            audit_file,
            f"{action_summary}: {len(config.active_patterns())} reglas permitidas, "
            f"{len(config.active_block_patterns())} bloqueadas ({active_services} servicios activos).",
        )
        return {
            "active_patterns": len(config.active_patterns()),
            "blocked_patterns": len(config.active_block_patterns()),
            "active_services": active_services,
        }
    finally:
        for leftover in [*tmp_acl_paths.values(), tmp_conf_path, *tmp_stage_paths]:
            if leftover is not None and leftover.exists():
                try:
                    leftover.unlink()
                except OSError:
                    pass


def apply_whitelist_atomically(
    entries: Iterable[str],
    domains_path: str | Path = DEFAULT_DOMAINS_PATH,
    squid_conf_path: str | Path = DEFAULT_SQUID_CONF_PATH,
    squid_bin: str | Sequence[str] = DEFAULT_SQUID_BIN,
    reload_cmd: Sequence[str] = ("systemctl", "reload", "squid"),
    audit_log_path: str | Path = DEFAULT_AUDIT_LOG_PATH,
    action_summary: str = "Actualización de lista blanca",
) -> dict[str, object]:
    """Valida `domains.txt` con `squid -k parse`, aplica atómicamente y recarga con rollback."""
    domains_file = Path(domains_path)
    squid_conf = Path(squid_conf_path)
    audit_file = Path(audit_log_path)

    cleaned, pruned = deduplicate_and_prune(entries)
    formatted = format_whitelist(cleaned)

    if not squid_conf.exists():
        raise WhitelistValidationError(f"No existe el archivo de configuración de Squid: {squid_conf}")

    tmp_domains_path: Path | None = None
    tmp_conf_path: Path | None = None
    tmp_live_path: Path | None = None
    bak_path = domains_file.with_name(domains_file.name + ".bak")

    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False, prefix="wl_cand_", suffix=".txt"
        ) as tf_dom:
            tf_dom.write(formatted)
            tmp_domains_path = Path(tf_dom.name)
        os.chmod(tmp_domains_path, 0o644)

        conf_text = squid_conf.read_text(encoding="utf-8", errors="replace")
        target_ref = str(domains_file)
        if target_ref in conf_text:
            candidate_conf = conf_text.replace(target_ref, str(tmp_domains_path))
        elif "/etc/whitelist/domains.txt" in conf_text:
            candidate_conf = conf_text.replace("/etc/whitelist/domains.txt", str(tmp_domains_path))
        else:
            candidate_conf = conf_text

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False, prefix="squid_cand_", suffix=".conf"
        ) as tf_conf:
            tf_conf.write(candidate_conf)
            tmp_conf_path = Path(tf_conf.name)

        proc = subprocess.run(
            _build_squid_parse_cmd(squid_bin, tmp_conf_path),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "Error desconocido").strip()
            raise WhitelistValidationError(
                f"La lista candidata falló la validación de Squid (`squid -k parse`):\n{detail}"
            )

        domains_file.parent.mkdir(parents=True, exist_ok=True)
        if domains_file.exists():
            shutil.copy2(domains_file, bak_path)
            _ensure_proxy_perms(bak_path)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(domains_file.parent),
            delete=False,
            prefix=".domains.",
            suffix=".tmp",
        ) as tf_live:
            tf_live.write(formatted)
            tmp_live_path = Path(tf_live.name)

        _ensure_proxy_perms(tmp_live_path)
        os.replace(tmp_live_path, domains_file)
        tmp_live_path = None

        reload_proc = subprocess.run(
            list(reload_cmd),
            capture_output=True,
            text=True,
            check=False,
        )
        if reload_proc.returncode != 0:
            detail = (reload_proc.stderr or reload_proc.stdout or "Fallo al recargar Squid").strip()
            if bak_path.exists():
                shutil.copy2(bak_path, domains_file)
                _ensure_proxy_perms(domains_file)
                subprocess.run(list(reload_cmd), capture_output=True, text=True, check=False)
            raise WhitelistApplyError(
                f"Se revirtió al estado anterior porque Squid no pudo recargarse:\n{detail}"
            )

        _append_audit_log(
            audit_file,
            f"{action_summary}: {len(cleaned)} dominios activos (simplificados={len(pruned)}).",
        )
        return {"entries": cleaned, "pruned": pruned}
    finally:
        for leftover in (tmp_domains_path, tmp_conf_path, tmp_live_path):
            if leftover is not None and leftover.exists():
                try:
                    leftover.unlink()
                except OSError:
                    pass


def _extract_host_from_squid_target(method: str, target: str) -> tuple[str, bool] | None:
    target = target.strip()
    if not target or target == "-":
        return None
    if method.upper() == "CONNECT":
        host_raw = target
        if host_raw.startswith("[") and "]" in host_raw:
            host = host_raw[1 : host_raw.index("]")]
        elif ":" in host_raw:
            host = host_raw.rsplit(":", 1)[0]
        else:
            host = host_raw
    else:
        parsed = urlparse(target if "://" in target else f"http://{target}")
        host = parsed.hostname or ""

    host = host.strip().strip(".").lower()
    if not host:
        return None
    return host, is_ip_literal(host)


def parse_squid_denied_log(
    log_path: str | Path = DEFAULT_ACCESS_LOG_PATH,
    max_lines: int = 5000,
    include_ips: bool = False,
    since_seconds: int | None = None,
    now: float | None = None,
) -> list[DeniedEntry]:
    """Parsea entradas TCP_DENIED recientes del access.log de Squid agrupadas por dominio."""
    path = Path(log_path)
    if not path.exists():
        return []

    cutoff_ts: float | None = None
    if since_seconds is not None and since_seconds > 0:
        ref_now = now if now is not None else datetime.now().timestamp()
        cutoff_ts = ref_now - since_seconds

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        tail_lines = deque(fh, maxlen=max_lines)

    aggregated: dict[tuple[str, bool], dict[str, object]] = {}

    for line in tail_lines:
        parts = line.split()
        if len(parts) < 7:
            continue
        ts_raw, _elapsed, _client, status_tag, _size, method, target = parts[:7]
        if "TCP_DENIED" not in status_tag:
            continue

        extracted = _extract_host_from_squid_target(method, target)
        if extracted is None:
            continue
        host, is_ip = extracted
        if is_ip and not include_ips:
            continue

        try:
            ts_val = float(ts_raw)
        except ValueError:
            ts_val = 0.0

        if cutoff_ts is not None and ts_val < cutoff_ts:
            continue

        key = (host, is_ip)
        bucket = aggregated.get(key)
        if bucket is None:
            aggregated[key] = {
                "count": 1,
                "last_ts": ts_val,
                "last_method": method.upper(),
            }
        else:
            bucket["count"] = int(bucket["count"]) + 1
            if ts_val >= float(bucket["last_ts"]):
                bucket["last_ts"] = ts_val
                bucket["last_method"] = method.upper()

    results: list[DeniedEntry] = []
    for (host, is_ip), data in aggregated.items():
        ts_val = float(data["last_ts"])
        last_seen = (
            datetime.fromtimestamp(ts_val).strftime("%Y-%m-%d %H:%M:%S")
            if ts_val > 0
            else "Desconocido"
        )
        results.append(
            DeniedEntry(
                domain=host,
                count=int(data["count"]),
                last_timestamp=ts_val,
                last_seen=last_seen,
                last_method=str(data["last_method"]),
                is_ip=is_ip,
            )
        )

    results.sort(key=lambda item: (item.last_timestamp, item.count), reverse=True)
    return results


def get_squid_service_status() -> str:
    if os.name == "nt":
        return "demo"
    if not shutil.which("systemctl"):
        return "unknown"
    proc = subprocess.run(
        ["systemctl", "is-active", "squid"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = (proc.stdout or "").strip().lower()
    if proc.returncode == 0 and out == "active":
        return "active"
    return out or "inactive"


def open_url_as_desktop_user(url: str) -> None:
    """Abre una URL https:// en el navegador sin elevar privilegios a root."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Solo se permiten URLs https:// del catálogo de servicios.")

    if os.name == "nt":
        webbrowser.open(url)
        return

    if is_root():
        target_user: str | None = None
        target_uid: int | None = None
        pkexec_uid = os.environ.get("PKEXEC_UID", "").strip()
        sudo_user = os.environ.get("SUDO_USER", "").strip()

        if pkexec_uid.isdigit() and pwd is not None:
            try:
                pw = pwd.getpwuid(int(pkexec_uid))
                target_user = pw.pw_name
                target_uid = pw.pw_uid
            except KeyError:
                pass
        elif sudo_user and sudo_user != "root" and pwd is not None:
            try:
                pw = pwd.getpwnam(sudo_user)
                target_user = pw.pw_name
                target_uid = pw.pw_uid
            except KeyError:
                pass

        if target_user and target_uid is not None and target_uid != 0:
            opener = shutil.which("xdg-open") or shutil.which("firefox-esr") or shutil.which("firefox")
            if not opener:
                raise RuntimeError("No se encontró xdg-open ni Firefox en el sistema.")
            env_parts = ["XDG_CURRENT_DESKTOP=XFCE"]
            for var in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY"):
                val = os.environ.get(var)
                if val:
                    env_parts.append(f"{var}={shlex.quote(val)}")
            runtime_dir = f"/run/user/{target_uid}"
            if Path(runtime_dir).exists():
                env_parts.append(f"XDG_RUNTIME_DIR={shlex.quote(runtime_dir)}")
                bus = Path(runtime_dir) / "bus"
                if bus.exists():
                    env_parts.append(f"DBUS_SESSION_BUS_ADDRESS=unix:path={bus}")
            cmd_str = " ".join([*env_parts, "nohup", shlex.quote(opener), shlex.quote(url), ">/dev/null 2>&1 &"])
            subprocess.Popen(["su", "-s", "/bin/sh", target_user, "-c", cmd_str])
            return
        raise RuntimeError("Por seguridad no se abre el navegador como root sin usuario de sesión.")

    opener = shutil.which("xdg-open") or shutil.which("firefox-esr") or shutil.which("firefox")
    if opener:
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        webbrowser.open(url)


def sync_files(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    whitelist_dir: str | Path = DEFAULT_WHITELIST_DIR,
    legacy_domains_path: str | Path | None = DEFAULT_DOMAINS_PATH,
) -> WhitelistConfig:
    """Crea/sincroniza config.json y compila los 4 archivos ACL de Squid en whitelist_dir."""
    cfg_file = Path(config_path)
    wl_dir = Path(whitelist_dir)
    wl_dir.mkdir(parents=True, exist_ok=True)
    cfg_file.parent.mkdir(parents=True, exist_ok=True)

    cfg = load_config(cfg_file, legacy_domains_path=legacy_domains_path)
    compiled = compile_squid_files(cfg)

    cfg_file.write_text(cfg.to_json(), encoding="utf-8")
    _ensure_proxy_perms(cfg_file)
    for fname, content in compiled.items():
        dest = wl_dir / fname
        dest.write_text(content, encoding="utf-8")
        _ensure_proxy_perms(dest)

    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Utilidades CLI de lista blanca LockSuite Linux.")
    parser.add_argument("--sync-files", action="store_true", help="Sincroniza config.json y compila ACLs Squid")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--whitelist-dir", type=Path, default=DEFAULT_WHITELIST_DIR)
    parser.add_argument("--legacy-domains", type=Path, default=DEFAULT_DOMAINS_PATH)
    args = parser.parse_args(argv)

    if args.sync_files:
        cfg = sync_files(
            config_path=args.config,
            whitelist_dir=args.whitelist_dir,
            legacy_domains_path=args.legacy_domains,
        )
        print(
            f"OK: {len(cfg.active_patterns())} reglas permitidas, "
            f"{len(cfg.active_block_patterns())} reglas bloqueadas en {args.whitelist_dir}"
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
