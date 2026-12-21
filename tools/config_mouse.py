#!/usr/bin/env python3
"""Configuración fácil de Mouse y Touchpad (rapidez, sensibilidad, doble clic y cursor).
Consume 0 MB de RAM en reposo: aplica ajustes vía xinput/xfconf-query y se cierra."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402


@dataclass
class MouseSettings:
    speed: float = 0.15  # libinput Accel Speed: -1.0 .. 1.0
    profile: str = "flat"  # "flat" (lineal / Windows preciso) | "adaptive" (acelerado)
    scroll_distance: int = 15  # libinput Scrolling Pixel Distance: 10 (rápido) .. 50 (lento)
    double_click_ms: int = 400  # xsettings /Net/DoubleClickTime: 250 .. 700
    cursor_size: int = 24  # xsettings /Gtk/CursorThemeSize: 18, 24, 32, 48
    natural_scroll: bool = False
    left_handed: bool = False
    touchpad_tapping: bool = True
    touchpad_disable_typing: bool = True

    def clamp(self) -> "MouseSettings":
        self.speed = round(max(-1.0, min(1.0, float(self.speed))), 2)
        if self.profile not in ("flat", "adaptive"):
            self.profile = "flat"
        self.scroll_distance = max(10, min(50, int(self.scroll_distance)))
        self.double_click_ms = max(250, min(700, int(self.double_click_ms)))
        if self.cursor_size not in (18, 24, 32, 48):
            self.cursor_size = 24
        self.natural_scroll = bool(self.natural_scroll)
        self.left_handed = bool(self.left_handed)
        self.touchpad_tapping = bool(self.touchpad_tapping)
        self.touchpad_disable_typing = bool(self.touchpad_disable_typing)
        return self


PRESETS: dict[str, tuple[str, dict[str, object]]] = {
    "Windows Clásico": (
        "Movimiento lineal 1:1, ágil y predecible",
        {"speed": 0.20, "profile": "flat", "double_click_ms": 400, "cursor_size": 24, "scroll_distance": 15},
    ),
    "Más Rápido": (
        "Ideal si el mouse se siente lento o pesado",
        {"speed": 0.55, "profile": "adaptive", "double_click_ms": 380, "cursor_size": 24, "scroll_distance": 12},
    ),
    "Extra Rápido": (
        "Máxima agilidad para pantallas anchas",
        {"speed": 0.85, "profile": "adaptive", "double_click_ms": 360, "cursor_size": 24, "scroll_distance": 10},
    ),
    "Precisión / Suave": (
        "Control fino para tareas de detalle",
        {"speed": -0.25, "profile": "flat", "double_click_ms": 450, "cursor_size": 24, "scroll_distance": 20},
    ),
    "Normal (Fábrica)": (
        "Valores neutros de Linux (libinput)",
        {"speed": 0.00, "profile": "adaptive", "double_click_ms": 400, "cursor_size": 24, "scroll_distance": 15},
    ),
}

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "linux-liviano" / "mouse.json"
DEFAULT_AUTOSTART_PATH = Path.home() / ".config" / "autostart" / "mouse-config-apply.desktop"

_VIRTUAL_HINTS = (
    "virtual core",
    "xtest",
    "keyboard",
    "power button",
    "sleep button",
    "lid switch",
    "video bus",
    "consumer control",
    "system control",
    "webcam",
    "hotkey",
    "acpi",
)
_TOUCHPAD_HINTS = ("touchpad", "synaptics", "elan", "trackpad", "alps")


def load_settings(config_path: Path = DEFAULT_CONFIG_PATH) -> MouseSettings:
    if config_path.is_file():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base = MouseSettings()
                for key in asdict(base):
                    if key in raw:
                        setattr(base, key, raw[key])
                return base.clamp()
        except (OSError, ValueError, TypeError):
            pass
    return MouseSettings()


def save_settings(settings: MouseSettings, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
    clean = MouseSettings(**asdict(settings)).clamp()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(asdict(clean), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def ensure_autostart_entry(autostart_path: Path = DEFAULT_AUTOSTART_PATH) -> None:
    autostart_path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Aplicar ajustes de Mouse y Touchpad\n"
        "Comment=Aplica sensibilidad y velocidad guardadas al iniciar sesión (0 MB residente)\n"
        "Exec=/usr/local/bin/config-mouse --apply\n"
        "Terminal=false\n"
        "OnlyShowIn=XFCE;\n"
        "StartupNotify=false\n"
    )
    autostart_path.write_text(content, encoding="utf-8")


def parse_xinput_pointers(xinput_output: str) -> list[dict[str, object]]:
    """Parsea la salida de `xinput list --short` y devuelve dispositivos apuntadores físicos."""
    devices: list[dict[str, object]] = []
    seen_ids: set[int] = set()
    for line in xinput_output.splitlines():
        if "slave  pointer" not in line.lower():
            continue
        m_id = re.search(r"id=(\d+)", line)
        if not m_id:
            continue
        dev_id = int(m_id.group(1))
        if dev_id in seen_ids:
            continue
        name = line.split("id=", 1)[0]
        name = re.sub(r"^[\s↳⎜∼]+", "", name).strip()
        low = name.lower()
        if any(h in low for h in _VIRTUAL_HINTS):
            continue
        seen_ids.add(dev_id)
        is_touchpad = any(h in low for h in _TOUCHPAD_HINTS)
        devices.append({"id": dev_id, "name": name, "is_touchpad": is_touchpad})
    return devices


def parse_available_props(props_output: str) -> set[str]:
    """Extrae nombres de propiedades de `xinput list-props <id>`."""
    found: set[str] = set()
    for line in props_output.splitlines():
        m = re.match(r"^\s*([^(:]+?)\s*\(\d+\):", line)
        if m:
            found.add(m.group(1).strip())
    return found


def parse_prop_values_count(props_output: str, prop_name: str) -> int:
    """Devuelve cuántos valores tiene una propiedad en `xinput list-props` (ej. 2 o 3 en Accel Profile)."""
    for line in props_output.splitlines():
        m = re.match(r"^\s*([^(:]+?)\s*\(\d+\):\s*(.*)$", line)
        if m and m.group(1).strip() == prop_name:
            vals = [v.strip() for v in m.group(2).split(",") if v.strip()]
            return len(vals)
    return 0


def list_pointing_devices() -> list[dict[str, object]]:
    if not shutil.which("xinput"):
        return []
    try:
        proc = subprocess.run(["xinput", "list", "--short"], capture_output=True, text=True, check=False, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    devs = parse_xinput_pointers(proc.stdout)
    for dev in devs:
        try:
            p_proc = subprocess.run(
                ["xinput", "list-props", str(dev["id"])],
                capture_output=True,
                text=True,
                check=False,
                timeout=3,
            )
            props = parse_available_props(p_proc.stdout)
            if "libinput Tapping Enabled" in props:
                dev["is_touchpad"] = True
            dev["props"] = props
            dev["accel_profile_len"] = parse_prop_values_count(p_proc.stdout, "libinput Accel Profile Enabled")
        except (OSError, subprocess.SubprocessError):
            dev["props"] = set()
            dev["accel_profile_len"] = 0
    return devs


def _run_quiet(cmd: list[str]) -> bool:
    try:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=2)
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def apply_settings_live(settings: MouseSettings) -> tuple[int, list[str]]:
    """Aplica ajustes inmediatamente vía xinput y xfconf-query. Devuelve (dispositivos_aplicados, notas)."""
    clean = MouseSettings(**asdict(settings)).clamp()
    notes: list[str] = []
    applied_devs = 0

    devices = list_pointing_devices()
    if shutil.which("xinput"):
        for dev in devices:
            dev_id = str(dev["id"])
            props = dev.get("props") or set()
            is_tp = bool(dev.get("is_touchpad"))
            changed_any = False

            if "libinput Accel Speed" in props:
                if _run_quiet(["xinput", "set-prop", dev_id, "libinput Accel Speed", f"{clean.speed:.2f}"]):
                    changed_any = True

            if "libinput Accel Profile Enabled" in props:
                # Orden libinput: [adaptive, flat] o [adaptive, flat, custom] — respetar la longitud exacta
                prof_args = ["0", "1"] if clean.profile == "flat" else ["1", "0"]
                prof_len = int(dev.get("accel_profile_len") or 0)
                if prof_len >= 3:
                    prof_args.extend(["0"] * (prof_len - len(prof_args)))
                if _run_quiet(["xinput", "set-prop", dev_id, "libinput Accel Profile Enabled", *prof_args]):
                    changed_any = True

            if "libinput Scrolling Pixel Distance" in props:
                _run_quiet(["xinput", "set-prop", dev_id, "libinput Scrolling Pixel Distance", str(clean.scroll_distance)])

            if "libinput Natural Scrolling Enabled" in props:
                _run_quiet(
                    ["xinput", "set-prop", dev_id, "libinput Natural Scrolling Enabled", "1" if clean.natural_scroll else "0"]
                )

            if "libinput Left Handed Enabled" in props:
                _run_quiet(["xinput", "set-prop", dev_id, "libinput Left Handed Enabled", "1" if clean.left_handed else "0"])

            if is_tp:
                if "libinput Tapping Enabled" in props:
                    _run_quiet(["xinput", "set-prop", dev_id, "libinput Tapping Enabled", "1" if clean.touchpad_tapping else "0"])
                if "libinput Disable While Typing Enabled" in props:
                    _run_quiet(
                        [
                            "xinput",
                            "set-prop",
                            dev_id,
                            "libinput Disable While Typing Enabled",
                            "1" if clean.touchpad_disable_typing else "0",
                        ]
                    )

            if changed_any:
                applied_devs += 1
        if not devices:
            notes.append("No se detectaron punteros libinput activos (se guardaron los valores para cuando conectes uno).")
    else:
        notes.append("xinput no disponible en este entorno (ajustes guardados en JSON).")

    if shutil.which("xfconf-query"):
        _run_quiet(
            ["xfconf-query", "-c", "xsettings", "-p", "/Net/DoubleClickTime", "-n", "-t", "int", "-s", str(clean.double_click_ms)]
        )
        _run_quiet(
            ["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeSize", "-n", "-t", "int", "-s", str(clean.cursor_size)]
        )

    return applied_devs, notes


def speed_label(val: float) -> str:
    pct = int(round(val * 100))
    if pct == 0:
        return "Normal (0%)"
    if pct > 0:
        return f"Más rápido (+{pct}%)"
    return f"Más lento ({pct}%)"


def launch_gui() -> int:
    settings = load_settings()

    root = tk.Tk()
    root.title("Configurar Mouse y Touchpad — Linux Liviano")
    ui_theme.fit_window(root, 720, 540, min_w=620, min_h=450)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    status_var = tk.StringVar(value="Mové el control deslizante para sentir el cambio al instante.")

    def _hdr_right(box: tk.Frame) -> None:
        if shutil.which("xfce4-mouse-settings"):
            ui_theme.make_button(
                box,
                "Avanzado XFCE",
                lambda: subprocess.Popen(["xfce4-mouse-settings"], start_new_session=True),
                variant="secondary",
                padx=9,
                pady=4,
                font_size=8,
            ).pack()

    ui_theme.make_header(
        root,
        "Mouse y Touchpad",
        "Ajustá rapidez, precisión, rueda y doble clic de forma simple (0 MB en reposo)",
        icon="🖱️",
        right_widget_factory=_hdr_right,
    )

    sv = ui_theme.ScrollableFrame(root, bg=ui_theme.BG_APP)
    sv.pack(fill=tk.BOTH, expand=True, padx=14, pady=(10, 6))
    body = sv.inner

    devices = list_pointing_devices()
    dev_card, dev_in = ui_theme.make_card(body, bg=ui_theme.BG_PAGE, padx=12, pady=8)
    dev_card.pack(fill=tk.X, pady=(0, 8))
    if devices:
        names = ", ".join(f"{'Touchpad' if d['is_touchpad'] else 'Mouse'}: {d['name']}" for d in devices[:3])
        if len(devices) > 3:
            names += f" (+{len(devices) - 3})"
        dev_txt = f"Detectados ({len(devices)}): {names}"
    else:
        dev_txt = "Dispositivos: sin acceso X11/xinput aún (los cambios se aplicarán al iniciar en Debian)."
    tk.Label(dev_in, text=dev_txt, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_TEXT, font=(ui_theme.FONT_UI, 8), anchor="w", wraplength=500, justify=tk.LEFT).pack(fill=tk.X)

    # Variables de control
    speed_var = tk.DoubleVar(value=settings.speed)
    speed_txt_var = tk.StringVar(value=speed_label(settings.speed))
    profile_var = tk.StringVar(value=settings.profile)
    scroll_var = tk.IntVar(value=settings.scroll_distance)
    dbl_var = tk.IntVar(value=settings.double_click_ms)
    cursor_var = tk.StringVar(value=str(settings.cursor_size))
    nat_scroll_var = tk.BooleanVar(value=settings.natural_scroll)
    left_var = tk.BooleanVar(value=settings.left_handed)
    tap_var = tk.BooleanVar(value=settings.touchpad_tapping)
    dwt_var = tk.BooleanVar(value=settings.touchpad_disable_typing)

    apply_after = [None]

    def current_settings() -> MouseSettings:
        return MouseSettings(
            speed=float(speed_var.get()),
            profile=profile_var.get(),
            scroll_distance=int(round(scroll_var.get())),
            double_click_ms=int(round(dbl_var.get())),
            cursor_size=int(cursor_var.get() or "24"),
            natural_scroll=bool(nat_scroll_var.get()),
            left_handed=bool(left_var.get()),
            touchpad_tapping=bool(tap_var.get()),
            touchpad_disable_typing=bool(dwt_var.get()),
        ).clamp()

    def apply_now() -> None:
        apply_after[0] = None
        cur = current_settings()
        speed_txt_var.set(speed_label(cur.speed))
        count, notes = apply_settings_live(cur)
        if count > 0:
            status_var.set(f"✓ Aplicado en vivo en {count} dispositivo(s). Tocá 'Guardar' para conservar tras reiniciar.")
        elif notes:
            status_var.set(notes[0])

    def schedule_apply(*_args: object) -> None:
        speed_txt_var.set(speed_label(float(speed_var.get())))
        if apply_after[0] is not None:
            try:
                root.after_cancel(apply_after[0])
            except tk.TclError:
                pass
        apply_after[0] = root.after(80, apply_now)

    # 1. Perfiles rápidos en 1 clic
    p_card, p_in = ui_theme.make_card(body, padx=14, pady=10)
    p_card.pack(fill=tk.X, pady=(0, 8))
    tk.Label(p_in, text="Perfiles rápidos (1 clic):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X, pady=(0, 6))
    p_grid = tk.Frame(p_in, bg=ui_theme.BG_CARD)
    p_grid.pack(fill=tk.X)
    for col in range(3):
        p_grid.columnconfigure(col, weight=1, uniform="preset")

    def apply_preset(name: str) -> None:
        desc, vals = PRESETS[name]
        speed_var.set(float(vals["speed"]))  # type: ignore[arg-type]
        profile_var.set(str(vals["profile"]))
        dbl_var.set(int(vals["double_click_ms"]))  # type: ignore[arg-type]
        cursor_var.set(str(vals["cursor_size"]))
        scroll_var.set(int(vals["scroll_distance"]))  # type: ignore[arg-type]
        apply_now()
        status_var.set(f"Perfil «{name}» aplicado ({desc}).")

    for idx, pname in enumerate(PRESETS):
        r, c = divmod(idx, 3)
        variant = "primary" if pname == "Windows Clásico" else "secondary"
        ui_theme.make_button(
            p_grid,
            pname,
            lambda n=pname: apply_preset(n),
            variant=variant,
            padx=8,
            pady=5,
            font_size=8,
        ).grid(row=r, column=c, sticky="ew", padx=3, pady=3)

    # 2. Rapidez y Sensibilidad
    s_card, s_in = ui_theme.make_card(body, padx=14, pady=10)
    s_card.pack(fill=tk.X, pady=(0, 8))

    spd_top = tk.Frame(s_in, bg=ui_theme.BG_CARD)
    spd_top.pack(fill=tk.X)
    tk.Label(spd_top, text="Rapidez del puntero (Sensibilidad):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT)
    tk.Label(spd_top, textvariable=speed_txt_var, bg=ui_theme.BG_INFO_SOFT, fg=ui_theme.FG_INFO, font=(ui_theme.FONT_UI, 8, "bold"), padx=8, pady=2).pack(side=tk.RIGHT)

    spd_row = tk.Frame(s_in, bg=ui_theme.BG_CARD)
    spd_row.pack(fill=tk.X, pady=(4, 8))
    tk.Label(spd_row, text="Lento", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT)
    ttk.Scale(spd_row, from_=-1.0, to=1.0, orient=tk.HORIZONTAL, variable=speed_var, command=schedule_apply).pack(
        side=tk.LEFT, fill=tk.X, expand=True, padx=8
    )
    tk.Label(spd_row, text="Rápido", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.RIGHT)

    tk.Label(s_in, text="Tipo de movimiento (Precisión):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X, pady=(2, 2))
    ttk.Radiobutton(
        s_in,
        text="Lineal / Parejo (sin aceleración brusca — recomendado estilo Windows)",
        value="flat",
        variable=profile_var,
        command=apply_now,
    ).pack(anchor="w")
    ttk.Radiobutton(
        s_in,
        text="Adaptativo (acelera si movés el mouse rápido)",
        value="adaptive",
        variable=profile_var,
        command=apply_now,
    ).pack(anchor="w")

    # 3. Rueda, Doble clic y Cursor
    d_card, d_in = ui_theme.make_card(body, padx=14, pady=10)
    d_card.pack(fill=tk.X, pady=(0, 8))

    d_grid = tk.Frame(d_in, bg=ui_theme.BG_CARD)
    d_grid.pack(fill=tk.X)
    d_grid.columnconfigure(0, weight=1)
    d_grid.columnconfigure(1, weight=1)

    # Columna izquierda: doble clic + scroll
    left_box = tk.Frame(d_grid, bg=ui_theme.BG_CARD)
    left_box.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    dbl_lbl_var = tk.StringVar(value=f"Doble clic: {settings.double_click_ms} ms")
    tk.Label(left_box, textvariable=dbl_lbl_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w").pack(fill=tk.X)

    def on_dbl_change(_v: str) -> None:
        dbl_lbl_var.set(f"Doble clic: {int(round(dbl_var.get()))} ms")
        schedule_apply()

    ttk.Scale(left_box, from_=250, to=700, orient=tk.HORIZONTAL, variable=dbl_var, command=on_dbl_change).pack(fill=tk.X, pady=(2, 8))

    scr_lbl_var = tk.StringVar(value=f"Rueda / scroll (menor = más rápido): {settings.scroll_distance}")
    tk.Label(left_box, textvariable=scr_lbl_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 8, "bold"), anchor="w").pack(fill=tk.X)

    def on_scr_change(_v: str) -> None:
        scr_lbl_var.set(f"Rueda / scroll (menor = más rápido): {int(round(scroll_var.get()))}")
        schedule_apply()

    ttk.Scale(left_box, from_=10, to=50, orient=tk.HORIZONTAL, variable=scroll_var, command=on_scr_change).pack(fill=tk.X, pady=(2, 2))

    # Columna derecha: tamaño cursor + prueba de doble clic
    right_box = tk.Frame(d_grid, bg=ui_theme.BG_CARD)
    right_box.grid(row=0, column=1, sticky="nsew")
    cur_row = tk.Frame(right_box, bg=ui_theme.BG_CARD)
    cur_row.pack(fill=tk.X, pady=(0, 8))
    tk.Label(cur_row, text="Tamaño del puntero:", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
    cur_combo = ttk.Combobox(cur_row, textvariable=cursor_var, values=["18", "24", "32", "48"], state="readonly", width=6)
    cur_combo.pack(side=tk.LEFT)
    cur_combo.bind("<<ComboboxSelected>>", lambda _e: apply_now())
    tk.Label(cur_row, text="px", bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(side=tk.LEFT, padx=(4, 0))

    last_click = [0.0]
    test_box = tk.Label(
        right_box,
        text="🎯 Probá tu doble clic acá",
        bg=ui_theme.BG_PAGE,
        fg=ui_theme.FG_TITLE,
        highlightbackground=ui_theme.BORDER_CARD,
        highlightthickness=1,
        font=(ui_theme.FONT_UI, 9, "bold"),
        pady=12,
        cursor="hand2",
    )
    test_box.pack(fill=tk.X)

    def on_test_click(_e: tk.Event) -> None:
        now = time.monotonic()
        delta_ms = (now - last_click[0]) * 1000.0
        last_click[0] = now
        limit = int(round(dbl_var.get()))
        if 30.0 < delta_ms <= limit:
            test_box.configure(text=f"✓ ¡Doble clic OK! ({int(delta_ms)} ms)", bg=ui_theme.BG_OK_SOFT, fg=ui_theme.FG_OK)
        else:
            test_box.configure(text="Hacé 2 clics seguidos acá...", bg=ui_theme.BG_INFO_SOFT, fg=ui_theme.FG_INFO)

    test_box.bind("<Button-1>", on_test_click)

    # 4. Comodidad y Touchpad
    o_card, o_in = ui_theme.make_card(body, padx=14, pady=10)
    o_card.pack(fill=tk.X, pady=(0, 6))
    o_grid = tk.Frame(o_in, bg=ui_theme.BG_CARD)
    o_grid.pack(fill=tk.X)
    o_grid.columnconfigure(0, weight=1)
    o_grid.columnconfigure(1, weight=1)

    ttk.Checkbutton(o_grid, text="Invertir rueda (scroll natural)", variable=nat_scroll_var, command=apply_now).grid(row=0, column=0, sticky="w", pady=2)
    ttk.Checkbutton(o_grid, text="Modo zurdo (intercambiar botones)", variable=left_var, command=apply_now).grid(row=0, column=1, sticky="w", pady=2)
    ttk.Checkbutton(o_grid, text="Touchpad: toque para hacer clic", variable=tap_var, command=apply_now).grid(row=1, column=0, sticky="w", pady=2)
    ttk.Checkbutton(o_grid, text="Touchpad: pausar al escribir", variable=dwt_var, command=apply_now).grid(row=1, column=1, sticky="w", pady=2)

    if shutil.which("toggle-touchpad"):
        ui_theme.make_button(
            o_in,
            "Alternar Touchpad ON/OFF (Win + Alt + T)",
            lambda: subprocess.Popen(["toggle-touchpad"], start_new_session=True),
            variant="secondary",
            padx=10,
            pady=4,
            font_size=8,
        ).pack(anchor="w", pady=(8, 0))

    # Pie fijo con Guardar / Cerrar
    footer = tk.Frame(root, bg=ui_theme.BG_PAGE, padx=14, pady=8)
    footer.pack(fill=tk.X, side=tk.BOTTOM, before=sv)
    tk.Label(footer, textvariable=status_var, bg=ui_theme.BG_PAGE, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8), anchor="w", wraplength=360, justify=tk.LEFT).pack(
        side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
    )

    def save_and_keep() -> None:
        cur = current_settings()
        save_settings(cur)
        ensure_autostart_entry()
        count, _notes = apply_settings_live(cur)
        status_var.set("✓ Guardado. Se aplicará automáticamente cada vez que inicies sesión.")
        messagebox.showinfo(
            "Configuración guardada",
            f"Ajustes guardados en:\n{DEFAULT_CONFIG_PATH}\n\n"
            f"Rapidez: {speed_label(cur.speed)} · Perfil: {'Lineal' if cur.profile == 'flat' else 'Adaptativo'}\n"
            f"Dispositivos actualizados ahora: {count}",
            parent=root,
        )

    ui_theme.make_button(footer, "Cerrar", root.destroy, variant="secondary", padx=12, pady=5, font_size=8).pack(side=tk.RIGHT)
    ui_theme.make_button(footer, "💾 Guardar", save_and_keep, variant="success", padx=12, pady=5, font_size=8).pack(
        side=tk.RIGHT, padx=(0, 6)
    )

    root.bind("<Escape>", lambda _e: root.destroy())
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Configuración fácil de Mouse y Touchpad (0 MB en reposo).")
    parser.add_argument("--apply", action="store_true", help="Aplica los ajustes guardados y sale inmediatamente")
    parser.add_argument("--status", action="store_true", help="Muestra dispositivos detectados y configuración actual")
    args = parser.parse_args(argv)

    if args.apply:
        settings = load_settings()
        apply_settings_live(settings)
        return 0

    if args.status:
        s = load_settings()
        devs = list_pointing_devices()
        print(json.dumps({"settings": asdict(s), "devices": [{"id": d["id"], "name": d["name"], "is_touchpad": d["is_touchpad"]} for d in devs]}, indent=2, ensure_ascii=False))
        return 0

    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
