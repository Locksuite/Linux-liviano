#!/usr/bin/env python3
"""Núcleo offline extraligero para el Asistente Local de Linux-liviano.

Diseñado para 0 MB en reposo y ~15-30 MB en uso sobre notebooks de 2 GB de RAM:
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
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
from typing import Any
import zipfile

try:
    from PIL import Image  # type: ignore
except ImportError:  # pragma: no cover - opcional en entornos mínimos
    Image = None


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
}

TEXT_SEARCH_EXTS = frozenset(
    {".txt", ".md", ".csv", ".log", ".json", ".py", ".sh", ".xml", ".html", ".ini", ".conf"}
)
OFFICE_ZIP_EXTS = frozenset({".docx", ".odt", ".epub"})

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

WINDOWS_SHORTCUTS_TEXT = "\n".join(
    [
        "Win / Ctrl+Esc  → Abrir Menú Inicio con buscador",
        "Win + A         → Abrir este Asistente Local",
        "Win + U         → Abrir Centro de Utilidades (todas las apps)",
        "Win + E         → Explorador de archivos (Thunar)",
        "Win + I         → Configuración del sistema",
        "Win + F         → Buscador instantáneo por nombre (FSearch)",
        "Win + S         → Buscador dentro de archivos y duplicados",
        "Win + V         → Historial del portapapeles",
        "Win + .         → Selector de emojis y símbolos (✓ → ₪ €)",
        "Win + Shift + T → Extraer texto de la pantalla (OCR)",
        "Win + Alt + T   → Activar o desactivar Touchpad",
        "Win + L         → Bloquear pantalla",
        "Win + Flechas   → Acoplar ventana (Aero Snap)",
        "Win + +         → Lupa de pantalla (xzoom)",
        "Impr Pant       → Captura de pantalla (Shift para zona)",
        "Alt + Espacio   → Lanzador rápido de aplicaciones",
        "Ctrl+Shift+Esc  → Administrador de tareas (ver o cerrar apps)",
    ]
)

CURATED_RECIPES: list[dict[str, Any]] = [
    {
        "id": "mouse_config",
        "title": "Mejorar mouse, sensibilidad, velocidad, rueda o doble clic",
        "keywords": "mouse raton puntero cursor sensibilidad velocidad rapidez rueda scroll doble clic touchpad",
        "body": (
            "Abrí 'Configurar Mouse y Touchpad' (Inicio o Centro de Utilidades) para elegir "
            "perfiles rápidos (Windows Clásico, Más Rápido, Extra Rápido, Precisión), ajustar "
            "velocidad libinput, perfil sin aceleración, rueda, doble clic y tamaño del cursor."
        ),
        "actions": [("Abrir Configurar Mouse", "run_cmd", {"cmd": ["config-mouse"]})],
    },
    {
        "id": "usb_optical",
        "title": "Usar pendrives USB y discos CD/DVD sin problemas",
        "keywords": "pendrive usb cd dvd lector expulsar montar exfat fat32 ntfs disco externo",
        "body": (
            "• Pendrives USB (FAT32, NTFS, exFAT): se montan y abren automáticamente al conectarlos. "
            "Para quitarlos de forma segura usá clic derecho → Expulsar en Thunar o el escritorio.\n"
            "• CD/DVD de datos, audio o video: se reconocen con udisks2/gvfs y se reproducen con Celluloid "
            "(cdda:// o dvd://). Los DVDs comerciales cifrados con CSS requieren instalar libdvdcss2 por separado."
        ),
        "actions": [
            ("Abrir Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]}),
            ("Abrir Explorador (Thunar)", "run_cmd", {"cmd": ["thunar"]}),
        ],
    },
    {
        "id": "ocr",
        "title": "Extraer texto de una imagen o pantalla (OCR offline)",
        "keywords": "ocr foto imagen captura texto copiar pantalla tesseract",
        "body": (
            "Presioná Win + Shift + T y seleccioná el área de la pantalla: el texto se "
            "copia automáticamente al portapapeles sin internet.\n"
            "También podés hacer clic derecho sobre una imagen o PDF en Thunar → Extraer texto (OCR)."
        ),
        "actions": [("Ejecutar OCR ahora", "run_cmd", {"cmd": ["ocr-captura", "--region"]})],
    },
    {
        "id": "whitelist",
        "title": "Permitir un sitio web o reparar una página que carga rota",
        "keywords": "internet pagina bloqueada lista blanca locksuite whitelist cdn fotos estilos squid",
        "body": (
            "1. Abrí Inicio → LockSuite — Gestor de Lista Blanca (pedirá la contraseña root).\n"
            "2. En Lista Blanca podés activar 25 servicios en 1 clic (Gmail, Drive, Docs, Zoom, Mercado Pago, etc.).\n"
            "3. Si un sitio aprobado carga sin fotos o roto, entrá a Bloqueados Recientes, "
            "filtrá por 'Últimos 30 seg' y permití el dominio CDN faltante."
        ),
        "actions": [("Abrir Gestor de Lista Blanca", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})],
    },
    {
        "id": "wifi_share",
        "title": "Pasar archivos al celular o a otra PC sin cables",
        "keywords": "celular android iphone pasar archivos wifi qr quickshare localsend sftp cable",
        "body": (
            "Tenés 3 opciones sin gastar RAM en reposo:\n"
            "• Compartir por Wi-Fi (QR): genera un enlace y código QR en la red local sin instalar nada en el celular.\n"
            "• Open QuickShare / LocalSend: desde Inicio o clic derecho en Thunar.\n"
            "• SSH/SFTP en LAN: copiá el comando sftp usuario@IP desde Estado del Sistema."
        ),
        "actions": [
            ("Abrir Compartir por Wi-Fi (QR)", "run_cmd", {"cmd": ["compartir-wifi"]}),
            ("Ver mi IP y SFTP", "prefill_query", {"query": "mi ip"}),
        ],
    },
    {
        "id": "pdf_tools",
        "title": "Unir, dividir, rotar o comprimir PDFs offline",
        "keywords": "pdf unir juntar dividir rotar comprimir liviano achicar paginas pdfarranger",
        "body": (
            "• Para reordenar, rotar o quitar páginas: abrí PDF Arranger desde Inicio.\n"
            "• Para unir varios PDFs o comprimir uno pesado: seleccionalos en Thunar → clic derecho → "
            "'Unir PDFs seleccionados' o 'Comprimir PDF (liviano)'."
        ),
        "actions": [("Abrir PDF Arranger", "run_cmd", {"cmd": ["pdfarranger"]})],
    },
    {
        "id": "media_tools",
        "title": "Achicar fotos, extraer MP3 o comprimir videos",
        "keywords": "imagen foto achicar redimensionar video comprimir audio mp3 ffmpeg thunar",
        "body": (
            "Hacé clic derecho sobre cualquier imagen o video en el explorador Thunar:\n"
            "• Imágenes: Redimensionar o convertir formato (JPG/PNG/WebP).\n"
            "• Videos: Extraer audio (MP3) o Comprimir video para enviar."
        ),
        "actions": [("Abrir carpeta personal en Thunar", "open_folder", {"path": "~"})],
    },
    {
        "id": "shortcuts",
        "title": "Atajos de teclado estilo Windows",
        "keywords": "atajos teclado windows teclas rapido win snap captura lupa emojis",
        "body": WINDOWS_SHORTCUTS_TEXT,
        "actions": [("Abrir Selector de Emojis/Símbolos", "run_cmd", {"cmd": ["selector-simbolos"]})],
    },
    {
        "id": "backup",
        "title": "Crear un punto de restauración manual (Timeshift) o revisar disco",
        "keywords": "respaldo backup restaurar timeshift smart disco salud limpiar espacio",
        "body": (
            "Antes de un cambio grande en el sistema abrí Timeshift desde Inicio (pide clave root) "
            "y tocá Crear. No hace copias automáticas para no consumir RAM ni llenar el disco.\n"
            "Para ver salud S.M.A.R.T. o liberar caché del sistema abrí Estado del Sistema."
        ),
        "actions": [
            ("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
            ("Ver archivos más pesados", "prefill_query", {"query": "archivos mas pesados"}),
        ],
    },
    {
        "id": "custom_apps",
        "title": "Crear tus propios programas livianos en ~/mis-apps/",
        "keywords": "programar app propia crear python tkinter ia mis-apps",
        "body": (
            "Podés crear apps livianas en Python Tkinter o web local (127.0.0.1) sin usar root ni Electron:\n"
            "Ejecutá en terminal: ~/mis-apps/crear-app.sh mi-programa\n"
            "Consultá ~/mis-apps/GUIA_IA.md para ver las plantillas recomendadas."
        ),
        "actions": [("Abrir carpeta ~/mis-apps", "open_folder", {"path": "~/mis-apps"})],
    },
    {
        "id": "compare_convert",
        "title": "Comparar archivos (Meld) y convertir documentos (Pandoc)",
        "keywords": "comparar diferencias meld convertir word docx odt epub markdown html pandoc codificacion hebreo",
        "body": (
            "• Comparar 2 archivos o carpetas lado a lado: abrí Meld (o clic derecho en Thunar → Comparar con Meld).\n"
            "• Convertir entre Word (.docx), LibreOffice (.odt), EPUB, HTML y Markdown: abrí Conversor y Herramientas de Archivos."
        ),
        "actions": [
            ("Abrir Conversor de Archivos", "run_cmd", {"cmd": ["herramientas-archivos"]}),
            ("Abrir Meld", "run_cmd", {"cmd": ["meld"]}),
        ],
    },
    {
        "id": "pdf_sign_ocr",
        "title": "Firmar, anotar o hacer buscable un PDF escaneado",
        "keywords": "firmar anotar dibujar pdf xournalpp buscable ocrmypdf proteger contraseña qpdf",
        "body": (
            "• Firmar o escribir encima de un PDF: abrí Xournal++ (o clic derecho en Thunar → Herramientas PDF).\n"
            "• Hacer que un PDF escaneado permita buscar y copiar texto: clic derecho → Hacer PDF buscable (OCRmyPDF).\n"
            "• Proteger con clave o reparar un PDF: Herramientas de Archivos → pestaña PDF."
        ),
        "actions": [
            ("Abrir Xournal++ (Firmar/Anotar)", "run_cmd", {"cmd": ["xournalpp"]}),
            ("Herramientas PDF", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "1"]}),
        ],
    },
    {
        "id": "privacy_mat2",
        "title": "Borrar metadatos ocultos (ubicación/autor) de fotos y PDFs",
        "keywords": "privacidad metadatos exif gps autor limpiar mat2 exiftool",
        "body": (
            "Antes de compartir fotos o documentos podés quitar datos ocultos (GPS, modelo de cámara, autor) con MAT2.\n"
            "En Thunar hacé clic derecho → Convertir y Limpiar → Limpiar metadatos privados."
        ),
        "actions": [("Abrir Limpiador de Metadatos", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "3"]})],
    },
    {
        "id": "hebrew_zmanim",
        "title": "Calendario Hebreo, Parashá y Zmanim 100% offline",
        "keywords": "calendario hebreo fecha hebrea zmanim shabat velas parasha jabad hebcal hdate",
        "body": (
            "Abrí Calendario Hebreo y Zmanim para ver la fecha hebrea del día, festividades, parashá de la semana, "
            "horarios solares (Netz, Shemá, Chatzot, Shkiá, encendido de velas) y conversor de fechas sin internet."
        ),
        "actions": [("Abrir Calendario Hebreo", "run_cmd", {"cmd": ["calendario-hebreo"]})],
    },
    {
        "id": "screen_record",
        "title": "Grabar la pantalla en video offline",
        "keywords": "grabar pantalla video tutorial captura simplescreenrecorder",
        "body": "Usá SimpleScreenRecorder desde Inicio o Centro de Utilidades para grabar pantalla/ventana y audio en MP4 sin internet.",
        "actions": [("Abrir SimpleScreenRecorder", "run_cmd", {"cmd": ["simplescreenrecorder"]})],
    },
    {
        "id": "rescue_disks",
        "title": "Discos, respaldos externos y recuperar archivos borrados",
        "keywords": "recuperar borrados photorec testdisk disco formatear usb booteable grsync respaldo",
        "body": (
            "• Formatear pendrives o grabar ISO: Discos (gnome-disks).\n"
            "• Copiar carpetas a disco externo (solo lo nuevo): Grsync.\n"
            "• Recuperar archivos borrados: abrí Rescate y Discos → PhotoRec."
        ),
        "actions": [("Abrir Centro de Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]})],
    },
    {
        "id": "qr_read",
        "title": "Leer códigos QR desde pantalla, foto o cámara",
        "keywords": "leer escanear qr codigo barras zbar camara",
        "body": "Abrí Centro Wi-Fi y QR → pestaña Leer QR para decodificar códigos desde una imagen, recorte de pantalla o cámara web.",
        "actions": [("Abrir Lector de QR", "run_cmd", {"cmd": ["compartir-wifi", "--tab", "2"]})],
    },
    {
        "id": "notes_calc_2fa",
        "title": "Notas tipo OneNote (Zim), Calculadora científica y 2FA offline",
        "keywords": "notas wiki zim onenote calculadora unidades qalculate 2fa totp codigos keepassxc",
        "body": (
            "• Notas organizadas en cuadernos offline: Zim.\n"
            "• Calculadora científica y conversor avanzado: Qalculate!.\n"
            "• Contraseñas y códigos 2FA (TOTP) sin celular: KeePassXC (clic derecho en entrada → TOTP)."
        ),
        "actions": [
            ("Abrir Notas Wiki (Zim)", "run_cmd", {"cmd": ["zim"]}),
            ("Abrir Qalculate!", "run_cmd", {"cmd": ["qalculate-gtk"]}),
            ("Abrir KeePassXC", "run_cmd", {"cmd": ["keepassxc"]}),
        ],
    },
    {
        "id": "offline_debs",
        "title": "Instalar o preparar paquetes .deb sin internet",
        "keywords": "paquetes deb instalar offline apt-offline actualizaciones",
        "body": "Usá Paquetes Sin Internet (.deb) para generar pedidos apt-offline o instalar archivos .deb locales guardados en ~/paquetes-offline/.",
        "actions": [("Abrir Paquetes Offline (.deb)", "run_cmd", {"cmd": ["paquetes-offline"]})],
    },
    {
        "id": "printers_scan",
        "title": "Configurar impresoras, imprimir a PDF o usar el escáner",
        "keywords": "impresora imprimir escaner escanear pdf cups simple-scan wifi",
        "body": (
            "• Impresoras USB o Wi-Fi: abrí Impresoras (system-config-printer).\n"
            "• Guardar cualquier documento como PDF: elegí la impresora virtual 'PDF' al imprimir.\n"
            "• Escanear hojas o fotos: abrí Escáner de Documentos (simple-scan)."
        ),
        "actions": [
            ("Abrir Impresoras", "run_cmd", {"cmd": ["system-config-printer"]}),
            ("Abrir Escáner", "run_cmd", {"cmd": ["simple-scan"]}),
        ],
    },
    {
        "id": "passwords_root",
        "title": "Contraseña de administrador (root) vs bóveda KeePassXC",
        "keywords": "contrasena password clave root admin administrador keepassxc 2fa",
        "body": (
            "• La contraseña secreta de root solo se pide al abrir LockSuite (Lista Blanca), Timeshift o mantenimiento.\n"
            "• Tu usuario diario no tiene sudo para que nadie pueda saltar el filtro de internet.\n"
            "• Para guardar tus claves personales y códigos 2FA sin internet usá KeePassXC."
        ),
        "actions": [("Abrir KeePassXC", "run_cmd", {"cmd": ["keepassxc"]})],
    },
]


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


def normalize_text(text: str) -> str:
    """Pasa a minúsculas, elimina tildes y normaliza espacios."""
    decomposed = unicodedata.normalize("NFD", text.lower().strip())
    no_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", no_marks)


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    return re.findall(r"[a-z0-9_.\-/]+", norm)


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
    for tok in tokens:
        if len(tok) < 4:
            continue
        if difflib.get_close_matches(tok, [c for c in candidates if " " not in c], n=1, cutoff=0.84):
            return True
    return False


def resolve_user_home(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()).resolve()


def resolve_folder_alias(text: str, home_dir: Path | None = None) -> Path:
    """Resuelve nombres de carpetas del usuario sin salir nunca de $HOME."""
    home = resolve_user_home(home_dir)
    norm = normalize_text(text)

    # Ruta explícita dentro de $HOME (~/... o ruta absoluta)
    match_tilde = re.search(r"(~/[^\s,;]+)", text)
    if match_tilde:
        candidate = (home / match_tilde.group(1)[2:]).resolve()
        if candidate.is_relative_to(home) and candidate.is_dir():
            return candidate

    alias_map: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("descargas", "descarga", "downloads", "bajada"), ("Descargas", "Downloads")),
        (("escritorio", "desktop"), ("Escritorio", "Desktop")),
        (("documentos", "documento", "documents", "docs"), ("Documentos", "Documents")),
        (("imagenes", "imagen", "fotos", "foto", "pictures"), ("Imágenes", "Imagenes", "Pictures")),
        (("videos", "video"), ("Videos", "Vídeos")),
        (("musica", "audio", "canciones", "music"), ("Música", "Musica", "Music")),
        (("mis-apps", "mis apps", "apps"), ("mis-apps",)),
    ]
    for keywords, folder_names in alias_map:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", norm):
                for fname in folder_names:
                    cand = (home / fname).resolve()
                    if cand.is_dir():
                        return cand
                # Si la carpeta estándar aún no existe, priorizar la primera convención existente o home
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
# 1. Calculadora segura y conversiones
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


def try_calc_or_convert(query: str) -> AssistantResult | None:
    """Evalúa aritmética segura, porcentajes y conversiones de unidades comunes."""
    norm = normalize_text(query)

    # Porcentaje: "15% de 48000" o "48000 + 21%" / "48000 - 15%"
    m_pct_of = re.search(r"(-?\d+(?:[.,]\d+)?)\s*%\s*(?:de|del)\s*(-?\d+(?:[.,]\d+)?)", norm)
    if m_pct_of:
        pct = float(m_pct_of.group(1).replace(",", "."))
        base = float(m_pct_of.group(2).replace(",", "."))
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

    m_pct_mod = re.search(r"(-?\d+(?:[.,]\d+)?)\s*([+\-])\s*(\d+(?:[.,]\d+)?)\s*%", norm)
    if m_pct_mod:
        base = float(m_pct_mod.group(1).replace(",", "."))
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

    # Conversiones de unidades comunes
    unit_factors: dict[str, tuple[str, float]] = {
        "b": ("bytes", 1.0),
        "byte": ("bytes", 1.0),
        "bytes": ("bytes", 1.0),
        "kb": ("bytes", 1024.0),
        "mb": ("bytes", 1024.0**2),
        "gb": ("bytes", 1024.0**3),
        "tb": ("bytes", 1024.0**4),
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
        "mm": ("meter", 0.001),
        "cm": ("meter", 0.01),
        "m": ("meter", 1.0),
        "metro": ("meter", 1.0),
        "metros": ("meter", 1.0),
        "km": ("meter", 1000.0),
        "g": ("gram", 1.0),
        "gr": ("gram", 1.0),
        "gramo": ("gram", 1.0),
        "gramos": ("gram", 1.0),
        "kg": ("gram", 1000.0),
        "kilo": ("gram", 1000.0),
        "kilos": ("gram", 1000.0),
    }

    m_conv = re.search(
        r"(-?\d+(?:[.,]\d+)?)\s*([a-z]+)\s+(?:a|en)\s+([a-z]+)\b",
        norm,
    )
    if m_conv:
        val = float(m_conv.group(1).replace(",", "."))
        src_u = m_conv.group(2)
        dst_u = m_conv.group(3)
        if src_u in ("c", "celsius") and dst_u in ("f", "fahrenheit"):
            out = val * 9.0 / 5.0 + 32.0
            out_txt = f"{out:.2f}".rstrip("0").rstrip(".")
            return AssistantResult(
                title="Conversión de temperatura",
                summary=f"{val:g} °C = {out_txt} °F",
                intent="calc",
                actions=[ActionButton("Copiar resultado", "copy_text", {"text": out_txt})],
            )
        if src_u in ("f", "fahrenheit") and dst_u in ("c", "celsius"):
            out = (val - 32.0) * 5.0 / 9.0
            out_txt = f"{out:.2f}".rstrip("0").rstrip(".")
            return AssistantResult(
                title="Conversión de temperatura",
                summary=f"{val:g} °F = {out_txt} °C",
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

    # Expresión matemática explícita ("cuanto es 1250 * 4 + 300" o "1250*4+300")
    cleaned = re.sub(
        r"^(?:calcula|calcular|cuanto es|cuanto da|resultado de|igual a|=)\s+",
        "",
        norm,
    ).strip()
    cleaned_expr = cleaned.replace(",", ".").replace("×", "*").replace("÷", "/").replace("^", "**")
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
# 2. Búsqueda de archivos, pesados, duplicados y contenido
# ---------------------------------------------------------------------------

def _extract_time_cutoff(norm_query: str, now_ts: float | None = None) -> tuple[float | None, str]:
    now = now_ts if now_ts is not None else time.time()
    if any(p in norm_query for p in ("hoy", "ultimas 24", "ultimo dia")):
        return now - 86400, "de hoy (últimas 24 h)"
    if "ayer" in norm_query:
        return now - 2 * 86400, "de los últimos 2 días"
    if any(p in norm_query for p in ("semana", "7 dias")):
        return now - 7 * 86400, "de los últimos 7 días"
    if any(p in norm_query for p in ("mes", "30 dias")):
        return now - 30 * 86400, "de los últimos 30 días"
    return None, ""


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
    """Extrae texto plano legible de archivos .docx, .odt o .epub usando solo stdlib."""
    chunks: list[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        for name in zf.namelist():
            low = name.lower()
            if low == "word/document.xml" or low == "content.xml" or low.endswith((".xhtml", ".html", ".htm", ".xml")):
                if low.startswith("[content_types]") or low.startswith("_rels"):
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
            else f"No apareció \"{phrase}\" dentro de textos, Word/ODT o PDFs en {folder}."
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
    norm = normalize_text(query)
    tokens = tokenize(query)

    cutoff, cutoff_label = _extract_time_cutoff(norm, now_ts=now_ts)
    exts = _extract_type_extensions(tokens)

    noise = set(STOPWORDS_ES) | {
        "hoy",
        "ayer",
        "semana",
        "pasada",
        "pasado",
        "mes",
        "ultimo",
        "ultimos",
        "dias",
        "descargas",
        "downloads",
        "escritorio",
        "desktop",
        "documentos",
        "imagenes",
        "fotos",
        "videos",
        "musica",
        "recientes",
        "reciente",
        "modifique",
        "edite",
    } | set(TYPE_FILTER_ALIASES.keys())
    keywords = [t for t in tokens if t not in noise and not t.startswith(".") and len(t) >= 2]

    found: list[tuple[float, int, Path]] = []
    for fpath, st in _iter_user_files(folder):
        if cutoff is not None and st.st_mtime < cutoff:
            continue
        if exts and fpath.suffix.lower() not in exts:
            continue
        if keywords:
            haystack = normalize_text(fpath.name)
            if not all(k in haystack for k in keywords):
                continue
        found.append((st.st_mtime, st.st_size, fpath))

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
    if keywords:
        desc_parts.append("nombre: " + " ".join(keywords))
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

    return AssistantResult(
        title=f"Archivos en {folder.name or folder}",
        summary=f"{len(found)} coincidencias ({filter_desc}). Mostrando las {len(items)} más recientes.",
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
# 4. Diagnóstico del sistema, hardware y apariencia XFCE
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


def _read_top_processes(limit: int = 5) -> list[tuple[int, str, int]]:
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
    disk = shutil.disk_usage(resolve_user_home(home_dir))
    free_gb = disk.free / (1024**3)
    total_gb = disk.total / (1024**3)
    top_procs = _read_top_processes(5)

    temps: list[str] = []
    tz_root = Path("/sys/class/thermal")
    if tz_root.is_dir():
        for zone in sorted(tz_root.glob("thermal_zone*")):
            try:
                raw_t = (zone / "temp").read_text(encoding="utf-8").strip()
                if raw_t.isdigit():
                    temps.append(f"{int(raw_t)/1000.0:.0f}°C")
            except OSError:
                pass

    pct_ram = int((used_mb / total_mb) * 100) if total_mb > 0 else 0
    summary = (
        f"RAM: {used_mb} MB usados / {total_mb} MB ({pct_ram}%), {avail_mb} MB disponibles. "
        f"Disco libre: {free_gb:.1f} GB de {total_gb:.1f} GB."
    )
    if temps:
        summary += f" Temperatura: {', '.join(temps[:2])}."

    items = []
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
                "subtitle": "En Debian 13 mostrará los 5 procesos con más RAM",
                "action_kind": "run_cmd",
                "action_payload": {"cmd": ["estado-sistema"]},
            }
        )

    return AssistantResult(
        title="Diagnóstico rápido de rendimiento",
        summary=summary,
        intent="diagnose",
        items=items,
        actions=[
            ActionButton("Abrir Administrador de Tareas", "run_cmd", {"cmd": ["xfce4-taskmanager"]}),
            ActionButton("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
            ActionButton("Limpiar caché de usuario", "prefill_query", {"query": "limpiar temporales"}),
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
        actions=[ActionButton("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]})],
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
# 5. Micro-utilidades: notas rápidas, corrector hunspell y resumen extractivo
# ---------------------------------------------------------------------------

def append_quick_note(note_text: str, home_dir: Path | None = None) -> Path:
    home = resolve_user_home(home_dir)
    docs_dir = home / "Documentos" if (home / "Documentos").is_dir() else (home / "Documents" if (home / "Documents").is_dir() else home / "Documentos")
    docs_dir.mkdir(parents=True, exist_ok=True)
    notes_file = docs_dir / "Notas_rapidas.txt"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    line = f"[{stamp}] {note_text.strip()}\n"
    with notes_file.open("a", encoding="utf-8") as fh:
        fh.write(line)
    return notes_file


def read_quick_notes(home_dir: Path | None = None, limit: int = 15) -> list[str]:
    home = resolve_user_home(home_dir)
    for d in ("Documentos", "Documents"):
        p = home / d / "Notas_rapidas.txt"
        if p.is_file():
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            return list(reversed(lines[-limit:]))
    return []


def spellcheck_with_hunspell(text: str) -> AssistantResult:
    if not shutil.which("hunspell"):
        return AssistantResult(
            title="Corrector ortográfico offline",
            summary="El paquete hunspell no está disponible en este entorno (se instala en Fase 3).",
            intent="spell",
        )
    # Detectar diccionario español disponible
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
            # & palabra count offset: sug1, sug2...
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
    """Resumen extractivo liviano por frecuencia de términos (sin LLM ni dependencias)."""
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

    top = sorted(scored, key=lambda x: x[0], reverse=True)[:max_sentences]
    top_ordered = [s for _sc, _idx, s in sorted(top, key=lambda x: x[1])]
    return top_ordered, words_total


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
    items = [{"title": f"Punto {i}", "subtitle": sent} for i, sent in enumerate(sentences, start=1)]
    return AssistantResult(
        title=f"Resumen extractivo: {path.name}",
        summary=f"~{word_count} palabras analizadas. Extracto literal de las {len(sentences)} frases más relevantes (sin inventar datos):",
        intent="summarize",
        items=items,
        actions=[ActionButton("Abrir documento", "open_path", {"path": str(path)})],
    )


# ---------------------------------------------------------------------------
# 6. Base de conocimiento local indexada (SQLite FTS5 + fallback)
# ---------------------------------------------------------------------------

def _discover_manual_path() -> Path | None:
    candidates = [
        Path("/usr/local/share/doc/linux-liviano/MANUAL_USUARIO.md"),
        Path(__file__).resolve().parent.parent / "docs" / "MANUAL_USUARIO.md",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


class LocalKnowledgeBase:
    """Índice ligero en memoria sobre recetas del sistema y MANUAL_USUARIO.md."""

    def __init__(self, manual_path: Path | None = None) -> None:
        self.entries: list[dict[str, Any]] = list(CURATED_RECIPES)
        mpath = manual_path if manual_path is not None else _discover_manual_path()
        if mpath and mpath.is_file():
            self._load_manual_sections(mpath)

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
                        (
                            idx,
                            normalize_text(entry["title"]),
                            normalize_text(entry.get("keywords", "")),
                            normalize_text(entry["body"]),
                        ),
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

    def search(self, query: str, limit: int = 4) -> list[dict[str, Any]]:
        tokens = [t for t in tokenize(query) if t not in STOPWORDS_ES and len(t) >= 2]
        if not tokens:
            return self.entries[:limit]

        if self._fts_enabled:
            fts_q = " OR ".join(f'"{t}"*' for t in tokens[:8] if t.isalnum())
            if fts_q:
                try:
                    with self._lock:
                        rows = self._conn.execute(
                            "SELECT idx FROM kb WHERE kb MATCH ? ORDER BY bm25(kb) LIMIT ?",
                            (fts_q, limit),
                        ).fetchall()
                    if rows:
                        return [self.entries[r[0]] for r in rows]
                except (sqlite3.OperationalError, sqlite3.ProgrammingError):
                    pass

        # Fallback por puntuación de tokens y keywords
        scored: list[tuple[int, dict[str, Any]]] = []
        for entry in self.entries:
            blob = normalize_text(f"{entry['title']} {entry.get('keywords', '')} {entry['body']}")
            score = sum(3 if t in normalize_text(entry["title"] + " " + entry.get("keywords", "")) else 1 for t in tokens if t in blob)
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [e for _s, e in scored[:limit]]


# ---------------------------------------------------------------------------
# 7. Enrutador principal de intenciones en español
# ---------------------------------------------------------------------------

APP_LAUNCH_ALIASES: list[tuple[tuple[str, ...], str, list[str], list[list[str]]]] = [
    (("lista blanca", "locksuite", "whitelist", "paginas permitidas"), "LockSuite — Gestor de Lista Blanca", ["pkexec", "/usr/local/bin/whitelist-manager"], []),
    (("centro de utilidades", "utilidades", "panel de control", "herramientas"), "Centro de Utilidades", ["centro-utilidades"], []),
    (("calculadora", "qalculate", "galculator"), "Calculadora Científica (Qalculate!)", ["qalculate-gtk"], [["galculator"]]),
    (("firefox", "navegador", "internet", "browser"), "Navegador Firefox ESR", ["firefox-esr"], []),
    (("word", "textmaker", "freeoffice", "documento"), "SoftMaker TextMaker (Word)", ["textmaker24free"], [["freeoffice-textmaker"], ["mousepad"]]),
    (("excel", "planmaker", "planilla", "gnumeric"), "PlanMaker / Planilla Ligera", ["planmaker24free"], [["freeoffice-planmaker"], ["gnumeric"]]),
    (("powerpoint", "presentations", "diapositivas"), "SoftMaker Presentations", ["presentations24free"], [["freeoffice-presentations"]]),
    (("calendario hebreo", "calendario", "zmanim"), "Calendario Hebreo y Zmanim", ["calendario-hebreo"], []),
    (("impresoras", "impresora"), "Configuración de Impresoras", ["system-config-printer"], []),
    (("escaner", "escanear", "scanner"), "Escáner de Documentos", ["simple-scan"], []),
    (("compartir wifi", "qr", "celular", "compartir por wifi"), "Centro Wi-Fi y Códigos QR", ["compartir-wifi"], []),
    (("discos", "usb", "rescate", "photorec", "timeshift"), "Centro de Rescate y Discos", ["rescate-discos"], []),
    (("camara", "webcam"), "Probar Cámara Web", ["probar-camara"], []),
    (("notas", "zim", "cuaderno"), "Cuaderno de Notas Wiki (Zim)", ["zim"], [["mousepad"]]),
    (("contrasenas", "claves", "keepass", "keepassxc", "2fa"), "Gestor de Contraseñas KeePassXC", ["keepassxc"], []),
    (("archivos", "explorador", "thunar", "carpetas"), "Explorador de Archivos (Thunar)", ["thunar"], []),
    (("mouse", "raton", "puntero", "cursor", "sensibilidad"), "Configurar Mouse y Touchpad", ["config-mouse"], []),
    (("estado del sistema", "estado", "sistema", "smart"), "Estado del Sistema", ["estado-sistema"], []),
    (("terminal", "consola"), "Terminal XFCE", ["xfce4-terminal"], []),
    (("administrador de tareas", "tareas"), "Administrador de Tareas", ["xfce4-taskmanager"], []),
]


def _load_hebrew_calendar_module():
    if "calendario_hebreo" in sys.modules:
        return sys.modules["calendario_hebreo"]
    candidates = [
        Path(__file__).resolve().parent / "calendario_hebreo.py",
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


def _get_today_hebrew_summary() -> tuple[str, list[dict[str, Any]]] | None:
    mod = _load_hebrew_calendar_module()
    if mod is None:
        return None
    today = date.today()
    hd = mod.gregorian_to_hebrew(today)
    parasha = mod.get_parasha_for_shabbat(today)
    hols = mod.get_jewish_holidays(today)
    cname, lat, lon, tz_std, c_mins = mod.detect_default_coords()
    tz = mod.resolve_tz_hours(cname, today, tz_std)
    zmanim = dict(mod.compute_zmanim_list(today, lat=lat, lon=lon, tz_hours=tz, candle_mins=c_mins))
    netz = zmanim.get("Netz HaJamá (Salida del sol)", "--:--")
    shkia = zmanim.get("Shkiá (Puesta del sol)", "--:--")
    tzeit = zmanim.get("Tzeit HaKojavim (Salida estrellas)", "--:--")
    summary = (
        f"Hoy ({today.strftime('%d/%m/%Y')}): {hd.format_es()} ({hd.format_he()}) · "
        f"Parashá: {parasha} · Shkiá ({cname}): {shkia}"
    )
    items = [
        {"title": f"Fecha hebrea: {hd.format_es()}", "subtitle": hd.format_he()},
        {"title": f"Parashá de la semana: {parasha}", "subtitle": " · ".join(hols) if hols else "Día regular"},
        {"title": f"Zmanim ({cname})", "subtitle": f"Netz: {netz}  |  Shkiá: {shkia}  |  Tzeit: {tzeit}"},
    ]
    return summary, items


class LocalAssistant:
    """Agente offline determinístico de ~0 MB en reposo."""

    def __init__(self, home_dir: Path | None = None, manual_path: Path | None = None) -> None:
        self.home_dir = resolve_user_home(home_dir)
        self.kb = LocalKnowledgeBase(manual_path=manual_path)

    def handle(self, query: str, execute_side_effects: bool = False) -> AssistantResult:
        raw = query.strip()
        if not raw:
            return AssistantResult(
                title="Asistente Local listo",
                summary="Escribí qué necesitás buscar, ordenar, ajustar o preguntar en lenguaje normal.",
                intent="empty",
                actions=[
                    ActionButton("Ver atajos Windows", "prefill_query", {"query": "ver atajos"}),
                    ActionButton("Ordenar Descargas", "prefill_query", {"query": "ordenar descargas"}),
                    ActionButton("¿Por qué está lenta?", "prefill_query", {"query": "por que esta lenta la pc"}),
                ],
            )

        norm = normalize_text(raw)
        tokens = tokenize(raw)

        # 1. Notas rápidas
        if norm.startswith(("anota ", "anotar ", "nota:", "nota ", "recorda ", "recordar ")):
            content = re.sub(r"^(?:anota|anotar|nota:|nota|recorda|recordar)\s+", "", raw, flags=re.IGNORECASE).strip()
            if content:
                note_path = append_quick_note(content, self.home_dir)
                return AssistantResult(
                    title="Nota guardada",
                    summary=f"Se agregó en {note_path}: \"{content}\"",
                    intent="note_add",
                    actions=[
                        ActionButton("Abrir Notas_rapidas.txt", "open_path", {"path": str(note_path)}),
                        ActionButton("Ver últimas notas", "prefill_query", {"query": "ver mis notas"}),
                    ],
                )
        if fuzzy_has_any(tokens, norm, ("ver notas", "mis notas", "notas rapidas", "leer notas")):
            notes = read_quick_notes(self.home_dir)
            items = [{"title": ln, "subtitle": "Nota rápida"} for ln in notes]
            return AssistantResult(
                title="Tus notas rápidas",
                summary=f"Mostrando {len(items)} nota(s) recientes." if items else "Todavía no guardaste notas rápidas.",
                intent="note_list",
                items=items,
            )

        # 2. Calculadora / conversiones
        calc_res = try_calc_or_convert(raw)
        if calc_res is not None:
            return calc_res

        # 3. Corrector ortográfico
        m_spell = re.match(r"^(?:como se escribe|corregi|corregir|ortografia)\s+(.+)$", norm)
        if m_spell:
            return spellcheck_with_hunspell(m_spell.group(1))

        # 4. Resumen de archivo
        if fuzzy_has_any(tokens, norm, ("resumi", "resumir", "resumen")):
            m_path = re.search(r"((?:~/|/|[A-Za-z]:[/\\])[^\n]+?\.[A-Za-z0-9]{2,5}|[^\s]+?\.(?:pdf|txt|md|csv|log|docx|odt|epub))\b", raw, flags=re.IGNORECASE)
            if m_path:
                cand_str = m_path.group(1).strip("\"' ")
                target = Path(cand_str)
                if cand_str.startswith("~/"):
                    target = self.home_dir / cand_str[2:]
                elif not target.is_absolute():
                    target = self.home_dir / cand_str
                return summarize_document_file(target)
            return AssistantResult(
                title="Resumir un documento (TXT, MD, Word/ODT o PDF)",
                summary="Elegí un documento desde tu carpeta personal para generar un resumen extractivo 100% offline.",
                intent="summarize_prompt",
                actions=[ActionButton("Elegir documento para resumir", "summarize_file", {})],
            )

        # 5. Deshacer último ordenamiento
        if fuzzy_has_any(tokens, norm, ("deshacer", "revertir", "volver atras")):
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

        # 6. Limpieza segura de usuario (thumbnails / papelera)
        if fuzzy_has_any(tokens, norm, ("limpiar temporales", "liberar espacio", "limpiar cache", "vaciar papelera", "limpiar miniaturas")):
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

        # 7. Ordenamiento de carpetas (siempre con vista previa)
        if fuzzy_has_any(tokens, norm, ("ordenar", "ordena", "organizar", "organiza", "clasificar", "agrupar")):
            folder = resolve_organize_default_folder(raw, self.home_dir)
            if any(w in tokens for w in ("foto", "fotos", "imagen", "imagenes")) and any(w in tokens for w in ("ano", "anos", "mes", "fecha", "fechas")):
                plan = build_organize_photos_plan(folder)
            elif any(w in tokens for w in ("viejo", "viejos", "antiguo", "antiguos")):
                plan = build_archive_old_plan(folder, min_age_days=30)
            else:
                plan = build_organize_by_type_plan(folder)

            items = [
                {
                    "title": f"{Path(m.src).name}  {m.reason}",
                    "subtitle": f"Destino: {m.dst}",
                    "path": m.src,
                }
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

        # 8. Apariencia XFCE y ergonomía
        if fuzzy_has_any(tokens, norm, ("modo oscuro", "tema oscuro", "dark mode")) or (
            "oscuro" in tokens and any(w in tokens for w in ("modo", "tema", "pon", "pone", "cambia", "cambiar", "usa", "usar", "activa", "activar", "apariencia"))
        ):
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
        if fuzzy_has_any(tokens, norm, ("modo claro", "tema claro", "light mode")) or (
            "claro" in tokens and any(w in tokens for w in ("modo", "tema", "pon", "pone", "cambia", "cambiar", "volve", "volver", "apariencia"))
        ):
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
        has_scale_modifier = any(
            w in tokens for w in ("grande", "agrandar", "chica", "chico", "pequena", "pequeno", "aumentar", "achicar", "tamano", "normal", "dpi")
        )
        if (
            fuzzy_has_any(tokens, norm, ("letra", "fuente", "icono", "iconos", "escala", "dpi"))
            or ("texto" in tokens and has_scale_modifier)
        ) and not any(w in tokens for w in ("ocr", "imagen", "foto", "captura")):
            mode = "large" if any(w in tokens for w in ("grande", "agrandar", "chica", "chico", "pequena", "pequeno", "aumentar")) else "normal"
            return AssistantResult(
                title="Tamaño de letra y barra",
                summary="Podés agrandar el texto y la barra para leer más cómodo o volver al tamaño normal (96 DPI).",
                intent="text_scale",
                actions=[
                    ActionButton("Letra Grande (114 DPI)", "set_text_scale", {"mode": "large"}),
                    ActionButton("Letra Extra Grande (124 DPI)", "set_text_scale", {"mode": "xlarge"}),
                    ActionButton("Tamaño Normal (96 DPI)", "set_text_scale", {"mode": "normal"}),
                ],
            )
        if fuzzy_has_any(tokens, norm, ("barra", "panel")) and any(w in tokens for w in ("ocultar", "oculta", "esconder", "fija", "fijar")):
            hide = any(w in tokens for w in ("ocultar", "oculta", "esconder"))
            return AssistantResult(
                title="Comportamiento de la barra inferior",
                summary="Elegí si la barra estilo Windows se oculta sola o queda fija abajo.",
                intent="panel_autohide",
                actions=[
                    ActionButton("Ocultar automáticamente", "set_panel_autohide", {"enable": True}),
                    ActionButton("Dejar barra fija", "set_panel_autohide", {"enable": False}),
                ]
                if not execute_side_effects
                else [ActionButton("Alternar", "set_panel_autohide", {"enable": not hide})],
            )
        if fuzzy_has_any(tokens, norm, ("luz nocturna", "luz calida", "pantalla calida", "redshift", "filtro azul")):
            enable = not any(w in tokens for w in ("apagar", "desactivar", "quitar", "normal"))
            return AssistantResult(
                title="Luz nocturna offline (Redshift)",
                summary="Ajustá el filtro cálido para cuidar la vista sin conexión.",
                intent="night_light",
                actions=[
                    ActionButton("Activar luz cálida (4300K)", "toggle_night_light", {"enable": True}),
                    ActionButton("Restaurar color normal", "toggle_night_light", {"enable": False}),
                ]
                if enable or True
                else [],
            )

        # 9. Hardware, volumen, IP, batería y rendimiento
        if fuzzy_has_any(tokens, norm, ("lenta", "lento", "trabada", "ram", "memoria", "cpu", "temperatura")):
            return diagnose_system_performance(self.home_dir)

        if fuzzy_has_any(tokens, norm, ("bateria", "cargador", "cuanta carga", "nivel de carga", "ahorro de energia")):
            return battery_status_result()

        if "ip" in tokens or fuzzy_has_any(tokens, norm, ("sftp", "mi ip", "red local")):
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

        if (
            "volumen" in tokens
            or "sonido" in tokens
            or "silenciar" in tokens
            or "silencia" in tokens
            or ("audio" in tokens and any(w in tokens for w in ("subi", "subir", "baja", "bajar", "silenciar", "silencia", "al")))
        ):
            m_pct = re.search(r"(\d{1,3})\s*%?", norm)
            pct = int(m_pct.group(1)) if m_pct else None
            if execute_side_effects:
                if "silenci" in norm or "mute" in norm:
                    _, msg = apply_hardware_action("vol_mute")
                elif pct is not None:
                    _, msg = apply_hardware_action("vol_set", pct)
                elif any(w in tokens for w in ("subi", "subir", "mas")):
                    _, msg = apply_hardware_action("vol_up")
                else:
                    _, msg = apply_hardware_action("vol_down")
            else:
                msg = "Usá los botones rápidos para ajustar el volumen sin abrir paneles."
            return AssistantResult(
                title="Control de volumen",
                summary=msg,
                intent="volume",
                actions=[
                    ActionButton("Subir +10%", "hardware_action", {"action": "vol_up"}),
                    ActionButton("Bajar -10%", "hardware_action", {"action": "vol_down"}),
                    ActionButton("Silenciar / Reactivar", "hardware_action", {"action": "vol_mute"}),
                    ActionButton("Fijar 80%", "hardware_action", {"action": "vol_set", "value": 80}),
                ],
            )

        if fuzzy_has_any(tokens, norm, ("mouse", "raton", "puntero", "cursor", "sensibilidad", "doble clic")):
            return AssistantResult(
                title="Configuración de Mouse y Touchpad",
                summary="Ajustá rapidez, sensibilidad libinput, perfil sin aceleración, rueda, doble clic y tamaño del cursor (0 MB en reposo).",
                intent="mouse_config",
                actions=[
                    ActionButton("Abrir Configurar Mouse", "run_cmd", {"cmd": ["config-mouse"]}),
                    ActionButton("Activar / Desactivar Touchpad", "hardware_action", {"action": "touchpad_toggle"}),
                ],
            )

        if "touchpad" in tokens or "panel tactil" in norm:
            return AssistantResult(
                title="Touchpad (panel táctil)",
                summary="Podés activarlo o desactivarlo al instante (también con Win + Alt + T).",
                intent="touchpad",
                actions=[ActionButton("Activar / Desactivar Touchpad", "hardware_action", {"action": "touchpad_toggle"})],
            )

        if "bluetooth" in tokens:
            return AssistantResult(
                title="Bluetooth",
                summary="Encendé o apagá el Bluetooth para ahorrar batería.",
                intent="bluetooth",
                actions=[
                    ActionButton("Encender Bluetooth", "hardware_action", {"action": "bt_on"}),
                    ActionButton("Apagar Bluetooth", "hardware_action", {"action": "bt_off"}),
                ],
            )

        if ("wifi" in tokens or "wi-fi" in norm) and any(
            w in tokens for w in ("apagar", "apaga", "desactivar", "desactiva", "prender", "prende", "activar", "activa", "encender", "enciende", "conectar", "red", "redes")
        ) and not any(w in tokens for w in ("compartir", "qr", "archivo", "archivos")):
            return AssistantResult(
                title="Control de Wi-Fi y Redes",
                summary="Encendé/apagá la antena Wi-Fi para ahorrar batería o abrí el gestor de conexiones.",
                intent="wifi_control",
                actions=[
                    ActionButton("Encender Wi-Fi", "hardware_action", {"action": "wifi_on"}),
                    ActionButton("Apagar Wi-Fi", "hardware_action", {"action": "wifi_off"}),
                    ActionButton("Configurar redes Wi-Fi", "run_cmd", {"cmd": ["nm-connection-editor"]}),
                    ActionButton("Compartir por Wi-Fi (QR)", "run_cmd", {"cmd": ["compartir-wifi"]}),
                ],
            )

        if "brillo" in tokens or "luminosidad" in tokens:
            return AssistantResult(
                title="Brillo de pantalla",
                summary="Ajustá el brillo rápido para ahorrar batería o cuidar la vista.",
                intent="brightness",
                actions=[
                    ActionButton("Subir brillo +15%", "hardware_action", {"action": "brightness_up"}),
                    ActionButton("Bajar brillo -15%", "hardware_action", {"action": "brightness_down"}),
                    ActionButton("Configuración de Energía", "run_cmd", {"cmd": ["xfce4-power-manager-settings"]}),
                ],
            )

        if any(w in tokens for w in ("proyector", "monitor", "pantalla externa", "hdmi")):
            return AssistantResult(
                title="Proyector o segundo monitor",
                summary="Abrí ARandR para acomodar o duplicar pantallas de forma visual y liviana.",
                intent="display",
                actions=[ActionButton("Abrir ARandR (pantallas)", "run_cmd", {"cmd": ["arandr"]})],
            )

        # Lanzador natural ("abrir calculadora", "abrir lista blanca", etc.)
        m_open = re.match(r"^(?:abri|abrir|abre|ejecuta|ejecutar|inicia|iniciar|lanza|lanzar)\s+(.+)$", norm)
        if m_open:
            target_app = m_open.group(1).strip()
            for aliases, label, cmd, alts in APP_LAUNCH_ALIASES:
                if any(al in target_app for al in aliases):
                    return AssistantResult(
                        title=f"Abrir {label}",
                        summary=f"Listo para abrir {label} (0 MB en reposo hasta que lo inicies).",
                        intent="open_app",
                        actions=[
                            ActionButton(
                                f"Abrir {label}",
                                "run_cmd",
                                {"cmd": cmd, **({"alts": alts} if alts else {})},
                            )
                        ],
                    )

        # Fecha hebrea / hoy (sin interceptar consultas generales de shabat/zmanim que van por KB)
        if re.search(r"\b(?:que fecha hebrea|fecha hebrea hoy|fecha de hoy|que dia es hoy)\b", norm):
            heb_live = _get_today_hebrew_summary()
            if heb_live is not None:
                heb_sum, heb_items = heb_live
                return AssistantResult(
                    title="Fecha de hoy y Calendario Hebreo",
                    summary=heb_sum,
                    intent="hebrew_today",
                    items=heb_items,
                    actions=[ActionButton("Abrir Calendario Hebreo y Zmanim", "run_cmd", {"cmd": ["calendario-hebreo"]})],
                )

        # 10. Atajos de teclado explícitos
        if fuzzy_has_any(tokens, norm, ("atajo", "atajos", "teclas", "teclado", "shortcuts")):
            return AssistantResult(
                title="Atajos estilo Windows en Linux Liviano",
                summary="Atajos principales configurados para trabajar sin usar el mouse:",
                intent="shortcuts",
                items=[
                    {"title": line.split("→", 1)[0].strip(), "subtitle": line.split("→", 1)[1].strip()}
                    for line in WINDOWS_SHORTCUTS_TEXT.splitlines()
                    if "→" in line
                ],
            )

        # 11. Búsqueda de archivos (pesados, duplicados, contenido, nombre/fecha/tipo)
        if fuzzy_has_any(tokens, norm, ("pesados", "pesado", "grandes", "grande", "ocupan mas", "espacio ocupado")):
            folder = resolve_folder_alias(raw, self.home_dir)
            return find_heavy_files(folder)

        if fuzzy_has_any(tokens, norm, ("duplicados", "duplicado", "repetidos", "repetido")):
            folder = resolve_organize_default_folder(raw, self.home_dir)
            return find_duplicate_files(folder)

        m_content = re.search(r"(?:donde dice|que diga|contiene|adentro|texto)\s+(.+)$", norm)
        if m_content and not any(w in tokens for w in ("como", "imagen", "foto", "ocr")):
            phrase = m_content.group(1).strip()
            phrase_clean = re.sub(r"\s+en\s+(?:descargas|documentos|escritorio|home)\b.*$", "", phrase).strip()
            phrase_clean = phrase_clean.strip("\"' ")
            if phrase_clean:
                folder = resolve_folder_alias(raw, self.home_dir)
                return search_in_file_contents(folder, phrase_clean)

        has_web_or_help_context = any(
            w in tokens for w in ("pagina", "web", "sitio", "internet", "rota", "roto", "bloqueada", "bloqueado", "whitelist", "lista")
        )
        has_search_verb = fuzzy_has_any(
            tokens, norm, ("busca", "buscame", "buscar", "encontra", "encontrar", "archivo", "archivos", "carpeta", "mostrame", "dame")
        )
        has_time_hint = any(w in tokens for w in ("hoy", "ayer", "semana", "recientes", "modifique"))
        has_type_filter = bool(_extract_type_extensions(tokens))
        is_howto = norm.startswith(("como ", "que es ", "donde esta ", "por que ", "para que ", "ayuda")) or any(
            p in norm for p in ("carga rota", "no funciona", "no abre", "no puedo", "sin fotos", "sin imagenes")
        )
        is_file_query = (
            not is_howto
            and not has_web_or_help_context
            and (
                has_search_verb
                or has_time_hint
                or (has_type_filter and len(tokens) <= 5)
            )
        )
        if is_file_query:
            return search_files_smart(raw, home_dir=self.home_dir)

        # 12. Base de conocimiento local (SQLite FTS5)
        kb_hits = self.kb.search(raw, limit=4)
        if kb_hits:
            top = kb_hits[0]
            summary_txt = top["body"]
            if top.get("id") == "hebrew_zmanim":
                heb_live = _get_today_hebrew_summary()
                if heb_live is not None:
                    summary_txt = f"{heb_live[0]}\n\n{summary_txt}"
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
            return AssistantResult(
                title=top["title"],
                summary=summary_txt,
                intent="kb_help",
                items=items,
                actions=actions,
            )

        return AssistantResult(
            title="No encontré una coincidencia exacta",
            summary="Probá pedirlo con palabras simples, por ejemplo: 'buscá pdfs de esta semana', 'ordená descargas', 'modo oscuro', 'por qué está lenta' o '15% de 48000'.",
            intent="fallback",
            actions=[
                ActionButton("Ver atajos Windows", "prefill_query", {"query": "ver atajos"}),
                ActionButton("Buscar archivos con FSearch", "run_cmd", {"cmd": ["fsearch"]}),
            ],
        )
