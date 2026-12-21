#!/usr/bin/env python3
"""Núcleo offline extraligero para el Asistente Local de Linux-liviano (v2).

Diseñado para 0 MB en reposo y ~19-22 MB en uso sobre notebooks de 2 GB de RAM:
sin LLMs pesados ni daemon en segundo plano. Todo procesamiento sobre archivos
reside dentro del $HOME del usuario y toda reorganización usa vista previa +
historial para deshacer.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import difflib
import hashlib
import importlib.util
import json
import math
import operator
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from typing import Any
import unicodedata
import zipfile

try:
    from PIL import Image  # type: ignore
except ImportError:  # pragma: no cover - opcional en entornos mínimos
    Image = None

# Permitir import de asistente_kb tanto desde el repo como desde /usr/local/lib/linux-liviano
_CORE_DIR = Path(__file__).resolve().parent
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

import asistente_kb  # noqa: E402


# Re-exportaciones para compatibilidad 100% hacia atrás
WINDOWS_SHORTCUTS_TEXT = asistente_kb.WINDOWS_SHORTCUTS_TEXT
CURATED_RECIPES: list[dict[str, Any]] = asistente_kb.CURATED_RECIPES
APP_LAUNCH_ALIASES = asistente_kb.APP_LAUNCH_ALIASES


STOPWORDS_ES = frozenset(
    {
        "a",
        "al",
        "algo",
        "algun",
        "alguna",
        "algunas",
        "alguno",
        "algunos",
        "ante",
        "archivo",
        "archivos",
        "asi",
        "ayuda",
        "busca",
        "buscame",
        "buscar",
        "carpeta",
        "carpetas",
        "como",
        "con",
        "cual",
        "cuales",
        "cuando",
        "cuanto",
        "cuantos",
        "de",
        "del",
        "dame",
        "decime",
        "decir",
        "dice",
        "dime",
        "donde",
        "el",
        "ella",
        "en",
        "encontra",
        "encontrar",
        "entre",
        "es",
        "esa",
        "esas",
        "ese",
        "esos",
        "esta",
        "estan",
        "estas",
        "este",
        "esto",
        "estos",
        "favor",
        "hace",
        "hacer",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "mostra",
        "mostrame",
        "mostrar",
        "mucho",
        "muy",
        "o",
        "para",
        "pc",
        "pero",
        "por",
        "puedo",
        "que",
        "quiero",
        "se",
        "sin",
        "sobre",
        "su",
        "sus",
        "te",
        "tengo",
        "tiene",
        "todos",
        "tu",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "ver",
        "y",
        "ya",
        "che",
        "hola",
        "buenas",
        "hola,",
    }
)

FILE_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Documentos": (
        ".pdf",
        ".doc",
        ".docx",
        ".odt",
        ".rtf",
        ".txt",
        ".md",
        ".xls",
        ".xlsx",
        ".ods",
        ".csv",
        ".ppt",
        ".pptx",
        ".odp",
        ".epub",
        ".djvu",
    ),
    "Imagenes": (
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".webp",
        ".bmp",
        ".svg",
        ".heic",
        ".tiff",
    ),
    "Videos": (".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv"),
    "Audio": (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"),
    "Comprimidos e Instaladores": (
        ".zip",
        ".rar",
        ".7z",
        ".tar",
        ".gz",
        ".xz",
        ".bz2",
        ".deb",
        ".iso",
        ".appimage",
    ),
    "Codigo y Datos": (
        ".py",
        ".sh",
        ".js",
        ".ts",
        ".html",
        ".css",
        ".json",
        ".xml",
        ".yaml",
        ".yml",
        ".sql",
    ),
}

TYPE_FILTER_ALIASES: dict[str, tuple[str, ...]] = {
    "pdf": (".pdf",),
    "pdfs": (".pdf",),
    "word": (".doc", ".docx", ".odt", ".rtf"),
    "documento": (".pdf", ".doc", ".docx", ".odt", ".txt", ".md"),
    "documentos": (".pdf", ".doc", ".docx", ".odt", ".txt", ".md"),
    "excel": (".xls", ".xlsx", ".ods", ".csv"),
    "planilla": (".xls", ".xlsx", ".ods", ".csv"),
    "planillas": (".xls", ".xlsx", ".ods", ".csv"),
    "presentacion": (".ppt", ".pptx", ".odp"),
    "foto": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif"),
    "fotos": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif"),
    "imagen": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".svg"),
    "imagenes": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".svg"),
    "video": (".mp4", ".mkv", ".avi", ".mov", ".webm"),
    "videos": (".mp4", ".mkv", ".avi", ".mov", ".webm"),
    "audio": (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus"),
    "musica": (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus"),
    "comprimido": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "comprimidos": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "zip": (".zip", ".rar", ".7z"),
    "texto": (".txt", ".md", ".csv", ".log"),
    "ebook": (".epub", ".djvu", ".pdf"),
    "deb": (".deb",),
    "iso": (".iso",),
}

TEXT_SEARCH_EXTS = frozenset(
    {".txt", ".md", ".csv", ".log", ".json", ".py", ".sh", ".xml", ".html", ".htm", ".ini", ".conf", ".rtf"}
)
OFFICE_ZIP_EXTS = frozenset({".docx", ".odt", ".epub", ".xlsx", ".pptx"})
SUMMARIZABLE_EXTS = frozenset({".pdf", ".txt", ".md", ".csv", ".log", ".docx", ".odt", ".epub", ".xlsx", ".pptx"})

SKIP_SCAN_DIRS = frozenset(
    {
        ".cache",
        ".local",
        ".config",
        ".mozilla",
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".thumbnails",
    }
)

_MEMORABLE_WORDS_ES: tuple[str, ...] = (
    "arbol", "arena", "azul", "barco", "bosque", "brisa", "campo", "carta",
    "casa", "cielo", "ciudad", "clima", "colina", "costa", "cumbre", "danza",
    "delta", "faro", "fiesta", "flor", "fuego", "fuente", "grano", "hoja",
    "isla", "jardin", "lago", "libro", "llama", "loma", "luna", "madera",
    "mapa", "marea", "monte", "nube", "ola", "olivo", "onda", "palma",
    "papel", "paso", "patio", "piedra", "pino", "playa", "plaza", "puente",
    "puerto", "raiz", "rama", "red", "rio", "roca", "rosa", "ruta",
    "sal", "sendero", "sierra", "sol", "tarde", "tierra", "torre", "trigo",
    "valle", "vela", "viento", "vida", "norte", "sur", "este", "oeste",
    "campo", "canto", "dulce", "fuerte", "claro", "verde", "dorado", "suave",
)

_HOLIDAY_ALIASES: dict[str, tuple[str, ...]] = {
    "rosh hashana": ("rosh hashana",),
    "yom kipur": ("yom kipur",),
    "sucot": ("sucot",),
    "shemini atzeret": ("shemini atzeret", "simjat tora"),
    "simjat tora": ("simjat tora", "shemini atzeret"),
    "januca": ("januca",),
    "tu bishvat": ("tu bishvat", "bishvat"),
    "purim": ("purim",),
    "pesaj": ("pesaj",),
    "lag baomer": ("lag baomer", "baomer"),
    "shavuot": ("shavuot",),
    "tisha beav": ("tisha beav", "beav"),
}

_DOMAIN_RE = re.compile(
    r"(?:https?://)?\b((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,18})\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ActionButton:
    label: str
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OrganizeMove:
    src: str
    dst: str
    reason: str


@dataclass(frozen=True)
class OrganizePlan:
    folder: str
    mode: str
    moves: list[OrganizeMove]
    summary: str


@dataclass
class AssistantResult:
    title: str
    summary: str
    intent: str
    items: list[dict[str, Any]] = field(default_factory=list)
    actions: list[ActionButton] = field(default_factory=list)
    organize_plan: OrganizePlan | None = None


@dataclass(frozen=True)
class ParsedQuery:
    raw: str
    norm: str
    raw_tokens: list[str]
    canon_tokens: list[str]
    quoted: list[str]
    domains: list[str]
    is_question: bool
    is_negated: bool

    @property
    def canon_text(self) -> str:
        return " ".join(self.canon_tokens)


@dataclass
class _ScoredCandidate:
    score: float
    intent: str
    label: str
    sample_query: str
    resolver: Any


def normalize_text(text: str) -> str:
    """Pasa a minúsculas, elimina tildes y normaliza espacios."""
    decomposed = unicodedata.normalize("NFD", text.lower().strip())
    no_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", no_marks)


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    return re.findall(r"[a-z0-9_.\-/]+", norm)


def stem_es(token: str) -> str:
    """Stemmer seguro para español: quita plurales simples sin recortar palabras cortas."""
    if len(token) < 5 or not token.isalpha():
        return token
    if token.endswith("ces") and len(token) >= 6:
        return token[:-3] + "z"
    if token.endswith("es") and len(token) >= 6 and token[-3] in "rlnzd":
        return token[:-2]
    if token.endswith("s") and token[-2] in "aeiou":
        return token[:-1]
    return token


def _canonicalize_token(tok: str) -> str:
    if tok in asistente_kb.ENCLITIC_VERBS:
        return asistente_kb.ENCLITIC_VERBS[tok]
    if tok in asistente_kb.TYPO_AND_SYNONYM_MAP:
        return asistente_kb.TYPO_AND_SYNONYM_MAP[tok]
    # Quitar puntuación terminal residual en tokens tipo "wifi?" o "zoom,"
    stripped = tok.strip(".,;:!?¿¡()[]{}")
    if stripped in asistente_kb.ENCLITIC_VERBS:
        return asistente_kb.ENCLITIC_VERBS[stripped]
    if stripped in asistente_kb.TYPO_AND_SYNONYM_MAP:
        return asistente_kb.TYPO_AND_SYNONYM_MAP[stripped]
    return stripped or tok


def _extract_domains(raw_text: str) -> list[str]:
    domains: list[str] = []
    seen: set[str] = set()
    for match in _DOMAIN_RE.finditer(raw_text):
        cand = match.group(1).lower().strip(".")
        if "." not in cand:
            continue
        tld = cand.rsplit(".", 1)[-1]
        if tld in asistente_kb.FILE_EXTENSIONS_NOT_DOMAINS:
            continue
        if cand in seen or len(cand) < 4:
            continue
        seen.add(cand)
        domains.append(cand)
    return domains


def preprocess_query(raw: str) -> ParsedQuery:
    """Normaliza la consulta preservando texto original y generando tokens canónicos."""
    raw_clean = raw.strip()
    norm = normalize_text(raw_clean)
    quoted = [m.group(1).strip() for m in re.finditer(r'["\'«]([^"\'»]{2,120})["\'»]', raw_clean)]
    raw_tokens = tokenize(raw_clean)
    canon_tokens = [_canonicalize_token(t) for t in raw_tokens]
    is_question = (
        raw_clean.endswith("?")
        or raw_clean.startswith("¿")
        or norm.startswith(
            ("como ", "que ", "cual ", "cuales ", "cuando ", "cuanto ", "cuantos ", "donde ", "por que ", "para que ", "puedo ", "esta permitido ", "hay ")
        )
    )
    is_negated = bool(re.search(r"\b(?:no|sin|nunca|tampoco|deja de)\b", norm))
    domains = _extract_domains(raw_clean)
    return ParsedQuery(
        raw=raw_clean,
        norm=norm,
        raw_tokens=raw_tokens,
        canon_tokens=canon_tokens,
        quoted=quoted,
        domains=domains,
        is_question=is_question,
        is_negated=is_negated,
    )


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    for unit in ("KB", "MB", "GB", "TB"):
        num_bytes_f = num_bytes / 1024.0
        if num_bytes_f < 1024.0 or unit == "TB":
            return f"{num_bytes_f:.1f} {unit}"
        num_bytes = int(num_bytes_f)
    return f"{num_bytes} B"


def fuzzy_has_any(tokens: list[str], norm_text: str, candidates: tuple[str, ...]) -> bool:
    """Comprueba coincidencia exacta en frase/tokens o coincidencia difusa leve."""
    for cand in candidates:
        if " " in cand:
            if cand in norm_text:
                return True
        elif cand in tokens:
            return True
    single_cands = [c for c in candidates if " " not in c]
    if not single_cands:
        return False
    for tok in tokens:
        if len(tok) < 4:
            continue
        if difflib.get_close_matches(tok, single_cands, n=1, cutoff=0.84):
            return True
    return False


def resolve_user_home(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()).resolve()


def resolve_folder_alias(text: str, home_dir: Path | None = None) -> Path:
    """Resuelve nombres de carpetas del usuario sin salir nunca de $HOME."""
    home = resolve_user_home(home_dir)
    norm = normalize_text(text)

    match_tilde = re.search(r"(~/[^\s,;]+)", text)
    if match_tilde:
        candidate = (home / match_tilde.group(1)[2:]).resolve()
        if candidate.is_relative_to(home) and candidate.is_dir():
            return candidate

    alias_map: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("descargas", "descarga", "downloads", "bajada", "bajadas", "descargaz"), ("Descargas", "Downloads")),
        (("escritorio", "desktop"), ("Escritorio", "Desktop")),
        (("documentos", "documento", "documents", "docs"), ("Documentos", "Documents")),
        (("imagenes", "imagen", "fotos", "foto", "pictures"), ("Imágenes", "Imagenes", "Pictures")),
        (("videos", "video"), ("Videos", "Vídeos")),
        (("musica", "audio", "canciones", "music"), ("Música", "Musica", "Music")),
        (("mis-apps", "mis apps", "apps"), ("mis-apps",)),
        (("paquetes-offline", "paquetes offline"), ("paquetes-offline",)),
    ]
    for keywords, folder_names in alias_map:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", norm):
                for fname in folder_names:
                    cand = (home / fname).resolve()
                    if cand.is_dir():
                        return cand
                return home

    return home


def resolve_organize_default_folder(text: str, home_dir: Path | None = None) -> Path:
    """Para ordenar, si no se especificó carpeta, prioriza Descargas antes que $HOME."""
    home = resolve_user_home(home_dir)
    explicit = resolve_folder_alias(text, home)
    if explicit != home:
        return explicit
    norm = normalize_text(text)
    if any(w in norm for w in ("inicio", "home", "principal", "toda la carpeta")):
        return home
    for fallback in ("Descargas", "Downloads", "Escritorio", "Desktop"):
        cand = home / fallback
        if cand.is_dir():
            return cand
    return home


# ---------------------------------------------------------------------------
# 1. Calculadora segura, finanzas, conversiones y aritmética de fechas
# ---------------------------------------------------------------------------

_SAFE_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_SAFE_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return float(_SAFE_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand)))
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            base = _eval_ast_node(node.left)
            exp = _eval_ast_node(node.right)
            if abs(exp) > 100 or abs(base) > 1_000_000:
                raise ValueError("Exponente demasiado grande.")
            return float(base**exp)
        if type(node.op) in _SAFE_BIN_OPS:
            left = _eval_ast_node(node.left)
            right = _eval_ast_node(node.right)
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise ValueError("División por cero.")
            return float(_SAFE_BIN_OPS[type(node.op)](left, right))
    raise ValueError("Expresión no permitida.")


def _fmt_number(val: float) -> str:
    if abs(val - round(val)) < 1e-9:
        return f"{int(round(val)):,}".replace(",", ".")
    formatted = f"{val:,.4f}".rstrip("0").rstrip(".")
    int_part, _, dec_part = formatted.partition(".")
    int_es = int_part.replace(",", ".")
    return f"{int_es},{dec_part}" if dec_part else int_es


def _parse_local_number(raw_num: str) -> float:
    """Interpreta números con separador de miles argentino (48.000) o decimal (1.5 / 1,5)."""
    s = raw_num.strip()
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return float(s)


def _parse_date_token(raw_date: str) -> date | None:
    s = raw_date.strip()
    m_dmy = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m_dmy:
        try:
            return date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        except ValueError:
            return None
    m_ymd = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m_ymd:
        try:
            return date(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)))
        except ValueError:
            return None
    return None


def _try_date_math(norm: str, today: date | None = None) -> AssistantResult | None:
    ref = today or date.today()

    m_between = re.search(
        r"(?:dias|cuantos dias)\s+(?:hay\s+)?entre\s+(?:el\s+)?(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{1,2}-\d{1,2})\s+y\s+(?:el\s+)?(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{1,2}-\d{1,2})",
        norm,
    )
    if m_between:
        d1 = _parse_date_token(m_between.group(1))
        d2 = _parse_date_token(m_between.group(2))
        if d1 and d2:
            diff = abs((d2 - d1).days)
            weeks, rem_days = divmod(diff, 7)
            return AssistantResult(
                title="Diferencia entre fechas",
                summary=f"Entre {d1.strftime('%d/%m/%Y')} y {d2.strftime('%d/%m/%Y')} hay {diff} día(s) ({weeks} sem y {rem_days} días).",
                intent="calc",
                actions=[ActionButton("Copiar días", "copy_text", {"text": str(diff)})],
            )

    m_until = re.search(
        r"(?:cuantos dias faltan|dias faltan|faltan)\s+(?:para\s+)?(?:el\s+)?(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{1,2}-\d{1,2})",
        norm,
    )
    if m_until:
        target = _parse_date_token(m_until.group(1))
        if target:
            diff = (target - ref).days
            if diff > 0:
                msg = f"Faltan {diff} día(s) para el {target.strftime('%d/%m/%Y')}."
            elif diff == 0:
                msg = f"¡Es hoy! ({target.strftime('%d/%m/%Y')})."
            else:
                msg = f"El {target.strftime('%d/%m/%Y')} fue hace {abs(diff)} día(s)."
            return AssistantResult(
                title="Cuenta de días",
                summary=msg,
                intent="calc",
                actions=[ActionButton("Copiar días", "copy_text", {"text": str(abs(diff))})],
            )

    m_offset_fwd = re.search(r"(?:que fecha es|fecha)\s+(?:en|dentro de)\s+(\d{1,4})\s+dias?\b", norm)
    if m_offset_fwd:
        n = int(m_offset_fwd.group(1))
        out = ref + timedelta(days=n)
        out_txt = out.strftime("%d/%m/%Y")
        return AssistantResult(
            title="Cálculo de fecha",
            summary=f"En {n} día(s) será {out_txt}.",
            intent="calc",
            actions=[ActionButton("Copiar fecha", "copy_text", {"text": out_txt})],
        )

    m_offset_back = re.search(r"(?:que fecha (?:fue|era)\s+)?hace\s+(\d{1,4})\s+dias?\b", norm)
    if m_offset_back and not any(w in norm for w in ("archivo", "archivos", "pdf", "foto", "descarga")):
        n = int(m_offset_back.group(1))
        out = ref - timedelta(days=n)
        out_txt = out.strftime("%d/%m/%Y")
        return AssistantResult(
            title="Cálculo de fecha",
            summary=f"Hace {n} día(s) fue {out_txt}.",
            intent="calc",
            actions=[ActionButton("Copiar fecha", "copy_text", {"text": out_txt})],
        )

    return None


def try_calc_or_convert(query: str) -> AssistantResult | None:
    """Evalúa aritmética segura, lenguaje natural, finanzas, porcentajes, unidades y fechas."""
    norm = normalize_text(query)

    # Aritmética de fechas
    date_res = _try_date_math(norm)
    if date_res is not None:
        return date_res

    # Finanzas: cuotas ("120000 en 6 cuotas")
    m_cuotas = re.search(r"(\d[\d.,]*)\s+en\s+(\d{1,3})\s+cuotas?", norm)
    if m_cuotas:
        total = _parse_local_number(m_cuotas.group(1))
        n_cuotas = int(m_cuotas.group(2))
        if n_cuotas >= 1:
            per = total / n_cuotas
            per_txt = _fmt_number(per)
            return AssistantResult(
                title="Cálculo de cuotas",
                summary=f"{_fmt_number(total)} en {n_cuotas} cuotas = {per_txt} por cuota (sin interés).",
                intent="calc",
                items=[
                    {"title": f"Valor de cada cuota: {per_txt}", "subtitle": f"Total: {_fmt_number(total)} ÷ {n_cuotas}"},
                ],
                actions=[ActionButton("Copiar cuota", "copy_text", {"text": per_txt})],
            )

    # Finanzas: IVA ("iva de 10000", "sumar iva a 10000", "sacar iva de 12100")
    m_iva_rm = re.search(r"(?:sacar|quitar|sin|descontar)\s+iva\s+(?:de|a)?\s*(\d[\d.,]*)(?:\s+(\d{1,2})\s*%)?", norm)
    if m_iva_rm:
        gross = _parse_local_number(m_iva_rm.group(1))
        rate = float(m_iva_rm.group(2)) if m_iva_rm.group(2) else 21.0
        net = gross / (1.0 + rate / 100.0)
        iva_val = gross - net
        net_txt = _fmt_number(net)
        return AssistantResult(
            title=f"Desglose sin IVA ({rate:g}%)",
            summary=f"Total {_fmt_number(gross)} → Neto: {net_txt}  |  IVA: {_fmt_number(iva_val)}",
            intent="calc",
            items=[
                {"title": f"Importe neto (sin IVA): {net_txt}", "subtitle": f"IVA ({rate:g}%): {_fmt_number(iva_val)}"},
            ],
            actions=[ActionButton("Copiar neto", "copy_text", {"text": net_txt})],
        )

    m_iva_add = re.search(r"(?:sumar\s+)?iva\s+(?:de|a)\s+(\d[\d.,]*)(?:\s+(\d{1,2})\s*%)?", norm)
    if m_iva_add:
        net = _parse_local_number(m_iva_add.group(1))
        rate = float(m_iva_add.group(2)) if m_iva_add.group(2) else 21.0
        iva_val = net * (rate / 100.0)
        gross = net + iva_val
        gross_txt = _fmt_number(gross)
        return AssistantResult(
            title=f"Cálculo con IVA ({rate:g}%)",
            summary=f"Neto {_fmt_number(net)} + IVA ({_fmt_number(iva_val)}) = {gross_txt}",
            intent="calc",
            items=[
                {"title": f"Total con IVA: {gross_txt}", "subtitle": f"Solo IVA ({rate:g}%): {_fmt_number(iva_val)}"},
            ],
            actions=[ActionButton("Copiar total", "copy_text", {"text": gross_txt})],
        )

    # Descuento / Recargo ("descuento 20% de 35000", "recargo 10% a 5000")
    m_disc = re.search(r"(descuento|rebaja|recargo|aumento)\s+(?:del?\s+)?(\d+(?:[.,]\d+)?)\s*%\s*(?:de|del|a|en|sobre)\s*(\d[\d.,]*)", norm)
    if m_disc:
        kind_w = m_disc.group(1)
        pct = float(m_disc.group(2).replace(",", "."))
        base = _parse_local_number(m_disc.group(3))
        delta = base * (pct / 100.0)
        is_add = kind_w in ("recargo", "aumento")
        final_v = base + delta if is_add else base - delta
        final_txt = _fmt_number(final_v)
        sign_lbl = "+" if is_add else "-"
        return AssistantResult(
            title="Cálculo comercial",
            summary=f"{_fmt_number(base)} {sign_lbl} {pct:g}% ({_fmt_number(delta)}) = {final_txt}",
            intent="calc",
            actions=[ActionButton("Copiar total", "copy_text", {"text": final_txt})],
        )

    # Regla de 3 simple: "si 3 son 1500 cuanto son 7"
    m_r3 = re.search(r"si\s+(\d[\d.,]*)\s+(?:son|es|valen|cuestan)\s+(\d[\d.,]*)[,\s]+(?:cuanto|cuantos)\s+(?:son|es|valen|cuestan)\s+(\d[\d.,]*)", norm)
    if m_r3:
        a = _parse_local_number(m_r3.group(1))
        b = _parse_local_number(m_r3.group(2))
        c = _parse_local_number(m_r3.group(3))
        if a != 0:
            res = (b * c) / a
            res_txt = _fmt_number(res)
            return AssistantResult(
                title="Regla de tres simple",
                summary=f"Si {_fmt_number(a)} → {_fmt_number(b)}, entonces {_fmt_number(c)} → {res_txt}",
                intent="calc",
                actions=[ActionButton("Copiar resultado", "copy_text", {"text": res_txt})],
            )

    # Raíz cuadrada: "raiz cuadrada de 144" / "raiz de 81"
    m_sqrt = re.search(r"\braiz\s+(?:cuadrada\s+)?(?:de\s+)?(\d[\d.,]*)", norm)
    if m_sqrt:
        val = _parse_local_number(m_sqrt.group(1))
        if val >= 0:
            res = math.sqrt(val)
            res_txt = _fmt_number(res)
            return AssistantResult(
                title="Raíz cuadrada",
                summary=f"√{_fmt_number(val)} = {res_txt}",
                intent="calc",
                actions=[ActionButton("Copiar resultado", "copy_text", {"text": res_txt})],
            )

    # Porcentaje: "15% de 48000" o "48000 + 21%" / "48000 - 15%"
    m_pct_of = re.search(r"(-?\d+(?:[.,]\d+)?)\s*%\s*(?:de|del)\s*(-?\d[\d.,]*)", norm)
    if m_pct_of:
        pct = float(m_pct_of.group(1).replace(",", "."))
        base = _parse_local_number(m_pct_of.group(2))
        res = base * (pct / 100.0)
        res_txt = _fmt_number(res)
        return AssistantResult(
            title="Cálculo de porcentaje",
            summary=f"{pct:g}% de {base:g} = {res_txt}",
            intent="calc",
            items=[
                {"title": f"Resultado: {res_txt}", "subtitle": f"Con suma (+{pct:g}%): {_fmt_number(base + res)} | Con descuento (-{pct:g}%): {_fmt_number(base - res)}"},
            ],
            actions=[ActionButton("Copiar resultado", "copy_text", {"text": res_txt})],
        )

    m_pct_mod = re.search(r"(-?\d[\d.,]*)\s*([+\-])\s*(\d+(?:[.,]\d+)?)\s*%", norm)
    if m_pct_mod:
        base = _parse_local_number(m_pct_mod.group(1))
        sign = m_pct_mod.group(2)
        pct = float(m_pct_mod.group(3).replace(",", "."))
        delta = base * (pct / 100.0)
        res = base + delta if sign == "+" else base - delta
        res_txt = _fmt_number(res)
        return AssistantResult(
            title="Cálculo con porcentaje",
            summary=f"{base:g} {sign} {pct:g}% = {res_txt}",
            intent="calc",
            items=[{"title": f"Resultado: {res_txt}", "subtitle": f"Diferencia ({pct:g}%): {_fmt_number(delta)}"}],
            actions=[ActionButton("Copiar resultado", "copy_text", {"text": res_txt})],
        )

    # Conversiones de unidades comunes (datos, tiempo, longitud, peso, volumen, velocidad, área, temp)
    unit_factors: dict[str, tuple[str, float]] = {
        # Datos
        "b": ("bytes", 1.0),
        "byte": ("bytes", 1.0),
        "bytes": ("bytes", 1.0),
        "kb": ("bytes", 1024.0),
        "mb": ("bytes", 1024.0**2),
        "gb": ("bytes", 1024.0**3),
        "tb": ("bytes", 1024.0**4),
        # Tiempo
        "seg": ("sec", 1.0),
        "segundo": ("sec", 1.0),
        "segundos": ("sec", 1.0),
        "s": ("sec", 1.0),
        "min": ("sec", 60.0),
        "minuto": ("sec", 60.0),
        "minutos": ("sec", 60.0),
        "h": ("sec", 3600.0),
        "hr": ("sec", 3600.0),
        "hora": ("sec", 3600.0),
        "horas": ("sec", 3600.0),
        "dia": ("sec", 86400.0),
        "dias": ("sec", 86400.0),
        "semana": ("sec", 604800.0),
        "semanas": ("sec", 604800.0),
        # Longitud
        "mm": ("meter", 0.001),
        "cm": ("meter", 0.01),
        "m": ("meter", 1.0),
        "metro": ("meter", 1.0),
        "metros": ("meter", 1.0),
        "km": ("meter", 1000.0),
        "kilometro": ("meter", 1000.0),
        "kilometros": ("meter", 1000.0),
        "pulgada": ("meter", 0.0254),
        "pulgadas": ("meter", 0.0254),
        "in": ("meter", 0.0254),
        "pie": ("meter", 0.3048),
        "pies": ("meter", 0.3048),
        "ft": ("meter", 0.3048),
        "milla": ("meter", 1609.344),
        "millas": ("meter", 1609.344),
        "mi": ("meter", 1609.344),
        # Peso
        "mg": ("gram", 0.001),
        "g": ("gram", 1.0),
        "gr": ("gram", 1.0),
        "gramo": ("gram", 1.0),
        "gramos": ("gram", 1.0),
        "kg": ("gram", 1000.0),
        "kilo": ("gram", 1000.0),
        "kilos": ("gram", 1000.0),
        "tonelada": ("gram", 1_000_000.0),
        "toneladas": ("gram", 1_000_000.0),
        "tn": ("gram", 1_000_000.0),
        "libra": ("gram", 453.59237),
        "libras": ("gram", 453.59237),
        "lb": ("gram", 453.59237),
        "onza": ("gram", 28.349523125),
        "onzas": ("gram", 28.349523125),
        "oz": ("gram", 28.349523125),
        # Volumen
        "ml": ("liter", 0.001),
        "cc": ("liter", 0.001),
        "l": ("liter", 1.0),
        "litro": ("liter", 1.0),
        "litros": ("liter", 1.0),
        "galon": ("liter", 3.785411784),
        "galones": ("liter", 3.785411784),
        "taza": ("liter", 0.24),
        "tazas": ("liter", 0.24),
        # Velocidad
        "km/h": ("mps", 1.0 / 3.6),
        "kmh": ("mps", 1.0 / 3.6),
        "m/s": ("mps", 1.0),
        "mph": ("mps", 0.44704),
        # Área
        "m2": ("sqm", 1.0),
        "km2": ("sqm", 1_000_000.0),
        "ha": ("sqm", 10_000.0),
        "hectarea": ("sqm", 10_000.0),
        "hectareas": ("sqm", 10_000.0),
    }

    m_conv = re.search(
        r"(-?\d+(?:[.,]\d+)?)\s*([a-z0-9/]+)\s+(?:a|en)\s+([a-z0-9/]+)\b",
        norm,
    )
    if m_conv:
        val = float(m_conv.group(1).replace(",", "."))
        src_u = m_conv.group(2)
        dst_u = m_conv.group(3)
        # Temperatura (°C, °F, K)
        temp_alias = {"c": "c", "celsius": "c", "f": "f", "fahrenheit": "f", "k": "k", "kelvin": "k"}
        if src_u in temp_alias and dst_u in temp_alias and temp_alias[src_u] != temp_alias[dst_u]:
            s_t, d_t = temp_alias[src_u], temp_alias[dst_u]
            c_val = val if s_t == "c" else ((val - 32.0) * 5.0 / 9.0 if s_t == "f" else val - 273.15)
            out = c_val if d_t == "c" else (c_val * 9.0 / 5.0 + 32.0 if d_t == "f" else c_val + 273.15)
            out_txt = f"{out:.2f}".rstrip("0").rstrip(".")
            sym = {"c": "°C", "f": "°F", "k": "K"}
            return AssistantResult(
                title="Conversión de temperatura",
                summary=f"{val:g} {sym[s_t]} = {out_txt} {sym[d_t]}",
                intent="calc",
                actions=[ActionButton("Copiar resultado", "copy_text", {"text": out_txt})],
            )
        if src_u in unit_factors and dst_u in unit_factors:
            dim1, f1 = unit_factors[src_u]
            dim2, f2 = unit_factors[dst_u]
            if dim1 == dim2:
                out = val * f1 / f2
                out_txt = f"{out:.4f}".rstrip("0").rstrip(".")
                return AssistantResult(
                    title="Conversión de unidades",
                    summary=f"{val:g} {src_u} = {out_txt} {dst_u}",
                    intent="calc",
                    actions=[ActionButton("Copiar resultado", "copy_text", {"text": out_txt})],
                )

    # Expresión matemática explícita o con conectores en español ("12 por 8", "500 dividido 4")
    cleaned = re.sub(
        r"^(?:calcula|calcular|cuanto es|cuanto da|cuanto sale|resultado de|igual a|=)\s+",
        "",
        norm,
    ).strip()
    cleaned_nat = cleaned
    cleaned_nat = re.sub(r"(?<=\d)\s+elevado\s+a(?:\s+la)?\s+(?=\d)", " ** ", cleaned_nat)
    cleaned_nat = re.sub(r"(?<=\d)\s+(?:por|x)\s+(?=\d)", " * ", cleaned_nat)
    cleaned_nat = re.sub(r"(?<=\d)\s+(?:dividido(?:\s+por)?|entre)\s+(?=\d)", " / ", cleaned_nat)
    cleaned_nat = re.sub(r"(?<=\d)\s+mas\s+(?=\d)", " + ", cleaned_nat)
    cleaned_nat = re.sub(r"(?<=\d)\s+menos\s+(?=\d)", " - ", cleaned_nat)
    # Normalizar miles solo si es grupo exacto de 3 dígitos (evita tocar 1.5)
    cleaned_nat = re.sub(r"\b(\d{1,3}(?:\.\d{3})+)\b", lambda m: m.group(1).replace(".", ""), cleaned_nat)
    cleaned_expr = cleaned_nat.replace(",", ".").replace("×", "*").replace("÷", "/").replace("^", "**")

    if re.fullmatch(r"[0-9+\-*/().%\s]+", cleaned_expr) and re.search(r"[+\-*/%]", cleaned_expr):
        try:
            tree = ast.parse(cleaned_expr, mode="eval")
            res = _eval_ast_node(tree)
            res_txt = _fmt_number(res)
            return AssistantResult(
                title="Calculadora rápida",
                summary=f"{cleaned} = {res_txt}",
                intent="calc",
                actions=[ActionButton("Copiar resultado", "copy_text", {"text": res_txt})],
            )
        except (SyntaxError, ValueError):
            pass
    return None


# ---------------------------------------------------------------------------
# 2. Búsqueda de archivos, pesados, carpetas, duplicados y contenido
# ---------------------------------------------------------------------------

def _extract_time_cutoff(norm_query: str, now_ts: float | None = None) -> tuple[float | None, str]:
    now = now_ts if now_ts is not None else time.time()
    m_days = re.search(r"ultimos?\s+(\d{1,3})\s+dias?\b", norm_query)
    if m_days:
        d = int(m_days.group(1))
        return now - d * 86400, f"de los últimos {d} días"
    if any(p in norm_query for p in ("ultima hora", "hace una hora")):
        return now - 3600, "de la última hora"
    if any(p in norm_query for p in ("hoy", "ultimas 24", "ultimo dia")):
        return now - 86400, "de hoy (últimas 24 h)"
    if "ayer" in norm_query:
        return now - 2 * 86400, "de los últimos 2 días"
    if any(p in norm_query for p in ("semana", "7 dias")):
        return now - 7 * 86400, "de los últimos 7 días"
    if any(p in norm_query for p in ("mes", "30 dias")):
        return now - 30 * 86400, "de los últimos 30 días"
    if any(p in norm_query for p in ("este ano", "ultimo ano")):
        return now - 365 * 86400, "del último año"
    return None, ""


def _extract_size_min_bytes(norm_query: str) -> tuple[int | None, str]:
    m = re.search(r"(?:mas de|mayores? (?:a|de)|superiores? a|>)\s*(\d+(?:[.,]\d+)?)\s*(kb|mb|gb|b)\b", norm_query)
    if not m:
        return None, ""
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    mult = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3}[unit]
    return int(val * mult), f"> {val:g} {unit.upper()}"


def _extract_type_extensions(tokens: list[str]) -> tuple[str, ...]:
    exts: list[str] = []
    for tok in tokens:
        if tok in TYPE_FILTER_ALIASES:
            exts.extend(TYPE_FILTER_ALIASES[tok])
        elif tok.startswith(".") and len(tok) <= 8 and tok[1:].isalnum():
            exts.append(tok)
    return tuple(dict.fromkeys(exts))


def _iter_user_files(root: Path, max_entries: int = 25000):
    """Recorre archivos de usuario omitiendo carpetas ocultas o cachés pesados."""
    count = 0
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    count += 1
                    if count > max_entries:
                        return
                    name = entry.name
                    if name.startswith(".") or name in SKIP_SCAN_DIRS:
                        continue
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            yield Path(entry.path), entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
        except OSError:
            continue


def find_heavy_files(folder: Path, limit: int = 20) -> AssistantResult:
    candidates: list[tuple[int, float, Path]] = []
    for fpath, st in _iter_user_files(folder):
        candidates.append((st.st_size, st.st_mtime, fpath))
    candidates.sort(key=lambda x: x[0], reverse=True)
    top = candidates[:limit]

    items = []
    for sz, mtime, fpath in top:
        dt_str = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y")
        items.append(
            {
                "title": f"{fpath.name}  —  {format_size(sz)}",
                "subtitle": f"{fpath.parent}  •  {dt_str}",
                "path": str(fpath),
                "action_kind": "open_folder",
                "action_payload": {"path": str(fpath.parent)},
            }
        )
    total_top = sum(x[0] for x in top)
    return AssistantResult(
        title=f"Archivos más pesados en {folder.name or folder}",
        summary=f"Mostrando los {len(items)} archivos más grandes (suman {format_size(total_top)}).",
        intent="files_heavy",
        items=items,
        actions=[
            ActionButton("Abrir Analizador de Disco", "run_cmd", {"cmd": ["baobab", str(folder)]}),
            ActionButton("Abrir carpeta en Thunar", "open_folder", {"path": str(folder)}),
        ],
    )


def folder_sizes_result(folder: Path, limit: int = 15) -> AssistantResult:
    """Suma el tamaño por subcarpeta directa y archivos sueltos (límite seguro 25000 entradas)."""
    totals: dict[str, int] = {}
    counts: dict[str, int] = {}
    root_files_size = 0
    root_files_count = 0
    folder_res = folder.resolve()

    for fpath, st in _iter_user_files(folder_res, max_entries=25000):
        try:
            rel = fpath.relative_to(folder_res)
        except ValueError:
            continue
        if len(rel.parts) == 1:
            root_files_size += st.st_size
            root_files_count += 1
        else:
            top_name = rel.parts[0]
            totals[top_name] = totals.get(top_name, 0) + st.st_size
            counts[top_name] = counts.get(top_name, 0) + 1

    grand_total = root_files_size + sum(totals.values())
    ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:limit]
    items: list[dict[str, Any]] = []
    for name, sz in ranked:
        sub_p = folder_res / name
        pct = (sz / grand_total * 100.0) if grand_total > 0 else 0.0
        items.append(
            {
                "title": f"📁 {name}  —  {format_size(sz)} ({pct:.0f}%)",
                "subtitle": f"{counts[name]} archivo(s)  •  {sub_p}",
                "path": str(sub_p),
                "action_kind": "open_folder",
                "action_payload": {"path": str(sub_p)},
            }
        )
    if root_files_count:
        pct = (root_files_size / grand_total * 100.0) if grand_total > 0 else 0.0
        items.append(
            {
                "title": f"📄 (Archivos sueltos en raíz)  —  {format_size(root_files_size)} ({pct:.0f}%)",
                "subtitle": f"{root_files_count} archivo(s) en {folder_res}",
                "path": str(folder_res),
                "action_kind": "open_folder",
                "action_payload": {"path": str(folder_res)},
            }
        )
    return AssistantResult(
        title=f"Espacio usado en {folder_res.name or folder_res}",
        summary=f"Total estimado: {format_size(grand_total)} (mostrando hasta {limit} subcarpetas).",
        intent="folder_sizes",
        items=items,
        actions=[
            ActionButton("Abrir Analizador de Disco", "run_cmd", {"cmd": ["baobab", str(folder_res)]}),
            ActionButton("Abrir carpeta en Thunar", "open_folder", {"path": str(folder_res)}),
        ],
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def find_duplicate_files(folder: Path, max_groups: int = 20) -> AssistantResult:
    by_size: dict[int, list[Path]] = {}
    for fpath, st in _iter_user_files(folder):
        if st.st_size == 0:
            continue
        by_size.setdefault(st.st_size, []).append(fpath)

    dup_groups: list[tuple[int, list[Path]]] = []
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = {}
        for p in paths:
            try:
                digest = _sha256_file(p)
            except OSError:
                continue
            by_hash.setdefault(digest, []).append(p)
        for group in by_hash.values():
            if len(group) >= 2:
                dup_groups.append((sz, sorted(group)))

    dup_groups.sort(key=lambda g: g[0] * (len(g[1]) - 1), reverse=True)
    items = []
    reclaimable = 0
    for sz, group in dup_groups[:max_groups]:
        reclaimable += sz * (len(group) - 1)
        items.append(
            {
                "title": f"{group[0].name} ({len(group)} copias de {format_size(sz)})",
                "subtitle": " | ".join(str(p) for p in group[:3]),
                "path": str(group[0]),
                "action_kind": "open_folder",
                "action_payload": {"path": str(group[0].parent)},
            }
        )

    summary = (
        f"Se encontraron {len(dup_groups)} grupos duplicados (ahorro potencial: {format_size(reclaimable)})."
        if items
        else f"No se detectaron archivos duplicados en {folder}."
    )
    return AssistantResult(
        title=f"Archivos duplicados en {folder.name or folder}",
        summary=summary,
        intent="files_duplicates",
        items=items,
        actions=[
            ActionButton("Abrir Buscador Avanzado", "run_cmd", {"cmd": ["buscador-contenido", str(folder)]}),
            ActionButton("Abrir carpeta en Thunar", "open_folder", {"path": str(folder)}),
        ],
    )


def _extract_office_zip_text(path: Path) -> str:
    """Extrae texto plano legible de .docx, .odt, .epub, .xlsx o .pptx usando solo stdlib."""
    chunks: list[str] = []
    ext = path.suffix.lower()
    with zipfile.ZipFile(path, "r") as zf:
        for name in sorted(zf.namelist()):
            low = name.lower()
            if low.startswith("[content_types]") or low.startswith("_rels"):
                continue
            want = False
            if ext == ".xlsx":
                want = low == "xl/sharedstrings.xml" or low.startswith("xl/worksheets/sheet") and low.endswith(".xml")
            elif ext == ".pptx":
                want = low.startswith("ppt/slides/slide") and low.endswith(".xml")
            else:
                want = low == "word/document.xml" or low == "content.xml" or low.endswith((".xhtml", ".html", ".htm", ".xml"))
            if not want:
                continue
            try:
                raw = zf.read(name).decode("utf-8", errors="replace")
            except OSError:
                continue
            clean = re.sub(r"<[^>]+>", " ", raw)
            chunks.append(clean)
    return "\n".join(chunks)


def _extract_search_snippet(path: Path, phrase: str) -> str | None:
    ext = path.suffix.lower()
    text = ""
    if ext in TEXT_SEARCH_EXTS:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    elif ext in OFFICE_ZIP_EXTS:
        try:
            text = _extract_office_zip_text(path)
        except (OSError, zipfile.BadZipFile):
            return None
    elif ext == ".pdf" and shutil.which("pdftotext"):
        try:
            proc = subprocess.run(
                ["pdftotext", "-q", str(path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=3,
            )
            if proc.returncode == 0:
                text = proc.stdout
        except (OSError, subprocess.SubprocessError):
            return None
    else:
        return None

    target = normalize_text(phrase)
    for line in text.splitlines():
        if target in normalize_text(line):
            clean = re.sub(r"\s+", " ", line).strip()
            return clean[:120] + ("…" if len(clean) > 120 else "")
    return None


def search_in_file_contents(folder: Path, phrase: str, limit: int = 20) -> AssistantResult:
    matches: list[dict[str, Any]] = []
    scanned_pdfs = 0
    for fpath, st in _iter_user_files(folder, max_entries=10000):
        if st.st_size > 15 * 1024 * 1024 or st.st_size == 0:
            continue
        ext = fpath.suffix.lower()
        if ext == ".pdf":
            if scanned_pdfs >= 200:
                continue
            scanned_pdfs += 1
        elif ext not in TEXT_SEARCH_EXTS and ext not in OFFICE_ZIP_EXTS:
            continue

        snippet = _extract_search_snippet(fpath, phrase)
        if snippet is not None:
            matches.append(
                {
                    "title": fpath.name,
                    "subtitle": f"{fpath.parent}  •  \"{snippet}\"",
                    "path": str(fpath),
                    "action_kind": "open_path",
                    "action_payload": {"path": str(fpath)},
                }
            )
            if len(matches) >= limit:
                break

    return AssistantResult(
        title=f"Búsqueda dentro de archivos: \"{phrase}\"",
        summary=(
            f"Encontradas {len(matches)} coincidencias en {folder}."
            if matches
            else f"No apareció \"{phrase}\" dentro de textos, Word/Excel/PPT/ODT o PDFs en {folder}."
        ),
        intent="files_content",
        items=matches,
        actions=[
            ActionButton("Abrir Buscador Avanzado", "run_cmd", {"cmd": ["buscador-contenido", str(folder), phrase]}),
            ActionButton("Buscar en Catfish", "run_cmd", {"cmd": ["catfish", str(folder)]}),
        ],
    )


def search_files_smart(query: str, home_dir: Path | None = None, now_ts: float | None = None) -> AssistantResult:
    home = resolve_user_home(home_dir)
    folder = resolve_folder_alias(query, home)
    pq = preprocess_query(query)
    norm = pq.norm
    tokens = pq.canon_tokens

    cutoff, cutoff_label = _extract_time_cutoff(norm, now_ts=now_ts)
    min_bytes, min_size_label = _extract_size_min_bytes(norm)
    exts = _extract_type_extensions(tokens)

    noise = set(STOPWORDS_ES) | {
        "hoy", "ayer", "semana", "pasada", "pasado", "mes", "ultimo", "ultimos", "ultima",
        "dias", "hora", "ano", "este", "descargas", "downloads", "escritorio", "desktop",
        "documentos", "imagenes", "fotos", "videos", "musica", "recientes", "reciente",
        "modifique", "edite", "mayores", "mayor", "superiores", "kb", "mb", "gb",
        "llame", "llama", "llamado", "nombre", "tipo",
    } | set(TYPE_FILTER_ALIASES.keys())
    keywords = [t for t in tokens if t not in noise and not t.startswith(".") and not t.isdigit() and len(t) >= 2]

    found: list[tuple[float, int, Path]] = []
    fuzzy_pool: list[tuple[float, float, int, Path]] = []
    for fpath, st in _iter_user_files(folder):
        if cutoff is not None and st.st_mtime < cutoff:
            continue
        if min_bytes is not None and st.st_size < min_bytes:
            continue
        if exts and fpath.suffix.lower() not in exts:
            continue
        haystack = normalize_text(fpath.name)
        if keywords:
            if all(k in haystack for k in keywords):
                found.append((st.st_mtime, st.st_size, fpath))
            elif len(found) == 0:
                stem_h = normalize_text(fpath.stem)
                parts = re.findall(r"[a-z0-9]+", stem_h)
                best_ratio = 0.0
                for kw in keywords:
                    if kw in stem_h:
                        best_ratio = max(best_ratio, 0.9)
                    for part in parts:
                        if len(part) >= 3:
                            r = difflib.SequenceMatcher(None, kw, part).ratio()
                            if r > best_ratio:
                                best_ratio = r
                if best_ratio >= 0.72:
                    fuzzy_pool.append((best_ratio, st.st_mtime, st.st_size, fpath))
        else:
            found.append((st.st_mtime, st.st_size, fpath))

    used_fuzzy = False
    if not found and keywords and fuzzy_pool:
        fuzzy_pool.sort(key=lambda x: (x[0], x[1]), reverse=True)
        found = [(mt, sz, fp) for _r, mt, sz, fp in fuzzy_pool[:25]]
        used_fuzzy = True
    else:
        found.sort(key=lambda x: x[0], reverse=True)

    items = []
    for mtime, sz, fpath in found[:25]:
        dt_str = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M")
        items.append(
            {
                "title": fpath.name,
                "subtitle": f"{format_size(sz)}  •  {dt_str}  •  {fpath.parent}",
                "path": str(fpath),
                "action_kind": "open_path",
                "action_payload": {"path": str(fpath)},
            }
        )

    desc_parts = []
    if exts:
        desc_parts.append("tipo " + "/".join(exts[:3]))
    if cutoff_label:
        desc_parts.append(cutoff_label)
    if min_size_label:
        desc_parts.append(min_size_label)
    if keywords:
        desc_parts.append(("nombre aprox.: " if used_fuzzy else "nombre: ") + " ".join(keywords))
    filter_desc = ", ".join(desc_parts) if desc_parts else "todos los archivos"

    actions_search = [
        ActionButton("Abrir buscador instantáneo FSearch", "run_cmd", {"cmd": ["fsearch"]}),
        ActionButton("Abrir carpeta en Thunar", "open_folder", {"path": str(folder)}),
    ]
    if keywords:
        kw_phrase = " ".join(keywords)
        actions_search.insert(
            0,
            ActionButton(f"Buscar '{kw_phrase}' dentro de archivos", "prefill_query", {"query": f"busca donde dice {kw_phrase}"}),
        )

    summary = (
        f"{len(found)} coincidencias aproximadas ({filter_desc}). Mostrando las {len(items)} más cercanas."
        if used_fuzzy
        else f"{len(found)} coincidencias ({filter_desc}). Mostrando las {len(items)} más recientes."
    )
    return AssistantResult(
        title=f"Archivos en {folder.name or folder}",
        summary=summary,
        intent="files_search",
        items=items,
        actions=actions_search,
    )


# ---------------------------------------------------------------------------
# 3. Ordenamiento seguro con Vista Previa y Deshacer
# ---------------------------------------------------------------------------

def _classify_extension(ext: str) -> str:
    ext_l = ext.lower()
    for category, exts in FILE_CATEGORIES.items():
        if ext_l in exts:
            return category
    return "Otros"


def _unique_dest(target: Path, reserved: set[Path]) -> Path:
    if not target.exists() and target not in reserved:
        reserved.add(target)
        return target
    stem = target.stem
    suffix = target.suffix
    parent = target.parent
    idx = 1
    while True:
        cand = parent / f"{stem}_{idx}{suffix}"
        if not cand.exists() and cand not in reserved:
            reserved.add(cand)
            return cand
        idx += 1


def build_organize_by_type_plan(folder: Path) -> OrganizePlan:
    moves: list[OrganizeMove] = []
    reserved: set[Path] = set()
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        entries = []

    for item in entries:
        if item.name.startswith(".") or not item.is_file() or item.is_symlink():
            continue
        cat = _classify_extension(item.suffix)
        dst_dir = folder / cat
        dst = _unique_dest(dst_dir / item.name, reserved)
        if dst.resolve() != item.resolve():
            moves.append(OrganizeMove(src=str(item), dst=str(dst), reason=f"→ {cat}/"))

    summary = (
        f"Vista previa: {len(moves)} archivo(s) listos para ordenar por tipo en {folder.name}."
        if moves
        else f"No hay archivos sueltos para ordenar en {folder}."
    )
    return OrganizePlan(folder=str(folder), mode="by_type", moves=moves, summary=summary)


def build_organize_single_type_plan(folder: Path, exts: tuple[str, ...], group_name: str) -> OrganizePlan:
    moves: list[OrganizeMove] = []
    reserved: set[Path] = set()
    ext_set = {e.lower() for e in exts}
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        entries = []

    for item in entries:
        if item.name.startswith(".") or not item.is_file() or item.is_symlink():
            continue
        if item.suffix.lower() not in ext_set:
            continue
        dst = _unique_dest(folder / group_name / item.name, reserved)
        if dst.resolve() != item.resolve():
            moves.append(OrganizeMove(src=str(item), dst=str(dst), reason=f"→ {group_name}/"))

    summary = (
        f"Vista previa: {len(moves)} archivo(s) pasarían a {group_name}/ dentro de {folder.name}."
        if moves
        else f"No hay archivos sueltos de tipo {'/'.join(exts[:3])} en {folder.name}."
    )
    return OrganizePlan(folder=str(folder), mode="single_type", moves=moves, summary=summary)


def _get_photo_date(path: Path) -> datetime:
    if Image is not None and path.suffix.lower() in {".jpg", ".jpeg", ".tiff"}:
        try:
            with Image.open(path) as img:
                exif = img.getexif()
                raw_dt = exif.get(36867) or exif.get(306)
                if isinstance(raw_dt, str):
                    return datetime.strptime(raw_dt[:19], "%Y:%m:%d %H:%M:%S")
        except Exception:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def build_organize_photos_plan(folder: Path) -> OrganizePlan:
    photo_exts = set(FILE_CATEGORIES["Imagenes"])
    moves: list[OrganizeMove] = []
    reserved: set[Path] = set()
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        entries = []

    for item in entries:
        if item.name.startswith(".") or not item.is_file() or item.is_symlink():
            continue
        if item.suffix.lower() not in photo_exts:
            continue
        dt = _get_photo_date(item)
        year_dir = dt.strftime("%Y")
        month_dir = dt.strftime("%Y-%m")
        dst = _unique_dest(folder / year_dir / month_dir / item.name, reserved)
        moves.append(OrganizeMove(src=str(item), dst=str(dst), reason=f"→ {year_dir}/{month_dir}/"))

    summary = (
        f"Vista previa: {len(moves)} foto(s) para agrupar por Año/Mes en {folder.name}."
        if moves
        else f"No hay fotos sueltas para agrupar en {folder}."
    )
    return OrganizePlan(folder=str(folder), mode="photos_date", moves=moves, summary=summary)


def build_archive_old_plan(folder: Path, min_age_days: int = 30, now_ts: float | None = None) -> OrganizePlan:
    now = now_ts if now_ts is not None else time.time()
    cutoff = now - (min_age_days * 86400)
    moves: list[OrganizeMove] = []
    reserved: set[Path] = set()
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        entries = []

    for item in entries:
        if item.name.startswith(".") or not item.is_file() or item.is_symlink():
            continue
        try:
            st = item.stat()
        except OSError:
            continue
        if st.st_mtime < cutoff:
            dst = _unique_dest(folder / "Archivo_Antiguo" / item.name, reserved)
            moves.append(OrganizeMove(src=str(item), dst=str(dst), reason=f"> {min_age_days} días"))

    summary = (
        f"Vista previa: {len(moves)} archivo(s) con más de {min_age_days} días pasarían a Archivo_Antiguo/."
        if moves
        else f"No hay archivos sueltos con más de {min_age_days} días en {folder}."
    )
    return OrganizePlan(folder=str(folder), mode="archive_old", moves=moves, summary=summary)


def default_undo_path(home_dir: Path | None = None) -> Path:
    return resolve_user_home(home_dir) / ".local" / "share" / "linux-liviano" / "asistente_undo.json"


def apply_organize_plan(plan: OrganizePlan, undo_path: Path | None = None) -> tuple[int, list[str]]:
    """Ejecuta un OrganizePlan y guarda historial para poder deshacer."""
    if not plan.moves:
        return 0, []

    created_dirs: list[str] = []
    applied_moves: list[dict[str, str]] = []
    errors: list[str] = []

    for mv in plan.moves:
        src = Path(mv.src)
        dst = Path(mv.dst)
        if not src.exists():
            errors.append(f"No encontrado: {src.name}")
            continue
        try:
            to_create: list[Path] = []
            plan_root = Path(plan.folder).resolve()
            for parent in dst.parents:
                if parent.resolve() == plan_root:
                    break
                if not parent.exists():
                    to_create.append(parent)
            for p in reversed(to_create):
                p.mkdir(parents=True, exist_ok=True)
                created_dirs.append(str(p))
            shutil.move(str(src), str(dst))
            applied_moves.append({"src": str(src), "dst": str(dst)})
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")

    if applied_moves:
        u_path = undo_path or default_undo_path()
        u_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "folder": plan.folder,
            "mode": plan.mode,
            "moves": applied_moves,
            "created_dirs": created_dirs,
        }
        u_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return len(applied_moves), errors


def undo_last_organize(undo_path: Path | None = None) -> tuple[int, list[str]]:
    """Revierte el último ordenamiento ejecutado por el asistente."""
    u_path = undo_path or default_undo_path()
    if not u_path.is_file():
        return 0, ["No hay un ordenamiento reciente para deshacer."]

    data = json.loads(u_path.read_text(encoding="utf-8"))
    moves = list(reversed(data.get("moves", [])))
    restored = 0
    errors: list[str] = []

    for mv in moves:
        src = Path(mv["src"])
        dst = Path(mv["dst"])
        if not dst.exists():
            errors.append(f"Ya no existe en destino: {dst.name}")
            continue
        if src.exists():
            errors.append(f"Ya existe en origen: {src.name}")
            continue
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            restored += 1
        except OSError as exc:
            errors.append(f"{dst.name}: {exc}")

    for d_str in reversed(data.get("created_dirs", [])):
        d_path = Path(d_str)
        try:
            if d_path.is_dir() and not any(d_path.iterdir()):
                d_path.rmdir()
        except OSError:
            pass

    if not errors:
        u_path.unlink(missing_ok=True)
    return restored, errors


def inspect_user_cleanable(home_dir: Path | None = None) -> tuple[int, int, dict[str, int]]:
    home = resolve_user_home(home_dir)
    targets = {
        "Miniaturas en caché": home / ".cache" / "thumbnails",
        "Papelera (archivos)": home / ".local" / "share" / "Trash" / "files",
        "Papelera (metadatos)": home / ".local" / "share" / "Trash" / "info",
    }
    total_bytes = 0
    total_files = 0
    breakdown: dict[str, int] = {}
    for label, path in targets.items():
        b = 0
        if path.exists():
            for root, _dirs, files in os.walk(path):
                for fname in files:
                    total_files += 1
                    try:
                        b += (Path(root) / fname).stat().st_size
                    except OSError:
                        pass
        breakdown[label] = b
        total_bytes += b
    return total_bytes, total_files, breakdown


def clean_user_caches_safe(home_dir: Path | None = None) -> int:
    home = resolve_user_home(home_dir)
    freed = 0
    for target in (
        home / ".cache" / "thumbnails",
        home / ".local" / "share" / "Trash" / "files",
        home / ".local" / "share" / "Trash" / "info",
    ):
        if not target.exists():
            continue
        for item in list(target.iterdir()):
            try:
                if item.is_dir() and not item.is_symlink():
                    for root, _dirs, files in os.walk(item):
                        for fn in files:
                            try:
                                freed += (Path(root) / fn).stat().st_size
                            except OSError:
                                pass
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    freed += item.stat().st_size
                    item.unlink(missing_ok=True)
            except OSError:
                pass
    return freed


# ---------------------------------------------------------------------------
# 4. Diagnóstico del sistema, red, unidades, hardware y apariencia XFCE
# ---------------------------------------------------------------------------

def _read_mem_summary() -> tuple[int, int, int]:
    info: dict[str, int] = {}
    p = Path("/proc/meminfo")
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            parts = v.strip().split()
            if parts and parts[0].isdigit():
                info[k] = int(parts[0])
    total = info.get("MemTotal", 0) // 1024
    avail = info.get("MemAvailable", info.get("MemFree", 0)) // 1024
    used = max(0, total - avail)
    return used, avail, total


def _read_zram_used_mb() -> tuple[float | None, float | None]:
    mm_stat = Path("/sys/block/zram0/mm_stat")
    if not mm_stat.is_file():
        return None, None
    try:
        parts = mm_stat.read_text(encoding="utf-8").split()
        if len(parts) >= 2:
            orig_mb = int(parts[0]) / (1024.0 * 1024.0)
            compr_mb = int(parts[1]) / (1024.0 * 1024.0)
            return orig_mb, compr_mb
    except (OSError, ValueError):
        pass
    return None, None


def _read_load_and_uptime() -> tuple[str, str]:
    load_str = ""
    up_str = ""
    p_load = Path("/proc/loadavg")
    if p_load.is_file():
        try:
            load_str = p_load.read_text(encoding="utf-8").split()[0]
        except (OSError, IndexError):
            pass
    p_up = Path("/proc/uptime")
    if p_up.is_file():
        try:
            secs = int(float(p_up.read_text(encoding="utf-8").split()[0]))
            hrs, rem = divmod(secs, 3600)
            mins = rem // 60
            up_str = f"{hrs}h {mins}m" if hrs else f"{mins}m"
        except (OSError, ValueError, IndexError):
            pass
    return load_str, up_str


def _read_top_processes(limit: int = 6) -> list[tuple[int, str, int]]:
    """Lee /proc/<pid> sin lanzar subprocesos; devuelve (rss_mb, comm, pid)."""
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return []
    page_size = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
    results: list[tuple[int, str, int]] = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            comm = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
            statm = (entry / "statm").read_text(encoding="utf-8", errors="replace").split()
            if len(statm) >= 2 and statm[1].isdigit():
                rss_mb = (int(statm[1]) * page_size) // (1024 * 1024)
                if rss_mb > 0:
                    results.append((rss_mb, comm, pid))
        except OSError:
            continue
    results.sort(key=lambda x: x[0], reverse=True)
    return results[:limit]


def _read_lan_ip() -> str:
    if shutil.which("ip"):
        try:
            proc_rt = subprocess.run(
                ["ip", "-4", "route", "get", "192.168.1.1"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            tokens = proc_rt.stdout.split()
            if "src" in tokens:
                src_ip = tokens[tokens.index("src") + 1]
                if src_ip and not src_ip.startswith("127."):
                    return src_ip
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
        try:
            proc = subprocess.run(
                ["ip", "-4", "-o", "addr", "show", "scope", "global"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            for line in proc.stdout.splitlines():
                parts = line.split()
                if "inet" in parts and len(parts) >= 2:
                    iface = parts[1]
                    idx = parts.index("inet")
                    if idx + 1 < len(parts):
                        cand = parts[idx + 1].split("/", 1)[0]
                        if cand and not cand.startswith("127.") and not iface.startswith(("docker", "virbr", "veth", "tun", "tap", "br-")):
                            return cand
        except (OSError, subprocess.SubprocessError):
            pass

    for probe in ("192.168.1.1", "10.0.0.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(0.2)
                sock.connect((probe, 80))
                ip = sock.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            continue
    return "127.0.0.1"


def diagnose_system_performance(home_dir: Path | None = None) -> AssistantResult:
    used_mb, avail_mb, total_mb = _read_mem_summary()
    zram_orig, zram_compr = _read_zram_used_mb()
    load_str, up_str = _read_load_and_uptime()
    disk = shutil.disk_usage(resolve_user_home(home_dir))
    free_gb = disk.free / (1024**3)
    total_gb = disk.total / (1024**3)
    top_procs = _read_top_processes(6)

    temps_val: list[float] = []
    tz_root = Path("/sys/class/thermal")
    if tz_root.is_dir():
        for zone in sorted(tz_root.glob("thermal_zone*")):
            try:
                raw_t = (zone / "temp").read_text(encoding="utf-8").strip()
                if raw_t.isdigit():
                    temps_val.append(int(raw_t) / 1000.0)
            except OSError:
                pass

    pct_ram = int((used_mb / total_mb) * 100) if total_mb > 0 else 0
    parts = [f"RAM: {used_mb}/{total_mb} MB ({pct_ram}%), {avail_mb} MB libres."]
    if zram_orig is not None and zram_compr is not None:
        parts.append(f"zRAM: {zram_orig:.0f} MB → {zram_compr:.0f} MB.")
    parts.append(f"Disco libre: {free_gb:.1f}/{total_gb:.1f} GB.")
    if temps_val:
        parts.append(f"Temp: {', '.join(f'{t:.0f}°C' for t in temps_val[:2])}.")
    if load_str or up_str:
        extra = " · ".join(x for x in (f"Carga {load_str}" if load_str else "", f"Encendido {up_str}" if up_str else "") if x)
        parts.append(f"({extra})")

    tips: list[str] = []
    if pct_ram >= 80:
        tips.append("RAM alta: cerrá pestañas pesadas en Firefox o programas que no uses.")
    if free_gb < 3.0:
        tips.append("Poco espacio en disco: limpiá caché o revisá archivos pesados.")
    if temps_val and max(temps_val) >= 75:
        tips.append("Temperatura elevada: revisá ventilación y reducí carga de video.")

    items: list[dict[str, Any]] = []
    for tip in tips:
        items.append({"title": f"💡 Consejo: {tip}", "subtitle": "Recomendación automática"})
    for rss_mb, comm, pid in top_procs:
        items.append(
            {
                "title": f"{comm} (PID {pid}) — {rss_mb} MB RAM",
                "subtitle": "Consumo en memoria física",
                "action_kind": "run_cmd",
                "action_payload": {"cmd": ["xfce4-taskmanager"]},
            }
        )

    if not items:
        items.append(
            {
                "title": "Sin lectura /proc en este entorno",
                "subtitle": "En Debian 13 mostrará los 6 procesos con más RAM",
                "action_kind": "run_cmd",
                "action_payload": {"cmd": ["estado-sistema"]},
            }
        )

    return AssistantResult(
        title="Diagnóstico rápido de rendimiento",
        summary=" ".join(parts),
        intent="diagnose",
        items=items,
        actions=[
            ActionButton("Administrador de Tareas", "run_cmd", {"cmd": ["xfce4-taskmanager"]}),
            ActionButton("Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
            ActionButton("Limpiar caché", "prefill_query", {"query": "limpiar temporales"}),
        ],
    )


def diagnose_network() -> AssistantResult:
    """Comprueba IP LAN, estado Wi-Fi/SSID y proxy local Squid (127.0.0.1:3128)."""
    ip = _read_lan_ip()
    wifi_radio = "desconocido"
    active_ssid = ""
    if shutil.which("nmcli"):
        try:
            r = subprocess.run(["nmcli", "radio", "wifi"], capture_output=True, text=True, check=False, timeout=2)
            wifi_radio = r.stdout.strip() or wifi_radio
            c = subprocess.run(
                ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            for line in c.stdout.splitlines():
                if line.startswith("yes:"):
                    active_ssid = line.split(":", 1)[1]
                    break
        except (OSError, subprocess.SubprocessError):
            pass

    squid_ok = False
    try:
        with socket.create_connection(("127.0.0.1", 3128), timeout=0.35):
            squid_ok = True
    except OSError:
        squid_ok = False

    if ip == "127.0.0.1":
        diagnosis = "No hay IP de red local: conectate a un Wi-Fi o cable de red."
    elif not squid_ok:
        diagnosis = f"Conectado en LAN ({ip}), pero el proxy Squid (127.0.0.1:3128) no responde."
    else:
        diagnosis = f"Red local activa ({ip}) y filtro LockSuite/Squid funcionando. Si no abre un sitio, revisá la lista blanca."

    user = os.environ.get("USER") or os.environ.get("USERNAME") or "usuario"
    sftp = f"sftp {user}@{ip}"
    items = [
        {"title": f"IP LAN: {ip}", "subtitle": f"SFTP: {sftp}"},
        {"title": f"Wi-Fi: {wifi_radio}" + (f" (Red: {active_ssid})" if active_ssid else ""), "subtitle": "Estado informado por NetworkManager"},
        {"title": f"Proxy Squid (127.0.0.1:3128): {'ACTIVO' if squid_ok else 'NO RESPONDE'}", "subtitle": "Control obligatorio de lista blanca"},
    ]
    return AssistantResult(
        title="Diagnóstico de red y conexión",
        summary=diagnosis,
        intent="network_diagnose",
        items=items,
        actions=[
            ActionButton("Configurar redes Wi-Fi", "run_cmd", {"cmd": ["nm-connection-editor"]}),
            ActionButton("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]}),
            ActionButton("Copiar comando SFTP", "copy_text", {"text": sftp}),
        ],
    )


def inspect_connected_drives() -> AssistantResult:
    """Lista pendrives y discos externos montados en /media/$USER, /run/media/$USER y /mnt."""
    user = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    roots = [Path("/mnt")]
    if user:
        roots.insert(0, Path("/media") / user)
        roots.insert(1, Path("/run/media") / user)
    else:
        roots.insert(0, Path("/media"))

    items: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            entries = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_dir():
                continue
            resolved = entry.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                du = shutil.disk_usage(resolved)
                sub = f"Libre: {format_size(du.free)} de {format_size(du.total)}  •  {resolved}"
            except OSError:
                sub = str(resolved)
            items.append(
                {
                    "title": f"💾 {entry.name}",
                    "subtitle": sub,
                    "path": str(resolved),
                    "action_kind": "open_folder",
                    "action_payload": {"path": str(resolved)},
                }
            )

    summary = (
        f"Se detectaron {len(items)} unidad(es) externa(s) montada(s)."
        if items
        else "No hay pendrives ni discos externos montados ahora (al enchufar uno se abre solo en Thunar)."
    )
    return AssistantResult(
        title="Pendrives y discos externos",
        summary=summary,
        intent="drives",
        items=items,
        actions=[
            ActionButton("Abrir Discos (gnome-disks)", "run_cmd", {"cmd": ["gnome-disks"]}),
            ActionButton("Abrir Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]}),
        ],
    )


def battery_status_result() -> AssistantResult:
    ps_root = Path("/sys/class/power_supply")
    items: list[dict[str, Any]] = []
    if ps_root.is_dir():
        for bat in sorted(ps_root.glob("BAT*")):
            try:
                cap = (bat / "capacity").read_text(encoding="utf-8").strip()
                status = (bat / "status").read_text(encoding="utf-8").strip()
                items.append({"title": f"{bat.name}: {cap}%", "subtitle": f"Estado: {status}"})
            except OSError:
                pass
    summary = items[0]["title"] + f" ({items[0]['subtitle']})" if items else "No se detectó batería (o entorno VM/PC de escritorio)."
    return AssistantResult(
        title="Estado de batería",
        summary=summary,
        intent="battery",
        items=items,
        actions=[
            ActionButton("Revisar carga segura", "run_cmd", {"cmd": ["chequeo-salud"]}),
            ActionButton("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
        ],
    )


def apply_xfce_theme(dark: bool) -> tuple[bool, str]:
    if not shutil.which("xfconf-query"):
        return False, "xfconf-query no disponible (solo aplica dentro de una sesión XFCE en Debian)."
    gtk_theme = "Arc-Dark" if dark else "Arc"
    icon_theme = "Papirus-Dark" if dark else "Papirus"
    panel_dark = "true" if dark else "false"
    cmds = [
        ["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-s", gtk_theme],
        ["xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName", "-s", icon_theme],
        ["xfconf-query", "-c", "xfwm4", "-p", "/general/theme", "-s", gtk_theme],
        ["xfconf-query", "-c", "xfce4-panel", "-p", "/panels/dark-mode", "-s", panel_dark],
    ]
    for cmd in cmds:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
    return True, f"Tema cambiado a {'Modo Oscuro (Arc-Dark)' if dark else 'Modo Claro (Arc)'}."


def apply_xfce_text_scale(mode: str) -> tuple[bool, str]:
    if not shutil.which("xfconf-query"):
        return False, "xfconf-query no disponible (solo aplica dentro de una sesión XFCE)."
    presets = {
        "large": (114, "Sans 11", "42"),
        "xlarge": (124, "Sans 12", "46"),
        "normal": (96, "Sans 10", "38"),
    }
    dpi, font_name, panel_size = presets.get(mode, presets["normal"])
    cmds = [
        ["xfconf-query", "-c", "xsettings", "-p", "/Xft/DPI", "-n", "-t", "int", "-s", str(dpi)],
        ["xfconf-query", "-c", "xsettings", "-p", "/Gtk/FontName", "-s", font_name],
        ["xfconf-query", "-c", "xfce4-panel", "-p", "/panels/panel-1/size", "-s", panel_size],
    ]
    for cmd in cmds:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
    return True, f"Tamaño ajustado (DPI {dpi}, fuente {font_name}, barra {panel_size}px)."


def apply_panel_autohide(enable: bool) -> tuple[bool, str]:
    if not shutil.which("xfconf-query"):
        return False, "xfconf-query no disponible (solo aplica dentro de XFCE)."
    val = "1" if enable else "0"
    subprocess.run(
        ["xfconf-query", "-c", "xfce4-panel", "-p", "/panels/panel-1/autohide-behavior", "-n", "-t", "int", "-s", val],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=2,
    )
    return True, "Barra configurada para ocultarse automáticamente." if enable else "Barra dejada fija abajo."


def apply_night_light(enable: bool | str) -> tuple[bool, str]:
    if not shutil.which("redshift"):
        return False, "redshift no está instalado en este equipo."
    if shutil.which("pkill"):
        subprocess.run(["pkill", "-x", "redshift"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
    if enable == "auto":
        conf = Path.home() / ".config" / "redshift.conf"
        cmd = ["redshift", "-c", str(conf)] if conf.is_file() else ["redshift"]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True, "Luz nocturna automática offline reactivada."
    cmd = ["redshift", "-P", "-O", "4300"] if enable else ["redshift", "-x"]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=3)
    return True, "Luz nocturna cálida aplicada (4300 K)." if enable else "Color normal de pantalla restaurado."


def apply_keyboard_layout(layout: str) -> tuple[bool, str]:
    """Cambia la distribución de teclado X11 (latam, es, us, il, latam,il)."""
    allowed = {
        "latam": ("Español Latinoamericano", []),
        "es": ("Español (España)", []),
        "us": ("Inglés (US)", []),
        "il": ("Hebreo (IL)", []),
        "latam,il": ("Español + Hebreo (cambiás con Alt + Shift)", ["-option", "grp:alt_shift_toggle"]),
    }
    if layout not in allowed:
        return False, f"Distribución no reconocida: {layout}"
    label, extra_opts = allowed[layout]
    if not shutil.which("setxkbmap"):
        return False, "setxkbmap no disponible (solo aplica dentro de X11/XFCE)."
    cmd = ["setxkbmap", "-layout", layout, *extra_opts]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
    if proc.returncode == 0:
        return True, f"Teclado cambiado a {label}."
    return False, f"No se pudo cambiar el teclado a {label}."


def _adjust_sysfs_brightness(delta_pct: int) -> tuple[bool, str]:
    bl_root = Path("/sys/class/backlight")
    if bl_root.is_dir():
        for dev in sorted(bl_root.iterdir()):
            cur_f = dev / "brightness"
            max_f = dev / "max_brightness"
            if not (cur_f.is_file() and max_f.is_file()):
                continue
            try:
                cur_v = int(cur_f.read_text(encoding="utf-8").strip())
                max_v = int(max_f.read_text(encoding="utf-8").strip())
                if max_v <= 0:
                    continue
                step = max(1, int(round(max_v * (abs(delta_pct) / 100.0))))
                new_v = min(max_v, cur_v + step) if delta_pct > 0 else max(max(1, int(max_v * 0.05)), cur_v - step)
                cur_f.write_text(str(new_v), encoding="utf-8")
                pct = int(round((new_v / max_v) * 100))
                return True, f"Brillo ajustado al {pct}%."
            except (OSError, ValueError):
                continue
    if shutil.which("xbacklight"):
        arg = f"+{abs(delta_pct)}" if delta_pct > 0 else f"-{abs(delta_pct)}"
        flag = "-inc" if delta_pct > 0 else "-dec"
        proc = subprocess.run(["xbacklight", flag, arg.lstrip("+-")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
        if proc.returncode == 0:
            return True, "Brillo de pantalla ajustado."
    if shutil.which("xfce4-power-manager-settings"):
        subprocess.Popen(["xfce4-power-manager-settings"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True, "Abriendo Configuración de Energía (también podés usar las teclas Fn de brillo)."
    return False, "Usá las teclas Fn de brillo de tu notebook o Configuración de Energía."


def apply_hardware_action(action: str, value: int | None = None) -> tuple[bool, str]:
    if action == "touchpad_toggle":
        bin_path = shutil.which("toggle-touchpad")
        if bin_path:
            subprocess.Popen([bin_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, "Touchpad alternado."
        return False, "Ejecutable toggle-touchpad no encontrado."

    if action in ("vol_set", "vol_up", "vol_down", "vol_mute"):
        if shutil.which("wpctl"):
            if action == "vol_mute":
                subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], check=False, timeout=2)
                return True, "Audio silenciado / reactivado."
            if action == "vol_set" and value is not None:
                v = max(0, min(100, value)) / 100.0
                subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v:.2f}"], check=False, timeout=2)
                return True, f"Volumen fijado en {max(0, min(100, value))}%."
            delta = "10%+" if action == "vol_up" else "10%-"
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", delta], check=False, timeout=2)
            return True, "Volumen ajustado."
        if shutil.which("pactl"):
            if action == "vol_mute":
                subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], check=False, timeout=2)
                return True, "Audio silenciado / reactivado."
            arg = f"{max(0, min(100, value or 50))}%" if action == "vol_set" else ("+10%" if action == "vol_up" else "-10%")
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", arg], check=False, timeout=2)
            return True, f"Volumen ajustado ({arg})."
        return False, "Controlador de audio (wpctl/pactl) no disponible."

    if action in ("bt_on", "bt_off"):
        if shutil.which("bluetoothctl"):
            state = "on" if action == "bt_on" else "off"
            subprocess.run(["bluetoothctl", "power", state], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=3)
            return True, f"Bluetooth {'encendido' if action == 'bt_on' else 'apagado'}."
        return False, "bluetoothctl no disponible."

    if action in ("wifi_on", "wifi_off"):
        if shutil.which("nmcli"):
            state = "on" if action == "wifi_on" else "off"
            subprocess.run(["nmcli", "radio", "wifi", state], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=3)
            return True, f"Wi-Fi {'encendido' if action == 'wifi_on' else 'apagado'}."
        return False, "nmcli no disponible."

    if action == "brightness_up":
        return _adjust_sysfs_brightness(15)
    if action == "brightness_down":
        return _adjust_sysfs_brightness(-15)

    return False, "Acción de hardware no reconocida."


# ---------------------------------------------------------------------------
# 5. Notas rápidas, contraseñas, temporizador, texto, hunspell y resumen
# ---------------------------------------------------------------------------

def _notes_file_path(home_dir: Path | None = None, for_write: bool = False) -> Path:
    home = resolve_user_home(home_dir)
    for d in ("Documentos", "Documents"):
        cand = home / d / "Notas_rapidas.txt"
        if cand.is_file():
            return cand
    docs_dir = home / "Documentos" if (home / "Documentos").is_dir() else (home / "Documents" if (home / "Documents").is_dir() else home / "Documentos")
    if for_write:
        docs_dir.mkdir(parents=True, exist_ok=True)
    return docs_dir / "Notas_rapidas.txt"


def append_quick_note(note_text: str, home_dir: Path | None = None) -> Path:
    notes_file = _notes_file_path(home_dir, for_write=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    line = f"[{stamp}] {note_text.strip()}\n"
    with notes_file.open("a", encoding="utf-8") as fh:
        fh.write(line)
    return notes_file


def read_quick_notes(home_dir: Path | None = None, limit: int = 15) -> list[str]:
    p = _notes_file_path(home_dir, for_write=False)
    if p.is_file():
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        return list(reversed(lines[-limit:]))
    return []


def search_quick_notes(term: str, home_dir: Path | None = None) -> list[str]:
    t_norm = normalize_text(term)
    all_notes = read_quick_notes(home_dir, limit=200)
    return [ln for ln in all_notes if t_norm in normalize_text(ln)]


def delete_quick_note(index_1based: int, home_dir: Path | None = None) -> tuple[bool, str]:
    """Elimina la nota #N según el orden mostrado por `read_quick_notes` (1 = más reciente)."""
    p = _notes_file_path(home_dir, for_write=False)
    if not p.is_file():
        return False, "No hay archivo de notas todavía."
    lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    if index_1based < 1 or index_1based > len(lines):
        return False, f"No existe la nota #{index_1based} (hay {len(lines)} nota(s))."
    remove_idx = len(lines) - index_1based
    removed = lines.pop(remove_idx)
    p.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")
    return True, f"Nota #{index_1based} eliminada: {removed}"


def generate_passwords_result() -> AssistantResult:
    """Genera 3 contraseñas seguras usando `secrets` (CSPRNG)."""
    alpha_std = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%-_"
    alpha_strong = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()-_=+"
    pw_16 = "".join(secrets.choice(alpha_std) for _ in range(16))
    pw_20 = "".join(secrets.choice(alpha_strong) for _ in range(20))
    words = [secrets.choice(_MEMORABLE_WORDS_ES) for _ in range(4)]
    phrase = "-".join(words) + f"-{secrets.randbelow(90) + 10}"
    items = [
        {"title": f"Fuerte (16 car.): {pw_16}", "subtitle": "Doble clic para copiar", "action_kind": "copy_text", "action_payload": {"text": pw_16}},
        {"title": f"Máxima (20 car.): {pw_20}", "subtitle": "Doble clic para copiar", "action_kind": "copy_text", "action_payload": {"text": pw_20}},
        {"title": f"Memorable: {phrase}", "subtitle": "4 palabras + número (doble clic para copiar)", "action_kind": "copy_text", "action_payload": {"text": phrase}},
    ]
    return AssistantResult(
        title="Generador de contraseñas seguras (offline)",
        summary="Generadas localmente con secrets (sin internet ni historial). Guardalas en KeePassXC.",
        intent="password_gen",
        items=items,
        actions=[
            ActionButton("Copiar fuerte (16)", "copy_text", {"text": pw_16}),
            ActionButton("Copiar memorable", "copy_text", {"text": phrase}),
            ActionButton("Abrir KeePassXC", "run_cmd", {"cmd": ["keepassxc"]}),
        ],
    )


def parse_timer_request(raw: str) -> AssistantResult | None:
    """Interpreta 'temporizador 10 min', 'alarma en 5 minutos sacar pan', 'avisame en 30 seg'."""
    norm = normalize_text(raw)
    m = re.search(
        r"(?:temporizador|cronometro|alarma|avisame|avisa|recordame|recordar)\s+(?:en\s+|de\s+|por\s+)?(\d+(?:[.,]\d+)?)\s*(s|seg|segundo|segundos|m|min|minuto|minutos|h|hr|hora|horas)\b(?:\s+(.+))?",
        norm,
    )
    if not m:
        return None
    amount = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    mult = 1 if unit.startswith("s") else (60 if unit.startswith("m") else 3600)
    seconds = int(round(amount * mult))
    seconds = max(5, min(86400, seconds))
    label = (m.group(3) or "Tiempo cumplido").strip()[:80]
    if seconds < 60:
        human = f"{seconds} seg"
    elif seconds < 3600:
        mins, s_rem = divmod(seconds, 60)
        human = f"{mins} min" + (f" {s_rem} s" if s_rem else "")
    else:
        hrs, rem = divmod(seconds, 3600)
        mins = rem // 60
        human = f"{hrs} h" + (f" {mins} min" if mins else "")
    return AssistantResult(
        title=f"Temporizador: {human}",
        summary=f"Listo para avisarte con una notificación en {human}: «{label}». No consume memoria ni deja daemon.",
        intent="timer",
        items=[{"title": f"Duración: {human} ({seconds} s)", "subtitle": f"Mensaje: {label}"}],
        actions=[ActionButton(f"Iniciar temporizador ({human})", "start_timer", {"seconds": seconds, "label": label})],
    )


def text_transform_result(raw: str) -> AssistantResult | None:
    """Contar palabras/caracteres o convertir texto a mayúsculas/minúsculas."""
    m_count = re.match(r"^(?:contar\s+palabras|cuantas\s+palabras\s+tiene)\s*[:\-]?\s*(.+)$", raw.strip(), flags=re.IGNORECASE)
    if m_count:
        txt = m_count.group(1).strip()
        words = len(txt.split())
        chars = len(txt)
        chars_ns = len(re.sub(r"\s+", "", txt))
        return AssistantResult(
            title="Contador de palabras y caracteres",
            summary=f"{words} palabra(s)  •  {chars} caracteres ({chars_ns} sin espacios).",
            intent="text_tool",
            items=[{"title": f"Palabras: {words}", "subtitle": f"Caracteres: {chars} | Sin espacios: {chars_ns}"}],
        )

    m_upper = re.match(r"^(?:pasar\s+a\s+mayusculas|a\s+mayusculas|mayusculas)\s*[:\-]?\s*(.+)$", raw.strip(), flags=re.IGNORECASE)
    if m_upper:
        out = m_upper.group(1).strip().upper()
        return AssistantResult(
            title="Texto en MAYÚSCULAS",
            summary=out,
            intent="text_tool",
            actions=[ActionButton("Copiar texto", "copy_text", {"text": out})],
        )

    m_lower = re.match(r"^(?:pasar\s+a\s+minusculas|a\s+minusculas|minusculas)\s*[:\-]?\s*(.+)$", raw.strip(), flags=re.IGNORECASE)
    if m_lower:
        out = m_lower.group(1).strip().lower()
        return AssistantResult(
            title="Texto en minúsculas",
            summary=out,
            intent="text_tool",
            actions=[ActionButton("Copiar texto", "copy_text", {"text": out})],
        )
    return None


def spellcheck_with_hunspell(text: str) -> AssistantResult:
    if not shutil.which("hunspell"):
        return AssistantResult(
            title="Corrector ortográfico offline",
            summary="El paquete hunspell no está disponible en este entorno (se instala en Fase 3).",
            intent="spell",
        )
    dict_arg = "es_AR"
    proc_list = subprocess.run(["hunspell", "-D"], capture_output=True, text=True, check=False, timeout=2)
    avail = proc_list.stdout + proc_list.stderr
    for cand in ("es_AR", "es_ES", "es_ANY", "en_US"):
        if cand in avail:
            dict_arg = cand
            break

    proc = subprocess.run(
        ["hunspell", "-d", dict_arg, "-a"],
        input=text + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=3,
    )
    items = []
    for line in proc.stdout.splitlines():
        if line.startswith("& "):
            header, suggs = line[2:].split(":", 1)
            word = header.split()[0]
            items.append({"title": f"Posible error: \"{word}\"", "subtitle": f"Sugerencias: {suggs.strip()}"})
        elif line.startswith("# "):
            word = line[2:].split()[0]
            items.append({"title": f"Palabra desconocida: \"{word}\"", "subtitle": "Sin sugerencias cercanas"})

    summary = (
        f"Revisado con diccionario {dict_arg}: todo correcto."
        if not items
        else f"Revisado con diccionario {dict_arg}: {len(items)} observación(es)."
    )
    return AssistantResult(title="Corrector ortográfico offline", summary=summary, intent="spell", items=items)


def summarize_text_extractive(text: str, max_sentences: int = 5) -> tuple[list[str], int]:
    """Resumen extractivo liviano por frecuencia de términos con deduplicación."""
    clean = re.sub(r"\s+", " ", text).strip()
    words_total = len(clean.split())
    if not clean:
        return [], 0

    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if len(s.strip()) >= 25]
    if not raw_sentences:
        return [clean[:240]], words_total
    if len(raw_sentences) <= max_sentences:
        return raw_sentences, words_total

    freq: Counter[str] = Counter()
    for sent in raw_sentences:
        for tok in tokenize(sent):
            if tok not in STOPWORDS_ES and len(tok) >= 3:
                freq[tok] += 1
    if not freq:
        return raw_sentences[:max_sentences], words_total

    max_f = max(freq.values())
    scored: list[tuple[float, int, str]] = []
    for idx, sent in enumerate(raw_sentences):
        toks = [t for t in tokenize(sent) if t not in STOPWORDS_ES and len(t) >= 3]
        if not toks:
            continue
        score = sum(freq[t] / max_f for t in toks) / math.sqrt(len(toks))
        if idx < 2:
            score *= 1.15
        scored.append((score, idx, sent))

    picked: list[tuple[int, str]] = []
    picked_sets: list[set[str]] = []
    for _sc, idx, sent in sorted(scored, key=lambda x: x[0], reverse=True):
        s_words = {t for t in tokenize(sent) if t not in STOPWORDS_ES and len(t) >= 3}
        if s_words and any(len(s_words & prev) / max(1, len(s_words | prev)) > 0.72 for prev in picked_sets):
            continue
        picked.append((idx, sent))
        picked_sets.append(s_words)
        if len(picked) >= max_sentences:
            break

    top_ordered = [s for _idx, s in sorted(picked, key=lambda x: x[0])]
    return top_ordered, words_total


def _top_keywords(text: str, limit: int = 5) -> list[str]:
    freq: Counter[str] = Counter()
    for tok in tokenize(text):
        if tok not in STOPWORDS_ES and len(tok) >= 4 and tok.isalpha():
            freq[tok] += 1
    return [w for w, _c in freq.most_common(limit)]


def find_summarize_candidates(name_hint: str, home_dir: Path | None = None, limit: int = 8) -> list[Path]:
    """Busca documentos resumibles que coincidan por nombre dentro de $HOME."""
    home = resolve_user_home(home_dir)
    hint_norm = normalize_text(name_hint).strip()
    if not hint_norm:
        return []
    hits: list[tuple[float, float, Path]] = []
    for fpath, st in _iter_user_files(home, max_entries=12000):
        if fpath.suffix.lower() not in SUMMARIZABLE_EXTS:
            continue
        fn_norm = normalize_text(fpath.name)
        if hint_norm in fn_norm:
            hits.append((1.0, st.st_mtime, fpath))
        else:
            r = difflib.SequenceMatcher(None, hint_norm, normalize_text(fpath.stem)).ratio()
            if r >= 0.70:
                hits.append((r, st.st_mtime, fpath))
    hits.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [p for _r, _mt, p in hits[:limit]]


def summarize_document_file(path: Path) -> AssistantResult:
    if not path.is_file():
        return AssistantResult(title="Resumir documento", summary=f"No se encontró el archivo: {path}", intent="summarize")

    ext = path.suffix.lower()
    raw_text = ""
    if ext == ".pdf":
        if shutil.which("pdftotext"):
            proc = subprocess.run(
                ["pdftotext", "-q", str(path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=6,
            )
            raw_text = proc.stdout
        else:
            return AssistantResult(
                title="Resumir PDF",
                summary="Se necesita pdftotext (poppler-utils) para leer PDFs desde el asistente.",
                intent="summarize",
            )
    elif ext in OFFICE_ZIP_EXTS:
        try:
            raw_text = _extract_office_zip_text(path)[:200_000]
        except (OSError, zipfile.BadZipFile) as exc:
            return AssistantResult(title="Resumir documento", summary=f"No se pudo leer {path.name}: {exc}", intent="summarize")
    else:
        raw_text = path.read_text(encoding="utf-8", errors="replace")[:200_000]

    sentences, word_count = summarize_text_extractive(raw_text, max_sentences=5)
    read_mins = max(1, round(word_count / 200)) if word_count else 0
    kws = _top_keywords(raw_text, limit=5)
    kw_txt = f" Temas: {', '.join(kws)}." if kws else ""
    items = [{"title": f"Punto {i}", "subtitle": sent} for i, sent in enumerate(sentences, start=1)]
    return AssistantResult(
        title=f"Resumen extractivo: {path.name}",
        summary=f"~{word_count} palabras ({read_mins} min lectura). Extracto de {len(sentences)} ideas clave.{kw_txt}",
        intent="summarize",
        items=items,
        actions=[ActionButton("Abrir documento", "open_path", {"path": str(path)})],
    )


# ---------------------------------------------------------------------------
# 6. Integraciones perezosas: Calendario Hebreo y Lista Blanca LockSuite
# ---------------------------------------------------------------------------

def _load_hebrew_calendar_module():
    if "calendario_hebreo" in sys.modules:
        return sys.modules["calendario_hebreo"]
    if "calendario_hebreo_dyn" in sys.modules:
        return sys.modules["calendario_hebreo_dyn"]
    candidates = [
        _CORE_DIR / "calendario_hebreo.py",
        Path("/usr/local/bin/calendario-hebreo"),
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                spec = importlib.util.spec_from_file_location("calendario_hebreo_dyn", str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[spec.name] = mod
                    spec.loader.exec_module(mod)
                    return mod
            except Exception:
                continue
    return None


def _get_hebrew_day_details(target_date: date) -> tuple[str, list[dict[str, Any]]] | None:
    mod = _load_hebrew_calendar_module()
    if mod is None:
        return None
    hd = mod.gregorian_to_hebrew(target_date)
    parasha = mod.get_parasha_for_shabbat(target_date)
    hols = mod.get_jewish_holidays(target_date)
    cname, lat, lon, tz_std, c_mins = mod.detect_default_coords()
    tz = mod.resolve_tz_hours(cname, target_date, tz_std)
    zlist = list(mod.compute_zmanim_list(target_date, lat=lat, lon=lon, tz_hours=tz, candle_mins=c_mins))
    zmap = dict(zlist)
    shkia = zmap.get("Shkiá (Puesta del sol)", "--:--")
    summary = (
        f"{target_date.strftime('%d/%m/%Y')}: {hd.format_es()} ({hd.format_he()}) · "
        f"Parashá: {parasha} · Shkiá ({cname}): {shkia}"
    )
    items: list[dict[str, Any]] = [
        {"title": f"Fecha hebrea: {hd.format_es()}", "subtitle": hd.format_he()},
        {"title": f"Parashá de la semana: {parasha}", "subtitle": " · ".join(hols) if hols else "Día regular"},
    ]
    for zname, ztime in zlist:
        items.append({"title": f"{zname}: {ztime}", "subtitle": cname})
    return summary, items


def _get_today_hebrew_summary() -> tuple[str, list[dict[str, Any]]] | None:
    return _get_hebrew_day_details(date.today())


def _get_next_shabbat_summary(ref_date: date | None = None) -> tuple[str, list[dict[str, Any]]] | None:
    mod = _load_hebrew_calendar_module()
    if mod is None:
        return None
    ref = ref_date or date.today()
    # weekday(): lun=0 ... vie=4, sáb=5, dom=6
    days_to_fri = (4 - ref.weekday()) % 7
    fri = ref + timedelta(days=days_to_fri)
    sat = fri + timedelta(days=1)
    cname, lat, lon, tz_std, c_mins = mod.detect_default_coords()
    tz_f = mod.resolve_tz_hours(cname, fri, tz_std)
    tz_s = mod.resolve_tz_hours(cname, sat, tz_std)
    z_fri = dict(mod.compute_zmanim_list(fri, lat=lat, lon=lon, tz_hours=tz_f, candle_mins=c_mins))
    z_sat = dict(mod.compute_zmanim_list(sat, lat=lat, lon=lon, tz_hours=tz_s, candle_mins=c_mins))
    velas = z_fri.get(f"Encendido de velas (-{c_mins} min)", z_fri.get("Shkiá (Puesta del sol)", "--:--"))
    for k, v in z_fri.items():
        if "velas" in k.lower():
            velas = v
            break
    shkia_fri = z_fri.get("Shkiá (Puesta del sol)", "--:--")
    havdala = z_sat.get("Tzeit HaKojavim (Salida estrellas)", "--:--")
    parasha = mod.get_parasha_for_shabbat(sat)
    summary = f"Shabat {parasha} ({sat.strftime('%d/%m/%Y')} · {cname}): Velas {velas} · Havdalá {havdala}."
    items = [
        {"title": f"Encendido de velas (Viernes {fri.strftime('%d/%m')}): {velas}", "subtitle": f"Shkiá viernes: {shkia_fri} ({cname})"},
        {"title": f"Shabat {parasha} (Sábado {sat.strftime('%d/%m/%Y')})", "subtitle": mod.gregorian_to_hebrew(sat).format_es()},
        {"title": f"Salida de Shabat / Havdalá: {havdala}", "subtitle": f"Tzeit HaKojavim ({cname})"},
    ]
    return summary, items


def _find_next_holiday(holiday_query: str, ref_date: date | None = None) -> AssistantResult | None:
    mod = _load_hebrew_calendar_module()
    if mod is None:
        return None
    ref = ref_date or date.today()
    hq = normalize_text(holiday_query)

    # Próximas fiestas generales
    if any(p in hq for p in ("proximas fiestas", "proximas festividades", "fiestas judias", "que fiestas")):
        found_items: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for off in range(0, 370):
            cur = ref + timedelta(days=off)
            hols = mod.get_jewish_holidays(cur)
            if not hols:
                continue
            base_name = re.sub(r"\s*\(Día \d+\)", "", hols[0]).strip()
            if base_name in seen_names:
                continue
            seen_names.add(base_name)
            hd = mod.gregorian_to_hebrew(cur)
            found_items.append(
                {
                    "title": f"{hols[0]} — {cur.strftime('%d/%m/%Y')} (en {off} días)",
                    "subtitle": hd.format_es(),
                }
            )
            if len(found_items) >= 6:
                break
        return AssistantResult(
            title="Próximas festividades judías",
            summary=f"Mostrando las próximas {len(found_items)} festividades desde {ref.strftime('%d/%m/%Y')}.",
            intent="hebrew_holiday",
            items=found_items,
            actions=[ActionButton("Abrir Calendario Hebreo", "run_cmd", {"cmd": ["calendario-hebreo"]})],
        )

    matched_terms: tuple[str, ...] | None = None
    for key, terms in _HOLIDAY_ALIASES.items():
        if key in hq or any(t in hq for t in terms):
            matched_terms = terms
            break
    if not matched_terms:
        return None

    matches: list[dict[str, Any]] = []
    for off in range(0, 380):
        cur = ref + timedelta(days=off)
        hols = mod.get_jewish_holidays(cur)
        for hname in hols:
            hnorm = normalize_text(hname)
            if any(t in hnorm for t in matched_terms):
                hd = mod.gregorian_to_hebrew(cur)
                when_txt = "hoy" if off == 0 else f"en {off} día(s)"
                matches.append(
                    {
                        "title": f"{hname} — {cur.strftime('%d/%m/%Y')} ({when_txt})",
                        "subtitle": hd.format_es(),
                    }
                )
                break
        if len(matches) >= 3:
            break

    if not matches:
        return None
    return AssistantResult(
        title="Próxima festividad hebrea",
        summary=matches[0]["title"] + f" ({matches[0]['subtitle']}).",
        intent="hebrew_holiday",
        items=matches,
        actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
    )


def _load_whitelist_modules():
    """Carga perezosa de whitelist_presets y whitelist_core sin consumir RAM al iniciar."""
    candidates = [
        _CORE_DIR.parent / "panel-whitelist",
        Path("/usr/local/lib/whitelist-panel"),
    ]
    for cand in candidates:
        if (cand / "whitelist_presets.py").is_file() and (cand / "whitelist_core.py").is_file():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            try:
                import whitelist_presets  # type: ignore
                import whitelist_core  # type: ignore
                return whitelist_presets, whitelist_core
            except Exception:
                continue
    return None, None


def _read_squid_list_safe(path: Path) -> list[str] | None:
    if not path.is_file():
        return None
    try:
        out: list[str] = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                out.append(s)
        return out
    except OSError:
        return None


def _host_matches_squid_regex(host: str, patterns: list[str]) -> bool:
    for pat in patterns:
        try:
            if re.search(pat, host, flags=re.IGNORECASE):
                return True
        except re.error:
            continue
    return False


def _host_matches_squid_dstdomain(host: str, entries: list[str]) -> bool:
    h = host.lower().strip(".")
    for ent in entries:
        e = ent.lower().strip()
        if not e:
            continue
        if e.startswith("."):
            bare = e[1:]
            if h == bare or h.endswith("." + bare):
                return True
        elif h == e:
            return True
    return False


def _match_preset_for_query(wp: Any, text_norm: str, domains: list[str]):
    for p in wp.SERVICE_PRESETS:
        pid_n = normalize_text(p.id).replace("-", " ")
        ptitle_n = normalize_text(p.title or p.name)
        pname_n = normalize_text(p.name)
        if domains:
            for d in domains:
                dl = d.lower()
                for pd in p.domains:
                    pdl = pd.lower().lstrip("=*.")
                    if pdl and (dl == pdl or dl.endswith("." + pdl)):
                        return p
        if p.id in text_norm or pid_n in text_norm or pname_n in text_norm:
            return p
        if ptitle_n and len(ptitle_n) >= 4 and ptitle_n in text_norm:
            return p
        # Alias cortos habituales
        short_key = p.id.replace("google-", "").replace("-", "")
        if len(short_key) >= 4 and short_key in text_norm.replace(" ", ""):
            return p
    return None


def inspect_whitelist_query(
    raw: str,
    whitelist_dir: Path = Path("/etc/whitelist"),
) -> AssistantResult | None:
    """Consulta en modo solo lectura el estado de dominios y tarjetas LockSuite."""
    wp, wc = _load_whitelist_modules()
    if wp is None or wc is None:
        return None
    pq = preprocess_query(raw)
    norm = pq.norm

    # Listar servicios disponibles / permitidos
    if any(p in norm for p in ("que paginas estan permitidas", "paginas permitidas", "servicios permitidos", "servicios de lista blanca", "listar whitelist", "listar lista blanca")):
        live_allow = _read_squid_list_safe(whitelist_dir / "domains.txt")
        live_rx = _read_squid_list_safe(whitelist_dir / "domains_regex.txt") or []
        items: list[dict[str, Any]] = []
        active_count = 0
        for p in wp.SERVICE_PRESETS:
            is_on = p.enabled_by_default
            if live_allow is not None and p.open_url:
                host_probe = re.sub(r"^https?://", "", p.open_url).split("/", 1)[0].lower()
                is_on = _host_matches_squid_dstdomain(host_probe, live_allow) or _host_matches_squid_regex(host_probe, live_rx)
            if is_on:
                active_count += 1
            badge = "✓ Permitido" if is_on else "— Desactivado"
            items.append(
                {
                    "title": f"{p.icon} {p.title or p.name}  [{badge}]",
                    "subtitle": p.description or p.open_url,
                }
            )
        src_lbl = "estado real de /etc/whitelist" if live_allow is not None else "valores de fábrica LockSuite"
        return AssistantResult(
            title="Servicios de Lista Blanca (LockSuite)",
            summary=f"{active_count} de {len(wp.SERVICE_PRESETS)} tarjetas activas (según {src_lbl}).",
            intent="whitelist_list",
            items=items,
            actions=[ActionButton("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})],
        )

    preset = _match_preset_for_query(wp, norm, pq.domains)
    host = pq.domains[0] if pq.domains else ""
    if not host and preset is not None and preset.open_url:
        host = re.sub(r"^https?://", "", preset.open_url).split("/", 1)[0].lower()
    if not host and preset is None:
        return None

    live_allow = _read_squid_list_safe(whitelist_dir / "domains.txt")
    live_allow_rx = _read_squid_list_safe(whitelist_dir / "domains_regex.txt") or []
    live_block = _read_squid_list_safe(whitelist_dir / "blocked_domains.txt")
    live_block_rx = _read_squid_list_safe(whitelist_dir / "blocked_regex.txt") or []
    have_live = live_allow is not None and live_block is not None

    kosher_blocked = bool(host and wp.is_kosher_blocked(host))
    note = wp.explain_blocked(host) if host else None

    if have_live and host:
        if _host_matches_squid_dstdomain(host, live_block or []) or _host_matches_squid_regex(host, live_block_rx):
            state_txt = "BLOQUEADO (regla fija / bloqueo)"
            allowed_live = False
        elif _host_matches_squid_dstdomain(host, live_allow or []) or _host_matches_squid_regex(host, live_allow_rx):
            state_txt = "PERMITIDO en la lista blanca activa"
            allowed_live = True
        else:
            state_txt = "BLOQUEADO por defecto (no está en la lista blanca)"
            allowed_live = False
    elif kosher_blocked:
        state_txt = "BLOQUEADO fijo (Kosher / buscador / IA)"
        allowed_live = False
    elif preset is not None:
        state_txt = "Disponible como tarjeta 1 clic" + (" (activa por defecto)" if preset.enabled_by_default else " (apagada por defecto)")
        allowed_live = bool(preset.enabled_by_default)
    else:
        state_txt = "No figura en tarjetas preconfiguradas (bloqueado por defecto)"
        allowed_live = False

    items = []
    if host:
        items.append({"title": f"Dominio: {host}", "subtitle": state_txt})
    if preset is not None:
        items.append(
            {
                "title": f"Tarjeta LockSuite: {preset.icon} {preset.title or preset.name}",
                "subtitle": preset.description or f"{len(preset.domains)} dominio(s) incluidos",
            }
        )
    if note:
        items.append({"title": "Explicación", "subtitle": note})

    actions = [ActionButton("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})]
    if allowed_live and preset is not None and preset.open_url:
        actions.append(ActionButton(f"Abrir {preset.title or preset.name}", "run_cmd", {"cmd": ["firefox-esr", preset.open_url]}))

    return AssistantResult(
        title=f"Lista Blanca: {preset.title if preset else host}",
        summary=f"Estado: {state_txt}." + (f" {note}" if note else ""),
        intent="whitelist_check",
        items=items,
        actions=actions,
    )


# ---------------------------------------------------------------------------
# 7. Acciones rápidas de herramientas de archivos, sesión y utilidades
# ---------------------------------------------------------------------------

def _file_tool_action_result(title: str, summary: str, intent: str, actions: list[ActionButton]) -> AssistantResult:
    return AssistantResult(title=title, summary=summary, intent=intent, actions=actions)


def _match_file_tool_intent(pq: ParsedQuery) -> _ScoredCandidate | None:
    norm = pq.norm
    toks = pq.canon_tokens
    rules: list[tuple[tuple[str, ...], str, str, list[ActionButton]]] = [
        (("unir pdf", "juntar pdf", "combinar pdf", "mezclar pdf"), "Unir PDFs offline", "Usá PDF Arranger para unir, reordenar o quitar páginas de varios PDFs.", [ActionButton("Abrir PDF Arranger", "run_cmd", {"cmd": ["pdfarranger"]})]),
        (("comprimir pdf", "achicar pdf", "bajar peso pdf", "pdf pesado", "reducir pdf"), "Comprimir PDF (liviano)", "Abrí Herramientas de Archivos → pestaña PDF, o hacé clic derecho en Thunar → Comprimir PDF.", [ActionButton("Abrir Herramientas PDF", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "1"]}), ActionButton("Elegir PDF...", "open_file_for_tool", {"tool": "herramientas-archivos", "tab": "1"})]),
        (("firmar pdf", "anotar pdf", "escribir pdf", "dibujar pdf", "anotar en pdf", "anotar en un pdf"), "Firmar o anotar un PDF", "Abrí Xournal++ para escribir, subrayar o firmar encima de cualquier PDF.", [ActionButton("Abrir Xournal++", "run_cmd", {"cmd": ["xournalpp"]}), ActionButton("Elegir PDF...", "open_file_for_tool", {"tool": "xournalpp"})]),
        (("proteger pdf", "quitar clave pdf", "contrasena pdf", "desbloquear pdf", "reparar pdf"), "Proteger / Reparar PDF (qpdf)", "En Herramientas de Archivos → pestaña PDF podés poner o quitar contraseña y reparar PDFs.", [ActionButton("Abrir Herramientas PDF", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "1"]})]),
        (("pdf buscable", "ocr pdf", "ocrmypdf"), "Hacer buscable un PDF escaneado", "Convertí un PDF escaneado para poder buscar y copiar texto con OCRmyPDF.", [ActionButton("Abrir Herramientas PDF", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "1"]})]),
        (("convertir word", "convertir docx", "convertir odt", "convertir epub", "convertir pdf", "pandoc"), "Conversor de documentos (Pandoc)", "Convertí entre Word (.docx), ODT, EPUB, HTML y Markdown sin internet.", [ActionButton("Abrir Conversor", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "0"]})]),
        (("arreglar texto hebreo", "windows-1255", "cp1255", "cp1252", "caracteres raros", "utf-8", "utf8"), "Corregir codificación de texto", "Pasá textos viejos Windows-1255 (hebreo) o Windows-1252 a UTF-8 limpio.", [ActionButton("Abrir Privacidad y Texto", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "3"]})]),
        (("borrar metadatos", "limpiar metadatos", "quitar gps", "quitar exif", "mat2"), "Limpiar metadatos privados (MAT2)", "Eliminá ubicación GPS, autor y datos ocultos de fotos o PDFs antes de enviarlos.", [ActionButton("Abrir Limpiador MAT2", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "3"]})]),
        (("achicar foto", "optimizar foto", "comprimir foto", "reducir foto", "achicar imagen", "optimizar imagen", "comprimir imagen"), "Optimizar y reducir fotos", "Reducí el peso de fotos JPG/PNG/WebP sin perder calidad visible.", [ActionButton("Abrir Herramientas de Imagen", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "2"]})]),
        (("extraer mp3", "extraer audio", "convertir video a audio", "sacar audio"), "Extraer audio (MP3) de un video", "En Thunar hacé clic derecho sobre el video → Convertir y Limpiar → Extraer audio (MP3).", [ActionButton("Abrir Thunar", "open_folder", {"path": "~"})]),
        (("comprimir video", "achicar video", "bajar peso video"), "Comprimir video offline", "En Thunar hacé clic derecho sobre el video → Convertir y Limpiar → Comprimir video.", [ActionButton("Abrir Thunar", "open_folder", {"path": "~"})]),
        (("comparar archivo", "comparar archivos", "comparar carpeta", "diferencias entre", "meld"), "Comparar archivos o carpetas (Meld)", "Abrí Meld para ver diferencias lado a lado entre dos textos o carpetas.", [ActionButton("Abrir Meld", "run_cmd", {"cmd": ["meld"]})]),
        (("verificar sha256", "comprobar sha256", "huella sha256", "checksum"), "Verificar integridad SHA-256", "Comprobá que una descarga coincida exactamente con su huella oficial SHA-256.", [ActionButton("Abrir Verificador SHA-256", "run_cmd", {"cmd": ["sha256-check"]})]),
        (("renombrar en lote", "renombrar varios", "renombrado masivo"), "Renombrar varios archivos a la vez", "Usá el Renombrador Masivo de Thunar para numerar o reemplazar nombres en lote.", [ActionButton("Abrir Renombrador Masivo", "run_cmd", {"cmd": ["thunar", "--bulk-rename"]})]),
        (("grabar pantalla", "grabar video pantalla", "tutorial pantalla"), "Grabar pantalla en video", "Usá SimpleScreenRecorder para grabar la pantalla o una ventana con audio en MP4.", [ActionButton("Abrir SimpleScreenRecorder", "run_cmd", {"cmd": ["simplescreenrecorder"]})]),
        (("grabar cd", "grabar dvd", "quemar cd", "quemar dvd"), "Grabar CD o DVD (Xfburn)", "Grabá discos de datos o audio con Xfburn sin servicios residentes.", [ActionButton("Abrir Xfburn", "run_cmd", {"cmd": ["xfburn"]})]),
        (("leer qr", "escanear qr", "decodificar qr"), "Leer códigos QR offline", "Decodificá un QR desde imagen, captura de pantalla o cámara web con zbar.", [ActionButton("Abrir Lector QR", "run_cmd", {"cmd": ["compartir-wifi", "--tab", "2"]})]),
    ]
    for phrases, title, summary, actions in rules:
        if any(p in norm for p in phrases):
            return _ScoredCandidate(
                score=0.91,
                intent="file_tool_action",
                label=title,
                sample_query=phrases[0],
                resolver=lambda t=title, s=summary, a=actions: _file_tool_action_result(t, s, "file_tool_action", a),
            )
    # Caso especial: OCR si piden "texto de una imagen/captura/foto"
    if any(w in toks for w in ("ocr", "extraer")) and any(w in toks for w in ("imagen", "foto", "captura", "pantalla")):
        return _ScoredCandidate(
            score=0.88,
            intent="file_tool_action",
            label="Extraer texto de pantalla (OCR)",
            sample_query="ocr pantalla",
            resolver=lambda: _file_tool_action_result(
                "Extraer texto de la pantalla (OCR offline)",
                "Presioná Win + Shift + T y seleccioná la zona: el texto se copia al portapapeles sin internet.",
                "file_tool_action",
                [ActionButton("Ejecutar OCR ahora", "run_cmd", {"cmd": ["ocr-captura", "--region"]})],
            ),
        )
    return None


# ---------------------------------------------------------------------------
# 8. Base de conocimiento local híbrida (SQLite FTS5 + léxica + difusa)
# ---------------------------------------------------------------------------

def _discover_manual_path() -> Path | None:
    candidates = [
        Path("/usr/local/share/doc/linux-liviano/MANUAL_USUARIO.md"),
        _CORE_DIR.parent / "docs" / "MANUAL_USUARIO.md",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


class LocalKnowledgeBase:
    """Índice ligero en memoria sobre 50+ recetas del sistema y MANUAL_USUARIO.md."""

    def __init__(self, manual_path: Path | None = None) -> None:
        self.entries: list[dict[str, Any]] = list(CURATED_RECIPES)
        mpath = manual_path if manual_path is not None else _discover_manual_path()
        if mpath and mpath.is_file():
            self._load_manual_sections(mpath)

        # Precomputar blobs normalizados para fallback/scoring rápido sin recomputar
        self._norm_title: list[str] = [normalize_text(e["title"]) for e in self.entries]
        self._norm_kw: list[str] = [normalize_text(e.get("keywords", "")) for e in self.entries]
        self._norm_body: list[str] = [normalize_text(e["body"]) for e in self.entries]
        self._vocab: list[str] = sorted(
            {
                tok
                for blob in (*self._norm_title, *self._norm_kw)
                for tok in re.findall(r"[a-z0-9]{4,}", blob)
            }
        )

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._fts_enabled = False
        try:
            with self._lock:
                self._conn.execute(
                    "CREATE VIRTUAL TABLE kb USING fts5(idx UNINDEXED, title, keywords, body)"
                )
                for idx, entry in enumerate(self.entries):
                    self._conn.execute(
                        "INSERT INTO kb (idx, title, keywords, body) VALUES (?, ?, ?, ?)",
                        (idx, self._norm_title[idx], self._norm_kw[idx], self._norm_body[idx]),
                    )
                self._fts_enabled = True
        except (sqlite3.OperationalError, sqlite3.ProgrammingError):
            self._fts_enabled = False

    def _load_manual_sections(self, path: Path) -> None:
        text = path.read_text(encoding="utf-8", errors="replace")
        sections = re.split(r"\n##\s+", text)
        for sec in sections[1:]:
            lines = sec.splitlines()
            if not lines:
                continue
            title = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if title and body:
                self.entries.append(
                    {
                        "id": f"manual_{len(self.entries)}",
                        "title": f"Manual: {title}",
                        "keywords": title,
                        "body": body[:900],
                        "actions": [],
                    }
                )

    def _expand_tokens(self, tokens: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for t in tokens:
            if t not in seen:
                seen.add(t)
                out.append(t)
            st = stem_es(t)
            if st != t and st not in seen:
                seen.add(st)
                out.append(st)
            if t in asistente_kb.CONCEPT_EXPANSIONS:
                for exp in asistente_kb.CONCEPT_EXPANSIONS[t]:
                    if exp not in seen:
                        seen.add(exp)
                        out.append(exp)
            # Recuperación difusa para typos no listados ("imprecsora", "pantaya", etc.)
            if len(t) >= 5 and t.isalpha() and t not in self._vocab:
                close = difflib.get_close_matches(t, self._vocab, n=1, cutoff=0.80)
                if close and close[0] not in seen:
                    seen.add(close[0])
                    out.append(close[0])
        return out

    def search(self, query: str, limit: int = 4, min_score: float = 1.0) -> list[dict[str, Any]]:
        kb_noise = STOPWORDS_ES | {
            "no", "ni", "si", "anda", "funciona", "sirve", "sale", "va", "van",
            "bien", "mal", "todo", "nada", "solo", "ahora", "otro", "otra", "vez",
            "cosa", "cosas", "poder", "saber", "quiere", "quiero", "necesito", "pasa",
        }
        pq = preprocess_query(query)
        base_tokens = [t for t in pq.canon_tokens if t not in kb_noise and len(t) >= 2]
        if not base_tokens:
            return []

        expanded = self._expand_tokens(base_tokens)
        base_set = set(base_tokens) | {stem_es(t) for t in base_tokens}
        scores: dict[int, float] = {}

        if self._fts_enabled:
            fts_terms = [f'"{t}"*' for t in expanded[:14] if t.isalnum() and len(t) >= 3]
            if fts_terms:
                fts_q = " OR ".join(fts_terms)
                try:
                    with self._lock:
                        rows = self._conn.execute(
                            "SELECT idx, bm25(kb, 4.0, 3.0, 1.0) AS rank FROM kb WHERE kb MATCH ? ORDER BY rank LIMIT ?",
                            (fts_q, max(limit * 3, 10)),
                        ).fetchall()
                    for idx, rank in rows:
                        # bm25 en SQLite es negativo (menor = mejor)
                        scores[int(idx)] = scores.get(int(idx), 0.0) + max(0.2, min(8.0, -float(rank)))
                except (sqlite3.OperationalError, sqlite3.ProgrammingError):
                    pass

        word_pats = {
            t: re.compile(rf"\b{re.escape(t)}\b") if len(t) <= 3 else None
            for t in expanded
        }

        for idx in range(len(self.entries)):
            title_b = self._norm_title[idx]
            kw_b = self._norm_kw[idx]
            body_b = self._norm_body[idx]
            lex = 0.0
            for t in expanded:
                pat = word_pats[t]
                w = 1.0 if t in base_set else 0.45
                hit_title = bool(pat.search(title_b)) if pat else (t in title_b)
                hit_kw = bool(pat.search(kw_b)) if pat else (t in kw_b)
                hit_body = bool(pat.search(body_b)) if pat else (t in body_b)
                if hit_title:
                    lex += 3.5 * w
                if hit_kw:
                    lex += 2.5 * w
                elif hit_body:
                    lex += 1.0 * w
            if lex > 0:
                if not str(self.entries[idx].get("id", "")).startswith("manual_"):
                    lex += 0.35
                scores[idx] = scores.get(idx, 0.0) + lex

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        filtered = [self.entries[idx] for idx, sc in ranked if sc >= min_score]
        return filtered[:limit]


# ---------------------------------------------------------------------------
# 9. Enrutador principal puntuado + contexto de sesión
# ---------------------------------------------------------------------------

def _shortcuts_result(query_norm: str = "") -> AssistantResult:
    lines = [ln for ln in WINDOWS_SHORTCUTS_TEXT.splitlines() if "→" in ln]
    filt = [t for t in tokenize(query_norm) if t not in STOPWORDS_ES and t not in ("atajo", "atajos", "tecla", "teclas", "teclado", "shortcut", "shortcuts", "windows")]
    if filt:
        prioritized = [ln for ln in lines if any(f in normalize_text(ln) for f in filt)]
        rest = [ln for ln in lines if ln not in prioritized]
        lines = prioritized + rest
    items = [{"title": ln.split("→", 1)[0].strip(), "subtitle": ln.split("→", 1)[1].strip()} for ln in lines]
    return AssistantResult(
        title="Atajos estilo Windows en Linux Liviano",
        summary="Atajos principales configurados para trabajar sin usar el mouse:",
        intent="shortcuts",
        items=items,
    )


def _time_now_result() -> AssistantResult:
    now = datetime.now()
    dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    txt = f"{dias[now.weekday()].capitalize()} {now.day} de {meses[now.month - 1]} de {now.year} — {now.strftime('%H:%M')}"
    return AssistantResult(
        title="Hora y fecha actual",
        summary=txt,
        intent="time_now",
        actions=[
            ActionButton("Copiar hora", "copy_text", {"text": now.strftime("%H:%M")}),
            ActionButton("Ver fecha hebrea y Zmanim", "prefill_query", {"query": "que fecha hebrea es hoy"}),
        ],
    )


def _match_open_app_candidate(pq: ParsedQuery) -> _ScoredCandidate | None:
    m_open = re.match(r"^(?:abrir|ejecutar|iniciar|lanzar)\s+(.+)$", pq.canon_text)
    if not m_open:
        return None
    target = m_open.group(1).strip()
    # Si piden abrir una carpeta conocida directo ("abrir descargas")
    folder_words = {
        "descargas": "Descargas",
        "downloads": "Descargas",
        "escritorio": "Escritorio",
        "documentos": "Documentos",
        "imagenes": "Imágenes",
        "fotos": "Imágenes",
        "videos": "Videos",
        "musica": "Música",
        "mis apps": "mis-apps",
        "mis-apps": "mis-apps",
    }
    for kw, fname in folder_words.items():
        if target == kw:
            return _ScoredCandidate(
                score=0.93,
                intent="open_app",
                label=f"Abrir carpeta {fname}",
                sample_query=pq.raw,
                resolver=lambda f=fname: AssistantResult(
                    title=f"Abrir carpeta {f}",
                    summary=f"Listo para abrir ~/{f} en el explorador Thunar.",
                    intent="open_app",
                    actions=[ActionButton(f"Abrir {f}", "open_folder", {"path": f"~/{f}"})],
                ),
            )

    best: tuple[int, str, list[str], list[list[str]]] | None = None
    for aliases, label, cmd, alts in APP_LAUNCH_ALIASES:
        for al in aliases:
            al_n = normalize_text(al)
            if al_n == target:
                best = (100, label, cmd, alts)
                break
            if al_n in target and (best is None or len(al_n) > best[0]):
                best = (len(al_n), label, cmd, alts)
        if best and best[0] == 100:
            break
    if best is None:
        return None
    _, label, cmd, alts = best
    return _ScoredCandidate(
        score=0.94,
        intent="open_app",
        label=f"Abrir {label}",
        sample_query=pq.raw,
        resolver=lambda l=label, c=cmd, a=alts: AssistantResult(
            title=f"Abrir {l}",
            summary=f"Listo para abrir {l} (0 MB en reposo hasta que lo inicies).",
            intent="open_app",
            actions=[ActionButton(f"Abrir {l}", "run_cmd", {"cmd": c, **({"alts": a} if a else {})})],
        ),
    )


class LocalAssistant:
    """Agente offline determinístico de ~0 MB en reposo con NLU puntuado y contexto."""

    def __init__(self, home_dir: Path | None = None, manual_path: Path | None = None) -> None:
        self.home_dir = resolve_user_home(home_dir)
        self.kb = LocalKnowledgeBase(manual_path=manual_path)
        self.context: dict[str, Any] = {
            "last_intent": "",
            "last_folder": self.home_dir,
            "last_items": [],
            "last_query": "",
            "last_result": None,
            "history": [],
        }

    def _remember(self, raw_query: str, res: AssistantResult) -> AssistantResult:
        self.context["last_intent"] = res.intent
        self.context["last_query"] = raw_query
        self.context["last_result"] = res
        if res.items:
            self.context["last_items"] = list(res.items)
        if raw_query:
            hist: list[str] = self.context["history"]
            if not hist or hist[-1] != raw_query:
                hist.append(raw_query)
                if len(hist) > 30:
                    del hist[0]
        return res

    def _try_contextual_followup(self, pq: ParsedQuery) -> AssistantResult | None:
        norm = pq.norm
        last_items: list[dict[str, Any]] = self.context.get("last_items") or []
        last_intent: str = self.context.get("last_intent") or ""
        last_query: str = self.context.get("last_query") or ""

        # "abrir el 1", "el 2", "resumir el 1", "copiar el 2"
        m_pick = re.fullmatch(r"(?:(abri|abrir|resumi|resumir|copia|copiar)\s+)?(?:el|la)\s+(\d{1,2})", norm)
        if m_pick and last_items:
            verb = _canonicalize_token(m_pick.group(1) or "abrir")
            idx = int(m_pick.group(2)) - 1
            if 0 <= idx < len(last_items):
                it = last_items[idx]
                path_s = it.get("path")
                if verb == "resumir" and path_s:
                    return summarize_document_file(Path(str(path_s)))
                if verb == "copiar":
                    txt = str(it.get("action_payload", {}).get("text") or path_s or it.get("title", ""))
                    return AssistantResult(
                        title=f"Elemento #{idx + 1} listo para copiar",
                        summary=txt,
                        intent="context_pick",
                        actions=[ActionButton("Copiar", "copy_text", {"text": txt})],
                    )
                if path_s:
                    return AssistantResult(
                        title=f"Abrir elemento #{idx + 1}: {Path(str(path_s)).name}",
                        summary=str(path_s),
                        intent="context_pick",
                        actions=[
                            ActionButton("Abrir archivo", "open_path", {"path": str(path_s)}),
                            ActionButton("Abrir carpeta", "open_folder", {"path": str(Path(str(path_s)).parent)}),
                        ],
                    )

        # "y en documentos", "y en escritorio", "en descargas"
        m_folder = re.fullmatch(r"(?:y\s+)?en\s+(descargas|documentos|escritorio|imagenes|fotos|videos|musica)", norm)
        if m_folder and last_intent in ("files_search", "files_heavy", "files_duplicates", "files_content", "folder_sizes"):
            new_folder = resolve_folder_alias(m_folder.group(1), self.home_dir)
            if last_intent == "files_heavy":
                return find_heavy_files(new_folder)
            if last_intent == "files_duplicates":
                return find_duplicate_files(new_folder)
            if last_intent == "folder_sizes":
                return folder_sizes_result(new_folder)
            if last_intent == "files_search":
                # Reemplazar carpeta previa en la consulta anterior
                cleaned_prev = re.sub(r"\ben\s+(?:descargas|documentos|escritorio|imagenes|fotos|videos|musica)\b", "", normalize_text(last_query)).strip()
                return search_files_smart(f"{cleaned_prev} en {m_folder.group(1)}", home_dir=self.home_dir)

        # "ahora duplicados", "ahora pesados", "ordenalos"
        if last_intent in ("files_search", "files_heavy", "files_duplicates", "folder_sizes", "organize_preview"):
            last_folder: Path = self.context.get("last_folder") or self.home_dir
            if norm in ("ahora duplicados", "y duplicados", "duplicados"):
                return find_duplicate_files(last_folder)
            if norm in ("ahora pesados", "y pesados", "mas pesados"):
                return find_heavy_files(last_folder)
            if norm in ("ordenalos", "ordenar", "ordena eso"):
                plan = build_organize_by_type_plan(last_folder)
                return AssistantResult(
                    title=f"Organizar carpeta: {last_folder.name or last_folder}",
                    summary=plan.summary,
                    intent="organize_preview",
                    items=[{"title": f"{Path(m.src).name}  {m.reason}", "subtitle": f"Destino: {m.dst}", "path": m.src} for m in plan.moves[:40]],
                    actions=([ActionButton("Aplicar ordenamiento", "apply_plan", {})] if plan.moves else []),
                    organize_plan=plan,
                )

        # "y mañana" después de consulta hebrea/zmanim
        if norm in ("y manana", "manana") and last_intent in ("hebrew_today", "hebrew_zmanim"):
            tomorrow = date.today() + timedelta(days=1)
            heb_tmr = _get_hebrew_day_details(tomorrow)
            if heb_tmr:
                return AssistantResult(
                    title="Fecha hebrea y Zmanim de mañana",
                    summary=heb_tmr[0],
                    intent="hebrew_zmanim",
                    items=heb_tmr[1],
                    actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                )
        return None

    def _build_candidates(self, pq: ParsedQuery, execute_side_effects: bool) -> list[_ScoredCandidate]:
        raw = pq.raw
        norm = pq.norm
        toks = pq.canon_tokens
        ctext = pq.canon_text
        cands: list[_ScoredCandidate] = []

        # 1. Notas rápidas (guardas estrictas contra "anotar en pdf", "recordar contraseña", etc.)
        is_pdf_annot = any(w in toks for w in ("pdf", "imagen", "foto", "pagina", "documento"))
        is_timer_like = bool(re.search(r"\ben\s+\d+(?:[.,]\d+)?\s*(?:s|seg|segundo|segundos|m|min|minuto|minutos|h|hr|hora|horas)\b", norm))
        is_pwd_context = "contrasena" in toks and norm.startswith("recordar")
        if (
            not is_pdf_annot
            and not is_timer_like
            and not is_pwd_context
            and re.match(r"^(?:anota|anotar|anotame|nota:|nota|recorda|recordar|recordame)\s+", norm)
        ):
            content = re.sub(r"^(?:anota|anotar|anotame|nota:|nota|recorda|recordar|recordame)\s+", "", raw, flags=re.IGNORECASE).strip()
            if content:
                def _do_note_add(c: str = content) -> AssistantResult:
                    note_path = append_quick_note(c, self.home_dir)
                    return AssistantResult(
                        title="Nota guardada",
                        summary=f"Se agregó en {note_path}: \"{c}\"",
                        intent="note_add",
                        actions=[
                            ActionButton("Abrir Notas_rapidas.txt", "open_path", {"path": str(note_path)}),
                            ActionButton("Ver últimas notas", "prefill_query", {"query": "ver mis notas"}),
                        ],
                    )
                cands.append(_ScoredCandidate(0.95, "note_add", "Guardar nota", raw, _do_note_add))

        m_note_del = re.match(r"^(?:borrar|eliminar)\s+nota\s+#?(\d{1,3})$", ctext)
        if m_note_del:
            idx_n = int(m_note_del.group(1))
            def _do_note_del(n: int = idx_n) -> AssistantResult:
                notes = read_quick_notes(self.home_dir, limit=100)
                preview = notes[n - 1] if 1 <= n <= len(notes) else f"Nota #{n}"
                if execute_side_effects:
                    _ok, msg = delete_quick_note(n, self.home_dir)
                    return AssistantResult(title="Borrar nota", summary=msg, intent="note_delete")
                return AssistantResult(
                    title=f"¿Eliminar nota #{n}?",
                    summary=preview,
                    intent="note_delete",
                    actions=[ActionButton(f"Confirmar borrado #{n}", "delete_note", {"index": n})] if 1 <= n <= len(notes) else [],
                )
            cands.append(_ScoredCandidate(0.96, "note_delete", "Borrar nota", raw, _do_note_del))

        m_note_search = re.match(r"^buscar\s+en\s+(?:mis\s+)?notas\s+(.+)$", ctext)
        if m_note_search:
            term = m_note_search.group(1).strip()
            def _do_note_search(t: str = term) -> AssistantResult:
                hits = search_quick_notes(t, self.home_dir)
                return AssistantResult(
                    title=f"Búsqueda en notas: \"{t}\"",
                    summary=f"{len(hits)} coincidencia(s)." if hits else f"No apareció \"{t}\" en tus notas.",
                    intent="note_list",
                    items=[{"title": ln, "subtitle": "Nota rápida"} for ln in hits[:20]],
                )
            cands.append(_ScoredCandidate(0.94, "note_list", "Buscar en notas", raw, _do_note_search))

        if fuzzy_has_any(toks, norm, ("ver notas", "mis notas", "notas rapidas", "leer notas")):
            def _do_note_list() -> AssistantResult:
                notes = read_quick_notes(self.home_dir)
                items = [{"title": f"{i}. {ln}", "subtitle": "Nota rápida"} for i, ln in enumerate(notes, start=1)]
                return AssistantResult(
                    title="Tus notas rápidas",
                    summary=f"Mostrando {len(items)} nota(s) recientes." if items else "Todavía no guardaste notas rápidas.",
                    intent="note_list",
                    items=items,
                )
            cands.append(_ScoredCandidate(0.93, "note_list", "Ver mis notas", "ver mis notas", _do_note_list))

        # 2. Calculadora, finanzas, conversiones y fechas
        calc_res = try_calc_or_convert(raw)
        if calc_res is not None:
            cands.append(_ScoredCandidate(0.96, "calc", "Calculadora", raw, lambda r=calc_res: r))

        # 3. Generador de contraseñas seguras
        if any(p in norm for p in ("generar contrasena", "crear contrasena", "contrasena segura", "generar clave", "clave segura", "crear clave", "generar password", "password seguro")) or (
            any(w in toks for w in ("generar", "crear", "inventar")) and "contrasena" in toks
        ):
            cands.append(_ScoredCandidate(0.94, "password_gen", "Generar contraseña", "generar contrasena segura", generate_passwords_result))

        # 4. Temporizador
        timer_res = parse_timer_request(raw)
        if timer_res is not None:
            cands.append(_ScoredCandidate(0.94, "timer", "Temporizador", raw, lambda r=timer_res: r))

        # 5. Transformación y conteo de texto
        txt_res = text_transform_result(raw)
        if txt_res is not None:
            cands.append(_ScoredCandidate(0.93, "text_tool", "Herramienta de texto", raw, lambda r=txt_res: r))

        # 6. Corrector ortográfico
        m_spell = re.match(r"^(?:como se escribe|corregi|corregir|ortografia)\s+(.+)$", norm)
        if m_spell:
            cands.append(_ScoredCandidate(0.92, "spell", "Corrector ortográfico", raw, lambda s=m_spell.group(1): spellcheck_with_hunspell(s)))

        # 7. Resumen de documento (ruta explícita, nombre o selector)
        if fuzzy_has_any(toks, norm, ("resumi", "resumir", "resumen")):
            def _do_summarize() -> AssistantResult:
                m_path = re.search(
                    r"((?:~/|/|[A-Za-z]:[/\\])[^\n]+?\.[A-Za-z0-9]{2,5}|[^\s]+?\.(?:pdf|txt|md|csv|log|docx|odt|epub|xlsx|pptx))\b",
                    raw,
                    flags=re.IGNORECASE,
                )
                if m_path:
                    cand_str = m_path.group(1).strip("\"' ")
                    target = Path(cand_str)
                    if cand_str.startswith("~/"):
                        target = self.home_dir / cand_str[2:]
                    elif not target.is_absolute():
                        target = self.home_dir / cand_str
                    return summarize_document_file(target)
                # Intentar resolver por nombre aproximado en $HOME
                hint = re.sub(r"^(?:resumi|resumir|resumen|resumime)\s+(?:el|la|un|una|mi|archivo|documento)?\s*", "", norm).strip()
                if hint and len(hint) >= 3:
                    hits = find_summarize_candidates(hint, self.home_dir)
                    if len(hits) == 1:
                        return summarize_document_file(hits[0])
                    if len(hits) > 1:
                        return AssistantResult(
                            title=f"Elegí qué documento resumir ({len(hits)})",
                            summary=f"Encontré varios archivos parecidos a «{hint}». Doble clic para resumir.",
                            intent="summarize_prompt",
                            items=[
                                {
                                    "title": p.name,
                                    "subtitle": str(p.parent),
                                    "path": str(p),
                                    "action_kind": "summarize_path",
                                    "action_payload": {"path": str(p)},
                                }
                                for p in hits
                            ],
                            actions=[ActionButton("Elegir otro archivo...", "summarize_file", {})],
                        )
                return AssistantResult(
                    title="Resumir un documento (TXT, MD, Word/ODT o PDF)",
                    summary="Elegí un documento desde tu carpeta personal para generar un resumen extractivo 100% offline.",
                    intent="summarize_prompt",
                    actions=[ActionButton("Elegir documento para resumir", "summarize_file", {})],
                )
            cands.append(_ScoredCandidate(0.92, "summarize", "Resumir documento", raw, _do_summarize))

        # 8. Deshacer último ordenamiento
        if fuzzy_has_any(toks, norm, ("deshacer", "revertir", "volver atras")):
            def _do_undo() -> AssistantResult:
                undo_p = default_undo_path(self.home_dir)
                if execute_side_effects:
                    restored, errs = undo_last_organize(undo_p)
                    return AssistantResult(
                        title="Deshacer ordenamiento",
                        summary=f"Restaurados {restored} archivo(s)." + (f" Observaciones: {'; '.join(errs)}" if errs else ""),
                        intent="undo",
                    )
                return AssistantResult(
                    title="Deshacer último ordenamiento",
                    summary=(
                        "Hay un ordenamiento reciente listo para revertirse."
                        if undo_p.is_file()
                        else "No hay ningún ordenamiento reciente guardado para deshacer."
                    ),
                    intent="undo",
                    actions=([ActionButton("Deshacer ahora", "undo_organize", {})] if undo_p.is_file() else []),
                )
            cands.append(_ScoredCandidate(0.92, "undo", "Deshacer", "deshacer", _do_undo))

        # 9. Limpieza segura de usuario
        if fuzzy_has_any(toks, norm, ("limpiar temporales", "liberar espacio", "limpiar cache", "vaciar papelera", "limpiar miniaturas")):
            def _do_clean() -> AssistantResult:
                total_b, total_f, breakdown = inspect_user_cleanable(self.home_dir)
                items = [{"title": k, "subtitle": format_size(v)} for k, v in breakdown.items()]
                return AssistantResult(
                    title="Limpieza segura de usuario",
                    summary=f"Se pueden liberar {format_size(total_b)} ({total_f} archivos de miniaturas/papelera) sin afectar tus documentos.",
                    intent="clean_user",
                    items=items,
                    actions=[
                        ActionButton(f"Limpiar {format_size(total_b)} ahora", "clean_user_cache", {}),
                        ActionButton("Limpieza avanzada (root)", "run_cmd", {"cmd": ["estado-sistema"]}),
                    ],
                )
            cands.append(_ScoredCandidate(0.90, "clean_user", "Limpiar caché", "limpiar temporales", _do_clean))

        # 10. Ordenamiento de carpetas (siempre con vista previa)
        single_ext_organize = (
            ("juntar" in toks or "agrupar" in toks or "ordenar" in toks)
            and any(w in toks for w in ("todos", "todas"))
            and bool(_extract_type_extensions(toks))
            and not any(p in norm for p in ("unir pdf", "juntar pdf", "combinar pdf"))
        )
        if fuzzy_has_any(toks, norm, ("ordenar", "organizar", "clasificar", "agrupar", "archivar")) or single_ext_organize:
            if not any(p in norm for p in ("ordenar pdf", "pdfarranger")):
                def _do_organize() -> AssistantResult:
                    folder = resolve_organize_default_folder(raw, self.home_dir)
                    self.context["last_folder"] = folder
                    exts_sel = _extract_type_extensions(toks)
                    if any(w in toks for w in ("foto", "fotos", "imagen", "imagenes")) and any(w in toks for w in ("ano", "anos", "mes", "fecha", "fechas")):
                        plan = build_organize_photos_plan(folder)
                    elif any(w in toks for w in ("viejo", "viejos", "antiguo", "antiguos", "archivar")):
                        m_days = re.search(r"(\d{1,3})\s*dias?", norm)
                        min_days = int(m_days.group(1)) if m_days else 30
                        plan = build_archive_old_plan(folder, min_age_days=min_days)
                    elif single_ext_organize and exts_sel:
                        grp = "PDFs" if ".pdf" in exts_sel else f"Archivos_{exts_sel[0].lstrip('.').upper()}"
                        plan = build_organize_single_type_plan(folder, exts_sel, grp)
                    else:
                        plan = build_organize_by_type_plan(folder)

                    items = [
                        {"title": f"{Path(m.src).name}  {m.reason}", "subtitle": f"Destino: {m.dst}", "path": m.src}
                        for m in plan.moves[:40]
                    ]
                    actions = [ActionButton("Aplicar ordenamiento", "apply_plan", {})] if plan.moves else []
                    if default_undo_path(self.home_dir).is_file():
                        actions.append(ActionButton("Deshacer último orden", "undo_organize", {}))
                    return AssistantResult(
                        title=f"Organizar carpeta: {folder.name or folder}",
                        summary=plan.summary,
                        intent="organize_preview",
                        items=items,
                        actions=actions,
                        organize_plan=plan,
                    )
                cands.append(_ScoredCandidate(0.89, "organize_preview", "Ordenar carpeta", "ordenar descargas", _do_organize))

        # 11. Apariencia XFCE (guarda anti-falso-positivo: "pantalla muy oscura" != modo oscuro)
        is_screen_brightness_complaint = "pantalla" in toks and any(w in toks for w in ("oscura", "oscuro", "apagada")) and "modo" not in toks and "tema" not in toks
        if not is_screen_brightness_complaint and (
            fuzzy_has_any(toks, norm, ("modo oscuro", "tema oscuro", "dark mode"))
            or ("oscuro" in toks and any(w in toks for w in ("modo", "tema", "poner", "cambiar", "usar", "activar", "apariencia")))
        ):
            def _do_dark() -> AssistantResult:
                msg = apply_xfce_theme(True)[1] if execute_side_effects else "Listo para cambiar ventanas, barra e íconos a Modo Oscuro (Arc-Dark)."
                return AssistantResult(
                    title="Apariencia: Modo Oscuro",
                    summary=msg,
                    intent="theme_dark",
                    actions=[
                        ActionButton("Aplicar Modo Oscuro", "set_theme", {"dark": True}),
                        ActionButton("Volver a Modo Claro", "set_theme", {"dark": False}),
                    ],
                )
            cands.append(_ScoredCandidate(0.92, "theme_dark", "Modo Oscuro", "modo oscuro", _do_dark))

        if fuzzy_has_any(toks, norm, ("modo claro", "tema claro", "light mode")) or (
            "claro" in toks and any(w in toks for w in ("modo", "tema", "poner", "cambiar", "volver", "apariencia"))
        ):
            def _do_light() -> AssistantResult:
                msg = apply_xfce_theme(False)[1] if execute_side_effects else "Listo para cambiar ventanas, barra e íconos a Modo Claro (Arc)."
                return AssistantResult(
                    title="Apariencia: Modo Claro",
                    summary=msg,
                    intent="theme_light",
                    actions=[
                        ActionButton("Aplicar Modo Claro", "set_theme", {"dark": False}),
                        ActionButton("Cambiar a Modo Oscuro", "set_theme", {"dark": True}),
                    ],
                )
            cands.append(_ScoredCandidate(0.92, "theme_light", "Modo Claro", "modo claro", _do_light))

        # Tamaño de letra/escala (guarda: "archivos de texto" NO es text_scale)
        is_text_file_query = any(w in toks for w in ("archivo", "archivos", "buscar", "contar"))
        has_scale_mod = any(w in toks for w in ("grande", "agrandar", "chica", "chico", "aumentar", "achicar", "tamano", "normal", "dpi", "extra"))
        if not is_text_file_query and (
            fuzzy_has_any(toks, norm, ("letra", "fuente", "icono", "iconos", "escala", "dpi"))
            or ("texto" in toks and has_scale_mod)
        ) and not any(w in toks for w in ("ocr", "imagen", "foto", "captura", "hebreo", "codificacion")):
            want_xl = "extra" in toks
            want_large = any(w in toks for w in ("grande", "agrandar", "chica", "chico", "aumentar"))
            def _do_scale(xl: bool = want_xl, lg: bool = want_large) -> AssistantResult:
                btns = [
                    ActionButton("Letra Grande (114 DPI)", "set_text_scale", {"mode": "large"}),
                    ActionButton("Letra Extra Grande (124 DPI)", "set_text_scale", {"mode": "xlarge"}),
                    ActionButton("Tamaño Normal (96 DPI)", "set_text_scale", {"mode": "normal"}),
                ]
                if xl:
                    btns = [btns[1], btns[0], btns[2]]
                elif not lg:
                    btns = [btns[2], btns[0], btns[1]]
                return AssistantResult(
                    title="Tamaño de letra y barra",
                    summary="Podés agrandar el texto y la barra para leer más cómodo o volver al tamaño normal (96 DPI).",
                    intent="text_scale",
                    actions=btns,
                )
            cands.append(_ScoredCandidate(0.88, "text_scale", "Tamaño de letra", "letra grande", _do_scale))

        if fuzzy_has_any(toks, norm, ("barra", "panel")) and any(w in toks for w in ("ocultar", "oculta", "esconder", "fija", "fijar")):
            hide = any(w in toks for w in ("ocultar", "oculta", "esconder"))
            def _do_panel(h: bool = hide) -> AssistantResult:
                b_hide = ActionButton("Ocultar automáticamente", "set_panel_autohide", {"enable": True})
                b_fix = ActionButton("Dejar barra fija", "set_panel_autohide", {"enable": False})
                return AssistantResult(
                    title="Comportamiento de la barra inferior",
                    summary="Elegí si la barra estilo Windows se oculta sola o queda fija abajo.",
                    intent="panel_autohide",
                    actions=[b_hide, b_fix] if h else [b_fix, b_hide],
                )
            cands.append(_ScoredCandidate(0.89, "panel_autohide", "Barra inferior", "ocultar barra", _do_panel))

        if fuzzy_has_any(toks, norm, ("luz nocturna", "luz calida", "pantalla calida", "redshift", "filtro azul")):
            disable = any(w in toks for w in ("apagar", "desactivar", "quitar", "normal"))
            b_on = ActionButton("Activar luz cálida (4300K)", "toggle_night_light", {"enable": True})
            b_off = ActionButton("Restaurar color normal", "toggle_night_light", {"enable": False})
            cands.append(
                _ScoredCandidate(
                    0.91,
                    "night_light",
                    "Luz nocturna",
                    "luz nocturna",
                    lambda d=disable, on=b_on, off=b_off: AssistantResult(
                        title="Luz nocturna offline (Redshift)",
                        summary="Ajustá el filtro cálido para cuidar la vista sin conexión.",
                        intent="night_light",
                        actions=[off, on] if d else [on, off],
                    ),
                )
            )

        # 12. Teclado Español / Hebreo / Inglés
        if "teclado" in toks and any(w in toks for w in ("hebreo", "il", "espanol", "latam", "espana", "ingles", "us", "cambiar", "idioma")):
            def _do_kbd() -> AssistantResult:
                b_heb = ActionButton("Español + Hebreo (Alt+Shift)", "set_keyboard_layout", {"layout": "latam,il"})
                b_lat = ActionButton("Español (LatAm)", "set_keyboard_layout", {"layout": "latam"})
                b_es = ActionButton("Español (España)", "set_keyboard_layout", {"layout": "es"})
                b_us = ActionButton("Inglés (US)", "set_keyboard_layout", {"layout": "us"})
                b_il = ActionButton("Solo Hebreo (IL)", "set_keyboard_layout", {"layout": "il"})
                if "hebreo" in toks or "il" in toks:
                    btns = [b_heb, b_il, b_lat, b_us]
                elif "ingles" in toks or "us" in toks:
                    btns = [b_us, b_lat, b_heb, b_es]
                elif "espana" in toks or "es" in toks:
                    btns = [b_es, b_lat, b_heb, b_us]
                else:
                    btns = [b_lat, b_heb, b_es, b_us]
                return AssistantResult(
                    title="Cambiar idioma del teclado",
                    summary="Elegí la distribución X11 inmediata. Con Español + Hebreo alternás usando Alt + Shift.",
                    intent="keyboard_layout",
                    actions=btns,
                )
            cands.append(_ScoredCandidate(0.91, "keyboard_layout", "Idioma del teclado", "teclado hebreo", _do_kbd))

        # 13. Sesión, energía, captura y cierre forzado
        if any(p in norm for p in ("bloquear pantalla", "bloquear pc", "lock")):
            cands.append(
                _ScoredCandidate(
                    0.92, "power_session", "Bloquear pantalla", "bloquear pantalla",
                    lambda: AssistantResult(
                        title="Bloquear pantalla",
                        summary="También podés bloquear al instante con Win + L.",
                        intent="power_session",
                        actions=[ActionButton("Bloquear ahora", "session_action", {"action": "lock"})],
                    ),
                )
            )
        elif any(p in norm for p in ("suspender pc", "suspender", "dormir pc", "apagar pc", "reiniciar pc", "cerrar sesion")):
            cands.append(
                _ScoredCandidate(
                    0.90, "power_session", "Sesión y apagado", raw,
                    lambda: AssistantResult(
                        title="Sesión y energía",
                        summary="Por seguridad, toda acción de apagado o suspensión pide confirmación.",
                        intent="power_session",
                        actions=[
                            ActionButton("Suspender ahora", "session_action", {"action": "suspend"}),
                            ActionButton("Menú Apagar / Reiniciar", "session_action", {"action": "logout_dialog"}),
                            ActionButton("Bloquear pantalla", "session_action", {"action": "lock"}),
                        ],
                    ),
                )
            )

        if any(p in norm for p in ("cerrar programa trabado", "matar ventana", "cerrar ventana colgada", "xkill")):
            cands.append(
                _ScoredCandidate(
                    0.92, "kill_window", "Cerrar ventana trabada", raw,
                    lambda: AssistantResult(
                        title="Cerrar a la fuerza una ventana trabada",
                        summary="Usá el Administrador de Tareas (Ctrl+Shift+Esc) o xkill para hacer clic en la ventana congelada.",
                        intent="kill_window",
                        actions=[
                            ActionButton("Abrir Administrador de Tareas", "run_cmd", {"cmd": ["xfce4-taskmanager"]}),
                            ActionButton("Usar xkill (clic en ventana)", "session_action", {"action": "xkill"}),
                        ],
                    ),
                )
            )

        if ("captura" in toks and not any(w in toks for w in ("ocr", "texto", "extraer"))) and (
            any(w in toks for w in ("sacar", "hacer", "tomar", "abrir", "pantalla")) or norm == "captura"
        ):
            cands.append(
                _ScoredCandidate(
                    0.87, "screenshot", "Captura de pantalla", "captura de pantalla",
                    lambda: AssistantResult(
                        title="Captura de pantalla",
                        summary="Usá Impr Pant (pantalla completa) o Shift + Impr Pant (zona). Para copiar texto usá Win + Shift + T.",
                        intent="screenshot",
                        actions=[
                            ActionButton("Abrir Capturador", "run_cmd", {"cmd": ["xfce4-screenshooter"]}),
                            ActionButton("Extraer texto (OCR)", "run_cmd", {"cmd": ["ocr-captura", "--region"]}),
                        ],
                    ),
                )
            )

        # 14. Diagnóstico de rendimiento, red y pendrives (guarda: "memoria usb" != diagnose!)
        is_usb_context = "usb" in toks or "pendrive" in pq.raw_tokens
        if is_usb_context and any(w in toks for w in ("conectado", "conectados", "enchufado", "montado", "detectado", "ver", "mostrar", "libre", "espacio", "hay", "memoria")):
            cands.append(_ScoredCandidate(0.90, "drives", "Pendrives conectados", "pendrives conectados", inspect_connected_drives))

        if not is_usb_context and fuzzy_has_any(toks, norm, ("lenta", "ram", "memoria", "cpu", "temperatura")):
            cands.append(_ScoredCandidate(0.86, "diagnose", "Diagnóstico PC", "por que esta lenta la pc", lambda: diagnose_system_performance(self.home_dir)))

        if any(p in norm for p in ("diagnostico de red", "diagnosticar red", "estado de red", "probar red", "test de red", "no tengo internet", "sin internet")):
            cands.append(_ScoredCandidate(0.91, "network_diagnose", "Diagnóstico de red", "diagnostico de red", diagnose_network))

        if fuzzy_has_any(toks, norm, ("bateria", "cargador", "cuanta carga", "nivel de carga", "ahorro de energia")):
            cands.append(_ScoredCandidate(0.86, "battery", "Batería", "bateria", battery_status_result))

        if "ip" in toks or fuzzy_has_any(toks, norm, ("sftp", "mi ip", "red local")):
            def _do_ip() -> AssistantResult:
                ip = _read_lan_ip()
                user = os.environ.get("USER") or os.environ.get("USERNAME") or "usuario"
                sftp = f"sftp {user}@{ip}"
                return AssistantResult(
                    title="Tu dirección en la red local (LAN)",
                    summary=f"IP local: {ip}  •  Conexión SFTP: {sftp}",
                    intent="lan_ip",
                    items=[{"title": f"IP actual: {ip}", "subtitle": f"Comando desde otra PC: {sftp}"}],
                    actions=[
                        ActionButton("Copiar comando SFTP", "copy_text", {"text": sftp}),
                        ActionButton("Compartir archivo por Wi-Fi (QR)", "run_cmd", {"cmd": ["compartir-wifi"]}),
                    ],
                )
            cands.append(_ScoredCandidate(0.88, "lan_ip", "Mi IP local", "mi ip", _do_ip))

        # 15. Controles de hardware con botón primario dinámico
        if (
            "volumen" in toks
            or "sonido" in toks
            or "silenciar" in toks
            or ("audio" in toks and any(w in toks for w in ("subir", "bajar", "silenciar", "al", "poner")))
        ) and not pq.is_question:
            m_pct = re.search(r"(\d{1,3})\s*%?", norm)
            pct = max(0, min(100, int(m_pct.group(1)))) if m_pct else None
            def _do_vol(p: int | None = pct) -> AssistantResult:
                if execute_side_effects:
                    if "silenci" in norm or "mute" in norm:
                        _, msg = apply_hardware_action("vol_mute")
                    elif p is not None:
                        _, msg = apply_hardware_action("vol_set", p)
                    elif any(w in toks for w in ("subir", "mas")):
                        _, msg = apply_hardware_action("vol_up")
                    else:
                        _, msg = apply_hardware_action("vol_down")
                else:
                    msg = "Usá los botones rápidos para ajustar el volumen sin abrir paneles."
                b_up = ActionButton("Subir +10%", "hardware_action", {"action": "vol_up"})
                b_dn = ActionButton("Bajar -10%", "hardware_action", {"action": "vol_down"})
                b_mt = ActionButton("Silenciar / Reactivar", "hardware_action", {"action": "vol_mute"})
                if p is not None:
                    btns = [ActionButton(f"Fijar {p}%", "hardware_action", {"action": "vol_set", "value": p}), b_up, b_dn, b_mt]
                elif "silenciar" in toks:
                    btns = [b_mt, b_up, b_dn]
                elif "bajar" in toks:
                    btns = [b_dn, b_up, b_mt]
                else:
                    btns = [b_up, b_dn, b_mt, ActionButton("Fijar 80%", "hardware_action", {"action": "vol_set", "value": 80})]
                return AssistantResult(title="Control de volumen", summary=msg, intent="volume", actions=btns)
            cands.append(_ScoredCandidate(0.89, "volume", "Volumen", "volumen", _do_vol))

        if fuzzy_has_any(toks, norm, ("mouse", "puntero", "cursor", "sensibilidad", "doble clic")):
            cands.append(
                _ScoredCandidate(
                    0.87, "mouse_config", "Configurar Mouse", "configurar mouse",
                    lambda: AssistantResult(
                        title="Configuración de Mouse y Touchpad",
                        summary="Ajustá rapidez, sensibilidad libinput, perfil sin aceleración, rueda, doble clic y tamaño del cursor (0 MB en reposo).",
                        intent="mouse_config",
                        actions=[
                            ActionButton("Abrir Configurar Mouse", "run_cmd", {"cmd": ["config-mouse"]}),
                            ActionButton("Activar / Desactivar Touchpad", "hardware_action", {"action": "touchpad_toggle"}),
                        ],
                    ),
                )
            )

        if "touchpad" in toks or "panel tactil" in norm:
            cands.append(
                _ScoredCandidate(
                    0.88, "touchpad", "Touchpad", "alternar touchpad",
                    lambda: AssistantResult(
                        title="Touchpad (panel táctil)",
                        summary="Podés activarlo o desactivarlo al instante (también con Win + Alt + T).",
                        intent="touchpad",
                        actions=[ActionButton("Activar / Desactivar Touchpad", "hardware_action", {"action": "touchpad_toggle"})],
                    ),
                )
            )

        if "bluetooth" in toks:
            b_on = ActionButton("Encender Bluetooth", "hardware_action", {"action": "bt_on"})
            b_off = ActionButton("Apagar Bluetooth", "hardware_action", {"action": "bt_off"})
            btns = [b_off, b_on] if any(w in toks for w in ("apagar", "desactivar")) else [b_on, b_off]
            cands.append(
                _ScoredCandidate(
                    0.88, "bluetooth", "Bluetooth", "bluetooth",
                    lambda bs=btns: AssistantResult(
                        title="Bluetooth",
                        summary="Encendé o apagá el Bluetooth para ahorrar batería.",
                        intent="bluetooth",
                        actions=[*bs, ActionButton("Abrir Blueman", "run_cmd", {"cmd": ["blueman-manager"]})],
                    ),
                )
            )

        if "wifi" in toks and any(w in toks for w in ("apagar", "desactivar", "encender", "activar", "conectar", "red", "redes")) and not any(w in toks for w in ("compartir", "qr", "archivo", "archivos")):
            b_on = ActionButton("Encender Wi-Fi", "hardware_action", {"action": "wifi_on"})
            b_off = ActionButton("Apagar Wi-Fi", "hardware_action", {"action": "wifi_off"})
            btns = [b_off, b_on] if any(w in toks for w in ("apagar", "desactivar")) else [b_on, b_off]
            cands.append(
                _ScoredCandidate(
                    0.90, "wifi_control", "Control de Wi-Fi", "apagar wifi",
                    lambda bs=btns: AssistantResult(
                        title="Control de Wi-Fi y Redes",
                        summary="Encendé/apagá la antena Wi-Fi para ahorrar batería o abrí el gestor de conexiones.",
                        intent="wifi_control",
                        actions=[
                            *bs,
                            ActionButton("Configurar redes Wi-Fi", "run_cmd", {"cmd": ["nm-connection-editor"]}),
                            ActionButton("Compartir por Wi-Fi (QR)", "run_cmd", {"cmd": ["compartir-wifi"]}),
                        ],
                    ),
                )
            )

        if "brillo" in toks or "luminosidad" in toks or is_screen_brightness_complaint:
            b_up = ActionButton("Subir brillo +15%", "hardware_action", {"action": "brightness_up"})
            b_dn = ActionButton("Bajar brillo -15%", "hardware_action", {"action": "brightness_down"})
            btns = [b_dn, b_up] if any(w in toks for w in ("bajar", "menos")) else [b_up, b_dn]
            cands.append(
                _ScoredCandidate(
                    0.89, "brightness", "Brillo de pantalla", "subir brillo",
                    lambda bs=btns: AssistantResult(
                        title="Brillo de pantalla",
                        summary="Ajustá el brillo rápido para ahorrar batería o cuidar la vista.",
                        intent="brightness",
                        actions=[*bs, ActionButton("Configuración de Energía", "run_cmd", {"cmd": ["xfce4-power-manager-settings"]})],
                    ),
                )
            )

        if any(w in toks for w in ("proyector", "monitor", "pantalla externa", "hdmi")):
            cands.append(
                _ScoredCandidate(
                    0.85, "display", "Proyector / Monitor", "proyector hdmi",
                    lambda: AssistantResult(
                        title="Proyector o segundo monitor",
                        summary="Abrí ARandR para acomodar o duplicar pantallas de forma visual y liviana.",
                        intent="display",
                        actions=[ActionButton("Abrir ARandR (pantallas)", "run_cmd", {"cmd": ["arandr"]})],
                    ),
                )
            )

        # 16. Lanzador natural de aplicaciones/carpetas
        open_cand = _match_open_app_candidate(pq)
        if open_cand is not None:
            cands.append(open_cand)

        # 17. Tareas de herramientas de archivos
        ft_cand = _match_file_tool_intent(pq)
        if ft_cand is not None:
            cands.append(ft_cand)

        # 18. Hora actual
        if re.search(r"\b(?:que hora es|la hora|hora actual)\b", norm):
            cands.append(_ScoredCandidate(0.95, "time_now", "Hora actual", "que hora es", _time_now_result))

        # 19. Calendario Hebreo, Zmanim, Shabat, Fiestas y Conversor (manteniendo compatibilidad kb_help)
        m_conv_heb = re.search(r"fecha hebrea\s+(?:es\s+)?(?:el\s+)?(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{1,2}-\d{1,2})", norm)
        if m_conv_heb:
            dt_conv = _parse_date_token(m_conv_heb.group(1))
            if dt_conv:
                def _do_heb_conv(d: date = dt_conv) -> AssistantResult:
                    det = _get_hebrew_day_details(d)
                    if det is None:
                        return AssistantResult(title="Calendario Hebreo", summary="Módulo calendario_hebreo no disponible.", intent="hebrew_convert")
                    return AssistantResult(
                        title=f"Conversión de fecha ({d.strftime('%d/%m/%Y')})",
                        summary=det[0],
                        intent="hebrew_convert",
                        items=det[1],
                        actions=[ActionButton("Abrir Calendario Hebreo", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                    )
                cands.append(_ScoredCandidate(0.95, "hebrew_convert", "Convertir fecha a hebreo", raw, _do_heb_conv))
        elif re.search(r"\b(?:que fecha hebrea|fecha hebrea hoy|fecha de hoy|que dia es hoy)\b", norm):
            def _do_heb_today() -> AssistantResult:
                heb_live = _get_today_hebrew_summary()
                if heb_live is None:
                    return AssistantResult(title="Fecha de hoy", summary=date.today().strftime("%d/%m/%Y"), intent="hebrew_today")
                return AssistantResult(
                    title="Fecha de hoy y Calendario Hebreo",
                    summary=heb_live[0],
                    intent="hebrew_today",
                    items=heb_live[1],
                    actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                )
            cands.append(_ScoredCandidate(0.94, "hebrew_today", "Fecha hebrea hoy", "que fecha hebrea es hoy", _do_heb_today))

        # No interceptar la frase general "cuando es shabat o zmanim calendario hebreo" para que pase a kb_help (con datos vivos)
        is_generic_heb_kb = "calendario hebreo" in norm and "shabat" in toks and "zmanim" in toks
        if not is_generic_heb_kb:
            if any(p in norm for p in ("hora de velas", "prenden las velas", "encendido de velas", "cuando entra shabat", "cuando sale shabat", "cuando termina shabat", "hora de shabat", "cuando es shabat", "havdala", "que parasha", "parasha de la semana", "parasha de esta semana")):
                def _do_shabat() -> AssistantResult:
                    sh = _get_next_shabbat_summary()
                    if sh is None:
                        return AssistantResult(title="Shabat y Velas", summary="Abrí Calendario Hebreo para ver horarios.", intent="hebrew_zmanim")
                    return AssistantResult(
                        title="Próximo Shabat, Velas y Havdalá",
                        summary=sh[0],
                        intent="hebrew_zmanim",
                        items=sh[1],
                        actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                    )
                cands.append(_ScoredCandidate(0.93, "hebrew_zmanim", "Horarios de Shabat", "hora de velas", _do_shabat))
            elif any(w in toks for w in ("zmanim", "shkia", "netz", "tzeit")) and "calendario hebreo" not in norm:
                target_d = date.today() + timedelta(days=1) if "manana" in toks else date.today()
                def _do_zmanim(td: date = target_d) -> AssistantResult:
                    det = _get_hebrew_day_details(td)
                    if det is None:
                        return AssistantResult(title="Zmanim", summary="Abrí Calendario Hebreo.", intent="hebrew_zmanim")
                    lbl = "mañana" if td > date.today() else "hoy"
                    return AssistantResult(
                        title=f"Zmanim de {lbl} ({td.strftime('%d/%m/%Y')})",
                        summary=det[0],
                        intent="hebrew_zmanim",
                        items=det[1],
                        actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                    )
                cands.append(_ScoredCandidate(0.93, "hebrew_zmanim", "Zmanim", "zmanim hoy", _do_zmanim))
            elif any(p in norm for p in ("cuando es ", "cuando cae ", "proximas fiestas", "fiestas judias")):
                hol_res = _find_next_holiday(ctext)
                if hol_res is not None:
                    cands.append(_ScoredCandidate(0.93, "hebrew_holiday", "Festividades judías", raw, lambda r=hol_res: r))

        # 20. Consulta viva de Lista Blanca LockSuite (solo si hay dominio, preset concreto o listado)
        # Mantener consultas genéricas ("pagina bloqueada lista blanca", "una pagina carga rota sin fotos") en kb_help
        asks_wl_check = (
            bool(pq.domains)
            or any(p in norm for p in ("esta permitido", "esta permitida", "puedo entrar a", "por que se bloquea", "por que bloquea", "probar dominio", "habilitar ", "permitir ", "que paginas estan permitidas", "servicios de lista blanca", "listar whitelist", "listar lista blanca"))
        )
        if asks_wl_check and not any(p in norm for p in ("carga rota", "sin fotos", "pagina bloqueada lista blanca")):
            wl_res = inspect_whitelist_query(raw)
            if wl_res is not None:
                cands.append(_ScoredCandidate(0.92, wl_res.intent, "Lista Blanca LockSuite", raw, lambda r=wl_res: r))

        # 21. Atajos de teclado (filtrables por tema)
        if fuzzy_has_any(toks, norm, ("atajos", "teclas", "teclado")):
            if not ("teclado" in toks and any(w in toks for w in ("hebreo", "il", "espanol", "latam", "espana", "ingles", "us", "cambiar", "idioma"))):
                cands.append(_ScoredCandidate(0.88, "shortcuts", "Atajos Windows", "ver atajos", lambda n=norm: _shortcuts_result(n)))

        # 22. Espacio por carpeta, archivos pesados y duplicados
        if any(p in norm for p in ("carpetas mas pesadas", "espacio por carpeta", "cuanto pesa", "que carpeta ocupa")):
            def _do_fsizes() -> AssistantResult:
                folder = resolve_folder_alias(raw, self.home_dir)
                self.context["last_folder"] = folder
                return folder_sizes_result(folder)
            cands.append(_ScoredCandidate(0.91, "folder_sizes", "Tamaño de carpetas", "carpetas mas pesadas", _do_fsizes))

        if fuzzy_has_any(toks, norm, ("pesados", "pesado", "grandes", "grande", "ocupan mas", "espacio ocupado")):
            def _do_heavy() -> AssistantResult:
                folder = resolve_folder_alias(raw, self.home_dir)
                self.context["last_folder"] = folder
                return find_heavy_files(folder)
            cands.append(_ScoredCandidate(0.85, "files_heavy", "Archivos pesados", "archivos mas pesados", _do_heavy))

        if fuzzy_has_any(toks, norm, ("duplicados", "duplicado", "repetidos", "repetido")):
            def _do_dups() -> AssistantResult:
                folder = resolve_organize_default_folder(raw, self.home_dir)
                self.context["last_folder"] = folder
                return find_duplicate_files(folder)
            cands.append(_ScoredCandidate(0.88, "files_duplicates", "Archivos duplicados", "archivos duplicados", _do_dups))

        # 23. Búsqueda dentro del contenido de archivos
        m_content = re.search(
            r"(?:donde dice|donde habla de|que diga|que mencione|contiene|con la palabra|en que archivo dice|buscar texto|adentro|texto)\s+(.+)$",
            norm,
        )
        if m_content and not any(w in toks for w in ("como", "imagen", "foto", "ocr", "hebreo", "codificacion", "mayusculas", "minusculas")) and not has_scale_mod:
            phrase = pq.quoted[0] if pq.quoted else m_content.group(1).strip()
            phrase_clean = re.sub(r"\s+en\s+(?:descargas|documentos|escritorio|home)\b.*$", "", phrase).strip()
            phrase_clean = phrase_clean.strip("\"' ")
            if phrase_clean and len(phrase_clean) >= 2:
                def _do_content(ph: str = phrase_clean) -> AssistantResult:
                    folder = resolve_folder_alias(raw, self.home_dir)
                    self.context["last_folder"] = folder
                    return search_in_file_contents(folder, ph)
                cands.append(_ScoredCandidate(0.90, "files_content", "Buscar texto en archivos", raw, _do_content))

        # 24. Búsqueda inteligente de archivos por nombre/fecha/tipo/tamaño
        has_web_or_help_context = any(
            w in toks for w in ("pagina", "web", "sitio", "internet", "rota", "roto", "bloqueada", "bloqueado", "whitelist", "lista", "locksuite")
        )
        has_search_verb = fuzzy_has_any(
            toks, norm, ("buscar", "encontrar", "archivo", "archivos", "carpeta", "mostrar", "dame")
        )
        has_time_hint = any(w in toks for w in ("hoy", "ayer", "semana", "recientes", "modifique", "hora"))
        has_type_filter = bool(_extract_type_extensions(toks))
        is_howto = norm.startswith(("como ", "que es ", "donde esta ", "por que ", "para que ", "ayuda")) or any(
            p in norm for p in ("carga rota", "no funciona", "no abre", "no puedo", "sin fotos", "sin imagenes", "no anda")
        )
        if (
            not is_howto
            and not has_web_or_help_context
            and (has_search_verb or has_time_hint or (has_type_filter and len(toks) <= 5))
        ):
            def _do_search() -> AssistantResult:
                folder = resolve_folder_alias(raw, self.home_dir)
                self.context["last_folder"] = folder
                return search_files_smart(raw, home_dir=self.home_dir)
            cands.append(_ScoredCandidate(0.84, "files_search", "Buscar archivos", raw, _do_search))

        return cands

    def handle(self, query: str, execute_side_effects: bool = False) -> AssistantResult:
        raw = query.strip()
        if not raw:
            return AssistantResult(
                title="Asistente Local listo",
                summary="Escribí qué necesitás buscar, ordenar, ajustar, calcular o preguntar en lenguaje normal (Tab autocompleta, ↑/↓ historial).",
                intent="empty",
                actions=[
                    ActionButton("Ver atajos Windows", "prefill_query", {"query": "ver atajos"}),
                    ActionButton("Ordenar Descargas", "prefill_query", {"query": "ordenar descargas"}),
                    ActionButton("¿Por qué está lenta?", "prefill_query", {"query": "por que esta lenta la pc"}),
                ],
            )

        pq = preprocess_query(raw)

        # Paso A: seguimiento contextual breve ("abrir el 1", "y en documentos", "ahora duplicados", "y mañana")
        ctx_res = self._try_contextual_followup(pq)
        if ctx_res is not None:
            return self._remember(raw, ctx_res)

        # Paso B: enrutamiento puntuado + botón de desambiguación si hay un 2° candidato cercano
        cands = self._build_candidates(pq, execute_side_effects=execute_side_effects)
        if cands:
            cands.sort(key=lambda c: c.score, reverse=True)
            best = cands[0]
            res = best.resolver()
            # Desambiguación suave: si hay otro intent distinto muy cercano y aún hay espacio en botones
            for alt in cands[1:]:
                if alt.intent != best.intent and alt.score >= 0.55 and (best.score - alt.score) <= 0.14:
                    if len(res.actions) < 5:
                        res.actions.append(
                            ActionButton(f"¿Buscabas: {alt.label}?", "prefill_query", {"query": alt.sample_query})
                        )
                    break
            return self._remember(raw, res)

        # Paso C: Base de conocimiento local híbrida (FTS5 + léxica + expansión + difusa)
        kb_hits = self.kb.search(raw, limit=4, min_score=1.0)
        if kb_hits:
            top = kb_hits[0]
            summary_txt = top["body"]
            if top.get("id") == "hebrew_zmanim":
                heb_live = _get_today_hebrew_summary()
                sh_live = _get_next_shabbat_summary()
                live_lines = []
                if heb_live is not None:
                    live_lines.append(heb_live[0])
                if sh_live is not None:
                    live_lines.append(sh_live[0])
                if live_lines:
                    summary_txt = "\n".join(live_lines) + "\n\n" + summary_txt
            actions = [
                ActionButton(label, kind, payload)
                for label, kind, payload in top.get("actions", [])
            ]
            items = [
                {
                    "title": h["title"],
                    "subtitle": h["body"].replace("\n", " "),
                    "action_kind": h["actions"][0][1] if h.get("actions") else "",
                    "action_payload": h["actions"][0][2] if h.get("actions") else {},
                }
                for h in kb_hits[1:]
            ]
            return self._remember(
                raw,
                AssistantResult(
                    title=top["title"],
                    summary=summary_txt,
                    intent="kb_help",
                    items=items,
                    actions=actions,
                ),
            )

        return self._remember(
            raw,
            AssistantResult(
                title="No encontré una coincidencia exacta",
                summary=(
                    "Probá con palabras simples, por ejemplo: 'buscá pdfs de esta semana', 'ordená descargas', "
                    "'¿puedo entrar a sefaria.org?', 'hora de velas', '120000 en 6 cuotas' o 'generar contraseña'."
                ),
                intent="fallback",
                actions=[
                    ActionButton("Ver atajos Windows", "prefill_query", {"query": "ver atajos"}),
                    ActionButton("Diagnóstico de red", "prefill_query", {"query": "diagnostico de red"}),
                    ActionButton("Buscar archivos con FSearch", "run_cmd", {"cmd": ["fsearch"]}),
                ],
            ),
        )
