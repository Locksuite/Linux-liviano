#!/usr/bin/env python3
"""Lógica central de gestión de lista blanca Squid (stdlib únicamente)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Iterable, Sequence
from urllib.parse import urlparse

try:
    import grp
except ImportError:  # pragma: no cover
    grp = None  # type: ignore[assignment]

PLACEHOLDER_SENTINEL = ".whitelist-placeholder.invalid"

DEFAULT_DOMAINS_PATH = Path("/etc/whitelist/domains.txt")
DEFAULT_SQUID_CONF_PATH = Path("/etc/squid/squid.conf")
DEFAULT_SQUID_BIN = "/usr/sbin/squid"
DEFAULT_ACCESS_LOG_PATH = Path("/var/log/squid/access.log")
DEFAULT_AUDIT_LOG_PATH = Path("/var/log/whitelist-manager.log")

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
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


PRESETS: dict[str, dict[str, object]] = {
    "wikipedia": {
        "label": "Wikipedia y Wikimedia",
        "description": "Enciclopedia y recursos multimedia de Wikimedia.",
        "domains": [".wikipedia.org", ".wikimedia.org", ".wiktionary.org", ".wikidata.org"],
    },
    "rae": {
        "label": "Diccionario RAE",
        "description": "Diccionario oficial de la Real Academia Española.",
        "domains": [".rae.es"],
    },
    "docs_dev": {
        "label": "Debian y Documentación Python",
        "description": "Repositorios/documentación oficial de Debian y Python.",
        "domains": [".debian.org", ".python.org", ".pypi.org", ".pythonhosted.org"],
    },
    "github": {
        "label": "GitHub",
        "description": "Repositorios, archivos raw y assets de GitHub.",
        "domains": [".github.com", ".githubusercontent.com", ".githubassets.com"],
    },
    "google_docs": {
        "label": "Google Docs, Drive y Search",
        "description": "Documentos en línea, Drive y recursos estáticos de Google.",
        "domains": [".google.com", ".googleapis.com", ".gstatic.com", ".googleusercontent.com"],
    },
    "chatgpt": {
        "label": "ChatGPT (OpenAI)",
        "description": "Interfaz web y assets CDN necesarios para ChatGPT.",
        "domains": [".chatgpt.com", ".openai.com", ".oaistatic.com", ".oaiusercontent.com"],
    },
    "claude": {
        "label": "Claude (Anthropic)",
        "description": "Asistente Claude y servicios de Anthropic.",
        "domains": [".claude.ai", ".anthropic.com"],
    },
    "gemini": {
        "label": "Gemini (Google AI)",
        "description": "Asistente Gemini y APIs estáticas requeridas.",
        "domains": [".google.com", ".googleapis.com", ".gstatic.com"],
    },
    "youtube": {
        "label": "YouTube",
        "description": "Videos y miniaturas (requiere googlevideo y ytimg).",
        "domains": [".youtube.com", ".youtu.be", ".ytimg.com", ".googlevideo.com", ".ggpht.com"],
    },
}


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

    # Maneja [ipv6]:puerto o host:puerto cuando no vino con esquema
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


def is_ip_literal(host: str) -> bool:
    clean = host.strip().strip("[]")
    try:
        ipaddress.ip_address(clean)
        return True
    except ValueError:
        return False


def normalize_domain(raw: str, include_subdomains: bool = True) -> str:
    """Normaliza una entrada de usuario (dominio o URL) al formato Squid dstdomain."""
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

    use_wildcard = include_subdomains or (had_leading_dot and include_subdomains)
    return f".{ascii_host}" if use_wildcard else ascii_host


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
        "# Lista blanca administrada por Gestor de Lista Blanca.",
        "# .dominio.com permite dominio.com y todos sus subdominios.",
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


def test_domain_against_list(domain_or_url: str, entries: Iterable[str]) -> tuple[bool, str | None]:
    """Evalúa si un dominio o URL coincide con alguna regla dstdomain de la lista."""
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


def _ensure_proxy_perms(path: Path) -> None:
    os.chmod(path, 0o640)
    if os.geteuid() == 0 and grp is not None:
        try:
            proxy_gid = grp.getgrnam("proxy").gr_gid
            os.chown(path, 0, proxy_gid)
        except KeyError:
            os.chown(path, 0, 0)


def _append_audit_log(audit_log_path: Path, message: str) -> None:
    try:
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        uid = os.environ.get("PKEXEC_UID", str(os.getuid()))
        with audit_log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] [uid={uid}] {message}\n")
    except OSError:
        pass


def apply_whitelist_atomically(
    entries: Iterable[str],
    domains_path: str | Path = DEFAULT_DOMAINS_PATH,
    squid_conf_path: str | Path = DEFAULT_SQUID_CONF_PATH,
    squid_bin: str = DEFAULT_SQUID_BIN,
    reload_cmd: Sequence[str] = ("systemctl", "reload", "squid"),
    audit_log_path: str | Path = DEFAULT_AUDIT_LOG_PATH,
    action_summary: str = "Actualización de lista blanca",
) -> dict[str, object]:
    """Valida con `squid -k parse` sobre temporales, aplica atómicamente y recarga con rollback."""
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
            [squid_bin, "-k", "parse", "-f", str(tmp_conf_path)],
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
