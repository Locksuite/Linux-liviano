#!/usr/bin/env python3
"""LockSuite Linux — Interfaz Material Design 3 fiel a LockSuite Windows (Tkinter, 0 MB en reposo)."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime
import io
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Callable
from urllib.parse import urlparse

try:
    from PIL import Image, ImageChops, ImageDraw

    _HAS_PIL = True
except ImportError:  # pragma: no cover (entorno mínimo sin Pillow)
    Image = None  # type: ignore[assignment]
    ImageChops = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    _HAS_PIL = False

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from whitelist_core import (  # noqa: E402
    DEFAULT_ACCESS_LOG_PATH,
    DEFAULT_AUDIT_LOG_PATH,
    DEFAULT_CONFIG_PATH,
    DEFAULT_DOMAINS_PATH,
    DEFAULT_SQUID_BIN,
    DEFAULT_SQUID_CONF_PATH,
    MIN_ROOT_PASSWORD_LENGTH,
    WhitelistConfig,
    WhitelistError,
    add_blocked_domain,
    add_domain_to_pack,
    apply_config_atomically,
    change_root_password,
    compile_squid_files,
    custom_pack_names,
    export_domains_backup_txt,
    get_squid_service_status,
    import_domains_backup_txt,
    is_root,
    load_config,
    normalize_user_input,
    open_url_as_desktop_user,
    parse_squid_denied_log,
    preset_sync,
    remove_domain_from_config,
    reserved_pack_names,
    reset_factory_presets,
    test_domain_against_config,
    toggle_pack,
    verify_root_password,
)
from whitelist_presets import (  # noqa: E402
    CATALOG_BY_ID,
    CUSTOM_BLOCKED_PACK_NAME,
    CUSTOM_PACK_NAME,
    ID_ALHATORAH,
    ID_ARCA,
    ID_EMESS,
    ID_GMAIL,
    ID_GOOGLE_CALENDAR,
    ID_GOOGLE_CHAT,
    ID_GOOGLE_CONTACTS,
    ID_GOOGLE_DOCS,
    ID_GOOGLE_DRIVE,
    ID_GOOGLE_KEEP,
    ID_GOOGLE_MEET,
    ID_GOOGLE_PHOTOS,
    ID_GOOGLE_TRANSLATE,
    ID_HEBCAL,
    ID_HEBREWBOOKS,
    ID_JDN,
    ID_KOLHALASHON,
    ID_KORE,
    ID_KOSHER_BLOCK,
    ID_MERCADOPAGO,
    ID_MI_ARGENTINA,
    ID_MITMACHIM,
    ID_MYZMANIM,
    ID_OTZAR,
    ID_PROG,
    ID_SEFARIA,
    ID_ZOOM,
    SERVICE_PRESETS,
    covers_kosher_blocked_sites,
    explain_blocked,
    is_kosher_blocked,
    looks_like_certificate_infrastructure,
)

APP_VERSION = "v2.0 · Linux"

# ----------------------------------------------------------------------
# Tokens Material Design 3 / Google (exactos de App.xaml y MainWindow.xaml)
# ----------------------------------------------------------------------
M3_SURFACE = "#F8FAFD"
M3_CONTAINER_LOWEST = "#FFFFFF"
M3_CONTAINER_LOW = "#F0F4F9"
M3_CONTAINER_SEARCH = "#EFF3F8"
M3_CONTAINER = "#E9EEF6"
M3_CONTAINER_HIGH = "#E1E6EE"
M3_RAIL_HOVER = "#E3E8F0"
M3_RAIL_PRESSED = "#D5DCE4"

M3_PRIMARY = "#0B57D0"
M3_PRIMARY_HOVER = "#0842A0"
M3_PRIMARY_CONTAINER = "#D3E3FD"
M3_PRIMARY_CONTAINER_HOVER = "#C2D7FC"
M3_ON_PRIMARY_CONTAINER = "#041E49"
M3_OUTLINE_FOCUS = "#A8C7FA"
M3_OUTLINE_VARIANT = "#DDE3EA"

M3_ON_SURFACE = "#1F1F1F"
M3_ON_SURFACE_VARIANT = "#444746"
M3_MUTED = "#5F6368"
M3_SUBTLE = "#747775"

M3_INFO_BG = "#E8F0FE"
M3_TILE_HOVER = "#F3F7FE"

M3_SUCCESS_BG = "#E6F4EA"
M3_SUCCESS_FG = "#137333"
M3_SUCCESS_CARD_BG = "#F2FBF4"
M3_SUCCESS_BORDER = "#A8DAB5"
M3_SUCCESS_BADGE_BG = "#CEEAD6"
M3_DOT_GREEN = "#1E8E3E"

M3_WARN_BG = "#FEF7E0"
M3_WARN_BORDER = "#FDD663"
M3_WARN_ALT_BORDER = "#F9AB00"
M3_WARN_FG = "#7A4F01"
M3_WARN_TEXT = "#B06000"
M3_DOT_AMBER = "#F9AB00"

M3_ERR_BG = "#FCE8E6"
M3_ERR_CARD_BG = "#FEF2F2"
M3_ERR_BORDER = "#F2B8B5"
M3_ERR_FG = "#C5221F"
M3_ERR_DARK = "#8C1D18"
M3_DOT_RED = "#D93025"

M3_HERO_OK = "#1E40AF"
M3_HERO_ERR = "#991B1B"
M3_HERO_WARN = "#B45309"

FONT_FAMILY = "Sans"
MONO_FAMILY = "Monospace"

# ----------------------------------------------------------------------
# Geometrías vectoriales Material 24x24 (exactas de ServiceVisualRegistry.cs y MainWindow.xaml)
# ----------------------------------------------------------------------
GEO_PADLOCK = (
    "M18,8h-1V6c0-2.76-2.24-5-5-5S7,3.24,7,6v2H6c-1.1,0-2,0.9-2,2v10c0,1.1,0.9,2,2,2h12"
    "c1.1,0,2-0.9,2-2V10C20,8.9,19.1,8,18,8z M12,17c-1.1,0-2-0.9-2-2s0.9-2,2-2s2,0.9,2,2"
    "S13.1,17,12,17z M15.1,8H8.9V6c0-1.71,1.39-3.1,3.1-3.1s3.1,1.39,3.1,3.1V8z"
)
GEO_GRID = (
    "M4,8h4V4H4V8z M10,20h4v-4h-4V20z M4,20h4v-4H4V20z M4,14h4v-4H4V14z M10,14h4v-4h-4V14z "
    "M16,4v4h4V4H16z M10,8h4V4h-4V8z M16,14h4v-4h-4V14z M16,20h4v-4h-4V20z"
)
GEO_HELP = (
    "M11,18h2v-2h-2V18z M12,2C6.48,2,2,6.48,2,12s4.48,10,10,10s10-4.48,10-10S17.52,2,12,2z "
    "M12,20c-4.41,0-8-3.59-8-8s3.59-8,8-8s8,3.59,8,8S16.41,20,12,20z M12,6c-2.21,0-4,1.79-4,4"
    "h2c0-1.1,0.9-2,2-2s2,0.9,2,2c0,2-3,1.75-3,5h2c0-2.25,3-2.5,3-5C16,7.79,14.21,6,12,6z"
)
GEO_GEAR = (
    "M19.14,12.94c0.04-0.31,0.06-0.63,0.06-0.94s-0.02-0.63-0.06-0.94l2.03-1.58c0.18-0.14,"
    "0.23-0.41,0.12-0.61l-1.92-3.32c-0.12-0.22-0.37-0.29-0.59-0.22l-2.39,0.96c-0.5-0.38-1.03-0.7"
    "-1.62-0.94L14.4,2.81c-0.04-0.24-0.24-0.41-0.48-0.41h-3.84c-0.24,0-0.43,0.17-0.47,0.41"
    "L9.25,5.35C8.66,5.59,8.12,5.92,7.63,6.29L5.24,5.33c-0.22-0.08-0.47,0-0.59,0.22L2.74,8.87"
    "C2.62,9.08,2.66,9.34,2.86,9.48l2.03,1.58C4.84,11.37,4.82,11.69,4.82,12s0.02,0.63,0.06,0.94"
    "l-2.03,1.58c-0.18,0.14-0.23,0.41-0.12,0.61l1.92,3.32c0.12,0.22,0.37,0.29,0.59,0.22l2.39-0.96"
    "c0.5,0.38,1.03,0.7,1.62,0.94l0.36,2.54c0.05,0.24,0.24,0.41,0.48,0.41h3.84c0.24,0,0.44-0.17,"
    "0.47-0.41l0.36-2.54c0.59-0.24,1.13-0.56,1.62-0.94l2.39,0.96c0.22,0.08,0.47,0,0.59-0.22"
    "l1.92-3.32c0.12-0.22,0.07-0.47-0.12-0.61L19.14,12.94z M12,15.6c-1.98,0-3.6-1.62-3.6-3.6"
    "s1.62-3.6,3.6-3.6s3.6,1.62,3.6,3.6S13.98,15.6,12,15.6z"
)
GEO_SEARCH = (
    "M15.5,14h-0.79l-0.28-0.27C15.41,12.59,16,11.11,16,9.5C16,5.91,13.09,3,9.5,3S3,5.91,3,9.5"
    "S5.91,16,9.5,16c1.61,0,3.09-0.59,4.23-1.57l0.27,0.28v0.79l5,4.99L20.49,19L15.5,14z "
    "M9.5,14C7.01,14,5,11.99,5,9.5S7.01,5,9.5,5S14,7.01,14,9.5S11.99,14,9.5,14z"
)
GEO_REFRESH = (
    "M17.65,6.35C16.2,4.9,14.21,4,12,4c-4.42,0-7.99,3.58-7.99,8s3.57,8,7.99,8c3.73,0,6.84-2.55,"
    "7.73-6h-2.08c-0.82,2.33-3.04,4-5.65,4c-3.31,0-6-2.69-6-6s2.69-6,6-6c1.66,0,3.14,0.69,"
    "4.22,1.78L13,11h7V4L17.65,6.35z"
)
GEO_INFO = (
    "M12,2C6.48,2,2,6.48,2,12s4.48,10,10,10s10-4.48,10-10S17.52,2,12,2z "
    "M13,17h-2v-6h2V17z M13,9h-2V7h2V9z"
)
GEO_MAIL = "M20,4H4C2.9,4,2,4.9,2,6v12c0,1.1,0.9,2,2,2h16c1.1,0,2-0.9,2-2V6C22,4.9,21.1,4,20,4z M20,8l-8,5L4,8V6l8,5l8-5V8z"
GEO_ACCOUNT_KEY = (
    "M12,12c2.21,0,4-1.79,4-4s-1.79-4-4-4S8,5.79,8,8S9.79,12,12,12z "
    "M12,14c-2.67,0-8,1.34-8,4v2h9.5c-0.32-0.61-0.5-1.28-0.5-2c0-1.66,0.9-3.1,2.24-3.88"
    "C14.12,14.04,12.95,14,12,14z M19,16v-2c0-1.1-0.9-2-2-2s-2,0.9-2,2v2c-0.55,0-1,0.45-1,1v4"
    "c0,0.55,0.45,1,1,1h4c0.55,0,1-0.45,1-1v-4C20,16.45,19.55,16,19,16z "
    "M18,16h-2v-2c0-0.55,0.45-1,1-1s1,0.45,1,1V16z"
)
GEO_CHAT = "M20,2H4C2.9,2,2,2.9,2,4v18l4-4h14c1.1,0,2-0.9,2-2V4C22,2.9,21.1,2,20,2z M8,11H6V9h2V11z M13,11h-2V9h2V11z M18,11h-2V9h2V11z"
GEO_DRIVE = "M7.71,3.5L1.15,15l3.43,6l6.55-11.5L7.71,3.5z M9.73,15L6.3,21h13.12l3.43-6H9.73z M22.28,14L15.42,2H8.58l6.86,12H22.28z"
GEO_DOCS = "M14,2H6C4.9,2,4,2.9,4,4v16c0,1.1,0.9,2,2,2h12c1.1,0,2-0.9,2-2V8L14,2z M16,18H8v-2h8V18z M16,14H8v-2h8V14z M13,9V3.5L18.5,9H13z"
GEO_PHOTOS = "M21,19V5c0-1.1-0.9-2-2-2H5C3.9,3,3,3.9,3,5v14c0,1.1,0.9,2,2,2h14C20.1,21,21,20.1,21,19z M8.5,13.5l2.5,3.01L14.5,12l4.5,6H5L8.5,13.5z"
GEO_KEEP = "M9,21c0,0.55,0.45,1,1,1h4c0.55,0,1-0.45,1-1v-1H9V21z M12,2C8.14,2,5,5.14,5,9c0,2.38,1.19,4.47,3,5.74V17c0,0.55,0.45,1,1,1h6c0.55,0,1-0.45,1-1v-2.26c1.81-1.27,3-3.36,3-5.74C19,5.14,15.86,2,12,2z"
GEO_CALENDAR = "M19,4h-1V2h-2v2H8V2H6v2H5C3.89,4,3.01,4.9,3.01,6L3,20c0,1.1,0.89,2,2,2h14c1.1,0,2-0.9,2-2V6C21,4.9,20.1,4,19,4z M19,20H5V10h14V20z M7,12h5v5H7V12z"
GEO_CONTACTS = "M12,12c2.21,0,4-1.79,4-4s-1.79-4-4-4S8,5.79,8,8S9.79,12,12,12z M12,14c-2.67,0-8,1.34-8,4v2h16v-2C20,15.34,14.67,14,12,14z"
GEO_VIDEO = "M17,10.5V7c0-0.55-0.45-1-1-1H4C3.45,6,3,6.45,3,7v10c0,0.55,0.45,1,1,1h12c0.55,0,1-0.45,1-1v-3.5l4,4v-11L17,10.5z"
GEO_TRANSLATE = (
    "M12.87,15.07l-2.54-2.51l0.03-0.03c1.74-1.94,2.98-4.17,3.71-6.53H17V4h-7V2H8v2H1v1.99h11.17"
    "C11.5,7.92,10.44,9.75,9,11.35C8.07,10.32,7.3,9.19,6.69,8h-2c0.73,1.63,1.73,3.17,2.98,4.56"
    "l-5.09,5.02L4,19l5-5l3.11,3.11L12.87,15.07z M18.5,10h-2L12,22h2l1.12-3h4.75L21,22h2L18.5,10z "
    "M15.88,17l1.62-4.33L19.12,17H15.88z"
)
GEO_BOOK = "M18,2H6C4.9,2,4,2.9,4,4v16c0,1.1,0.9,2,2,2h12c1.1,0,2-0.9,2-2V4C20,2.9,19.1,2,18,2z M6,4h5v8l-2.5-1.5L6,12V4z"
GEO_LIBRARY = "M4,6H2v14c0,1.1,0.9,2,2,2h14v-2H4V6z M20,2H8C6.9,2,6,2.9,6,4v12c0,1.1,0.9,2,2,2h12c1.1,0,2-0.9,2-2V4C22,2.9,21.1,2,20,2z M19,11h-4v4h-2v-4H9V9h4V5h2v4h4V11z"
GEO_AUDIO = "M12,3c-4.97,0-9,4.03-9,9v7c0,1.1,0.9,2,2,2h4v-8H5v-1c0-3.87,3.13-7,7-7s7,3.13,7,7v1h-4v8h4c1.1,0,2-0.9,2-2v-7C21,7.03,16.97,3,12,3z"
GEO_ARCHIVE = "M4,10v7h3v-7H4z M10,10v7h3v-7H10z M2,22h19v-3H2V22z M16,10v7h3v-7H16z M11.5,1L2,6v2h19V6L11.5,1z"
GEO_CLOCK = "M11.99,2C6.47,2,2,6.48,2,12s4.47,10,9.99,10C17.52,22,22,17.52,22,12S17.52,2,11.99,2z M12,20c-4.42,0-8-3.58-8-8s3.58-8,8-8s8,3.58,8,8S16.42,20,12,20z M12.5,7H11v6l5.25,3.15l0.75-1.23l-4.5-2.67V7z"
GEO_FORUM = "M21,6h-2v9H6v2c0,0.55,0.45,1,1,1h11l4,4V7C22,6.45,21.55,6,21,6z M17,12V3c0-0.55-0.45-1-1-1H3C2.45,2,2,2.45,2,3v14l4-4h10C16.55,13,17,12.55,17,12z"
GEO_NEWS = "M20,3H4C2.9,3,2,3.9,2,5v14c0,1.1,0.9,2,2,2h16c1.1,0,2-0.9,2-2V5C22,3.9,21.1,3,20,3z M11,17H5v-6h6V17z M19,17h-6v-2h6V17z M19,13h-6v-2h6V13z M19,9H5V7h14V9z"
GEO_PAYMENT = "M20,4H4C2.89,4,2.01,4.89,2.01,6L2,18c0,1.11,0.89,2,2,2h16c1.11,0,2-0.89,2-2V6C22,4.89,21.11,4,20,4z M20,18H4v-6h16V18z M20,8H4V6h16V8z"
GEO_RECEIPT = "M19.5,3.5L18,2l-1.5,1.5L15,2l-1.5,1.5L12,2l-1.5,1.5L9,2L7.5,3.5L6,2v14H3v3c0,1.66,1.34,3,3,3h12c1.66,0,3-1.34,3-3V2L19.5,3.5z M15,20H6c-0.55,0-1-0.45-1-1v-1h10V20z M19,19c0,0.55-0.45,1-1,1s-1-0.45-1-1v-3H8V5h11V19z M9,7h9v2H9V7z M9,11h9v2H9V11z"
GEO_BADGE = "M20,7h-5V4c0-1.1-0.9-2-2-2h-2C9.9,2,9,2.9,9,4v3H4C2.9,7,2,7.9,2,9v11c0,1.1,0.9,2,2,2h16c1.1,0,2-0.9,2-2V9C22,7.9,21.1,7,20,7z M11,4h2v5h-2V4z M12,12c1.38,0,2.5,1.12,2.5,2.5S13.38,17,12,17s-2.5-1.12-2.5-2.5S10.62,12,12,12z M17,20H7v-0.5c0-1.66,3.33-2.5,5-2.5s5,0.84,5,2.5V20z"
GEO_GLOBE = "M12,2C6.48,2,2,6.48,2,12s4.48,10,10,10s10-4.48,10-10S17.52,2,12,2z M11,19.93c-3.95-0.49-7-3.85-7-7.93c0-0.62,0.08-1.21,0.21-1.79L9,15v1c0,1.1,0.9,2,2,2V19.93z M17.9,17.39c-0.26-0.81-1-1.39-1.9-1.39h-1v-3c0-0.55-0.45-1-1-1H8v-2h2c0.55,0,1-0.45,1-1V7h2c1.1,0,2-0.9,2-2v-0.41c2.93,1.19,5,4.06,5,7.41C20,14.08,19.2,15.97,17.9,17.39z"
GEO_RADIO = "M3.24,6.15C2.51,6.43,2,7.17,2,8v12c0,1.1,0.89,2,2,2h16c1.11,0,2-0.9,2-2V8c0-1.11-0.89-2-2-2H8.3l8.26-3.34L15.88,1L3.24,6.15z M7,20c-1.66,0-3-1.34-3-3s1.34-3,3-3s3,1.34,3,3S8.66,20,7,20z M20,12h-2v-2h-2v2H4V8h16V12z"
GEO_SHIELD = "M12,1L3,5v6c0,5.55,3.84,10.74,9,12c5.16-1.26,9-6.45,9-12V5L12,1z"
GEO_BLOCK = "M12,2C6.48,2,2,6.48,2,12s4.48,10,10,10s10-4.48,10-10S17.52,2,12,2z M4,12c0-4.42,3.58-8,8-8c1.85,0,3.55,0.63,4.9,1.69L5.69,16.9C4.63,15.55,4,13.85,4,12z M12,20c-1.85,0-3.55-0.63-4.9-1.69L18.31,7.1C19.37,8.45,20,10.15,20,12C20,16.42,16.42,20,12,20z"

GOOGLE_ACCOUNT_LOGIN_ID = "google-accounts-login"
CUSTOM_SITE_ID = "custom-site"

SERVICE_VISUALS: dict[str, tuple[str, str, str]] = {
    ID_GMAIL: ("#FCE8E6", "#D93025", GEO_MAIL),
    GOOGLE_ACCOUNT_LOGIN_ID: ("#E8F0FE", "#1A73E8", GEO_ACCOUNT_KEY),
    ID_GOOGLE_CHAT: ("#E6F4EA", "#1E8E3E", GEO_CHAT),
    ID_GOOGLE_DRIVE: ("#FEF7E0", "#E37400", GEO_DRIVE),
    ID_GOOGLE_DOCS: ("#E8F0FE", "#1967D2", GEO_DOCS),
    ID_GOOGLE_PHOTOS: ("#F3E8FD", "#8430CE", GEO_PHOTOS),
    ID_GOOGLE_KEEP: ("#FEF7E0", "#F29900", GEO_KEEP),
    ID_GOOGLE_CALENDAR: ("#E8F0FE", "#1A73E8", GEO_CALENDAR),
    ID_GOOGLE_CONTACTS: ("#E4F7FB", "#007B83", GEO_CONTACTS),
    ID_GOOGLE_MEET: ("#E6F4EA", "#00897B", GEO_VIDEO),
    ID_GOOGLE_TRANSLATE: ("#E8F0FE", "#1A73E8", GEO_TRANSLATE),
    ID_ZOOM: ("#E8F0FE", "#0B5CFF", GEO_VIDEO),
    ID_SEFARIA: ("#E8EAF6", "#283593", GEO_BOOK),
    ID_HEBREWBOOKS: ("#EFEBE9", "#5D4037", GEO_LIBRARY),
    ID_ALHATORAH: ("#E0F2F1", "#00695C", GEO_BOOK),
    ID_KOLHALASHON: ("#E8F0FE", "#1967D2", GEO_AUDIO),
    ID_OTZAR: ("#FFF8E1", "#B06000", GEO_ARCHIVE),
    ID_HEBCAL: ("#E8F5E9", "#2E7D32", GEO_CALENDAR),
    ID_MYZMANIM: ("#FFF3E0", "#E65100", GEO_CLOCK),
    ID_PROG: ("#E8F0FE", "#1565C0", GEO_FORUM),
    ID_MITMACHIM: ("#EDE7F6", "#5E35B1", GEO_FORUM),
    ID_KORE: ("#E0F7FA", "#00838F", GEO_NEWS),
    ID_JDN: ("#FCE8E6", "#C5221F", GEO_NEWS),
    ID_EMESS: ("#E8F0FE", "#0B57D0", GEO_RADIO),
    ID_MERCADOPAGO: ("#E3F2FD", "#0288D1", GEO_PAYMENT),
    ID_ARCA: ("#E8EAF6", "#3949AB", GEO_RECEIPT),
    ID_MI_ARGENTINA: ("#E1F5FE", "#0277BD", GEO_BADGE),
    CUSTOM_SITE_ID: ("#F1F3F4", "#3C4043", GEO_GLOBE),
}


def _service_visual(preset_id: str | None, blocks: bool = False) -> tuple[str, str, str]:
    if blocks:
        return ("#FCE8E6", "#C5221F", GEO_BLOCK)
    if preset_id and preset_id in SERVICE_VISUALS:
        return SERVICE_VISUALS[preset_id]
    return ("#EFF3F8", "#444746", GEO_SHIELD)


# ----------------------------------------------------------------------
# Renderizado SVG Path 24x24 anti-aliased (Pillow PNG -> tk.PhotoImage)
# ----------------------------------------------------------------------
_SVG_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _sample_cubic(p0, p1, p2, p3, steps: int = 8) -> list[tuple[float, float]]:
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _sample_quad(p0, p1, p2, steps: int = 6) -> list[tuple[float, float]]:
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**2) * p0[0] + 2 * mt * t * p1[0] + (t**2) * p2[0]
        y = (mt**2) * p0[1] + 2 * mt * t * p1[1] + (t**2) * p2[1]
        pts.append((x, y))
    return pts


def _parse_svg_subpaths(path_data: str) -> list[list[tuple[float, float]]]:
    tokens = _SVG_TOKEN_RE.findall(path_data)
    subpaths: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    x = y = sx = sy = 0.0
    prev_cp: tuple[float, float] | None = None
    prev_cmd = ""
    cmd = ""
    i = 0

    def _is_cmd(tok: str) -> bool:
        return len(tok) == 1 and tok.isalpha()

    while i < len(tokens):
        if _is_cmd(tokens[i]):
            cmd = tokens[i]
            i += 1
        elif not cmd:
            break

        if cmd in ("M", "m"):
            if cur:
                subpaths.append(cur)
                cur = []
            nx = float(tokens[i])
            ny = float(tokens[i + 1])
            i += 2
            if cmd == "m":
                x += nx
                y += ny
            else:
                x, y = nx, ny
            sx, sy = x, y
            cur.append((x, y))
            prev_cp = None
            prev_cmd = cmd
            cmd = "l" if cmd == "m" else "L"
        elif cmd in ("L", "l"):
            nx = float(tokens[i])
            ny = float(tokens[i + 1])
            i += 2
            x, y = (x + nx, y + ny) if cmd == "l" else (nx, ny)
            cur.append((x, y))
            prev_cp = None
            prev_cmd = cmd
        elif cmd in ("H", "h"):
            nx = float(tokens[i])
            i += 1
            x = x + nx if cmd == "h" else nx
            cur.append((x, y))
            prev_cp = None
            prev_cmd = cmd
        elif cmd in ("V", "v"):
            ny = float(tokens[i])
            i += 1
            y = y + ny if cmd == "v" else ny
            cur.append((x, y))
            prev_cp = None
            prev_cmd = cmd
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, x3, y3 = (float(tokens[i + k]) for k in range(6))
            i += 6
            if cmd == "c":
                p1 = (x + x1, y + y1)
                p2 = (x + x2, y + y2)
                p3 = (x + x3, y + y3)
            else:
                p1, p2, p3 = (x1, y1), (x2, y2), (x3, y3)
            cur.extend(_sample_cubic((x, y), p1, p2, p3))
            prev_cp = p2
            x, y = p3
            prev_cmd = cmd
        elif cmd in ("S", "s"):
            x2, y2, x3, y3 = (float(tokens[i + k]) for k in range(4))
            i += 4
            if prev_cmd in ("C", "c", "S", "s") and prev_cp is not None:
                p1 = (2 * x - prev_cp[0], 2 * y - prev_cp[1])
            else:
                p1 = (x, y)
            if cmd == "s":
                p2 = (x + x2, y + y2)
                p3 = (x + x3, y + y3)
            else:
                p2, p3 = (x2, y2), (x3, y3)
            cur.extend(_sample_cubic((x, y), p1, p2, p3))
            prev_cp = p2
            x, y = p3
            prev_cmd = cmd
        elif cmd in ("Q", "q"):
            x1, y1, x2, y2 = (float(tokens[i + k]) for k in range(4))
            i += 4
            if cmd == "q":
                p1 = (x + x1, y + y1)
                p2 = (x + x2, y + y2)
            else:
                p1, p2 = (x1, y1), (x2, y2)
            cur.extend(_sample_quad((x, y), p1, p2))
            prev_cp = p1
            x, y = p2
            prev_cmd = cmd
        elif cmd in ("Z", "z"):
            if cur:
                subpaths.append(cur)
                cur = []
            x, y = sx, sy
            prev_cp = None
            prev_cmd = cmd
            cmd = ""
        else:
            break

    if cur:
        subpaths.append(cur)
    return subpaths


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _rasterize_evenodd_icon(path_data: str, size: int, color_hex: str) -> "Image.Image":
    ss = 4
    canvas_sz = size * ss
    scale = canvas_sz / 24.0
    mask = Image.new("L", (canvas_sz, canvas_sz), 0)
    for sub in _parse_svg_subpaths(path_data):
        if len(sub) < 3:
            continue
        pts = [(px * scale, py * scale) for px, py in sub]
        layer = Image.new("L", (canvas_sz, canvas_sz), 0)
        ImageDraw.Draw(layer).polygon(pts, fill=255)
        mask = ImageChops.difference(mask, layer)
    color_img = Image.new("RGBA", (canvas_sz, canvas_sz), _hex_to_rgba(color_hex))
    color_img.putalpha(mask)
    return color_img.resize((size, size), Image.Resampling.LANCZOS)


class _IconFactory:
    """Genera y cachea iconos vectoriales Material 3 y badges redondeados (0 deps si falta PIL)."""

    def __init__(self) -> None:
        self._cache: dict[tuple, tk.PhotoImage] = {}
        self._svg_cache: dict[tuple[str, int, str], "Image.Image"] = {}

    def _to_photo(self, pil_img: "Image.Image") -> tk.PhotoImage:
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return tk.PhotoImage(data=b64)

    def _fallback_photo(self, size: int, color_hex: str, bg_hex: str | None = None) -> tk.PhotoImage:
        img = tk.PhotoImage(width=size, height=size)
        if bg_hex:
            img.put(bg_hex, to=(0, 0, size, size))
        pad = max(3, size // 4)
        img.put(color_hex, to=(pad, pad, size - pad, size - pad))
        return img

    def glyph(self, path_data: str, size: int, color_hex: str) -> tk.PhotoImage:
        key = ("glyph", path_data, size, color_hex)
        if key in self._cache:
            return self._cache[key]
        if _HAS_PIL:
            img = self._svg_img(path_data, size, color_hex)
            photo = self._to_photo(img)
        else:
            photo = self._fallback_photo(size, color_hex)
        self._cache[key] = photo
        return photo

    def _svg_img(self, path_data: str, size: int, color_hex: str) -> "Image.Image":
        key = (path_data, size, color_hex)
        if key not in self._svg_cache:
            self._svg_cache[key] = _rasterize_evenodd_icon(path_data, size, color_hex)
        return self._svg_cache[key]

    def badge(
        self,
        box_size: int,
        radius: int,
        bg_hex: str,
        fg_hex: str,
        path_data: str,
        icon_size: int,
        outer_bg: str | None = None,
    ) -> tk.PhotoImage:
        key = ("badge", box_size, radius, bg_hex, fg_hex, path_data, icon_size, outer_bg)
        if key in self._cache:
            return self._cache[key]
        if _HAS_PIL:
            ss = 4
            big = box_size * ss
            base_color = _hex_to_rgba(outer_bg, 255) if outer_bg else (0, 0, 0, 0)
            canvas = Image.new("RGBA", (big, big), base_color)
            draw = ImageDraw.Draw(canvas)
            draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=radius * ss, fill=_hex_to_rgba(bg_hex))
            small = canvas.resize((box_size, box_size), Image.Resampling.LANCZOS)
            icon_img = self._svg_img(path_data, icon_size, fg_hex)
            offset = ((box_size - icon_size) // 2, (box_size - icon_size) // 2)
            small.alpha_composite(icon_img, dest=offset)
            photo = self._to_photo(small)
        else:
            photo = self._fallback_photo(box_size, fg_hex, bg_hex)
        self._cache[key] = photo
        return photo

    def brand_logo(self, dot_color: str) -> tk.PhotoImage:
        key = ("brand", dot_color)
        if key in self._cache:
            return self._cache[key]
        if _HAS_PIL:
            size = 36
            ss = 4
            big = size * ss
            canvas = Image.new("RGBA", (big, big), _hex_to_rgba(M3_CONTAINER_LOW))
            draw = ImageDraw.Draw(canvas)
            draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=10 * ss, fill=_hex_to_rgba(M3_PRIMARY))
            small = canvas.resize((size, size), Image.Resampling.LANCZOS)
            lock_img = self._svg_img(GEO_PADLOCK, 21, "#FFFFFF")
            small.alpha_composite(lock_img, dest=((size - 21) // 2, (size - 21) // 2))
            dot_layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            dd = ImageDraw.Draw(dot_layer)
            cx, cy = (size - 6) * ss, (size - 6) * ss
            r_out = int(5.5 * ss)
            r_in = int(3.8 * ss)
            dd.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), fill=_hex_to_rgba(M3_PRIMARY))
            dd.ellipse((cx - r_in, cy - r_in, cx + r_in, cy + r_in), fill=_hex_to_rgba(dot_color))
            small.alpha_composite(dot_layer.resize((size, size), Image.Resampling.LANCZOS))
            photo = self._to_photo(small)
        else:
            photo = self._fallback_photo(36, "#FFFFFF", M3_PRIMARY)
        self._cache[key] = photo
        return photo


# ----------------------------------------------------------------------
# Utilidades de geometría redondeada para Canvas Tkinter
# ----------------------------------------------------------------------
def _rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float, segs: int = 6) -> list[float]:
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts: list[float] = []
    corners = [
        (x2 - r, y1 + r, -math.pi / 2, 0.0),
        (x2 - r, y2 - r, 0.0, math.pi / 2),
        (x1 + r, y2 - r, math.pi / 2, math.pi),
        (x1 + r, y1 + r, math.pi, 1.5 * math.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for s in range(segs + 1):
            a = a0 + (a1 - a0) * (s / segs)
            pts.append(cx + r * math.cos(a))
            pts.append(cy + r * math.sin(a))
    return pts


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    r: float,
    fill: str,
    outline: str = "",
    width: int = 1,
) -> int:
    pts = _rounded_rect_points(x1, y1, x2, y2, r)
    if not outline or width <= 0:
        return canvas.create_polygon(pts, fill=fill, outline=fill, width=0)
    return canvas.create_polygon(pts, fill=fill, outline=outline, width=width)


def _get_cached_font(widget: tk.Widget, family: str, size: int, weight: str = "normal") -> tkfont.Font:
    root = widget.nametowidget(".")
    cache: dict[tuple[str, int, str], tkfont.Font] | None = getattr(root, "_locksuite_font_cache", None)
    if cache is None:
        cache = {}
        setattr(root, "_locksuite_font_cache", cache)
    key = (family, int(size), weight)
    font = cache.get(key)
    if font is None:
        font = tkfont.Font(root=root, family=family, size=int(size), weight=weight)
        cache[key] = font
    return font


class M3PillButton(tk.Canvas):
    """Botón píldora estilo Material Design 3 con estados hover/press/focus/disabled."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None] | None = None,
        *,
        bg: str = M3_PRIMARY,
        fg: str = "#FFFFFF",
        hover_bg: str = M3_PRIMARY_HOVER,
        press_bg: str | None = None,
        border: str = "",
        border_width: int = 1,
        canvas_bg: str | None = None,
        height: int = 36,
        padx: int = 16,
        radius: int | None = None,
        font_size: int = 9,
        bold: bool = True,
        min_width: int = 0,
        icon: tk.PhotoImage | None = None,
        anchor: str = "center",
        fill_width: bool = False,
        disabled: bool = False,
        badge_text: str = "",
        badge_bg: str = M3_SUCCESS_BG,
        badge_fg: str = M3_SUCCESS_FG,
        badge_font_size: int = 7,
        badge_padx: int = 6,
        badge_height: int = 18,
    ) -> None:
        self._canvas_bg = canvas_bg if canvas_bg is not None else self._safe_parent_bg(parent)
        self._text = text
        self._command = command
        self._bg = bg
        self._fg = fg
        self._hover_bg = hover_bg
        self._press_bg = press_bg if press_bg is not None else hover_bg
        self._border = border
        self._border_width = border_width
        self._height = height
        self._padx = padx
        self._radius = radius if radius is not None else height // 2
        self._font_size = font_size
        self._bold = bold
        self._font = _get_cached_font(parent, FONT_FAMILY, font_size, "bold" if bold else "normal")
        self._min_width = min_width
        self._icon = icon
        self._anchor = anchor
        self._fill_width = fill_width
        self._disabled = disabled
        self._badge_text = badge_text
        self._badge_bg = badge_bg
        self._badge_fg = badge_fg
        self._badge_font_size = badge_font_size
        self._badge_padx = badge_padx
        self._badge_height = badge_height
        self._badge_font = _get_cached_font(parent, FONT_FAMILY, badge_font_size, "bold")
        self._hovered = False
        self._pressed = False
        self._focused = False

        req_w = self._compute_width()
        super().__init__(
            parent,
            width=req_w,
            height=height,
            bg=self._canvas_bg,
            highlightthickness=0,
            bd=0,
            takefocus=0 if disabled else 1,
            cursor="arrow" if disabled else "hand2",
        )
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._on_key)
        self.bind("<space>", self._on_key)
        self._redraw()

    @staticmethod
    def _safe_parent_bg(widget: tk.Widget) -> str:
        try:
            return str(widget.cget("bg"))
        except tk.TclError:
            return M3_SURFACE

    def _compute_width(self) -> int:
        tw = self._font.measure(self._text) if self._text else 0
        icon_w = (self._icon.width() + (8 if self._text else 0)) if self._icon else 0
        badge_w = (self._badge_font.measure(self._badge_text) + self._badge_padx * 2 + 8) if self._badge_text else 0
        return max(self._min_width, tw + icon_w + badge_w + self._padx * 2)

    def set_style(
        self,
        *,
        text: str | None = None,
        bg: str | None = None,
        fg: str | None = None,
        hover_bg: str | None = None,
        press_bg: str | None = None,
        border: str | None = None,
        bold: bool | None = None,
        icon: tk.PhotoImage | None = None,
        disabled: bool | None = None,
        badge_text: str | None = None,
        badge_bg: str | None = None,
        badge_fg: str | None = None,
    ) -> None:
        if text is not None:
            self._text = text
        if bg is not None:
            self._bg = bg
        if fg is not None:
            self._fg = fg
        if hover_bg is not None:
            self._hover_bg = hover_bg
            if press_bg is None:
                self._press_bg = hover_bg
        if press_bg is not None:
            self._press_bg = press_bg
        if border is not None:
            self._border = border
        if bold is not None:
            self._bold = bold
            self._font = _get_cached_font(self, FONT_FAMILY, self._font_size, "bold" if bold else "normal")
        if icon is not None:
            self._icon = icon
        if disabled is not None:
            self._disabled = disabled
            self.configure(cursor="arrow" if disabled else "hand2", takefocus=0 if disabled else 1)
        if badge_text is not None:
            self._badge_text = badge_text
        if badge_bg is not None:
            self._badge_bg = badge_bg
        if badge_fg is not None:
            self._badge_fg = badge_fg
        if not self._fill_width:
            self.configure(width=self._compute_width())
        self._redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        if not self._disabled:
            self._hovered = True
            self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e: tk.Event) -> None:
        if not self._disabled:
            self._pressed = True
            self._redraw()

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and not self._disabled and self._command is not None:
            if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
                self._command()

    def _on_focus_in(self, _e: tk.Event) -> None:
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _e: tk.Event) -> None:
        self._focused = False
        self._redraw()

    def _on_key(self, _e: tk.Event) -> None:
        if not self._disabled and self._command is not None:
            self._command()

    def _redraw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 2:
            w = self._compute_width()
        if h <= 2:
            h = self._height
        if self._disabled:
            fill = "#D5DCE4"
            fg = M3_SUBTLE
            outline = self._border
        elif self._pressed:
            fill = self._press_bg
            fg = self._fg
            outline = self._border
        elif self._hovered:
            fill = self._hover_bg
            fg = self._fg
            outline = self._border
        else:
            fill = self._bg
            fg = self._fg
            outline = self._border

        bw = self._border_width
        if self._focused and not self._disabled:
            outline = M3_PRIMARY
            bw = 2

        pad = 1.0 if bw <= 1 else 1.5
        _draw_rounded_rect(self, pad, pad, w - 1 - pad, h - 1 - pad, self._radius, fill=fill, outline=outline, width=bw)

        cy = h / 2.0
        if self._anchor == "w":
            cx = float(self._padx)
            if self._icon is not None:
                self.create_image(cx + self._icon.width() / 2.0, cy, image=self._icon)
                cx += self._icon.width() + 10
            if self._text:
                self.create_text(cx, cy, text=self._text, fill=fg, font=self._font, anchor="w")
        else:
            tw = self._font.measure(self._text) if self._text else 0
            iw = self._icon.width() if self._icon else 0
            gap = 7 if (self._icon and self._text) else 0
            total = iw + gap + tw
            start_x = (w - total) / 2.0
            if self._icon is not None:
                self.create_image(start_x + iw / 2.0, cy, image=self._icon)
                start_x += iw + gap
            if self._text:
                self.create_text(start_x, cy, text=self._text, fill=fg, font=self._font, anchor="w")

        if self._badge_text:
            bw_px = self._badge_font.measure(self._badge_text) + self._badge_padx * 2
            bh_px = self._badge_height
            bx2 = w - 8.0
            bx1 = bx2 - bw_px
            by1 = (h - bh_px) / 2.0
            by2 = by1 + bh_px
            _draw_rounded_rect(self, bx1, by1, bx2, by2, bh_px / 2.0, fill=self._badge_bg, outline="", width=0)
            self.create_text((bx1 + bx2) / 2.0, cy, text=self._badge_text, fill=self._badge_fg, font=self._badge_font)


class M3PillBadge(tk.Canvas):
    """Pequeña píldora de estado Material Design 3."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        *,
        bg: str = M3_SUCCESS_BG,
        fg: str = M3_SUCCESS_FG,
        border: str = "",
        canvas_bg: str | None = None,
        font_size: int = 8,
        padx: int = 8,
        height: int = 20,
        bold: bool = True,
    ) -> None:
        cbg = canvas_bg if canvas_bg is not None else M3PillButton._safe_parent_bg(parent)
        self._text = text
        self._bg = bg
        self._fg = fg
        self._border = border
        self._height = height
        self._padx = padx
        self._font = _get_cached_font(parent, FONT_FAMILY, font_size, "bold" if bold else "normal")
        req_w = self._font.measure(text) + padx * 2
        super().__init__(parent, width=req_w, height=height, bg=cbg, highlightthickness=0, bd=0)
        self._redraw()

    def set(self, text: str, bg: str, fg: str, border: str = "") -> None:
        self._text = text
        self._bg = bg
        self._fg = fg
        self._border = border
        req_w = self._font.measure(text) + self._padx * 2
        self.configure(width=req_w)
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(int(self.cget("width")), self.winfo_width())
        h = self._height
        _draw_rounded_rect(self, 0.5, 0.5, w - 1.5, h - 1.5, h / 2.0, fill=self._bg, outline=self._border, width=1 if self._border else 0)
        self.create_text(w / 2.0, h / 2.0, text=self._text, fill=self._fg, font=self._font)


class M3Card(tk.Frame):
    """Tarjeta redondeada Material Design 3 usando Canvas de fondo sin bordes duros."""

    def __init__(
        self,
        parent: tk.Widget,
        *,
        bg: str = M3_CONTAINER_LOWEST,
        border: str = M3_OUTLINE_VARIANT,
        radius: int = 14,
        padx: int = 16,
        pady: int = 14,
        outer_bg: str | None = None,
    ) -> None:
        self._outer_bg = outer_bg if outer_bg is not None else M3PillButton._safe_parent_bg(parent)
        self._card_bg = bg
        self._border = border
        self._radius = radius
        super().__init__(parent, bg=self._outer_bg, bd=0, highlightthickness=0)
        self._canvas = tk.Canvas(self, bg=self._outer_bg, bd=0, highlightthickness=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        pad_inset = max(4, min(8, radius // 2))
        self.inner = tk.Frame(self, bg=bg, padx=max(0, padx - pad_inset), pady=max(0, pady - pad_inset), bd=0, highlightthickness=0)
        self.inner.pack(fill=tk.BOTH, expand=True, padx=pad_inset, pady=pad_inset)
        self.bind("<Configure>", self._redraw)

    def set_colors(self, bg: str, border: str) -> None:
        self._card_bg = bg
        self._border = border
        self._recolor_tree(self.inner, bg)
        self._redraw()

    def _recolor_tree(self, widget: tk.Widget, bg: str) -> None:
        if widget is self._canvas:
            return
        try:
            if isinstance(widget, (tk.Frame, tk.Label)):
                widget.configure(bg=bg)
            elif isinstance(widget, tk.Canvas):
                widget.configure(bg=bg)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._recolor_tree(child, bg)

    def _redraw(self, _event: tk.Event | None = None) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 4 or h <= 4:
            return
        self._canvas.delete("all")
        _draw_rounded_rect(
            self._canvas,
            0.5,
            0.5,
            w - 1.5,
            h - 1.5,
            self._radius,
            fill=self._card_bg,
            outline=self._border,
            width=1 if self._border else 0,
        )


class M3PillSearchBar(tk.Frame):
    """Barra de búsqueda píldora estilo Google / LockSuite Windows."""

    def __init__(
        self,
        parent: tk.Widget,
        icons: _IconFactory,
        variable: tk.StringVar,
        placeholder: str,
        *,
        bg: str = M3_CONTAINER_SEARCH,
        outer_bg: str | None = None,
        width: int = 250,
        height: int = 38,
    ) -> None:
        obg = outer_bg if outer_bg is not None else M3PillButton._safe_parent_bg(parent)
        self._bg = bg
        self._height = height
        self._placeholder = placeholder
        self._var = variable
        super().__init__(parent, bg=obg, width=width, height=height, bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._canvas = tk.Canvas(self, bg=obg, bd=0, highlightthickness=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)

        row = tk.Frame(self, bg=bg)
        row.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)

        search_icon = icons.glyph(GEO_SEARCH, 15, M3_MUTED)
        tk.Label(row, image=search_icon, bg=bg, bd=0).pack(side=tk.LEFT, padx=(0, 7))

        self.entry = tk.Entry(
            row,
            textvariable=variable,
            bg=bg,
            fg=M3_ON_SURFACE,
            insertbackground=M3_PRIMARY,
            bd=0,
            highlightthickness=0,
            font=(FONT_FAMILY, 9),
        )
        self.entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._placeholder_lbl = tk.Label(
            row,
            text=placeholder,
            bg=bg,
            fg=M3_SUBTLE,
            font=(FONT_FAMILY, 9),
            anchor="w",
            cursor="xterm",
        )
        self._placeholder_lbl.bind("<Button-1>", lambda _e: self.entry.focus_set())

        self._clear_btn = tk.Label(
            row,
            text="✕",
            bg=bg,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 9, "bold"),
            cursor="hand2",
            padx=4,
        )
        self._clear_btn.bind("<Button-1>", lambda _e: self._clear())

        self.entry.bind("<FocusIn>", lambda _e: self._update_state())
        self.entry.bind("<FocusOut>", lambda _e: self._update_state())
        variable.trace_add("write", lambda *_a: self._update_state())
        self.bind("<Configure>", self._redraw)
        self._update_state()

    def _clear(self) -> None:
        self._var.set("")
        self.entry.focus_set()

    def _update_state(self) -> None:
        has_text = bool(self._var.get())
        if has_text:
            self._placeholder_lbl.place_forget()
            self._clear_btn.pack(side=tk.RIGHT)
        else:
            self._clear_btn.pack_forget()
            self._placeholder_lbl.place(in_=self.entry, x=1, y=0, relheight=1.0)
        self._redraw()

    def _redraw(self, _event: tk.Event | None = None) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 4 or h <= 4:
            return
        try:
            focused = self.focus_get() == self.entry
        except (KeyError, tk.TclError):
            focused = False
        border = M3_PRIMARY if focused else M3_OUTLINE_VARIANT
        bw = 2 if focused else 1
        self._canvas.delete("all")
        _draw_rounded_rect(self._canvas, 1.0, 1.0, w - 2.0, h - 2.0, h / 2.0, fill=self._bg, outline=border, width=bw)


class _ToolTip:
    """Tooltip discreto al pasar el cursor sobre tarjetas."""

    def __init__(self, widget: tk.Widget, text: str, *, track_subtree: bool = False) -> None:
        self.widget = widget
        self.text = text
        self.track_subtree = track_subtree
        self.tw: tk.Toplevel | None = None
        self._after_id: str | None = None
        self.attach(widget)
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def attach(self, target: tk.Widget) -> None:
        target.bind("<Enter>", self._schedule, add="+")
        target.bind("<Leave>", self._maybe_hide, add="+")
        target.bind("<ButtonPress>", self._hide, add="+")

    def _pointer_inside_widget(self) -> bool:
        try:
            px, py = self.widget.winfo_pointerxy()
            hit = self.widget.winfo_containing(px, py)
        except (KeyError, tk.TclError):
            return False
        return hit is not None and (hit == self.widget or str(hit).startswith(str(self.widget) + "."))

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.widget:
            self._hide()

    def _schedule(self, _e: tk.Event) -> None:
        if not self.text or self.tw is not None:
            return
        if self._after_id is not None and self.track_subtree:
            return
        self._cancel()
        self._after_id = self.widget.after(550, self._show)

    def _maybe_hide(self, _e: tk.Event | None = None) -> None:
        if self.track_subtree and self._pointer_inside_widget():
            return
        self._hide()

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _show(self) -> None:
        self._after_id = None
        if self.tw is not None or not self.widget.winfo_exists():
            return
        if self.track_subtree and not self._pointer_inside_widget():
            return
        try:
            x = self.widget.winfo_rootx() + 18
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
        except tk.TclError:
            return
        lbl = tk.Label(
            tw,
            text=self.text,
            bg="#1F1F1F",
            fg="#FFFFFF",
            font=(FONT_FAMILY, 8),
            justify=tk.LEFT,
            wraplength=320,
            padx=9,
            pady=6,
        )
        lbl.pack()
        self.tw = tw

    def _hide(self, _e: tk.Event | None = None) -> None:
        self._cancel()
        if self.tw is not None:
            try:
                self.tw.destroy()
            except tk.TclError:
                pass
            self.tw = None


class _ScrollableView(tk.Frame):
    """Contenedor desplazable liviano compatible con rueda en X11 y Windows."""

    def __init__(self, parent: tk.Widget, bg: str = M3_SURFACE) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)

        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        top = self.winfo_toplevel()
        self._b4 = top.bind("<Button-4>", self._on_mousewheel, add="+")
        self._b5 = top.bind("<Button-5>", self._on_mousewheel, add="+")
        self._bmw = top.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        try:
            top = self.winfo_toplevel()
            if self._b4:
                top.unbind("<Button-4>", self._b4)
            if self._b5:
                top.unbind("<Button-5>", self._b5)
            if self._bmw:
                top.unbind("<MouseWheel>", self._bmw)
        except tk.TclError:
            pass

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window_id, width=max(1, event.width - 10))

    def _on_mousewheel(self, event: tk.Event) -> None:
        if not self.winfo_ismapped():
            return
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        if widget is None or not (widget == self or str(widget).startswith(str(self) + ".")):
            return
        if self.canvas.yview() == (0.0, 1.0):
            return
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(3, "units")
        elif getattr(event, "delta", 0):
            step = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(step * 3, "units")


# ----------------------------------------------------------------------
# Diálogos Material Design 3 fieles a LockSuite Windows
# ----------------------------------------------------------------------
def _make_m3_input(parent: tk.Widget, variable: tk.StringVar, show: str = "") -> tuple[tk.Frame, tk.Entry]:
    wrap = tk.Frame(parent, bg=M3_CONTAINER_LOW, highlightbackground=M3_OUTLINE_VARIANT, highlightcolor=M3_PRIMARY, highlightthickness=1, bd=0)
    ent = tk.Entry(
        wrap,
        textvariable=variable,
        show=show,
        bg=M3_CONTAINER_LOW,
        fg=M3_ON_SURFACE,
        insertbackground=M3_PRIMARY,
        bd=0,
        highlightthickness=0,
        font=(FONT_FAMILY, 10),
    )
    ent.pack(fill=tk.X, padx=10, pady=7)
    return wrap, ent


def _center_modal(win: tk.Toplevel, parent: tk.Misc, width: int, height: int) -> None:
    win.update_idletasks()
    try:
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        if pw > 100 and ph > 100:
            x = max(0, px + (pw - width) // 2)
            y = max(0, py + (ph - height) // 2)
            win.geometry(f"{width}x{height}+{x}+{y}")
            return
    except tk.TclError:
        pass
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    win.geometry(f"{width}x{height}+{max(0, (sw - width) // 2)}+{max(0, (sh - height) // 2)}")


class _PasswordDialog(tk.Toplevel):
    """Diálogo modal fiel a PasswordDialog.xaml de LockSuite Windows."""

    def __init__(
        self,
        parent: tk.Misc,
        header_text: str = "Ingrese la contraseña del administrador",
        subtitle_text: str = "Se requiere autorización para modificar los sitios permitidos o la configuración.",
        ok_text: str = "Desbloquear",
        title: str = "Acceso de Administrador — LockSuite",
    ) -> None:
        super().__init__(parent)
        self.title(title)
        self.configure(bg=M3_SURFACE)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.password: str | None = None

        card = M3Card(self, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=22, pady=20, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)
        body = card.inner

        tk.Label(body, text=header_text, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 12, "bold"), anchor="w", wraplength=350, justify=tk.LEFT).pack(fill=tk.X)
        tk.Label(body, text=subtitle_text, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 9), anchor="w", wraplength=350, justify=tk.LEFT).pack(fill=tk.X, pady=(4, 14))

        self.pw_var = tk.StringVar()
        inp_wrap, self.entry = _make_m3_input(body, self.pw_var, show="•")
        inp_wrap.pack(fill=tk.X)
        self.entry.bind("<Return>", lambda _e: self._on_ok())

        btns = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        btns.pack(fill=tk.X, pady=(16, 0))
        M3PillButton(
            btns, ok_text, self._on_ok, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=18, min_width=108
        ).pack(side=tk.RIGHT)
        M3PillButton(
            btns, "Cancelar", self.destroy, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=16, min_width=90
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        _center_modal(self, parent, 450, 245)
        self.entry.focus_set()

    def _on_ok(self) -> None:
        pw = self.pw_var.get()
        if not pw:
            messagebox.showwarning("Dato requerido", "Por favor ingresá una contraseña.", parent=self)
            self.entry.focus_set()
            return
        self.password = pw
        self.destroy()


class _ChangeRootPasswordDialog(tk.Toplevel):
    """Diálogo M3 para cambiar la contraseña de administración (root del sistema)."""

    def __init__(self, parent: tk.Misc, demo_mode: bool = False, audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH) -> None:
        super().__init__(parent)
        self.title("Cambiar Contraseña de Administración (root) — LockSuite")
        self.configure(bg=M3_SURFACE)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.demo_mode = demo_mode
        self.audit_log_path = audit_log_path
        self.changed = False

        card = M3Card(self, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=22, pady=18, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)
        body = card.inner

        tk.Label(body, text="Cambiar contraseña de administración (root)", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold"), anchor="w", wraplength=460, justify=tk.LEFT).pack(fill=tk.X)

        info_card = M3Card(body, bg=M3_INFO_BG, border=M3_OUTLINE_FOCUS, radius=10, padx=14, pady=10, outer_bg=M3_CONTAINER_LOWEST)
        info_card.pack(fill=tk.X, pady=(8, 12))
        tk.Label(
            info_card.inner,
            text="¿Qué es? Es la contraseña maestra del equipo (usuario root). Protege este panel de LockSuite (vía pkexec), Timeshift y cambios del sistema.\n"
            "Es importante cambiar la contraseña inicial por una propia y segura para que nadie más pueda modificar la lista blanca.",
            bg=M3_INFO_BG,
            fg=M3_ON_PRIMARY_CONTAINER,
            font=(FONT_FAMILY, 8),
            wraplength=405,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X)

        tk.Label(body, text="Contraseña actual de administración (root):", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 8, "bold"), anchor="w").pack(fill=tk.X)
        self.old_var = tk.StringVar()
        w_old, self.old_entry = _make_m3_input(body, self.old_var, show="•")
        w_old.pack(fill=tk.X, pady=(3, 8))

        tk.Label(body, text="Nueva contraseña:", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 8, "bold"), anchor="w").pack(fill=tk.X)
        self.new_var = tk.StringVar()
        w_new, self.new_entry = _make_m3_input(body, self.new_var, show="•")
        w_new.pack(fill=tk.X, pady=(3, 8))

        tk.Label(body, text="Repetir nueva contraseña:", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 8, "bold"), anchor="w").pack(fill=tk.X)
        self.confirm_var = tk.StringVar()
        w_conf, self.conf_entry = _make_m3_input(body, self.confirm_var, show="•")
        w_conf.pack(fill=tk.X, pady=(3, 4))

        tk.Label(
            body,
            text=f"Mínimo {MIN_ROOT_PASSWORD_LENGTH} caracteres (recomendado: 8+ combinando letras y números). No cambia la clave de GRUB.",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=430,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 4))

        self.err_var = tk.StringVar(value="")
        tk.Label(body, textvariable=self.err_var, bg=M3_CONTAINER_LOWEST, fg=M3_ERR_FG, font=(FONT_FAMILY, 8, "bold"), wraplength=430, justify=tk.LEFT, anchor="w").pack(fill=tk.X)

        self.old_entry.bind("<Return>", lambda _e: self.new_entry.focus_set())
        self.new_entry.bind("<Return>", lambda _e: self.conf_entry.focus_set())
        self.conf_entry.bind("<Return>", lambda _e: self._on_save())

        btns = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        btns.pack(fill=tk.X, pady=(12, 0))
        M3PillButton(
            btns, "Guardar nueva contraseña", self._on_save, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=18
        ).pack(side=tk.RIGHT)
        M3PillButton(
            btns, "Cancelar", self.destroy, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=16
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        _center_modal(self, parent, 540, 480)
        self.old_entry.focus_set()

    def _on_save(self) -> None:
        old_pw = self.old_var.get()
        new_pw = self.new_var.get()
        conf_pw = self.confirm_var.get()
        if not old_pw:
            self.err_var.set("Ingresá la contraseña actual de administración (root).")
            self.old_entry.focus_set()
            return
        if len(new_pw) < MIN_ROOT_PASSWORD_LENGTH:
            self.err_var.set(f"La nueva contraseña debe tener al menos {MIN_ROOT_PASSWORD_LENGTH} caracteres.")
            self.new_entry.focus_set()
            return
        if new_pw != conf_pw:
            self.err_var.set("Las nuevas contraseñas no coinciden.")
            self.confirm_var.set("")
            self.conf_entry.focus_set()
            return
        if self.demo_mode:
            messagebox.showinfo(
                "Modo Demo",
                "En Modo Demo no se modifica la contraseña real de root.\n"
                "Al abrir LockSuite como administrador (pkexec), esta acción actualiza la clave de root mediante chpasswd.",
                parent=self,
            )
            self.destroy()
            return
        if not is_root():
            self.err_var.set("Se requieren permisos de administrador (pkexec root) para cambiar la contraseña.")
            return
        ok, err = change_root_password(old_pw, new_pw, audit_log_path=self.audit_log_path)
        if not ok:
            self.err_var.set(err or "No se pudo cambiar la contraseña de root.")
            self.old_entry.focus_set()
            return
        self.changed = True
        messagebox.showinfo(
            "Contraseña actualizada",
            "La contraseña de administración (root) se actualizó correctamente.\n\n"
            "Recordá guardarla en un lugar seguro: se pedirá la próxima vez que abras LockSuite, Timeshift o hagas cambios de sistema.",
            parent=self,
        )
        self.destroy()


class _AddDomainDialog(tk.Toplevel):
    """Diálogo modal fiel a AddDomainDialog.xaml de LockSuite Windows (Permitir / Prohibir)."""

    def __init__(
        self,
        parent: tk.Misc,
        pack_names: list[str],
        reserved_names: list[str],
        default_block: bool = False,
        initial_domain: str = "",
    ) -> None:
        super().__init__(parent)
        self.title("Gestionar Dominio — LockSuite")
        self.configure(bg=M3_SURFACE)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self._reserved = {r.strip().lower() for r in reserved_names if r.strip()}
        self.result: tuple[str, str | None, bool] | None = None

        card = M3Card(self, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=22, pady=18, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)
        body = card.inner

        self.header_lbl = tk.Label(body, text="", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 12, "bold"), anchor="w")
        self.header_lbl.pack(fill=tk.X)
        tk.Label(
            body,
            text="Escribí el dominio, URL o patrón (ej. ejemplo.com, =exacto.com, *.ejemplo.com o lh*.ejemplo.com)",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=390,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 12))

        mode_row = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        mode_row.pack(fill=tk.X, pady=(0, 12))
        self.mode_var = tk.StringVar(value="block" if default_block else "allow")
        tk.Radiobutton(
            mode_row,
            text="Permitir dominio",
            variable=self.mode_var,
            value="allow",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_SUCCESS_FG,
            activebackground=M3_CONTAINER_LOWEST,
            selectcolor=M3_CONTAINER_LOWEST,
            font=(FONT_FAMILY, 9, "bold"),
            cursor="hand2",
            command=self._update_mode_ui,
        ).pack(side=tk.LEFT, padx=(0, 16))
        tk.Radiobutton(
            mode_row,
            text="Prohibir dominio (bloqueo)",
            variable=self.mode_var,
            value="block",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_ERR_FG,
            activebackground=M3_CONTAINER_LOWEST,
            selectcolor=M3_CONTAINER_LOWEST,
            font=(FONT_FAMILY, 9, "bold"),
            cursor="hand2",
            command=self._update_mode_ui,
        ).pack(side=tk.LEFT)

        tk.Label(body, text="Dominio o URL:", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 9, "bold"), anchor="w").pack(fill=tk.X)
        self.domain_var = tk.StringVar(value=initial_domain)
        inp_wrap, self.entry = _make_m3_input(body, self.domain_var)
        inp_wrap.pack(fill=tk.X, pady=(3, 10))
        self.entry.bind("<Return>", lambda _e: self._on_ok())

        self.pack_panel = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        tk.Label(self.pack_panel, text="Paquete de destino:", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 9, "bold"), anchor="w").pack(fill=tk.X)
        safe_packs = [p for p in pack_names if p.strip().lower() not in self._reserved] or [CUSTOM_PACK_NAME]
        self.pack_var = tk.StringVar(value=safe_packs[0])
        self.pack_combo = ttk.Combobox(self.pack_panel, textvariable=self.pack_var, values=safe_packs, font=(FONT_FAMILY, 9))
        self.pack_combo.pack(fill=tk.X, ipady=2, pady=(3, 0))
        self.pack_panel.pack(fill=tk.X)

        btns = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        btns.pack(fill=tk.X, pady=(16, 0))
        self.ok_btn = M3PillButton(
            btns, "Agregar", self._on_ok, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=18, min_width=108
        )
        self.ok_btn.pack(side=tk.RIGHT)
        M3PillButton(
            btns, "Cancelar", self.destroy, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=16, min_width=90
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        self._update_mode_ui()
        _center_modal(self, parent, 500, 360)
        self.entry.focus_set()

    def _update_mode_ui(self) -> None:
        is_block = self.mode_var.get() == "block"
        if is_block:
            self.header_lbl.configure(text="Prohibir dominio (bloqueo con prioridad)")
            self.pack_panel.pack_forget()
            self.ok_btn.set_style(text="Bloquear", bg=M3_ERR_FG, fg="#FFFFFF", hover_bg=M3_ERR_DARK)
        else:
            self.header_lbl.configure(text="Agregar dominio a la lista blanca")
            self.pack_panel.pack(fill=tk.X, before=self.ok_btn.master)
            self.ok_btn.set_style(text="Agregar", bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER)

    def _on_ok(self) -> None:
        raw = self.domain_var.get()
        try:
            pattern = normalize_user_input(raw)
        except ValueError as exc:
            messagebox.showwarning("Dominio inválido", str(exc), parent=self)
            self.entry.focus_set()
            return

        is_block = self.mode_var.get() == "block"
        if not is_block and covers_kosher_blocked_sites(pattern):
            proceed = messagebox.askyesno(
                "Dominio muy amplio",
                f"«{pattern}» abarca el buscador de Google y/o Gemini.\n\n"
                "Esas partes seguirán bloqueadas por el «Bloqueo fijo» mientras esté activo, "
                "pero habilitaría muchos otros servicios de Google (Play, Noticias, Mapas, etc.).\n\n"
                "Para Gmail, Chat, Drive y Fotos conviene usar sus tarjetas en Configuración. ¿Agregar igual?",
                parent=self,
                icon=messagebox.WARNING,
            )
            if not proceed:
                return

        if not is_block:
            pack_name = self.pack_var.get().strip() or CUSTOM_PACK_NAME
            if pack_name.lower() in self._reserved:
                messagebox.showwarning(
                    "Paquete reservado",
                    f"«{pack_name}» es un paquete reservado del sistema o de bloqueo. Elegí o escribí otro nombre.",
                    parent=self,
                )
                self.pack_combo.focus_set()
                return
            self.result = (pattern, pack_name, False)
        else:
            self.result = (pattern, None, True)
        self.destroy()


# ----------------------------------------------------------------------
# Aplicación Principal Material Design 3 — Fiel a LockSuite Windows
# ----------------------------------------------------------------------
class WhitelistManagerApp:
    """Interfaz gráfica principal con diseño Material 3 idéntico a LockSuite Windows."""

    def __init__(
        self,
        root: tk.Tk,
        config_path: Path = DEFAULT_CONFIG_PATH,
        whitelist_dir: Path | None = None,
        squid_conf_path: Path = DEFAULT_SQUID_CONF_PATH,
        access_log_path: Path = DEFAULT_ACCESS_LOG_PATH,
        audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH,
        squid_bin: str = DEFAULT_SQUID_BIN,
        demo_mode: bool = False,
        legacy_domains_path: Path | None = DEFAULT_DOMAINS_PATH,
        explicit_demo: bool = False,
    ) -> None:
        self.root = root
        self.config_path = Path(config_path)
        self.whitelist_dir = Path(whitelist_dir) if whitelist_dir is not None else self.config_path.parent
        self.squid_conf_path = Path(squid_conf_path)
        self.access_log_path = Path(access_log_path)
        self.audit_log_path = Path(audit_log_path)
        self.squid_bin = squid_bin
        self.demo_mode = demo_mode
        self.explicit_demo = explicit_demo
        self.legacy_domains_path = Path(legacy_domains_path) if legacy_domains_path is not None else None

        self.icons = _IconFactory()
        self.config: WhitelistConfig = WhitelistConfig()
        self.current_view = "Aplicaciones"
        self.current_admin_tab = "Lista"
        # Si abrió vía pkexec (root) ya autenticó el usuario; si presiona "Bloquear" queda bloqueado.
        self.admin_unlocked: bool = (not self.demo_mode) and is_root()
        self.expanded_packs: set[str] = set()
        self.cleared_before_ts: float = 0.0
        self._denied_raw_entries = []
        self.denied_entries_cache = []
        self._user_search_after: str | None = None
        self._pack_search_after: str | None = None
        self._denied_filter_after: str | None = None
        self._user_resize_after: str | None = None
        self._svc_resize_after: str | None = None
        self._user_cols = 3
        self._svc_cols = 3
        self._last_user_cw = 0
        self._last_svc_cw = 0

        self.nav_buttons: dict[str, M3PillButton] = {}
        self.admin_tab_buttons: dict[str, M3PillButton] = {}
        self.views: dict[str, tk.Widget] = {}
        self.admin_views: dict[str, tk.Widget] = {}

        self.root.title("LockSuite — Acceso Seguro")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        max_w = max(720, sw - 16)
        max_h = max(480, sh - 52)
        w = min(1100, max_w)
        h = min(710, max_h)
        min_w = min(860, max_w)
        min_h = min(500, max_h)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - 38 - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min_w, min_h)
        self.root.configure(bg=M3_SURFACE)

        self._sidebar_width = 248 if w >= 1080 else 234
        self._setup_ttk_style()
        self._build_shell()
        self.root.bind("<Control-f>", self._on_ctrl_f)
        self.root.bind("<Control-F>", self._on_ctrl_f)
        self.refresh_all(initial=True)

    def _setup_ttk_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Vertical.TScrollbar", background="#CBD5E1", troughcolor=M3_SURFACE, borderwidth=0, arrowsize=12)

    def _on_ctrl_f(self, _e: tk.Event) -> str:
        if self.current_view == "Aplicaciones":
            self.user_search_bar.entry.focus_set()
            self.user_search_bar.entry.select_range(0, tk.END)
        elif self.current_view == "Admin" and self.current_admin_tab == "Lista":
            self.pack_search_bar.entry.focus_set()
            self.pack_search_bar.entry.select_range(0, tk.END)
        return "break"

    def _build_shell(self) -> None:
        container = tk.Frame(self.root, bg=M3_SURFACE)
        container.pack(fill=tk.BOTH, expand=True)

        # ---- Navigation Rail izquierdo (#F0F4F9, borde derecho #DDE3EA) ----
        sidebar = tk.Frame(container, bg=M3_CONTAINER_LOW, width=self._sidebar_width)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        tk.Frame(container, bg=M3_OUTLINE_VARIANT, width=1).pack(side=tk.LEFT, fill=tk.Y)

        # Marca + chip de estado
        brand = tk.Frame(sidebar, bg=M3_CONTAINER_LOW, padx=16, pady=20)
        brand.pack(fill=tk.X)
        brand_row = tk.Frame(brand, bg=M3_CONTAINER_LOW)
        brand_row.pack(fill=tk.X)
        self.brand_logo_lbl = tk.Label(brand_row, image=self.icons.brand_logo(M3_DOT_GREEN), bg=M3_CONTAINER_LOW, bd=0)
        self.brand_logo_lbl.pack(side=tk.LEFT, padx=(0, 10))
        brand_txt = tk.Frame(brand_row, bg=M3_CONTAINER_LOW)
        brand_txt.pack(side=tk.LEFT, fill=tk.X)
        tk.Label(brand_txt, text="LockSuite", bg=M3_CONTAINER_LOW, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 15, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(brand_txt, text="Navegación Segura", bg=M3_CONTAINER_LOW, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)

        self.sidebar_status_pill = M3PillBadge(
            brand, "Protegido", bg=M3_SUCCESS_BG, fg=M3_SUCCESS_FG, canvas_bg=M3_CONTAINER_LOW, font_size=8, padx=10, height=22
        )
        self.sidebar_status_pill.pack(anchor="w", pady=(12, 0))

        # Navegación de usuario (sin Extensiones de Chrome ni Portal Cautivo Windows)
        nav_frame = tk.Frame(sidebar, bg=M3_CONTAINER_LOW, padx=12)
        nav_frame.pack(fill=tk.X)

        self._nav_specs = [
            ("Aplicaciones", "Aplicaciones", GEO_GRID),
            ("Ayuda", "Ayuda", GEO_HELP),
        ]
        for key, label, geo in self._nav_specs:
            icon = self.icons.glyph(geo, 18, M3_ON_SURFACE_VARIANT)
            btn = M3PillButton(
                nav_frame,
                label,
                lambda k=key: self.switch_view(k),
                bg=M3_CONTAINER_LOW,
                fg=M3_ON_SURFACE_VARIANT,
                hover_bg=M3_RAIL_HOVER,
                press_bg=M3_RAIL_PRESSED,
                canvas_bg=M3_CONTAINER_LOW,
                height=42,
                padx=12,
                font_size=10,
                bold=False,
                icon=icon,
                anchor="w",
                fill_width=True,
            )
            btn.pack(fill=tk.X, pady=2)
            self.nav_buttons[key] = btn

        # Footer inferior: separador + botón Configuración (engranaje) + versión
        bottom = tk.Frame(sidebar, bg=M3_CONTAINER_LOW, padx=12, pady=14)
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Frame(bottom, bg=M3_OUTLINE_VARIANT, height=1).pack(fill=tk.X, padx=4, pady=(0, 10))

        gear_row = tk.Frame(bottom, bg=M3_CONTAINER_LOW)
        gear_row.pack(fill=tk.X)
        self.gear_btn = M3PillButton(
            gear_row,
            "Configuración",
            self._on_open_settings,
            bg=M3_CONTAINER_LOW,
            fg=M3_ON_SURFACE_VARIANT,
            hover_bg=M3_RAIL_HOVER,
            press_bg=M3_RAIL_PRESSED,
            canvas_bg=M3_CONTAINER_LOW,
            height=42,
            padx=10,
            font_size=9,
            bold=False,
            icon=self.icons.glyph(GEO_GEAR, 17, M3_ON_SURFACE_VARIANT),
            anchor="w",
            fill_width=True,
        )
        self.gear_btn.pack(fill=tk.X)

        self._update_gear_badge()

        tk.Label(bottom, text=APP_VERSION, bg=M3_CONTAINER_LOW, fg=M3_SUBTLE, font=(FONT_FAMILY, 8), anchor="w").pack(
            fill=tk.X, padx=12, pady=(8, 0)
        )

        # ---- Área principal derecha ----
        right = tk.Frame(container, bg=M3_SURFACE)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.banner_host = tk.Frame(right, bg=M3_SURFACE, padx=22)
        self.banner_host.pack(fill=tk.X, pady=(12, 0))

        self.view_host = tk.Frame(right, bg=M3_SURFACE, padx=22, pady=8)
        self.view_host.pack(fill=tk.BOTH, expand=True)

        self._build_aplicaciones_view()
        self._build_ayuda_view()
        self._build_admin_view()

        self.switch_view("Aplicaciones")

    def _update_gear_badge(self) -> None:
        self.gear_btn.set_style(badge_text="Admin" if self.admin_unlocked else "")

    def _render_alert_banners(self, squid_state: str) -> None:
        for child in self.banner_host.winfo_children():
            child.destroy()

        shown = False
        if self.demo_mode:
            card = M3Card(self.banner_host, bg=M3_WARN_BG, border=M3_WARN_BORDER, radius=12, padx=14, pady=9, outer_bg=M3_SURFACE)
            card.pack(fill=tk.X, pady=(0, 8))
            tk.Label(
                card.inner,
                text="⚠  Modo vista previa (sin privilegios root): los cambios se muestran solo en memoria y no modifican /etc/whitelist ni Squid.",
                bg=M3_WARN_BG,
                fg=M3_WARN_FG,
                font=(FONT_FAMILY, 9),
                wraplength=680,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X)
            shown = True
        elif squid_state not in ("active", "unknown"):
            card = M3Card(self.banner_host, bg=M3_ERR_BG, border=M3_ERR_BORDER, radius=12, padx=14, pady=9, outer_bg=M3_SURFACE)
            card.pack(fill=tk.X, pady=(0, 8))
            tk.Label(
                card.inner,
                text="⛔  El servicio Squid no está activo. La navegación filtrada permanecerá bloqueada hasta iniciarlo (systemctl restart squid).",
                bg=M3_ERR_BG,
                fg=M3_ERR_DARK,
                font=(FONT_FAMILY, 9),
                wraplength=680,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X)
            shown = True

        self.banner_host.pack_configure(pady=(12, 0) if shown else (4, 0))

    def _update_sidebar_status(self, squid_state: str) -> None:
        if self.demo_mode:
            self.brand_logo_lbl.configure(image=self.icons.brand_logo(M3_DOT_AMBER))
            self.sidebar_status_pill.set("Vista previa", M3_WARN_BG, M3_WARN_TEXT)
        elif squid_state not in ("active", "unknown"):
            self.brand_logo_lbl.configure(image=self.icons.brand_logo(M3_DOT_RED))
            self.sidebar_status_pill.set("Sin conexión", M3_ERR_BG, M3_ERR_FG)
        else:
            self.brand_logo_lbl.configure(image=self.icons.brand_logo(M3_DOT_GREEN))
            self.sidebar_status_pill.set("Protegido", M3_SUCCESS_BG, M3_SUCCESS_FG)

    def switch_view(self, key: str) -> None:
        self.current_view = key
        for name, widget in self.views.items():
            if name == key:
                widget.pack(fill=tk.BOTH, expand=True)
            else:
                widget.pack_forget()

        for name, label, geo in self._nav_specs:
            btn = self.nav_buttons[name]
            active = name == key
            fg = M3_ON_PRIMARY_CONTAINER if active else M3_ON_SURFACE_VARIANT
            btn.set_style(
                bg=M3_PRIMARY_CONTAINER if active else M3_CONTAINER_LOW,
                fg=fg,
                hover_bg=M3_PRIMARY_CONTAINER_HOVER if active else M3_RAIL_HOVER,
                bold=active,
                icon=self.icons.glyph(geo, 18, fg),
            )

        gear_active = key == "Admin"
        gfg = M3_ON_PRIMARY_CONTAINER if gear_active else M3_ON_SURFACE_VARIANT
        self.gear_btn.set_style(
            bg=M3_PRIMARY_CONTAINER if gear_active else M3_CONTAINER_LOW,
            fg=gfg,
            hover_bg=M3_PRIMARY_CONTAINER_HOVER if gear_active else M3_RAIL_HOVER,
            bold=gear_active,
            icon=self.icons.glyph(GEO_GEAR, 18, gfg),
        )
        self._update_gear_badge()

        if key == "Aplicaciones":
            self.root.after_idle(self._render_user_apps)
        elif key == "Admin" and self.current_admin_tab == "Lista":
            self.root.after_idle(self._render_service_cards)

    def _on_open_settings(self) -> None:
        if self.explicit_demo:
            self.admin_unlocked = True
            self.switch_view("Admin")
            return

        if not is_root():
            self._show_non_root_access_dialog()
            return

        if not self.admin_unlocked:
            dlg = _PasswordDialog(
                self.root,
                header_text="Ingrese la contraseña del administrador",
                subtitle_text="Ingresá la contraseña de root para volver a desbloquear la configuración de LockSuite.",
                ok_text="Desbloquear",
            )
            self.root.wait_window(dlg)
            if dlg.password is None:
                return
            ok, err = verify_root_password(dlg.password)
            if not ok:
                messagebox.showwarning("Autenticación denegada", err or "Contraseña incorrecta.", parent=self.root)
                return
            self.admin_unlocked = True
            self._update_gear_badge()

        self.switch_view("Admin")

    def _show_non_root_access_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Acceso de Administrador — LockSuite")
        win.configure(bg=M3_SURFACE)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        card = M3Card(win, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=22, pady=18, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)
        body = card.inner
        tk.Label(body, text="Se requieren permisos de administrador", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 12, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            body,
            text="Abrí LockSuite con permisos de root (pkexec) para modificar sitios permitidos, bloqueos o la contraseña de administración.",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 9),
            wraplength=390,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(6, 16))

        def _relaunch_pkexec() -> None:
            win.destroy()
            launcher = "/usr/local/bin/whitelist-manager"
            if shutil.which("pkexec") and Path(launcher).exists():
                subprocess.Popen(["pkexec", launcher], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.root.destroy()
            else:
                messagebox.showinfo("No disponible", "No se encontró pkexec o /usr/local/bin/whitelist-manager en este equipo.", parent=self.root)

        def _preview() -> None:
            win.destroy()
            self.demo_mode = True
            self.explicit_demo = True
            self.admin_unlocked = True
            self.refresh_all()
            self.switch_view("Admin")

        btns = tk.Frame(body, bg=M3_CONTAINER_LOWEST)
        btns.pack(fill=tk.X)
        M3PillButton(btns, "Desbloquear (pkexec)", _relaunch_pkexec, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=16).pack(side=tk.RIGHT)
        M3PillButton(btns, "Solo lectura", _preview, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=14).pack(side=tk.RIGHT, padx=(0, 8))
        win.bind("<Escape>", lambda _e: win.destroy())
        _center_modal(win, self.root, 460, 225)

    def _on_lock_admin(self) -> None:
        self.admin_unlocked = False
        self._update_gear_badge()
        self.switch_view("Aplicaciones")

    # ------------------------------------------------------------------
    # 1. VISTA USUARIO: APLICACIONES PERMITIDAS (ViewInicio de Windows)
    # ------------------------------------------------------------------
    def _build_aplicaciones_view(self) -> None:
        sv = _ScrollableView(self.view_host, bg=M3_SURFACE)
        self.views["Aplicaciones"] = sv
        self._apps_scroll = sv
        body = sv.inner

        # Barra superior Google-style
        hdr = tk.Frame(body, bg=M3_SURFACE)
        hdr.pack(fill=tk.X, pady=(6, 14))
        hdr_left = tk.Frame(hdr, bg=M3_SURFACE)
        hdr_left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 12))
        tk.Label(hdr_left, text="Tus aplicaciones permitidas", bg=M3_SURFACE, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 17, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            hdr_left,
            text="Hacé clic en cualquier página o aplicación para abrirla en tu navegador.",
            bg=M3_SURFACE,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 9),
            wraplength=420,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 0))

        hdr_right = tk.Frame(hdr, bg=M3_SURFACE)
        hdr_right.pack(side=tk.RIGHT, anchor="center")
        self.user_search_var = tk.StringVar()
        self.user_search_var.trace_add("write", lambda *_a: self._schedule_user_filter())
        self.user_search_bar = M3PillSearchBar(
            hdr_right,
            self.icons,
            self.user_search_var,
            "Buscar página...",
            bg=M3_CONTAINER_SEARCH,
            outer_bg=M3_SURFACE,
            width=225,
            height=38,
        )
        self.user_search_bar.pack(side=tk.LEFT, padx=(0, 8))

        M3PillButton(
            hdr_right,
            "",
            self.refresh_all,
            bg=M3_CONTAINER_LOWEST,
            fg=M3_ON_SURFACE_VARIANT,
            hover_bg=M3_CONTAINER_LOW,
            border=M3_OUTLINE_VARIANT,
            canvas_bg=M3_SURFACE,
            height=38,
            padx=10,
            min_width=38,
            icon=self.icons.glyph(GEO_REFRESH, 18, M3_ON_SURFACE_VARIANT),
        ).pack(side=tk.LEFT)

        # Banner de ayuda de inicio de sesión Google
        self.google_tip_card = M3Card(body, bg=M3_INFO_BG, border="", radius=12, padx=14, pady=10, outer_bg=M3_SURFACE)
        tip_row = tk.Frame(self.google_tip_card.inner, bg=M3_INFO_BG)
        tip_row.pack(fill=tk.X)
        tk.Label(tip_row, image=self.icons.glyph(GEO_INFO, 18, M3_PRIMARY), bg=M3_INFO_BG, bd=0).pack(side=tk.LEFT, anchor="n", padx=(0, 10), pady=(1, 0))
        self.google_tip_var = tk.StringVar(value="")
        self.google_tip_lbl = tk.Label(
            tip_row,
            textvariable=self.google_tip_var,
            bg=M3_INFO_BG,
            fg=M3_ON_PRIMARY_CONTAINER,
            font=(FONT_FAMILY, 9),
            wraplength=650,
            justify=tk.LEFT,
            anchor="w",
        )
        self.google_tip_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Grilla principal de lanzadores
        self.user_apps_grid = tk.Frame(body, bg=M3_SURFACE)
        self.user_apps_grid.pack(fill=tk.X)

        # Sección "Otras páginas permitidas"
        self.custom_apps_section = tk.Frame(body, bg=M3_SURFACE)
        tk.Label(
            self.custom_apps_section,
            text="Otras páginas permitidas",
            bg=M3_SURFACE,
            fg=M3_ON_SURFACE,
            font=(FONT_FAMILY, 12, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(14, 10))
        self.custom_apps_grid = tk.Frame(self.custom_apps_section, bg=M3_SURFACE)
        self.custom_apps_grid.pack(fill=tk.X)

        # Estado vacío
        self.user_empty_card = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=24, pady=24, outer_bg=M3_SURFACE)
        self.empty_title_var = tk.StringVar(value="")
        self.empty_sub_var = tk.StringVar(value="")
        tk.Label(self.user_empty_card.inner, textvariable=self.empty_title_var, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold")).pack()
        tk.Label(self.user_empty_card.inner, textvariable=self.empty_sub_var, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 9)).pack(pady=(5, 12))
        self.empty_clear_btn = M3PillButton(
            self.user_empty_card.inner,
            "Mostrar todas",
            lambda: self.user_search_var.set(""),
            bg=M3_PRIMARY_CONTAINER,
            fg=M3_ON_PRIMARY_CONTAINER,
            hover_bg=M3_PRIMARY_CONTAINER_HOVER,
            canvas_bg=M3_CONTAINER_LOWEST,
            height=34,
            padx=16,
        )

        sv.canvas.bind("<Configure>", self._on_user_canvas_resize, add="+")

    def _on_user_canvas_resize(self, event: tk.Event) -> None:
        new_cols = 3 if event.width >= 750 else 2
        if new_cols != self._user_cols or abs(event.width - self._last_user_cw) >= 50:
            if self._user_resize_after is not None:
                try:
                    self.root.after_cancel(self._user_resize_after)
                except tk.TclError:
                    pass
            self._user_resize_after = self.root.after(40, self._render_user_apps)

    def _schedule_user_filter(self) -> None:
        if self._user_search_after is not None:
            try:
                self.root.after_cancel(self._user_search_after)
            except tk.TclError:
                pass
        self._user_search_after = self.root.after(100, self._render_user_apps)

    def _build_user_shortcuts(self) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        packs_by_id = {p.id: p for p in self.config.packs if p.id}
        allow_google_accounts = (
            not self.config.is_hard_blocked("accounts.google.com")
            and any(
                p.enabled and not p.blocks and any(self._pattern_matches_host(d, "accounts.google.com") for d in p.domains)
                for p in self.config.packs
            )
        )
        gmail_pack = packs_by_id.get(ID_GMAIL)
        gmail_preset = CATALOG_BY_ID.get(ID_GMAIL)
        gmail_enabled = bool(
            gmail_pack
            and gmail_pack.enabled
            and gmail_preset
            and not self._is_url_blocked(gmail_preset.open_url)
        )

        main_apps: list[dict[str, str]] = []
        inserted_login = False

        def _google_login_item() -> dict[str, str]:
            return {
                "key": GOOGLE_ACCOUNT_LOGIN_ID,
                "preset_id": GOOGLE_ACCOUNT_LOGIN_ID,
                "title": "Abrir Mail si no está abierta la cuenta" if gmail_enabled else "Iniciar sesión en Google (cuenta)",
                "subtitle": (
                    "Iniciá sesión en accounts.google.com primero para entrar a Gmail, Drive, Docs o cualquier app de Google."
                    if gmail_enabled
                    else "Iniciá sesión en accounts.google.com primero para entrar a Drive, Docs o cualquier app de Google habilitada."
                ),
                "badge": "Iniciar sesión Google",
                "url": "https://accounts.google.com/",
                "tooltip": "Abre accounts.google.com para iniciar sesión en cualquier app de Google cuando todavía no hay cuenta abierta (evita redirigir a Workspace).",
            }

        for preset in SERVICE_PRESETS:
            pack = packs_by_id.get(preset.id)
            if not (pack and pack.enabled and preset.open_url):
                continue
            if self._is_url_blocked(preset.open_url):
                continue
            main_apps.append(
                {
                    "key": preset.id,
                    "preset_id": preset.id,
                    "title": preset.title or preset.name,
                    "subtitle": preset.description,
                    "badge": "",
                    "url": preset.open_url,
                    "tooltip": f"{preset.open_url}\n\nNota: {preset.notice}" if preset.notice else f"Abrir {preset.title or preset.name} ({preset.open_url})",
                }
            )
            if not inserted_login and allow_google_accounts and preset.id == ID_GMAIL:
                main_apps.append(_google_login_item())
                inserted_login = True

        if not inserted_login and allow_google_accounts:
            main_apps.insert(0, _google_login_item())

        known_hosts = {"accounts.google.com"}
        for app in main_apps:
            host = urlparse(app["url"]).hostname
            if host:
                known_hosts.add(host.lower())

        custom_apps: list[dict[str, str]] = []
        for pack in self.config.packs:
            if pack.built_in or pack.blocks or not pack.enabled:
                continue
            for raw in pack.domains:
                pat = raw.strip().lower().rstrip(".")
                if not pat or "*" in pat:
                    continue
                host = pat[1:] if pat.startswith(("=", ".")) else pat
                if "." not in host or looks_like_certificate_infrastructure(host):
                    continue
                if self.config.is_hard_blocked(host) or is_kosher_blocked(host):
                    continue
                if host in known_hosts:
                    continue
                known_hosts.add(host)
                custom_apps.append(
                    {
                        "key": f"custom:{host}",
                        "preset_id": CUSTOM_SITE_ID,
                        "title": host,
                        "subtitle": f"Sitio permitido ({pack.name})",
                        "badge": "",
                        "url": f"https://{host}/",
                        "tooltip": f"Abrir https://{host}/",
                    }
                )
        return main_apps, custom_apps

    def _pattern_matches_host(self, pattern: str, host: str) -> bool:
        from whitelist_core import pattern_matches

        return pattern_matches(pattern, host)

    def _is_url_blocked(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return bool(host) and (self.config.is_hard_blocked(host) or is_kosher_blocked(host))

    def _render_user_apps(self) -> None:
        for child in self.user_apps_grid.winfo_children():
            child.destroy()
        for child in self.custom_apps_grid.winfo_children():
            child.destroy()

        main_apps, custom_apps = self._build_user_shortcuts()
        q = self.user_search_var.get().strip().lower()
        if q:
            main_apps = [a for a in main_apps if q in a["title"].lower() or q in a["subtitle"].lower() or q in a["url"].lower()]
            custom_apps = [a for a in custom_apps if q in a["title"].lower() or q in a["subtitle"].lower()]

        has_google_tip = any(a["key"] == GOOGLE_ACCOUNT_LOGIN_ID for a in main_apps)
        if has_google_tip:
            gmail_on = any(a["key"] == ID_GMAIL for a in main_apps)
            self.google_tip_var.set(
                "¿Todavía no iniciaste sesión en Google? Usá la tarjeta «Abrir Mail si no está abierta la cuenta» (accounts.google.com) primero para entrar a Gmail, Drive, Docs o cualquier app de Google."
                if gmail_on
                else "¿Todavía no iniciaste sesión en Google? Usá la tarjeta «Iniciar sesión en Google (cuenta)» (accounts.google.com) primero para entrar a Drive, Docs o cualquier app de Google habilitada."
            )
            self.google_tip_card.pack(fill=tk.X, pady=(0, 14), before=self.user_apps_grid)
        else:
            self.google_tip_card.pack_forget()

        cw = self._apps_scroll.canvas.winfo_width()
        if cw <= 1:
            cw = max(self.root.winfo_width() - self._sidebar_width - 70, 560)
        self._last_user_cw = cw
        inner_w = max(320, cw - 12)
        self.google_tip_lbl.configure(wraplength=max(320, inner_w - 64))

        cols = 3 if cw >= 750 else 2
        self._user_cols = cols
        for c in range(3):
            self.user_apps_grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="uapp" if c < cols else "")
            self.custom_apps_grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="capp" if c < cols else "")
        card_wrap = max(130, (inner_w - (cols - 1) * 12) // cols - 34)

        for idx, app in enumerate(main_apps):
            r, c = divmod(idx, cols)
            pad_r = 0 if c == cols - 1 else 12
            bg_hex, fg_hex, geo = _service_visual(app["preset_id"])
            card = M3Card(self.user_apps_grid, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=16, pady=15, outer_bg=M3_SURFACE)
            card.grid(row=r, column=c, sticky="nsew", padx=(0, pad_r), pady=(0, 12))
            self._wire_tile_interactions(card, app["url"], app["tooltip"], M3_CONTAINER_LOWEST, M3_TILE_HOVER, M3_INFO_BG, M3_OUTLINE_VARIANT, M3_OUTLINE_FOCUS)

            top = tk.Frame(card.inner, bg=M3_CONTAINER_LOWEST)
            top.pack(fill=tk.X)
            badge_img = self.icons.badge(42, 12, bg_hex, fg_hex, geo, 22, outer_bg=None)
            tk.Label(top, image=badge_img, bg=M3_CONTAINER_LOWEST, bd=0).pack(side=tk.LEFT)
            if app["badge"]:
                M3PillBadge(top, app["badge"], bg=M3_PRIMARY_CONTAINER, fg=M3_ON_PRIMARY_CONTAINER, canvas_bg=M3_CONTAINER_LOWEST, font_size=7, padx=8, height=20).pack(side=tk.LEFT, padx=(8, 0), anchor="n")
            tk.Label(top, text="↗", bg=M3_CONTAINER_LOWEST, fg=M3_SUBTLE, font=(FONT_FAMILY, 11)).pack(side=tk.RIGHT, anchor="n")

            tk.Label(
                card.inner,
                text=app["title"],
                bg=M3_CONTAINER_LOWEST,
                fg=M3_ON_SURFACE,
                font=(FONT_FAMILY, 11, "bold"),
                wraplength=card_wrap,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X, pady=(10, 0))
            tk.Label(
                card.inner,
                text=app["subtitle"],
                bg=M3_CONTAINER_LOWEST,
                fg=M3_MUTED,
                font=(FONT_FAMILY, 8),
                wraplength=card_wrap,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X, pady=(4, 0))

        if custom_apps:
            self.custom_apps_section.pack(fill=tk.X)
            for idx, app in enumerate(custom_apps):
                r, c = divmod(idx, cols)
                pad_r = 0 if c == cols - 1 else 12
                bg_hex, fg_hex, geo = _service_visual(CUSTOM_SITE_ID)
                card = M3Card(self.custom_apps_grid, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=14, padx=14, pady=12, outer_bg=M3_SURFACE)
                card.grid(row=r, column=c, sticky="nsew", padx=(0, pad_r), pady=(0, 10))
                self._wire_tile_interactions(card, app["url"], app["tooltip"], M3_CONTAINER_LOWEST, M3_TILE_HOVER, M3_INFO_BG, M3_OUTLINE_VARIANT, M3_OUTLINE_FOCUS)

                row = tk.Frame(card.inner, bg=M3_CONTAINER_LOWEST)
                row.pack(fill=tk.X)
                badge_img = self.icons.badge(38, 10, bg_hex, fg_hex, geo, 19, outer_bg=None)
                tk.Label(row, image=badge_img, bg=M3_CONTAINER_LOWEST, bd=0).pack(side=tk.LEFT, padx=(0, 10))
                txt = tk.Frame(row, bg=M3_CONTAINER_LOWEST)
                txt.pack(side=tk.LEFT, fill=tk.X, expand=True)
                tk.Label(txt, text=app["title"], bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(fill=tk.X)
                tk.Label(txt, text=app["subtitle"], bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)
                tk.Label(row, text="↗", bg=M3_CONTAINER_LOWEST, fg=M3_SUBTLE, font=(FONT_FAMILY, 10)).pack(side=tk.RIGHT)
        else:
            self.custom_apps_section.pack_forget()

        if not main_apps and not custom_apps:
            self.empty_title_var.set("No se encontraron aplicaciones que coincidan con tu búsqueda" if q else "No hay aplicaciones habilitadas para mostrar")
            self.empty_sub_var.set("Probá borrar o cambiar el texto de búsqueda." if q else "Hacé clic en Configuración (abajo a la izquierda) para habilitar servicios.")
            if q:
                self.empty_clear_btn.pack()
            else:
                self.empty_clear_btn.pack_forget()
            self.user_empty_card.pack(fill=tk.X, pady=(12, 0))
        else:
            self.user_empty_card.pack_forget()

    def _wire_tile_interactions(
        self,
        card: M3Card,
        url: str,
        tooltip: str,
        idle_bg: str,
        hover_bg: str,
        press_bg: str,
        idle_border: str,
        hover_border: str,
    ) -> None:
        tip = _ToolTip(card, tooltip, track_subtree=True)

        def _pointer_in_card() -> bool:
            try:
                px, py = self.root.winfo_pointerxy()
                hit = self.root.winfo_containing(px, py)
            except (KeyError, tk.TclError):
                return False
            return hit is not None and (hit == card or str(hit).startswith(str(card) + "."))

        def _bind_all(w: tk.Widget) -> None:
            w.configure(cursor="hand2")
            w.bind("<Enter>", lambda _e: card.set_colors(hover_bg, hover_border), add="+")
            w.bind("<Leave>", lambda _e: _maybe_leave(), add="+")
            w.bind("<ButtonPress-1>", lambda _e: card.set_colors(press_bg, hover_border), add="+")
            w.bind("<ButtonRelease-1>", lambda _e: _on_click(), add="+")
            if w is not card:
                tip.attach(w)
            for ch in w.winfo_children():
                _bind_all(ch)

        def _maybe_leave() -> None:
            if not _pointer_in_card():
                card.set_colors(idle_bg, idle_border)

        def _on_click() -> None:
            card.set_colors(idle_bg, idle_border)
            if _pointer_in_card():
                self._on_open_url(url)

        card.after_idle(lambda: _bind_all(card) if card.winfo_exists() else None)

    # ------------------------------------------------------------------
    # 2. VISTA AYUDA / PREGUNTAS FRECUENTES (ViewAyuda de Windows)
    # ------------------------------------------------------------------
    def _build_ayuda_view(self) -> None:
        sv = _ScrollableView(self.view_host, bg=M3_SURFACE)
        self.views["Ayuda"] = sv
        body = sv.inner

        tk.Label(body, text="Ayuda / Preguntas frecuentes", bg=M3_SURFACE, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 16, "bold"), anchor="w").pack(fill=tk.X, pady=(6, 14))

        faqs = [
            (
                "¿Cómo entro a Gmail, Drive, Docs o Meet si todavía no inicié sesión?",
                "Cuando no hay cuenta de Google abierta en el navegador, abrir mail.google.com puede redirigir a Google Workspace (bloqueado). "
                "Hacé clic primero en «Abrir Mail si no está abierta la cuenta» (abre accounts.google.com), iniciá sesión con tu correo y después ya podés abrir Gmail, Drive, Docs o cualquier app de Google.",
            ),
            (
                "¿Por qué no están las mismas extensiones que en LockSuite Windows?",
                "En Windows las extensiones eran para Chrome/Edge/Brave. En Debian Linux usamos Firefox ESR optimizado para 2 GB de RAM, "
                "que ya trae uBlock Origin y Auto Tab Discard instalados y bloqueados por política (/etc/firefox/policies/policies.json).",
            ),
            (
                "¿Por qué no funciona el buscador de Google, Gemini ni YouTube?",
                "Están bloqueados a propósito por el «Bloqueo fijo: buscador de Google y Gemini», incluso cuando Gmail, Drive o Fotos están permitidos. "
                "Para buscar tus correos o archivos, usá el buscador interno dentro de Gmail o Google Drive.",
            ),
            (
                "¿Se pueden ver videos en Google Chat y Google Fotos?",
                "En Google Chat y Google Fotos podés descargar tus videos siempre para reproducirlos con mpv. "
                "La vista previa embebida que usa servidores de YouTube (googlevideo.com) permanece bloqueada a propósito por seguridad kosher.",
            ),
            (
                "¿Cómo permito o prohíbo sitios nuevos o arreglo una página que carga sin fotos?",
                "Entrá al engranaje «Configuración» (abajo a la izquierda). Desde «Aplicaciones y Dominios» podés activar los 26 servicios preconfigurados o usar «+ Permitir Dominio» / «+ Bloquear Dominio». "
                "Si una página permitida carga rota, entrá a «Últimos Dominios Bloqueados», elegí «Últimos 30 seg» y permití el CDN faltante.",
            ),
            (
                "¿Por qué es importante cambiar la contraseña de administración (root)?",
                "En Linux-liviano la contraseña de root es la única contraseña maestra que permite abrir LockSuite (vía pkexec), Timeshift y cambiar el sistema. "
                "Podés cambiarla desde «Configuración → Sistema y Seguridad → Modificar contraseña de administración (root)...». Guardala siempre en un lugar seguro.",
            ),
            (
                "¿El usuario común puede evadir el filtro instalando otro navegador o scripts?",
                "No. El usuario cotidiano no tiene sudo ni salida directa a internet en nftables: todo navegador o app en ~/mis-apps/ queda sujeto a Squid y al mismo bloqueo.",
            ),
        ]
        for q, a in faqs:
            card = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=18, pady=15, outer_bg=M3_SURFACE)
            card.pack(fill=tk.X, pady=(0, 10))
            tk.Label(card.inner, text=q, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), wraplength=690, justify=tk.LEFT, anchor="w").pack(fill=tk.X)
            tk.Label(card.inner, text=a, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 9), wraplength=690, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(5, 0))

    # ------------------------------------------------------------------
    # 3. VISTA ADMINISTRADOR (ViewAdmin de Windows — 4 Sub-Pestañas)
    # ------------------------------------------------------------------
    def _build_admin_view(self) -> None:
        frame = tk.Frame(self.view_host, bg=M3_SURFACE)
        self.views["Admin"] = frame

        # Encabezado Admin
        top = tk.Frame(frame, bg=M3_SURFACE)
        top.pack(fill=tk.X, pady=(4, 12))
        left = tk.Frame(top, bg=M3_SURFACE)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(left, text="Configuración de Administrador", bg=M3_SURFACE, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 15, "bold")).pack(side=tk.LEFT)
        self.admin_session_pill = M3PillBadge(
            left,
            "Modo Demo" if self.demo_mode else "Sesión desbloqueada",
            bg=M3_WARN_BG if self.demo_mode else M3_SUCCESS_BG,
            fg=M3_WARN_FG if self.demo_mode else M3_SUCCESS_FG,
            canvas_bg=M3_SURFACE,
            font_size=8,
            padx=10,
            height=22,
        )
        self.admin_session_pill.pack(side=tk.LEFT, padx=(10, 0))

        M3PillButton(
            top,
            "🔒 Bloquear y salir de Config",
            self._on_lock_admin,
            bg=M3_CONTAINER_LOWEST,
            fg=M3_ON_SURFACE,
            hover_bg=M3_CONTAINER_LOW,
            border=M3_OUTLINE_VARIANT,
            canvas_bg=M3_SURFACE,
            height=34,
            padx=14,
            font_size=9,
        ).pack(side=tk.RIGHT)

        # Sub-pestañas segmentadas píldora
        tabs_row = tk.Frame(frame, bg=M3_SURFACE)
        tabs_row.pack(fill=tk.X, pady=(0, 12))
        is_compact = self._sidebar_width < 245
        for key, label in [
            ("Lista", "Aplicaciones y Dominios"),
            ("Recientes", "Últimos Dominios Bloqueados"),
            ("Respaldo", "Copia de Seguridad (.txt)"),
            ("Sistema", "Sistema y Seguridad"),
        ]:
            btn = M3PillButton(
                tabs_row,
                label,
                lambda k=key: self.switch_admin_tab(k),
                bg=M3_CONTAINER_SEARCH,
                fg=M3_ON_SURFACE_VARIANT,
                hover_bg="#E2E8F0",
                border=M3_OUTLINE_VARIANT,
                canvas_bg=M3_SURFACE,
                height=34,
                padx=10 if is_compact else 13,
                font_size=8 if is_compact else 9,
                bold=False,
            )
            btn.pack(side=tk.LEFT, padx=(0, 6 if is_compact else 8))
            self.admin_tab_buttons[key] = btn

        self.admin_host = tk.Frame(frame, bg=M3_SURFACE)
        self.admin_host.pack(fill=tk.BOTH, expand=True)

        self._build_admin_lista_tab()
        self._build_admin_recientes_tab()
        self._build_admin_respaldo_tab()
        self._build_admin_sistema_tab()
        self.switch_admin_tab("Lista")

    def switch_admin_tab(self, key: str) -> None:
        self.current_admin_tab = key
        for name, widget in self.admin_views.items():
            if name == key:
                widget.pack(fill=tk.BOTH, expand=True)
            else:
                widget.pack_forget()
        for name, btn in self.admin_tab_buttons.items():
            active = name == key
            btn.set_style(
                bg=M3_PRIMARY_CONTAINER if active else M3_CONTAINER_SEARCH,
                fg=M3_ON_PRIMARY_CONTAINER if active else M3_ON_SURFACE_VARIANT,
                hover_bg=M3_PRIMARY_CONTAINER_HOVER if active else "#E2E8F0",
                border=M3_OUTLINE_FOCUS if active else M3_OUTLINE_VARIANT,
                bold=active,
            )
        if key == "Lista":
            self.root.after_idle(self._render_service_cards)
        elif key == "Recientes":
            self.refresh_denied_logs(reload_disk=False)
        elif key == "Sistema":
            self._render_sistema_stats()

    # ---- Admin Tab 1: Aplicaciones y Dominios ----
    def _build_admin_lista_tab(self) -> None:
        sv = _ScrollableView(self.admin_host, bg=M3_SURFACE)
        self.admin_views["Lista"] = sv
        self._lb_scroll = sv
        body = sv.inner

        hdr = tk.Frame(body, bg=M3_SURFACE)
        hdr.pack(fill=tk.X, pady=(0, 12))
        hdr_left = tk.Frame(hdr, bg=M3_SURFACE)
        hdr_left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        tk.Label(hdr_left, text="Servicios con un clic", bg=M3_SURFACE, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 12, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            hdr_left,
            text="Activá o bloqueá cada aplicación. Lo que permitas aparece automáticamente en la pantalla de inicio del usuario.",
            bg=M3_SURFACE,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=420,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 0))

        hdr_btns = tk.Frame(hdr, bg=M3_SURFACE)
        hdr_btns.pack(side=tk.RIGHT, anchor="n")
        M3PillButton(
            hdr_btns,
            "+ Permitir Dominio",
            lambda: self.open_add_domain_dialog(default_block=False),
            bg=M3_PRIMARY,
            fg="#FFFFFF",
            hover_bg=M3_PRIMARY_HOVER,
            canvas_bg=M3_SURFACE,
            height=34,
            padx=14,
            font_size=8,
        ).pack(side=tk.LEFT, padx=(0, 8))
        M3PillButton(
            hdr_btns,
            "+ Bloquear Dominio",
            lambda: self.open_add_domain_dialog(default_block=True),
            bg=M3_ERR_BG,
            fg=M3_ERR_FG,
            hover_bg="#F8D2CE",
            canvas_bg=M3_SURFACE,
            height=34,
            padx=14,
            font_size=8,
        ).pack(side=tk.LEFT)

        self.services_grid = tk.Frame(body, bg=M3_SURFACE)
        self.services_grid.pack(fill=tk.X, pady=(0, 12))
        sv.canvas.bind("<Configure>", self._on_lb_canvas_resize, add="+")

        # Sección Paquetes y dominios
        tk.Label(body, text="Paquetes y dominios (permitidos y bloqueados)", bg=M3_SURFACE, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 12, "bold"), anchor="w").pack(fill=tk.X, pady=(6, 3))
        tk.Label(
            body,
            text="«ejemplo.com» habilita el sitio y subdominios; «=ejemplo.com» solo exacto; «lh*.ejemplo.com» prefijo. Los paquetes de bloqueo tienen prioridad sobre todo lo permitido.",
            bg=M3_SURFACE,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 8),
            wraplength=680,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 10))

        self.pack_search_var = tk.StringVar()
        self.pack_search_var.trace_add("write", lambda *_a: self._schedule_pack_filter())
        self.pack_search_bar = M3PillSearchBar(
            body,
            self.icons,
            self.pack_search_var,
            "Buscar paquete o dominio...",
            bg=M3_CONTAINER_LOWEST,
            outer_bg=M3_SURFACE,
            width=420,
            height=38,
        )
        self.pack_search_bar.pack(fill=tk.X, pady=(0, 12))

        self.packs_container = tk.Frame(body, bg=M3_SURFACE)
        self.packs_container.pack(fill=tk.X)

    def _on_lb_canvas_resize(self, event: tk.Event) -> None:
        new_cols = 3 if event.width >= 760 else 2
        if new_cols != self._svc_cols or abs(event.width - self._last_svc_cw) >= 50:
            if self._svc_resize_after is not None:
                try:
                    self.root.after_cancel(self._svc_resize_after)
                except tk.TclError:
                    pass
            self._svc_resize_after = self.root.after(80, self._render_service_cards)

    def _render_service_cards(self) -> None:
        for child in self.services_grid.winfo_children():
            child.destroy()

        cw = self._lb_scroll.canvas.winfo_width()
        if cw <= 1:
            cw = max(self.root.winfo_width() - self._sidebar_width - 70, 560)
        self._last_svc_cw = cw
        inner_w = max(320, cw - 12)
        cols = 3 if cw >= 760 else 2
        self._svc_cols = cols
        for c in range(3):
            self.services_grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="svc" if c < cols else "")
        card_wrap = max(145, (inner_w - (cols - 1) * 10) // cols - 28)

        packs_by_id = {p.id: p for p in self.config.packs if p.id}
        for idx, preset in enumerate(SERVICE_PRESETS):
            pack = packs_by_id.get(preset.id)
            enabled = bool(pack and pack.enabled)

            bg = M3_SUCCESS_CARD_BG if enabled else M3_CONTAINER_LOWEST
            border = M3_SUCCESS_BORDER if enabled else M3_OUTLINE_VARIANT
            card = M3Card(self.services_grid, bg=bg, border=border, radius=14, padx=12, pady=12, outer_bg=M3_SURFACE)
            r, c = divmod(idx, cols)
            pad_r = 0 if c == cols - 1 else 10
            card.grid(row=r, column=c, sticky="nsew", padx=(0, pad_r), pady=(0, 10))

            top = tk.Frame(card.inner, bg=bg)
            top.pack(fill=tk.X)
            bg_hex, fg_hex, geo = _service_visual(preset.id)
            badge_sz = 30 if cols == 3 else 34
            icon_sz = 16 if cols == 3 else 18
            badge_img = self.icons.badge(badge_sz, 8, bg_hex, fg_hex, geo, icon_sz, outer_bg=bg)
            tk.Label(top, image=badge_img, bg=bg, bd=0).pack(side=tk.LEFT, padx=(0, 7))
            tk.Label(
                top,
                text=preset.title or preset.name,
                bg=bg,
                fg=M3_ON_SURFACE,
                font=(FONT_FAMILY, 9 if cols == 3 else 10, "bold"),
                anchor="w",
                wraplength=max(70, card_wrap - 98),
                justify=tk.LEFT,
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

            M3PillBadge(
                top,
                "Permitido" if enabled else "Bloqueado",
                bg=M3_SUCCESS_BADGE_BG if enabled else M3_CONTAINER_LOW,
                fg=M3_SUCCESS_FG if enabled else M3_MUTED,
                canvas_bg=bg,
                font_size=7,
                padx=6,
                height=19,
            ).pack(side=tk.RIGHT, padx=(4, 0))

            tk.Label(card.inner, text=preset.description, bg=bg, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 8), wraplength=card_wrap, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(7, 0))

            if preset.notice:
                tk.Label(card.inner, text=preset.notice, bg=bg, fg=M3_WARN_TEXT, font=(FONT_FAMILY, 7), wraplength=card_wrap, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(4, 0))

            tk.Frame(card.inner, bg=bg).pack(fill=tk.BOTH, expand=True)

            actions = tk.Frame(card.inner, bg=bg)
            actions.pack(fill=tk.X, pady=(9, 0))
            title_short = preset.title or preset.name
            if cols == 3 and len(title_short) > 10:
                btn_lbl = "Bloquear" if enabled else "Permitir"
            else:
                btn_lbl = f"Bloquear {title_short}" if enabled else f"Permitir {title_short}"
            M3PillButton(
                actions,
                btn_lbl,
                lambda pid=preset.id: self._on_toggle_pack(pid),
                bg=M3_CONTAINER_HIGH if enabled else M3_PRIMARY,
                fg=M3_ON_SURFACE if enabled else "#FFFFFF",
                hover_bg="#D4DBE6" if enabled else M3_PRIMARY_HOVER,
                canvas_bg=bg,
                height=29,
                padx=11,
                font_size=8,
            ).pack(side=tk.LEFT)

            if enabled and preset.open_url and not self._is_url_blocked(preset.open_url):
                M3PillButton(
                    actions,
                    "Abrir ↗",
                    lambda u=preset.open_url: self._on_open_url(u),
                    bg=M3_CONTAINER_LOWEST,
                    fg=M3_ON_SURFACE,
                    hover_bg=M3_CONTAINER_LOW,
                    border=M3_OUTLINE_VARIANT,
                    canvas_bg=bg,
                    height=29,
                    padx=9,
                    font_size=8,
                ).pack(side=tk.LEFT, padx=(6, 0))

    def _render_packs_list(self) -> None:
        for child in self.packs_container.winfo_children():
            child.destroy()

        query = self.pack_search_var.get().strip().lower()
        found = 0
        for pack in self.config.packs:
            title_hit = False
            if query:
                preset = CATALOG_BY_ID.get(pack.id or "")
                title_hit = preset is not None and query in (preset.title or "").lower()
                if query not in pack.name.lower() and not title_hit and not any(query in d.lower() for d in pack.domains):
                    continue
            found += 1

            bg = M3_ERR_CARD_BG if pack.blocks else M3_CONTAINER_LOWEST
            border = M3_ERR_BORDER if pack.blocks else M3_OUTLINE_VARIANT
            card = M3Card(self.packs_container, bg=bg, border=border, radius=14, padx=16, pady=13, outer_bg=M3_SURFACE)
            card.pack(fill=tk.X, pady=(0, 10))

            header = tk.Frame(card.inner, bg=bg)
            header.pack(fill=tk.X)
            left = tk.Frame(header, bg=bg)
            left.pack(side=tk.LEFT, fill=tk.X, expand=True)

            trow = tk.Frame(left, bg=bg)
            trow.pack(fill=tk.X)
            vbg, vfg, vgeo = _service_visual(pack.id, blocks=pack.blocks)
            p_icon = self.icons.badge(26, 7, vbg, vfg, vgeo, 14, outer_bg=bg)
            tk.Label(trow, image=p_icon, bg=bg, bd=0).pack(side=tk.LEFT, padx=(0, 8))
            tk.Label(trow, text=pack.name, bg=bg, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(side=tk.LEFT)

            cnt = len(pack.domains)
            summary = f"{cnt} {'dominio siempre bloqueado' if cnt == 1 else 'dominios siempre bloqueados'}" if pack.blocks else f"{cnt} {'dominio' if cnt == 1 else 'dominios'}"
            tk.Label(left, text=summary, bg=bg, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X, padx=(34, 0), pady=(1, 0))
            if pack.blocks:
                tk.Label(
                    left,
                    text="Bloqueo con prioridad: estos sitios quedan bloqueados aunque otro paquete los permita.",
                    bg=bg,
                    fg=M3_ERR_FG,
                    font=(FONT_FAMILY, 8),
                    wraplength=460,
                    justify=tk.LEFT,
                    anchor="w",
                ).pack(fill=tk.X, padx=(34, 0), pady=(2, 0))

            chk_var = tk.BooleanVar(value=pack.enabled)
            pack_key = pack.id or pack.name
            tk.Checkbutton(
                header,
                text="Activo" if pack.blocks else "Habilitado",
                variable=chk_var,
                bg=bg,
                fg=M3_ON_SURFACE,
                activebackground=bg,
                selectcolor=M3_CONTAINER_LOWEST,
                font=(FONT_FAMILY, 9, "bold"),
                cursor="hand2",
                command=lambda pk=pack_key, var=chk_var: self._on_pack_checkbox(pk, var.get()),
            ).pack(side=tk.RIGHT)

            is_expanded = pack_key in self.expanded_packs
            arrow = "▾" if is_expanded else "▸"
            tk.Button(
                card.inner,
                text=f"{arrow} Ver dominios incluidos ({cnt})",
                bg=bg,
                fg=M3_ON_SURFACE_VARIANT,
                activebackground=bg,
                bd=0,
                font=(FONT_FAMILY, 9),
                anchor="w",
                cursor="hand2",
                command=lambda pk=pack_key: self._toggle_pack_expand(pk),
            ).pack(fill=tk.X, pady=(8, 0))

            if is_expanded:
                dom_box = tk.Frame(card.inner, bg=bg, padx=12)
                dom_box.pack(fill=tk.X, pady=(6, 0))
                if not pack.domains:
                    tk.Label(dom_box, text="(Sin dominios)", bg=bg, fg=M3_SUBTLE, font=(FONT_FAMILY, 8)).pack(anchor="w")
                for dom in pack.domains:
                    if query and query not in dom.lower() and query not in pack.name.lower() and not title_hit:
                        continue
                    drow = tk.Frame(dom_box, bg=bg)
                    drow.pack(fill=tk.X, pady=2)
                    tk.Label(drow, text=dom, bg=bg, fg=M3_ON_SURFACE, font=(MONO_FAMILY, 9), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
                    if not (pack.built_in and pack.blocks):
                        tk.Button(
                            drow,
                            text="✕",
                            bg=M3_ERR_BG,
                            fg=M3_ERR_FG,
                            bd=0,
                            width=3,
                            font=(FONT_FAMILY, 8, "bold"),
                            cursor="hand2",
                            command=lambda d=dom, pk=pack_key, b=pack.blocks: self._on_remove_domain(d, pk, b),
                        ).pack(side=tk.RIGHT)

        if found == 0:
            ec = M3Card(self.packs_container, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=14, padx=22, pady=20, outer_bg=M3_SURFACE)
            ec.pack(fill=tk.X)
            tk.Label(ec.inner, text="No se encontraron paquetes ni dominios", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold")).pack()
            tk.Label(ec.inner, text="Probá modificar o limpiar el texto del buscador.", bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 9)).pack(pady=(3, 10))
            M3PillButton(ec.inner, "Limpiar búsqueda", lambda: self.pack_search_var.set(""), bg=M3_PRIMARY_CONTAINER, fg=M3_ON_PRIMARY_CONTAINER, hover_bg=M3_PRIMARY_CONTAINER_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=32, padx=14).pack()

    def _schedule_pack_filter(self) -> None:
        if self._pack_search_after is not None:
            try:
                self.root.after_cancel(self._pack_search_after)
            except tk.TclError:
                pass
        self._pack_search_after = self.root.after(110, self._render_packs_list)

    def _toggle_pack_expand(self, pack_key: str) -> None:
        if pack_key in self.expanded_packs:
            self.expanded_packs.remove(pack_key)
        else:
            self.expanded_packs.add(pack_key)
        self._render_packs_list()

    # ---- Admin Tab 2: Últimos Dominios Bloqueados ----
    def _build_admin_recientes_tab(self) -> None:
        frame = tk.Frame(self.admin_host, bg=M3_SURFACE)
        self.admin_views["Recientes"] = frame

        hdr = tk.Frame(frame, bg=M3_SURFACE)
        hdr.pack(fill=tk.X, pady=(0, 10))
        tk.Label(hdr, text="Últimos dominios bloqueados por el filtro (Squid):", bg=M3_SURFACE, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(side=tk.LEFT)
        M3PillButton(
            hdr, "Vaciar Historial", self._clear_recent_view, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_SURFACE, height=32, padx=14, font_size=8
        ).pack(side=tk.RIGHT)

        bar = tk.Frame(frame, bg=M3_SURFACE)
        bar.pack(fill=tk.X, pady=(0, 10))
        self.denied_filter_var = tk.StringVar()
        self.denied_filter_var.trace_add("write", lambda *_a: self._schedule_denied_filter())
        M3PillSearchBar(bar, self.icons, self.denied_filter_var, "Filtrar dominio...", bg=M3_CONTAINER_LOWEST, outer_bg=M3_SURFACE, width=240, height=34).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        tk.Label(bar, text="Ventana:", bg=M3_SURFACE, fg=M3_ON_SURFACE_VARIANT, font=(FONT_FAMILY, 9)).pack(side=tk.LEFT, padx=(0, 4))
        self.denied_window_map: dict[str, int | None] = {
            "Todo": None,
            "Últimos 30 seg": 30,
            "Últimos 5 min": 300,
            "Última hora": 3600,
        }
        self.denied_window_var = tk.StringVar(value="Todo")
        win_combo = ttk.Combobox(bar, textvariable=self.denied_window_var, values=list(self.denied_window_map.keys()), state="readonly", width=14)
        win_combo.pack(side=tk.LEFT, padx=(0, 8))
        win_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_denied_logs(reload_disk=True))

        M3PillButton(
            bar, "Actualizar", lambda: self.refresh_denied_logs(reload_disk=True), bg=M3_CONTAINER_SEARCH, fg=M3_ON_SURFACE, hover_bg="#E2E8F0", border=M3_OUTLINE_VARIANT, canvas_bg=M3_SURFACE, height=32, padx=12, font_size=8
        ).pack(side=tk.RIGHT)

        card = M3Card(frame, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=6, pady=6, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True)
        self.denied_scroll = _ScrollableView(card.inner, bg=M3_CONTAINER_LOWEST)
        self.denied_scroll.pack(fill=tk.BOTH, expand=True)

    def _schedule_denied_filter(self) -> None:
        if self._denied_filter_after is not None:
            try:
                self.root.after_cancel(self._denied_filter_after)
            except tk.TclError:
                pass
        self._denied_filter_after = self.root.after(110, self._render_denied_table)

    def _clear_recent_view(self) -> None:
        self.cleared_before_ts = datetime.now().timestamp()
        self._render_denied_table()

    def refresh_denied_logs(self, reload_disk: bool = True) -> None:
        if reload_disk or not self._denied_raw_entries:
            since_sec = self.denied_window_map.get(self.denied_window_var.get())
            self._denied_raw_entries = parse_squid_denied_log(self.access_log_path, since_seconds=since_sec)
        self._render_denied_table()

    def _render_denied_table(self) -> None:
        for child in self.denied_scroll.inner.winfo_children():
            child.destroy()

        needle = self.denied_filter_var.get().strip().lower()
        entries = [
            e for e in self._denied_raw_entries if e.last_timestamp >= self.cleared_before_ts and (not needle or needle in e.domain)
        ]
        self.denied_entries_cache = entries

        if not entries:
            box = tk.Frame(self.denied_scroll.inner, bg=M3_CONTAINER_LOWEST, pady=36, padx=20)
            box.pack(fill=tk.X)
            tk.Label(box, text="Todavía no hay dominios bloqueados registrados", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold")).pack()
            tk.Label(
                box,
                text="Cuando Squid bloquee un intento en la ventana elegida, aparecerá aquí con notas de ayuda para aprobarlo en 1 clic.",
                bg=M3_CONTAINER_LOWEST,
                fg=M3_MUTED,
                font=(FONT_FAMILY, 9),
                wraplength=460,
                justify=tk.CENTER,
            ).pack(pady=(6, 0))
            return

        table = tk.Frame(self.denied_scroll.inner, bg=M3_CONTAINER_LOWEST)
        table.pack(fill=tk.X)
        table.columnconfigure(0, weight=1)
        table.columnconfigure(1, minsize=120)
        table.columnconfigure(2, minsize=62)
        table.columnconfigure(3, minsize=156)

        hdr_bg = M3_SURFACE
        tk.Label(table, text="Dominio Intentado", bg=hdr_bg, fg=M3_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="w", padx=12, pady=8).grid(row=0, column=0, sticky="ew")
        tk.Label(table, text="Hora", bg=hdr_bg, fg=M3_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", pady=8).grid(row=0, column=1, sticky="ew")
        tk.Label(table, text="Intentos", bg=hdr_bg, fg=M3_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", pady=8).grid(row=0, column=2, sticky="ew")
        tk.Label(table, text="Acción", bg=hdr_bg, fg=M3_MUTED, font=(FONT_FAMILY, 8, "bold"), anchor="center", padx=8, pady=8).grid(row=0, column=3, sticky="ew")

        row_i = 1
        for entry in entries[:150]:
            tk.Frame(table, bg=M3_OUTLINE_VARIANT, height=1).grid(row=row_i, column=0, columnspan=4, sticky="ew")
            row_i += 1

            left = tk.Frame(table, bg=M3_CONTAINER_LOWEST, padx=12, pady=7)
            left.grid(row=row_i, column=0, sticky="ew")
            tk.Label(left, text=entry.domain, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(MONO_FAMILY, 9, "bold"), anchor="w").pack(fill=tk.X)
            note = explain_blocked(entry.domain)
            if note:
                tk.Label(left, text=note, bg=M3_CONTAINER_LOWEST, fg=M3_WARN_TEXT, font=(FONT_FAMILY, 7), wraplength=280, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(2, 0))

            tk.Label(table, text=entry.last_seen, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="center").grid(row=row_i, column=1, sticky="ew")
            tk.Label(table, text=str(entry.count), bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 9, "bold"), anchor="center").grid(row=row_i, column=2, sticky="ew")

            btns = tk.Frame(table, bg=M3_CONTAINER_LOWEST, padx=6, pady=6)
            btns.grid(row=row_i, column=3, sticky="e")
            M3PillButton(
                btns, "✓ Permitir", lambda d=entry.domain: self._allow_from_recent(d, exact=False), bg=M3_SUCCESS_BG, fg=M3_SUCCESS_FG, hover_bg=M3_SUCCESS_BADGE_BG, canvas_bg=M3_CONTAINER_LOWEST, height=26, padx=10, font_size=8
            ).pack(side=tk.LEFT, padx=(0, 4))
            M3PillButton(
                btns, "Exacto", lambda d=entry.domain: self._allow_from_recent(d, exact=True), bg=M3_CONTAINER_LOW, fg=M3_ON_SURFACE_VARIANT, hover_bg=M3_CONTAINER_HIGH, canvas_bg=M3_CONTAINER_LOWEST, height=26, padx=8, font_size=8, bold=False
            ).pack(side=tk.LEFT)
            row_i += 1

    # ---- Admin Tab 3: Copia de Seguridad (.txt) ----
    def _build_admin_respaldo_tab(self) -> None:
        sv = _ScrollableView(self.admin_host, bg=M3_SURFACE)
        self.admin_views["Respaldo"] = sv
        body = sv.inner

        c1 = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=20, pady=18, outer_bg=M3_SURFACE)
        c1.pack(fill=tk.X, pady=(0, 12))
        tk.Label(c1.inner, text="Exportar copia de seguridad (.txt)", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            c1.inner,
            text="Genera un archivo de texto legible con TODOS los dominios permitidos, paquetes activos y dominios prohibidos. "
            "Compatible con LockSuite Windows para llevar tu configuración de un equipo a otro.",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 9),
            wraplength=650,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(5, 12))
        M3PillButton(c1.inner, "Exportar lista de dominios (.txt)...", self.export_txt, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=36, padx=18).pack(anchor="w")

        c2 = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=20, pady=18, outer_bg=M3_SURFACE)
        c2.pack(fill=tk.X, pady=(0, 12))
        tk.Label(c2.inner, text="Importar lista de dominios (.txt)", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            c2.inner,
            text="Importá un archivo de respaldo de LockSuite (Linux o Windows) para restaurar exactamente tus paquetes y dominios permitidos/prohibidos, "
            "o un .txt simple con secciones [PERMITIDOS] y [PROHIBIDOS].",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_MUTED,
            font=(FONT_FAMILY, 9),
            wraplength=650,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(5, 12))
        M3PillButton(c2.inner, "Importar archivo de dominios (.txt)...", self.import_txt, bg=M3_PRIMARY_CONTAINER, fg=M3_ON_PRIMARY_CONTAINER, hover_bg=M3_PRIMARY_CONTAINER_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=36, padx=18).pack(anchor="w")

        c3 = M3Card(body, bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, radius=14, padx=18, pady=14, outer_bg=M3_SURFACE)
        c3.pack(fill=tk.X)
        tk.Label(c3.inner, text="Respaldo JSON y paquetes de fábrica", bg=M3_CONTAINER_LOW, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            c3.inner,
            text=f"La configuración activa se guarda automáticamente en {self.config_path} y se valida con squid -k parse antes de recargar.",
            bg=M3_CONTAINER_LOW,
            fg=M3_ON_SURFACE_VARIANT,
            font=(FONT_FAMILY, 8),
            wraplength=650,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(3, 10))
        b3 = tk.Frame(c3.inner, bg=M3_CONTAINER_LOW)
        b3.pack(anchor="w")
        M3PillButton(b3, "Exportar (.json)", self.export_json, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_HIGH, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOW, height=32, padx=14, font_size=8).pack(side=tk.LEFT, padx=(0, 8))
        M3PillButton(b3, "Importar (.json)", self.import_json, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_HIGH, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOW, height=32, padx=14, font_size=8).pack(side=tk.LEFT, padx=(0, 8))
        M3PillButton(b3, "Restaurar fábrica", self.restore_factory, bg=M3_ERR_BG, fg=M3_ERR_FG, hover_bg="#F8D2CE", canvas_bg=M3_CONTAINER_LOW, height=32, padx=14, font_size=8).pack(side=tk.LEFT)

    # ---- Admin Tab 4: Sistema y Seguridad ----
    def _build_admin_sistema_tab(self) -> None:
        sv = _ScrollableView(self.admin_host, bg=M3_SURFACE)
        self.admin_views["Sistema"] = sv
        body = sv.inner

        # Hero Banner dinámico
        self.hero_card = M3Card(body, bg=M3_HERO_OK, border="", radius=16, padx=20, pady=16, outer_bg=M3_SURFACE)
        self.hero_card.pack(fill=tk.X, pady=(0, 14))
        hrow = tk.Frame(self.hero_card.inner, bg=M3_HERO_OK)
        hrow.pack(fill=tk.X)
        hleft = tk.Frame(hrow, bg=M3_HERO_OK)
        hleft.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.hero_title_var = tk.StringVar(value="Protección por Lista Blanca Activa")
        self.hero_sub_var = tk.StringVar(value="")
        tk.Label(hleft, textvariable=self.hero_title_var, bg=M3_HERO_OK, fg="#FFFFFF", font=(FONT_FAMILY, 13, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(hleft, textvariable=self.hero_sub_var, bg=M3_HERO_OK, fg="#F1F5F9", font=(FONT_FAMILY, 9), wraplength=540, justify=tk.LEFT, anchor="w").pack(fill=tk.X, pady=(4, 0))
        tk.Label(hrow, image=self.icons.glyph(GEO_PADLOCK, 32, "#FFFFFF"), bg=M3_HERO_OK, bd=0).pack(side=tk.RIGHT, padx=(12, 0))

        # 3 Tarjetas de estadísticas
        stats_row = tk.Frame(body, bg=M3_SURFACE)
        stats_row.pack(fill=tk.X, pady=(0, 14))
        for col in range(3):
            stats_row.columnconfigure(col, weight=1, uniform="sysstat")
        self.stat_vals: dict[str, tk.StringVar] = {}
        self.stat_hints: dict[str, tk.StringVar] = {}
        for idx, (k, lbl, color) in enumerate([
            ("allow", "Dominios Permitidos", M3_ON_SURFACE),
            ("block", "Reglas de Bloqueo", M3_PRIMARY),
            ("svcs", "Servicios Activos", M3_SUCCESS_FG),
        ]):
            sc = M3Card(stats_row, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=14, padx=14, pady=12, outer_bg=M3_SURFACE)
            px = (0, 6) if idx == 0 else ((6, 0) if idx == 2 else (3, 3))
            sc.grid(row=0, column=idx, sticky="nsew", padx=px)
            tk.Label(sc.inner, text=lbl, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)
            vv = tk.StringVar(value="0")
            hv = tk.StringVar(value="")
            self.stat_vals[k] = vv
            self.stat_hints[k] = hv
            tk.Label(sc.inner, textvariable=vv, bg=M3_CONTAINER_LOWEST, fg=color, font=(FONT_FAMILY, 18, "bold"), anchor="w").pack(fill=tk.X, pady=(3, 1))
            tk.Label(sc.inner, textvariable=hv, bg=M3_CONTAINER_LOWEST, fg=M3_SUBTLE, font=(FONT_FAMILY, 8), anchor="w").pack(fill=tk.X)

        # Comprobador de URL / dominio
        ct = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=18, pady=14, outer_bg=M3_SURFACE)
        ct.pack(fill=tk.X, pady=(0, 12))
        tk.Label(ct.inner, text="Comprobar si un sitio o URL está permitido", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(fill=tk.X)
        trow = tk.Frame(ct.inner, bg=M3_CONTAINER_LOWEST)
        trow.pack(fill=tk.X, pady=(8, 4))
        self.test_url_var = tk.StringVar()
        twrap, tent = _make_m3_input(trow, self.test_url_var)
        twrap.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tent.bind("<Return>", lambda _e: self.run_domain_test())
        M3PillButton(trow, "Probar", self.run_domain_test, bg=M3_PRIMARY, fg="#FFFFFF", hover_bg=M3_PRIMARY_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=34, padx=16, font_size=9).pack(side=tk.LEFT)
        self.test_result_var = tk.StringVar(value="Ingresá una URL o dominio (ej. https://mail.google.com).")
        self.test_result_lbl = tk.Label(ct.inner, textvariable=self.test_result_var, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 8), wraplength=620, justify=tk.LEFT, anchor="w")
        self.test_result_lbl.pack(fill=tk.X, pady=(2, 0))

        # Diagnóstico del sistema
        cd = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=18, pady=14, outer_bg=M3_SURFACE)
        cd.pack(fill=tk.X, pady=(0, 12))
        tk.Label(cd.inner, text="Diagnóstico del Sistema (Debian 13)", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 10, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 8))
        self.diag_box = tk.Frame(cd.inner, bg=M3_CONTAINER_LOWEST)
        self.diag_box.pack(fill=tk.X)
        d_btns = tk.Frame(cd.inner, bg=M3_CONTAINER_LOWEST)
        d_btns.pack(anchor="w", pady=(10, 0))
        M3PillButton(d_btns, "Recargar Squid", self.reload_squid_now, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=32, padx=14, font_size=8).pack(side=tk.LEFT, padx=(0, 8))
        M3PillButton(d_btns, "Validar sintaxis", self.validate_squid_syntax, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, hover_bg=M3_CONTAINER_LOW, border=M3_OUTLINE_VARIANT, canvas_bg=M3_CONTAINER_LOWEST, height=32, padx=14, font_size=8).pack(side=tk.LEFT, padx=(0, 8))
        M3PillButton(d_btns, "Ver registro de cambios", self.show_audit_log, bg=M3_PRIMARY_CONTAINER, fg=M3_ON_PRIMARY_CONTAINER, hover_bg=M3_PRIMARY_CONTAINER_HOVER, canvas_bg=M3_CONTAINER_LOWEST, height=32, padx=14, font_size=8).pack(side=tk.LEFT)

        # Contraseña de Administración (root) — EXACTAMENTE como pidió el usuario
        cp = M3Card(body, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=16, padx=18, pady=16, outer_bg=M3_SURFACE)
        cp.pack(fill=tk.X)
        tk.Label(cp.inner, text="Contraseña de Administración (root)", bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            cp.inner,
            text="Es la contraseña maestra de administración del equipo (usuario root). Protege este panel de LockSuite (vía pkexec), Timeshift y cualquier cambio del sistema; la cuenta diaria no tiene sudo y no puede modificar el filtro sin ella.",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_ON_SURFACE_VARIANT,
            font=(FONT_FAMILY, 9),
            wraplength=650,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(5, 8))

        warn_strip = M3Card(cp.inner, bg=M3_WARN_BG, border=M3_WARN_BORDER, radius=10, padx=12, pady=8, outer_bg=M3_CONTAINER_LOWEST)
        warn_strip.pack(fill=tk.X, pady=(0, 12))
        tk.Label(
            warn_strip.inner,
            text="⚠  Importante: cambiá la contraseña inicial de administración (root) por una clave propia y segura para que el filtro funcione correctamente y nadie pueda desactivar LockSuite ni modificar los sitios permitidos.",
            bg=M3_WARN_BG,
            fg=M3_WARN_FG,
            font=(FONT_FAMILY, 8, "bold"),
            wraplength=620,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X)

        pw_btns = tk.Frame(cp.inner, bg=M3_CONTAINER_LOWEST)
        pw_btns.pack(anchor="w")
        M3PillButton(
            pw_btns,
            "Modificar contraseña de administración (root)...",
            self.open_change_root_password_dialog,
            bg=M3_PRIMARY_CONTAINER,
            fg=M3_ON_PRIMARY_CONTAINER,
            hover_bg=M3_PRIMARY_CONTAINER_HOVER,
            canvas_bg=M3_CONTAINER_LOWEST,
            height=36,
            padx=18,
            font_size=9,
        ).pack(side=tk.LEFT)
        tk.Label(
            cp.inner,
            text="Nota: esto cambia la contraseña de root del sistema (pkexec / LockSuite / Timeshift). No cambia la contraseña del menú de arranque GRUB.",
            bg=M3_CONTAINER_LOWEST,
            fg=M3_SUBTLE,
            font=(FONT_FAMILY, 8),
            wraplength=640,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(8, 0))

    def _render_sistema_stats(self) -> None:
        squid_state = "demo" if self.demo_mode else get_squid_service_status()
        if self.demo_mode:
            hbg = M3_HERO_WARN
            htitle = "Vista previa de Lista Blanca (Modo Demo)"
            hsub = "Los cambios se simulan en memoria. Al abrir desde el menú Inicio con clave root (pkexec), se aplican directamente en Squid."
        elif squid_state in ("active", "unknown"):
            hbg = M3_HERO_OK
            htitle = "Protección por Lista Blanca Activa"
            hsub = "Todo el tráfico web pasa por Squid (127.0.0.1:3128) y nftables bloquea cualquier evasión directa (IP, DoH, DoT y QUIC)."
        else:
            hbg = M3_HERO_ERR
            htitle = "Servicio Squid Detenido"
            hsub = "Revisá el estado del servicio Squid o ejecutá systemctl restart squid como root."
        self.hero_card.set_colors(hbg, "")
        self.hero_title_var.set(htitle)
        self.hero_sub_var.set(hsub)

        active_svcs = sum(
            1 for p in self.config.packs if p.id and p.id in CATALOG_BY_ID and CATALOG_BY_ID[p.id].is_service and p.enabled
        )
        allow_cnt = len(self.config.active_patterns())
        block_cnt = len(self.config.active_block_patterns())
        recent_cnt = len(self.denied_entries_cache)
        kosher_pack = next((p for p in self.config.packs if p.id == ID_KOSHER_BLOCK), None)
        kosher_on = bool(kosher_pack and kosher_pack.enabled)

        self.stat_vals["allow"].set(str(allow_cnt))
        self.stat_hints["allow"].set("Patrones activos en Squid")
        self.stat_vals["block"].set(str(block_cnt))
        self.stat_hints["block"].set(f"Intentos recientes: {recent_cnt}")
        self.stat_vals["svcs"].set(f"{active_svcs} / {len(SERVICE_PRESETS)}")
        self.stat_hints["svcs"].set("Habilitados con 1 clic")

        for child in self.diag_box.winfo_children():
            child.destroy()
        rows = [
            ("Proxy Local Squid:", "127.0.0.1:3128 (bloqueado por políticas de Firefox ESR)"),
            ("Estado de Squid:", "Activo y filtrando" if squid_state == "active" else ("Modo Demo (solo lectura)" if self.demo_mode else squid_state)),
            ("Cortafuegos (nftables):", "Default-Deny salida externa · Red local LAN libre"),
            ("Bloqueo Fijo Kosher:", "Activo (buscador Google, Gemini, YouTube, translate.goog, Mercado Play)" if kosher_on else "DESACTIVADO"),
            ("Configuración:", str(self.config_path)),
            ("Archivos ACL Squid:", f"{self.whitelist_dir}/{{domains,domains_regex,blocked_*}}.txt"),
        ]
        for k, v in rows:
            r = tk.Frame(self.diag_box, bg=M3_CONTAINER_LOWEST)
            r.pack(fill=tk.X, pady=2)
            tk.Label(r, text=k, width=22, bg=M3_CONTAINER_LOWEST, fg=M3_MUTED, font=(FONT_FAMILY, 8), anchor="w").pack(side=tk.LEFT)
            tk.Label(r, text=v, bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, font=(FONT_FAMILY, 8, "bold"), anchor="w", wraplength=440, justify=tk.LEFT).pack(side=tk.LEFT, fill=tk.X, expand=True)

    # ------------------------------------------------------------------
    # Lógica de acciones y persistencia atómica
    # ------------------------------------------------------------------
    def _user_dialog_dir(self) -> str:
        pk_uid = os.environ.get("PKEXEC_UID", "").strip()
        if pk_uid.isdigit():
            try:
                import pwd

                return pwd.getpwuid(int(pk_uid)).pw_dir
            except (KeyError, ImportError, OSError):
                pass
        return str(Path.home())

    def _chown_to_pkexec_user(self, file_path: Path) -> None:
        pk_uid = os.environ.get("PKEXEC_UID", "").strip()
        if is_root() and pk_uid.isdigit():
            try:
                import pwd

                pw = pwd.getpwuid(int(pk_uid))
                os.chown(file_path, pw.pw_uid, pw.pw_gid)
            except (KeyError, ImportError, OSError):
                pass

    def refresh_all(self, initial: bool = False) -> None:
        try:
            self.config = load_config(self.config_path, legacy_domains_path=self.legacy_domains_path)
        except Exception as exc:
            if not initial:
                messagebox.showerror("Error al leer configuración", str(exc), parent=self.root)
            self.config = load_config(Path("__nonexistent__"), legacy_domains_path=None)

        squid_state = "demo" if self.demo_mode else get_squid_service_status()
        self._update_sidebar_status(squid_state)
        self._render_alert_banners(squid_state)
        if self.demo_mode:
            self.admin_session_pill.set("Modo Demo", M3_WARN_BG, M3_WARN_FG)
        else:
            self.admin_session_pill.set("Sesión desbloqueada", M3_SUCCESS_BG, M3_SUCCESS_FG)

        self.refresh_denied_logs(reload_disk=True)
        self._render_user_apps()
        self._render_service_cards()
        self._render_packs_list()
        self._render_sistema_stats()

    def _persist_and_apply(self, summary: str) -> bool:
        if self.demo_mode:
            self._render_user_apps()
            self._render_service_cards()
            self._render_packs_list()
            self._render_sistema_stats()
            return True

        if not is_root():
            messagebox.showerror(
                "Permisos insuficientes",
                "Ejecutá LockSuite desde el menú Inicio (pkexec) para aplicar cambios como root.",
                parent=self.root,
            )
            return False

        try:
            apply_config_atomically(
                self.config,
                config_path=self.config_path,
                whitelist_dir=self.whitelist_dir,
                squid_conf_path=self.squid_conf_path,
                squid_cmd=self.squid_bin,
                audit_log_path=self.audit_log_path,
                action_summary=summary,
            )
        except WhitelistError as exc:
            messagebox.showerror("Error al aplicar cambios", str(exc), parent=self.root)
            return False

        self._render_user_apps()
        self._render_service_cards()
        self._render_packs_list()
        self._render_sistema_stats()
        return True

    def _on_toggle_pack(self, pack_id: str) -> None:
        pack = next((p for p in self.config.packs if p.id == pack_id), None)
        if pack is None:
            return
        prev = pack.enabled
        toggle_pack(self.config, pack_id, not prev)
        if not self._persist_and_apply(f"Servicio '{pack.name}' {'permitido' if pack.enabled else 'bloqueado'}"):
            pack.enabled = prev
            self._render_user_apps()
            self._render_service_cards()
            self._render_packs_list()

    def _on_pack_checkbox(self, pack_key: str, desired: bool) -> None:
        pack = next((p for p in self.config.packs if (p.id or p.name) == pack_key), None)
        if pack is None:
            return
        prev = pack.enabled
        if pack.blocks and not desired:
            ok = messagebox.askyesno(
                "Desactivar bloqueo",
                f"Vas a desactivar «{pack.name}».\n\n"
                "Mientras esté desactivado, esos sitios podrían quedar accesibles si otro paquete los permite.\n\n¿Continuar?",
                parent=self.root,
                icon=messagebox.WARNING,
            )
            if not ok:
                pack.enabled = True
                self._render_packs_list()
                return
        toggle_pack(self.config, pack_key, desired)
        if not self._persist_and_apply(f"Paquete '{pack.name}' {'activado' if desired else 'desactivado'}"):
            pack.enabled = prev
            self._render_user_apps()
            self._render_service_cards()
            self._render_packs_list()

    def _on_open_url(self, url: str) -> None:
        if self._is_url_blocked(url):
            host = urlparse(url).hostname or url
            messagebox.showinfo("Sitio bloqueado", f"«{host}» está bloqueado por una regla de bloqueo activa.", parent=self.root)
            return
        try:
            open_url_as_desktop_user(url)
        except Exception as exc:
            messagebox.showwarning("Abrir servicio", f"No se pudo abrir automáticamente el navegador:\n{exc}\n\nDirección: {url}", parent=self.root)

    def _run_transactional_change(self, mutator: Callable[[], str | None]) -> bool:
        prev_json = self.config.to_json()
        summary = mutator()
        if summary is None:
            return False
        if not self._persist_and_apply(summary):
            self.config = WhitelistConfig.from_json(prev_json)
            self._render_user_apps()
            self._render_service_cards()
            self._render_packs_list()
            self._render_sistema_stats()
            return False
        return True

    def open_add_domain_dialog(self, default_block: bool = False) -> None:
        dlg = _AddDomainDialog(
            self.root,
            custom_pack_names(self.config),
            reserved_pack_names(self.config),
            default_block=default_block,
        )
        self.root.wait_window(dlg)
        if dlg.result is None:
            return
        pattern, pack_name, is_block = dlg.result
        if is_block:
            def _mutate_block() -> str | None:
                _pack, added = add_blocked_domain(self.config, pattern, CUSTOM_BLOCKED_PACK_NAME)
                if not added:
                    messagebox.showinfo("Ya existe", f"'{pattern}' ya está en «{CUSTOM_BLOCKED_PACK_NAME}».", parent=self.root)
                    return None
                return f"Bloqueado '{pattern}' en '{CUSTOM_BLOCKED_PACK_NAME}'"

            if self._run_transactional_change(_mutate_block):
                messagebox.showinfo("Dominio prohibido", f"El dominio '{pattern}' fue agregado a «{CUSTOM_BLOCKED_PACK_NAME}».", parent=self.root)
        else:
            target = pack_name or CUSTOM_PACK_NAME

            def _mutate_allow() -> str | None:
                _pack, added = add_domain_to_pack(self.config, pattern, pack_name=target)
                if not added:
                    messagebox.showinfo("Ya existe", f"'{pattern}' ya está en '{target}'.", parent=self.root)
                    return None
                return f"Agregado '{pattern}' a '{target}'"

            if self._run_transactional_change(_mutate_allow):
                messagebox.showinfo("Dominio permitido", f"Dominio '{pattern}' agregado a la lista blanca.", parent=self.root)

    def open_change_root_password_dialog(self) -> None:
        dlg = _ChangeRootPasswordDialog(self.root, demo_mode=self.demo_mode, audit_log_path=self.audit_log_path)
        self.root.wait_window(dlg)

    def _on_remove_domain(self, domain: str, pack_key: str, is_block_pack: bool) -> None:
        msg = (
            f"«{domain}» está en un paquete de bloqueo. Si lo quitás, dejará de bloquearse si otro paquete lo permite.\n\n¿Quitar?"
            if is_block_pack
            else f"¿Eliminar '{domain}' de este paquete?"
        )
        if not messagebox.askyesno("Confirmar eliminación", msg, parent=self.root):
            return

        def _mutate() -> str | None:
            if not remove_domain_from_config(self.config, domain, pack_key=pack_key):
                return None
            return f"Eliminado '{domain}' de '{pack_key}'"

        self._run_transactional_change(_mutate)

    def _allow_from_recent(self, domain: str, exact: bool) -> None:
        if self.config.is_hard_blocked(domain) or is_kosher_blocked(domain):
            messagebox.showinfo(
                "Bloqueo fijo",
                f"«{domain}» está bloqueado a propósito por un paquete de bloqueo fijo (por ejemplo, buscador de Google, Gemini o YouTube).\n\n"
                "Agregarlo a la lista blanca no lo habilitaría.",
                parent=self.root,
            )
            return
        try:
            pattern = normalize_user_input(domain, exact=exact)
        except ValueError as exc:
            messagebox.showwarning("Dominio inválido", str(exc), parent=self.root)
            return
        if covers_kosher_blocked_sites(pattern):
            ok = messagebox.askyesno(
                "Dominio amplio",
                f"«{pattern}» cubre dominios bloqueados por el filtro fijo. ¿Agregar igual a '{CUSTOM_PACK_NAME}'?",
                parent=self.root,
                icon=messagebox.WARNING,
            )
            if not ok:
                return

        def _mutate() -> str | None:
            _pack, added = add_domain_to_pack(self.config, pattern, pack_name=CUSTOM_PACK_NAME)
            if not added:
                messagebox.showinfo("Ya existe", f"'{pattern}' ya estaba permitido en '{CUSTOM_PACK_NAME}'.", parent=self.root)
                return None
            return f"Permitido desde Últimos Dominios Bloqueados: '{pattern}'"

        self._run_transactional_change(_mutate)

    def run_domain_test(self) -> None:
        raw = self.test_url_var.get()
        try:
            res = test_domain_against_config(raw, self.config)
        except ValueError as exc:
            self.test_result_lbl.configure(fg=M3_WARN_FG)
            self.test_result_var.set(f"Entrada inválida: {exc}")
            return
        if res["hard_blocked"]:
            self.test_result_lbl.configure(fg=M3_ERR_FG)
            self.test_result_var.set(f"BLOQUEADO FIJO — '{res['host']}' coincide con '{res['matched_rule']}' en '{res['matched_pack']}'.")
        elif res["allowed"]:
            self.test_result_lbl.configure(fg=M3_SUCCESS_FG)
            self.test_result_var.set(f"PERMITIDO — '{res['host']}' coincide con '{res['matched_rule']}' (paquete: {res['matched_pack']}).")
        else:
            self.test_result_lbl.configure(fg=M3_ERR_FG)
            self.test_result_var.set(f"BLOQUEADO — '{res['host']}' no está en ningún paquete habilitado.")

    def export_txt(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar copia de seguridad de dominios",
            initialdir=self._user_dialog_dir(),
            defaultextension=".txt",
            initialfile=f"LockSuite-dominios-{datetime.now().strftime('%Y-%m-%d')}.txt",
            filetypes=[("Archivo de texto", "*.txt"), ("Todos", "*.*")],
        )
        if not target:
            return
        out = Path(target)
        try:
            out.write_text(export_domains_backup_txt(self.config), encoding="utf-8")
            self._chown_to_pkexec_user(out)
        except OSError as exc:
            messagebox.showerror("Error al exportar", f"No se pudo guardar el archivo:\n{exc}", parent=self.root)
            return
        messagebox.showinfo("Exportación completada", f"Copia de seguridad exportada correctamente en:\n{target}", parent=self.root)

    def import_txt(self) -> None:
        src = filedialog.askopenfilename(
            parent=self.root,
            title="Importar archivo de dominios (.txt)",
            initialdir=self._user_dialog_dir(),
            filetypes=[("Archivo de texto", "*.txt"), ("Todos", "*.*")],
        )
        if not src:
            return
        try:
            raw_txt = Path(src).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror("Error al leer archivo", f"No se pudo leer el archivo:\n{exc}", parent=self.root)
            return
        preview = import_domains_backup_txt(raw_txt, current_config=self.config)
        if not preview.get("success"):
            messagebox.showwarning("Archivo inválido", str(preview.get("error") or "No contiene dominios válidos."), parent=self.root)
            return

        if preview.get("is_full_backup"):
            invalid_list = list(preview.get("invalid") or [])
            extra_inv = f"\n• Líneas inválidas ignoradas: {len(invalid_list)}" if invalid_list else ""
            confirm = messagebox.askyesno(
                "Confirmar importación",
                "Se detectó una copia de seguridad completa de LockSuite:\n\n"
                f"• Paquetes activos: {preview['enabled_packs']}\n"
                f"• Patrones permitidos activos: {preview['allow_count']}\n"
                f"• Patrones prohibidos activos: {preview['block_count']}{extra_inv}\n\n"
                "¿Aplicar esta configuración ahora?",
                parent=self.root,
            )
            if not confirm:
                return
            next_cfg = preview["config"]
        else:
            mode = messagebox.askyesnocancel(
                "Modo de importación",
                "Se detectó una lista simple de dominios.\n\n"
                "• SÍ = Combinar con los dominios personalizados actuales.\n"
                "• NO = Reemplazar los dominios personalizados actuales con los del archivo.\n"
                "• Cancelar = No hacer cambios.",
                parent=self.root,
            )
            if mode is None:
                return
            applied_res = import_domains_backup_txt(raw_txt, current_config=self.config, replace_custom_in_simple_mode=(not mode))
            if not applied_res.get("success"):
                messagebox.showwarning("Archivo inválido", str(applied_res.get("error") or "Error al importar."), parent=self.root)
                return
            next_cfg = applied_res["config"]
            preview = applied_res

        def _mutate() -> str:
            self.config = next_cfg  # type: ignore[assignment]
            return f"Respaldo .txt importado desde {Path(src).name}"

        if self._run_transactional_change(_mutate):
            messagebox.showinfo(
                "Importación exitosa",
                f"Dominios importados y aplicados correctamente.\n\n"
                f"• Paquetes permitidos activos: {preview['enabled_packs']}\n"
                f"• Patrones permitidos: {preview['allow_count']}\n"
                f"• Patrones prohibidos: {preview['block_count']}",
                parent=self.root,
            )

    def export_json(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar configuración LockSuite (.json)",
            initialdir=self._user_dialog_dir(),
            defaultextension=".json",
            initialfile="locksuite-whitelist.json",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not target:
            return
        out = Path(target)
        try:
            out.write_text(self.config.to_json(), encoding="utf-8")
            self._chown_to_pkexec_user(out)
        except OSError as exc:
            messagebox.showerror("Error al exportar", f"No se pudo guardar el archivo:\n{exc}", parent=self.root)
            return
        messagebox.showinfo("Exportado", f"Configuración guardada en:\n{target}", parent=self.root)

    def import_json(self) -> None:
        src = filedialog.askopenfilename(
            parent=self.root,
            title="Importar configuración LockSuite (.json)",
            initialdir=self._user_dialog_dir(),
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not src:
            return
        try:
            imported = WhitelistConfig.from_json(Path(src).read_text(encoding="utf-8", errors="replace"))
            preset_sync(imported)
        except Exception as exc:
            messagebox.showerror("Archivo inválido", f"No se pudo importar el JSON:\n{exc}", parent=self.root)
            return

        def _mutate() -> str:
            self.config = imported
            return f"Configuración importada desde {Path(src).name}"

        self._run_transactional_change(_mutate)

    def restore_factory(self) -> None:
        if not messagebox.askyesno(
            "Restaurar paquetes de fábrica",
            "Se restaurarán los paquetes preconfigurados a su estado original (tus paquetes personalizados se conservarán).\n\n¿Continuar?",
            parent=self.root,
        ):
            return

        def _mutate() -> str:
            self.config = reset_factory_presets(self.config, keep_custom=True)
            return "Paquetes de fábrica restaurados"

        self._run_transactional_change(_mutate)

    def reload_squid_now(self) -> None:
        self._persist_and_apply("Recarga manual de Squid")

    def validate_squid_syntax(self) -> None:
        if self.demo_mode:
            compiled = compile_squid_files(self.config)
            messagebox.showinfo(
                "Modo Demo",
                "Compilación en memoria OK:\n" + "\n".join(f"• {k}: {len(v.splitlines())} líneas" for k, v in compiled.items()),
                parent=self.root,
            )
            return
        proc = subprocess.run([self.squid_bin, "-k", "parse", "-f", str(self.squid_conf_path)], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            messagebox.showinfo("Squid OK", "La sintaxis de Squid (`squid -k parse`) es válida.", parent=self.root)
        else:
            messagebox.showerror("Error Squid", (proc.stderr or proc.stdout or "Fallo desconocido").strip(), parent=self.root)

    def show_audit_log(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Registro de cambios de Lista Blanca — LockSuite")
        win.configure(bg=M3_SURFACE)
        win.geometry("680x400")
        card = M3Card(win, bg=M3_CONTAINER_LOWEST, border=M3_OUTLINE_VARIANT, radius=14, padx=10, pady=10, outer_bg=M3_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)
        card.inner.rowconfigure(0, weight=1)
        card.inner.columnconfigure(0, weight=1)
        txt = tk.Text(card.inner, width=64, height=18, wrap=tk.WORD, font=(MONO_FAMILY, 9), bg=M3_CONTAINER_LOWEST, fg=M3_ON_SURFACE, bd=0)
        vsb = ttk.Scrollbar(card.inner, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        txt.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        if self.audit_log_path.exists():
            try:
                content = self.audit_log_path.read_text(encoding="utf-8", errors="replace")
                txt.insert("1.0", content or "(Sin registros aún)")
            except OSError as exc:
                txt.insert("1.0", f"(No se pudo leer {self.audit_log_path}: {exc})")
        else:
            txt.insert("1.0", f"(No existe {self.audit_log_path} aún)")
        txt.configure(state=tk.DISABLED)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LockSuite Linux — Interfaz Material 3 de Lista Blanca Squid.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--whitelist-dir", type=Path, default=None)
    parser.add_argument("--domains", type=Path, default=DEFAULT_DOMAINS_PATH)
    parser.add_argument("--squid-conf", type=Path, default=DEFAULT_SQUID_CONF_PATH)
    parser.add_argument("--access-log", type=Path, default=DEFAULT_ACCESS_LOG_PATH)
    parser.add_argument("--audit-log", type=Path, default=DEFAULT_AUDIT_LOG_PATH)
    parser.add_argument("--squid-bin", default=DEFAULT_SQUID_BIN)
    parser.add_argument("--demo", action="store_true", help="Modo vista previa en solo lectura")
    args = parser.parse_args(argv)

    demo_mode = args.demo or (not is_root())

    root = tk.Tk()
    WhitelistManagerApp(
        root=root,
        config_path=args.config,
        whitelist_dir=args.whitelist_dir or args.config.parent,
        squid_conf_path=args.squid_conf,
        access_log_path=args.access_log,
        audit_log_path=args.audit_log,
        squid_bin=args.squid_bin,
        demo_mode=demo_mode,
        legacy_domains_path=args.domains,
        explicit_demo=args.demo,
    )
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
