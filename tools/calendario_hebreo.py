#!/usr/bin/env python3
"""Calendario Hebreo, Parashá y Zmanim 100% offline (0 MB en reposo)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from pathlib import Path
import re
import sys
import tkinter as tk
from tkinter import ttk
try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]

TOOLS_DIR = Path(__file__).resolve().parent
LIB_DIR = Path("/usr/local/lib/linux-liviano")
for _cand_dir in (TOOLS_DIR, LIB_DIR):
    if _cand_dir.is_dir() and str(_cand_dir) not in sys.path:
        sys.path.insert(0, str(_cand_dir))

import ui_theme  # noqa: E402

HEBREW_EPOCH = -1373427  # RD de 1 Tishrei 1 AM respecto a date.toordinal()

# Meses del año hebreo (numeración interna 1=Nisan .. 6=Elul, 7=Tishrei .. 12=Adar/Adar I, 13=Adar II)
MONTH_NAMES_ES = {
    1: "Nisán",
    2: "Iyar",
    3: "Siván",
    4: "Tamuz",
    5: "Av",
    6: "Elul",
    7: "Tishrei",
    8: "Jeshván",
    9: "Kislev",
    10: "Tevet",
    11: "Shevat",
    12: "Adar",
    13: "Adar II",
}

MONTH_NAMES_HE = {
    1: "ניסן",
    2: "אייר",
    3: "סיון",
    4: "תמוז",
    5: "אב",
    6: "אלול",
    7: "תשרי",
    8: "חשוון",
    9: "כסלו",
    10: "טבת",
    11: "שבט",
    12: "אדר",
    13: "אדר ב׳",
}

CIVIL_MONTH_ORDER_COMMON = [7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6]
CIVIL_MONTH_ORDER_LEAP = [7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4, 5, 6]

PARASHIOT = [
    "Bereshit", "Noaj", "Lej Lejá", "Vayerá", "Jayei Sará", "Toldot",
    "Vayetzé", "Vayishlaj", "Vayeshev", "Miketz", "Vayigash", "Vayejí",
    "Shemot", "Vaerá", "Bo", "Beshalaj", "Yitró", "Mishpatim",
    "Terumá", "Tetzavé", "Ki Tisá", "Vayakhel", "Pekudei",
    "Vayikrá", "Tzav", "Sheminí", "Tazría", "Metzorá",
    "Ajarei Mot", "Kedoshim", "Emor", "Behar", "Bejukotai",
    "Bamidbar", "Nasó", "Behaalotejá", "Shlaj", "Koraj",
    "Jukat", "Balak", "Pinjás", "Matot", "Masei",
    "Devarim", "Vaetjanán", "Ékev", "Reé", "Shoftim",
    "Ki Tetzé", "Ki Tavó", "Nitzavim", "Vayelej", "Haazinu", "Vezot Haberajá",
]

CITY_PRESETS: dict[str, tuple[float, float, float, int]] = {
    # nombre: (lat, lon, utc_offset_std, candle_minutes)
    "Buenos Aires, AR": (-34.6037, -58.3816, -3.0, 18),
    "Jerusalén, IL": (31.7683, 35.2137, 2.0, 40),
    "Tel Aviv, IL": (32.0853, 34.7818, 2.0, 18),
    "Nueva York, US": (40.7128, -74.0060, -5.0, 18),
    "Miami, US": (25.7617, -80.1918, -5.0, 18),
    "Madrid, ES": (40.4168, -3.7038, 1.0, 18),
    "Ciudad de México, MX": (19.4326, -99.1332, -6.0, 18),
}

CITY_TIMEZONES: dict[str, str] = {
    "Buenos Aires, AR": "America/Argentina/Buenos_Aires",
    "Jerusalén, IL": "Asia/Jerusalem",
    "Tel Aviv, IL": "Asia/Jerusalem",
    "Nueva York, US": "America/New_York",
    "Miami, US": "America/New_York",
    "Madrid, ES": "Europe/Madrid",
    "Ciudad de México, MX": "America/Mexico_City",
}


def resolve_tz_hours(city_name: str, gdate: date, fallback_tz: float) -> float:
    """Devuelve el desplazamiento UTC real (con DST verano/invierno) para la ciudad y fecha."""
    tz_id = CITY_TIMEZONES.get(city_name)
    if tz_id and ZoneInfo is not None:
        try:
            dt = datetime(gdate.year, gdate.month, gdate.day, 12, 0, tzinfo=ZoneInfo(tz_id))
            off = dt.utcoffset()
            if off is not None:
                return off.total_seconds() / 3600.0
        except (ZoneInfoNotFoundError, OSError, ValueError):
            pass
    return fallback_tz


@dataclass(frozen=True)
class HebrewDate:
    year: int
    month: int  # 1=Nisan..6=Elul, 7=Tishrei..12=Adar/Adar I, 13=Adar II
    day: int

    def month_name_es(self) -> str:
        if self.month == 12 and is_hebrew_leap_year(self.year):
            return "Adar I"
        return MONTH_NAMES_ES[self.month]

    def month_name_he(self) -> str:
        if self.month == 12 and is_hebrew_leap_year(self.year):
            return "אדר א׳"
        return MONTH_NAMES_HE[self.month]

    def format_es(self) -> str:
        return f"{self.day} de {self.month_name_es()} de {self.year}"

    def format_he(self) -> str:
        return f"{to_hebrew_numeral(self.day)} {self.month_name_he()} {to_hebrew_numeral(self.year)}"


def to_hebrew_numeral(num: int) -> str:
    """Convierte un número entero (ej. día o año hebreo) a letras hebreas (gematria)."""
    if num <= 0:
        return str(num)
    n = num % 1000
    if n == 0:
        n = 1000
    parts: list[str] = []
    hundreds = [(400, "ת"), (300, "ש"), (200, "ר"), (100, "ק")]
    tens = [(90, "צ"), (80, "פ"), (70, "ע"), (60, "ס"), (50, "נ"), (40, "מ"), (30, "ל"), (20, "כ"), (10, "י")]
    ones = [(9, "ט"), (8, "ח"), (7, "ז"), (6, "ו"), (5, "ה"), (4, "ד"), (3, "ג"), (2, "ב"), (1, "א")]
    for val, ch in hundreds:
        while n >= val:
            parts.append(ch)
            n -= val
    if n == 15:
        parts.extend(["ט", "ו"])
    elif n == 16:
        parts.extend(["ט", "ז"])
    else:
        for val, ch in tens:
            if n >= val:
                parts.append(ch)
                n -= val
        for val, ch in ones:
            if n >= val:
                parts.append(ch)
                n -= val
    s = "".join(parts)
    if len(s) == 1:
        return s + "׳"
    return s[:-1] + "״" + s[-1]


def is_hebrew_leap_year(year: int) -> bool:
    return ((7 * year + 1) % 19) < 7


def _hebrew_calendar_elapsed_days(year: int) -> int:
    months_elapsed = (235 * year - 234) // 19
    parts = 12084 + 13753 * months_elapsed
    day = months_elapsed * 29 + parts // 25920
    if (3 * (day + 1)) % 7 < 3:
        day += 1
    return day


def _hebrew_new_year_delay(year: int) -> int:
    ny0 = _hebrew_calendar_elapsed_days(year)
    ny1 = _hebrew_calendar_elapsed_days(year + 1)
    ny_prev = _hebrew_calendar_elapsed_days(year - 1)
    if ny1 - ny0 == 356:
        return 2
    if ny0 - ny_prev == 382:
        return 1
    return 0


def hebrew_new_year_rd(year: int) -> int:
    return HEBREW_EPOCH + _hebrew_calendar_elapsed_days(year) + _hebrew_new_year_delay(year)


def hebrew_year_days(year: int) -> int:
    return hebrew_new_year_rd(year + 1) - hebrew_new_year_rd(year)


def is_long_cheshvan(year: int) -> bool:
    return hebrew_year_days(year) % 10 == 5


def is_short_kislev(year: int) -> bool:
    return hebrew_year_days(year) % 10 == 3


def hebrew_month_days(year: int, month: int) -> int:
    if month in (2, 4, 6, 10, 13):
        return 29
    if month == 12 and not is_hebrew_leap_year(year):
        return 29
    if month == 8 and not is_long_cheshvan(year):
        return 29
    if month == 9 and is_short_kislev(year):
        return 29
    return 30


def hebrew_to_rd(hdate: HebrewDate) -> int:
    rd = hebrew_new_year_rd(hdate.year) + hdate.day - 1
    if hdate.month < 7:
        for m in range(7, 13 if not is_hebrew_leap_year(hdate.year) else 14):
            rd += hebrew_month_days(hdate.year, m)
        for m in range(1, hdate.month):
            rd += hebrew_month_days(hdate.year, m)
    else:
        for m in range(7, hdate.month):
            rd += hebrew_month_days(hdate.year, m)
    return rd


def hebrew_to_gregorian(hdate: HebrewDate) -> date:
    return date.fromordinal(hebrew_to_rd(hdate))


def gregorian_to_hebrew(gdate: date) -> HebrewDate:
    rd = gdate.toordinal()
    approx = (rd - HEBREW_EPOCH) * 98496 // 35975351 + 1
    year = approx - 1
    while hebrew_new_year_rd(year + 1) <= rd:
        year += 1
    start_month = 1 if rd < hebrew_to_rd(HebrewDate(year, 1, 1)) else 7
    # Buscar desde Tishrei si es >= 1 Tishrei
    month = 7
    order = CIVIL_MONTH_ORDER_LEAP if is_hebrew_leap_year(year) else CIVIL_MONTH_ORDER_COMMON
    for m in order:
        if rd <= hebrew_to_rd(HebrewDate(year, m, hebrew_month_days(year, m))):
            month = m
            break
    day = rd - hebrew_to_rd(HebrewDate(year, month, 1)) + 1
    return HebrewDate(year, month, day)


def get_jewish_holidays(gdate: date, israel: bool = False) -> list[str]:
    hd = gregorian_to_hebrew(gdate)
    m, d, y = hd.month, hd.day, hd.year
    wd = gdate.weekday()  # Mon=0 .. Sat=5, Sun=6
    tags: list[str] = []

    if d == 1 and m != 7:
        tags.append(f"Rosh Jodesh {hd.month_name_es()}")
    elif d == 30:
        next_hd = gregorian_to_hebrew(gdate + timedelta(days=1))
        tags.append(f"Rosh Jodesh {next_hd.month_name_es()}")

    if m == 7:
        if d in (1, 2):
            tags.append(f"Rosh Hashaná (Día {d})")
        elif (d == 3 and wd != 5) or (d == 4 and wd == 6):
            tags.append("Tzom Guedaliá")
        elif d == 9:
            tags.append("Erev Yom Kipur")
        elif d == 10:
            tags.append("Yom Kipur")
        elif d == 14:
            tags.append("Erev Sucot")
        elif d == 15:
            tags.append("Sucot (Día 1)")
        elif d == 16:
            tags.append("Sucot (Día 2)" if not israel else "Jol HaMoed Sucot")
        elif 17 <= d <= 20:
            tags.append("Jol HaMoed Sucot")
        elif d == 21:
            tags.append("Hoshaná Rabá")
        elif d == 22:
            tags.append("Sheminí Atzeret / Simjat Torá" if israel else "Sheminí Atzeret")
        elif d == 23 and not israel:
            tags.append("Simjat Torá")

    # Jánuca (8 días desde 25 Kislev)
    chanukah_start = hebrew_to_rd(HebrewDate(y, 9, 25))
    diff_ch = gdate.toordinal() - chanukah_start
    if 0 <= diff_ch <= 7:
        tags.append(f"Jánuca (Día {diff_ch + 1})")

    if m == 10 and d == 10:
        tags.append("Ayuno 10 de Tevet")
    if m == 11 and d == 15:
        tags.append("Tu BiShvat")

    adar_m = 13 if is_hebrew_leap_year(y) else 12
    if m == adar_m:
        if (d == 13 and wd != 5) or (d == 11 and wd == 3):
            tags.append("Taanit Ester")
        elif d == 14:
            tags.append("Purim")
        elif d == 15:
            tags.append("Shushán Purim")

    if m == 1:
        if d == 14:
            tags.append("Erev Pésaj")
        elif d == 15:
            tags.append("Pésaj (Día 1)")
        elif d == 16:
            tags.append("Pésaj (Día 2)" if not israel else "Jol HaMoed Pésaj")
        elif 17 <= d <= 20:
            tags.append("Jol HaMoed Pésaj")
        elif d == 21:
            tags.append("Séptimo día de Pésaj")
        elif d == 22 and not israel:
            tags.append("Octavo día de Pésaj")

    if m == 2 and d == 18:
        tags.append("Lag BaOmer")
    if m == 3:
        if d == 5:
            tags.append("Erev Shavuot")
        elif d == 6:
            tags.append("Shavuot" if israel else "Shavuot (Día 1)")
        elif d == 7 and not israel:
            tags.append("Shavuot (Día 2)")
    if m == 4 and ((d == 17 and wd != 5) or (d == 18 and wd == 6)):
        tags.append("Ayuno 17 de Tamuz")
    if m == 5:
        if (d == 9 and wd != 5) or (d == 10 and wd == 6):
            tags.append("Tishá BeAv")
        elif d == 15:
            tags.append("Tu BeAv")

    return tags


def is_yom_tov(gdate: date, israel: bool = False) -> bool:
    hd = gregorian_to_hebrew(gdate)
    m, d = hd.month, hd.day
    if m == 7 and d in (1, 2, 10, 15, 22):
        return True
    if not israel and m == 7 and d in (16, 23):
        return True
    if m == 1 and d in (15, 21):
        return True
    if not israel and m == 1 and d in (16, 22):
        return True
    if m == 3 and (d == 6 or (not israel and d == 7)):
        return True
    return False


def get_parasha_for_shabbat(shabbat_date: date, israel: bool = False) -> str:
    """Calcula la Parashá de la semana para una fecha de Shabat (sábado)."""
    if shabbat_date.weekday() != 5:
        days_to_sat = (5 - shabbat_date.weekday()) % 7
        shabbat_date = shabbat_date + timedelta(days=days_to_sat)

    if is_yom_tov(shabbat_date, israel):
        return "Festividad (Yom Tov)"
    hd = gregorian_to_hebrew(shabbat_date)
    if (hd.month == 7 and 15 <= hd.day <= 21) or (hd.month == 1 and 15 <= hd.day <= 22):
        return "Shabat Jol HaMoed"

    # Construir lista exacta de shabatot regulares del ciclo Torá (desde Shabat Bereshit hasta Shabat antes de Simjat Torá)
    y = hd.year
    simchat_torah = hebrew_to_gregorian(HebrewDate(y, 7, 22 if israel else 23))
    if shabbat_date <= simchat_torah:
        cycle_year = y - 1
    else:
        cycle_year = y

    st_prev = hebrew_to_gregorian(HebrewDate(cycle_year, 7, 22 if israel else 23))
    days_after_st = (5 - st_prev.weekday()) % 7
    if days_after_st == 0:
        days_after_st = 7
    shabbat_bereshit = st_prev + timedelta(days=days_after_st)

    st_next = hebrew_to_gregorian(HebrewDate(cycle_year + 1, 7, 22 if israel else 23))
    shabbat_before_next_st = st_next - timedelta(days=((st_next.weekday() - 5) % 7 or 7))

    # Enumerar todos los Shabatot con lectura semanal entre Bereshit y Simjat Torá siguiente
    regular_saturdays: list[date] = []
    cur = shabbat_bereshit
    while cur <= shabbat_before_next_st:
        chd = gregorian_to_hebrew(cur)
        is_pesach_shabbat = chd.month == 1 and (15 <= chd.day <= (21 if israel else 22))
        is_sukkot_shabbat = chd.month == 7 and (15 <= chd.day <= (22 if israel else 23))
        is_rh_yk = chd.month == 7 and chd.day in (1, 2, 10)
        is_shavuot = chd.month == 3 and (chd.day == 6 or (not israel and chd.day == 7))
        if not (is_pesach_shabbat or is_sukkot_shabbat or is_rh_yk or is_shavuot):
            regular_saturdays.append(cur)
        cur += timedelta(days=7)

    # Índice objetivo
    if shabbat_date not in regular_saturdays:
        return "Lectura festiva"
    target_idx = regular_saturdays.index(shabbat_date)

    # Determinar el año calendario civil correspondiente a este ciclo (donde están Pesaj/Shavuot/Elul)
    reading_year = cycle_year + 1
    leap = is_hebrew_leap_year(reading_year)

    # Reglas exactas de fusión (hebcal / Tikkun) para los pares clásicos:
    # Pares posibles: (21,22) Vayakhel-Pekudei, (26,27) Tazria-Metzora, (28,29) Ajarei-Kedoshim,
    # (31,32) Behar-Bejukotai, (38,39) Jukat-Balak, (41,42) Matot-Masei, (50,51) Nitzavim-Vayelej.
    # Construimos la secuencia de 53 lecturas (Bereshit..Haazinu = índices 0..52) con las uniones exactas:
    rh_next = hebrew_to_gregorian(HebrewDate(reading_year + 1, 7, 1))
    # Contar cuántos Shabatot hay entre Rosh Hashaná (reading_year+1) y Simjat Torá:
    # Si 1 Tishrei es Jueves (3) o Sábado (5) -> Vayelej se lee entre RH y YK o YK y Sukkot, así que Nitzavim y Vayelej van SEPARADAS.
    # Si 1 Tishrei es Lunes (0) o Martes (1) -> Nitzavim y Vayelej van UNIDAS antes de RH.
    combine_nv = rh_next.weekday() in (0, 1)

    # Cantidad total de shabatot disponibles antes de RH next vs hasta Simjat Torá:
    total_slots = len(regular_saturdays)
    # Necesitamos acomodar exactamente 53 porciones (0..52) en `total_slots` semanas.
    # Las uniones fijas según calendario:
    # Empezamos con las 53 porciones individuales y fusionamos de acuerdo al excedente (53 - total_slots):
    merges: set[int] = set()
    if combine_nv:
        merges.add(50)  # Nitzavim-Vayelej

    # En año bisiesto hay suficientes semanas para no fusionar Vayakhel-Pekudei, Tazria-Metzora, Ajarei-Kedoshim, Behar-Bejukotai
    # Matot-Masei se une casi siempre salvo cuando hace falta estirar; Jukat-Balak en Diáspora si 6 Sivan es Viernes (o 21 Nisan / 16 Sivan).
    if not israel:
        shavuot1 = hebrew_to_gregorian(HebrewDate(reading_year, 3, 6))
        if shavuot1.weekday() == 4:  # Shavuot empieza viernes -> Shabat es 2° día en Diáspora
            merges.add(38)  # Jukat-Balak

    # Ajustar exactamente para que len(schedule) == total_slots
    candidate_order = [41, 21, 26, 28, 31] if not leap else [41, 31, 21, 26, 28]
    for m_idx in candidate_order:
        if 53 - len(merges) <= total_slots:
            break
        merges.add(m_idx)

    # Construir lista final de nombres
    schedule: list[str] = []
    i = 0
    while i < 53:
        if i in merges and i + 1 < 53:
            schedule.append(f"{PARASHIOT[i]} - {PARASHIOT[i + 1]}")
            i += 2
        else:
            schedule.append(PARASHIOT[i])
            i += 1

    # Ajuste fino si sobra 1 semana (desarmar Matot-Masei si fue agregado)
    if len(schedule) < total_slots and 41 in merges:
        merges.remove(41)
        schedule = []
        i = 0
        while i < 53:
            if i in merges and i + 1 < 53:
                schedule.append(f"{PARASHIOT[i]} - {PARASHIOT[i + 1]}")
                i += 2
            else:
                schedule.append(PARASHIOT[i])
                i += 1

    if 0 <= target_idx < len(schedule):
        return schedule[target_idx]
    return "Vezot Haberajá"


# ---------------------------------------------------------------------------
# Zmanim solares NOAA 100% offline
# ---------------------------------------------------------------------------

def _fmt_minutes(minutes: float | None) -> str:
    if minutes is None:
        return "--:--"
    total = int(round(minutes)) % 1440
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


def _julian_day(gdate: date) -> float:
    y, m, d = gdate.year, gdate.month, gdate.day
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5


def compute_solar_events(gdate: date, lat: float, lon: float, tz_hours: float) -> dict[str, float | None]:
    jd = _julian_day(gdate) + 0.5
    t = (jd - 2451545.0) / 36525.0

    l0 = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)

    m_rad = math.radians(m)
    c = (
        math.sin(m_rad) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2 * m_rad) * (0.019993 - 0.000101 * t)
        + math.sin(3 * m_rad) * 0.000289
    )
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))

    eps0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))

    decl_rad = math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_long)))
    var_y = math.tan(math.radians(eps) / 2.0) ** 2
    l0_rad = math.radians(l0)
    eq_time = 4.0 * math.degrees(
        var_y * math.sin(2 * l0_rad)
        - 2.0 * e * math.sin(m_rad)
        + 4.0 * e * var_y * math.sin(m_rad) * math.cos(2 * l0_rad)
        - 0.5 * (var_y ** 2) * math.sin(4 * l0_rad)
        - 1.25 * (e ** 2) * math.sin(2 * m_rad)
    )
    solar_noon = 720.0 - 4.0 * lon - eq_time + tz_hours * 60.0

    lat_rad = math.radians(lat)

    def _event_for_zenith(zenith_deg: float, morning: bool) -> float | None:
        cos_ha = (math.cos(math.radians(zenith_deg)) / (math.cos(lat_rad) * math.cos(decl_rad))) - math.tan(lat_rad) * math.tan(decl_rad)
        if cos_ha < -1.0 or cos_ha > 1.0:
            return None
        ha_deg = math.degrees(math.acos(cos_ha))
        return solar_noon - 4.0 * ha_deg if morning else solar_noon + 4.0 * ha_deg

    sunrise = _event_for_zenith(90.833, True)
    sunset = _event_for_zenith(90.833, False)
    alot_16 = _event_for_zenith(106.1, True)
    misheyakir = _event_for_zenith(101.5, True)
    tzeit_85 = _event_for_zenith(98.5, False)

    out: dict[str, float | None] = {
        "alot_16": alot_16,
        "alot_72": (sunrise - 72.0) if sunrise is not None else None,
        "misheyakir": misheyakir,
        "sunrise": sunrise,
        "chatzot": solar_noon,
        "sunset": sunset,
        "tzeit_85": tzeit_85,
        "tzeit_72": (sunset + 72.0) if sunset is not None else None,
    }
    if sunrise is not None and sunset is not None:
        shaah_gra = (sunset - sunrise) / 12.0
        out["shema_gra"] = sunrise + 3.0 * shaah_gra
        out["tefila_gra"] = sunrise + 4.0 * shaah_gra
        out["mincha_gedola"] = solar_noon + max(30.0, 0.5 * shaah_gra)
        out["mincha_ketana"] = sunrise + 9.5 * shaah_gra
        out["plag"] = sunrise + 10.75 * shaah_gra
    if out["alot_72"] is not None and out["tzeit_72"] is not None:
        shaah_mga = (out["tzeit_72"] - out["alot_72"]) / 12.0
        out["shema_mga"] = out["alot_72"] + 3.0 * shaah_mga
        out["tefila_mga"] = out["alot_72"] + 4.0 * shaah_mga
    return out


def compute_zmanim_list(
    gdate: date,
    lat: float = -34.6037,
    lon: float = -58.3816,
    tz_hours: float = -3.0,
    candle_mins: int = 18,
    israel: bool = False,
) -> list[tuple[str, str]]:
    ev = compute_solar_events(gdate, lat, lon, tz_hours)
    rows = [
        ("Alot HaShachar (72 min)", _fmt_minutes(ev.get("alot_72"))),
        ("Misheyakir (Talit / Tefilín)", _fmt_minutes(ev.get("misheyakir"))),
        ("Netz HaJamá (Salida del sol)", _fmt_minutes(ev.get("sunrise"))),
        ("Sof Zman Shemá (MGA)", _fmt_minutes(ev.get("shema_mga"))),
        ("Sof Zman Shemá (GRA)", _fmt_minutes(ev.get("shema_gra"))),
        ("Sof Zman Tefilá (GRA)", _fmt_minutes(ev.get("tefila_gra"))),
        ("Jatzot HaYom (Mediodía solar)", _fmt_minutes(ev.get("chatzot"))),
        ("Minjá Guedolá", _fmt_minutes(ev.get("mincha_gedola"))),
        ("Minjá Ketaná", _fmt_minutes(ev.get("mincha_ketana"))),
        ("Plag HaMinjá", _fmt_minutes(ev.get("plag"))),
        ("Shkiá (Puesta del sol)", _fmt_minutes(ev.get("sunset"))),
        ("Tzeit HaKojavim (Salida estrellas)", _fmt_minutes(ev.get("tzeit_85"))),
        ("Tzeit Rabenu Tam (72 min)", _fmt_minutes(ev.get("tzeit_72"))),
    ]
    wd = gdate.weekday()
    tomorrow = gdate + timedelta(days=1)
    if wd == 4 or (is_yom_tov(tomorrow, israel) and wd != 5):
        sunset = ev.get("sunset")
        candles = (sunset - candle_mins) if sunset is not None else None
        rows.insert(10, (f"🕯️ Encendido de velas (-{candle_mins}m)", _fmt_minutes(candles)))
    if wd == 5 or is_yom_tov(gdate, israel):
        rows.append(("✨ Fin de Shabat / Yom Tov (Havdalá)", _fmt_minutes(ev.get("tzeit_85"))))
    return rows


def detect_default_coords() -> tuple[str, float, float, float, int]:
    conf = Path.home() / ".config" / "redshift.conf"
    if conf.is_file():
        txt = conf.read_text(encoding="utf-8", errors="replace")
        m_lat = re.search(r"^\s*lat\s*=\s*(-?\d+(?:\.\d+)?)", txt, re.M)
        m_lon = re.search(r"^\s*lon\s*=\s*(-?\d+(?:\.\d+)?)", txt, re.M)
        if m_lat and m_lon:
            lat = float(m_lat.group(1))
            lon = float(m_lon.group(1))
            local_off = datetime.now().astimezone().utcoffset()
            tz = local_off.total_seconds() / 3600.0 if local_off else round(lon / 15.0)
            return "Ubicación de Redshift (Personal)", lat, lon, tz, 18
    return "Buenos Aires, AR", -34.6037, -58.3816, -3.0, 18


def launch_gui() -> int:
    root = tk.Tk()
    root.title("Calendario Hebreo y Zmanim Offline — Linux Liviano")
    ui_theme.fit_window(root, 900, 550, min_w=720, min_h=470)
    root.configure(bg=ui_theme.BG_APP)
    ui_theme.apply_base_style(root)

    ui_theme.make_header(
        root,
        "Calendario Hebreo y Zmanim",
        "Fechas, Parashá semanal, festividades y horarios solares 100% offline",
        icon="✡️",
    )

    today = date.today()
    selected_date = [today]
    view_ym = [today.year, today.month]
    israel_var = tk.BooleanVar(value=False)

    city_name, def_lat, def_lon, def_tz, def_c = detect_default_coords()
    city_options = list(CITY_PRESETS.keys())
    if city_name not in CITY_PRESETS:
        CITY_PRESETS[city_name] = (def_lat, def_lon, def_tz, def_c)
        city_options.insert(0, city_name)

    city_var = tk.StringVar(value=city_name)

    main = tk.Frame(root, bg=ui_theme.BG_APP, padx=10, pady=8)
    main.pack(fill=tk.BOTH, expand=True)

    # Columna izquierda: Calendario mensual
    left = tk.Frame(main, bg=ui_theme.BG_APP)
    left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

    nav_card, nav_in = ui_theme.make_card(left, padx=8, pady=7)
    nav_card.pack(fill=tk.X, pady=(0, 6))

    month_title_var = tk.StringVar()
    he_month_sub_var = tk.StringVar()

    def shift_month(delta: int) -> None:
        y, m = view_ym
        m += delta
        if m > 12:
            y += 1
            m = 1
        elif m < 1:
            y -= 1
            m = 12
        view_ym[0], view_ym[1] = y, m
        render_calendar()

    def go_today() -> None:
        t = date.today()
        selected_date[0] = t
        view_ym[0], view_ym[1] = t.year, t.month
        render_calendar()
        render_day_details()

    ui_theme.make_button(nav_in, "◀ Ant.", lambda: shift_month(-1), variant="secondary", padx=7, pady=4, font_size=8).pack(side=tk.LEFT)
    title_center = tk.Frame(nav_in, bg=ui_theme.BG_CARD)
    title_center.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
    tk.Label(title_center, textvariable=month_title_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 10, "bold")).pack()
    tk.Label(title_center, textvariable=he_month_sub_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 7)).pack()
    ui_theme.make_button(nav_in, "Hoy", go_today, variant="primary", padx=7, pady=4, font_size=8).pack(side=tk.RIGHT, padx=(4, 0))
    ui_theme.make_button(nav_in, "Sig. ▶", lambda: shift_month(1), variant="secondary", padx=7, pady=4, font_size=8).pack(side=tk.RIGHT)

    cal_card, cal_in = ui_theme.make_card(left, padx=5, pady=5)
    cal_card.pack(fill=tk.BOTH, expand=True)

    # Columna derecha: Detalles del día + Zmanim + Conversor
    right = tk.Frame(main, bg=ui_theme.BG_APP, width=305)
    right.pack(side=tk.RIGHT, fill=tk.BOTH)
    right.pack_propagate(False)

    day_card, day_in = ui_theme.make_card(right, padx=10, pady=8)
    day_card.pack(fill=tk.X, pady=(0, 6))

    sel_greg_var = tk.StringVar()
    sel_heb_var = tk.StringVar()
    sel_parasha_var = tk.StringVar()
    sel_hol_var = tk.StringVar()

    tk.Label(day_in, textvariable=sel_greg_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 8)).pack(anchor="w")
    tk.Label(day_in, textvariable=sel_heb_var, bg=ui_theme.BG_CARD, fg=ui_theme.BG_PRIMARY, font=(ui_theme.FONT_UI, 10, "bold"), wraplength=280, justify=tk.LEFT).pack(anchor="w", pady=(2, 3))
    tk.Label(day_in, textvariable=sel_parasha_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 8, "bold"), wraplength=280, justify=tk.LEFT).pack(anchor="w")
    tk.Label(day_in, textvariable=sel_hol_var, bg=ui_theme.BG_CARD, fg=ui_theme.FG_WARN, font=(ui_theme.FONT_UI, 8, "bold"), wraplength=280, justify=tk.LEFT).pack(anchor="w", pady=(2, 0))

    zman_card, zman_in = ui_theme.make_card(right, padx=8, pady=7)
    zman_card.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

    z_top = tk.Frame(zman_in, bg=ui_theme.BG_CARD)
    z_top.pack(fill=tk.X, pady=(0, 5))
    ttk.Combobox(z_top, textvariable=city_var, values=city_options, state="readonly", width=18).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    ttk.Checkbutton(z_top, text="Israel", variable=israel_var, command=lambda: (render_calendar(), render_day_details())).pack(side=tk.RIGHT)

    tree_z = ttk.Treeview(zman_in, columns=("name", "time"), show="headings", height=5)
    tree_z.heading("name", text="Zman / Horario")
    tree_z.heading("time", text="Hora")
    tree_z.column("name", width=185)
    tree_z.column("time", width=60, anchor=tk.E)
    ui_theme.attach_scrollbars(zman_in, tree_z).pack(fill=tk.BOTH, expand=True)

    # Conversor rápido abajo
    conv_card, conv_in = ui_theme.make_card(right, padx=8, pady=6)
    conv_card.pack(fill=tk.X, side=tk.BOTTOM, before=zman_card)
    tk.Label(conv_in, text="Ir a fecha (AAAA-MM-DD):", bg=ui_theme.BG_CARD, fg=ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 8, "bold")).pack(anchor="w", pady=(0, 3))
    conv_row = tk.Frame(conv_in, bg=ui_theme.BG_CARD)
    conv_row.pack(fill=tk.X)
    jump_var = tk.StringVar(value=today.isoformat())
    jump_entry = ttk.Entry(conv_row, textvariable=jump_var)
    jump_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    def jump_to_date() -> None:
        try:
            d = date.fromisoformat(jump_var.get().strip())
        except ValueError:
            return
        selected_date[0] = d
        view_ym[0], view_ym[1] = d.year, d.month
        render_calendar()
        render_day_details()

    ui_theme.make_button(conv_row, "Ir", jump_to_date, variant="primary", padx=10, pady=3, font_size=8).pack(side=tk.RIGHT)
    jump_entry.bind("<Return>", lambda _e: jump_to_date())

    SPANISH_MONTHS = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    SPANISH_DAYS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]

    def render_calendar() -> None:
        for w in cal_in.winfo_children():
            w.destroy()
        y, m = view_ym
        month_title_var.set(f"{SPANISH_MONTHS[m]} {y}")
        first = date(y, m, 1)
        last_day = 28
        for cand in (31, 30, 29, 28):
            try:
                date(y, m, cand)
                last_day = cand
                break
            except ValueError:
                continue
        last = date(y, m, last_day)
        h1, h2 = gregorian_to_hebrew(first), gregorian_to_hebrew(last)
        he_month_sub_var.set(f"{h1.month_name_es()} – {h2.month_name_es()} {h2.year}")

        for c_idx in range(7):
            cal_in.columnconfigure(c_idx, weight=1, uniform="cal")
            hdr_fg = ui_theme.BG_PRIMARY if c_idx == 5 else ui_theme.FG_MUTED
            tk.Label(cal_in, text=SPANISH_DAYS[c_idx], bg=ui_theme.BG_CARD, fg=hdr_fg, font=(ui_theme.FONT_UI, 8, "bold"), pady=3).grid(row=0, column=c_idx, sticky="ew")

        row_i = 1
        col_i = first.weekday()
        for day_num in range(1, last_day + 1):
            cur_d = date(y, m, day_num)
            hd = gregorian_to_hebrew(cur_d)
            hols = get_jewish_holidays(cur_d, israel_var.get())
            is_sel = cur_d == selected_date[0]
            is_today = cur_d == today
            is_sat = cur_d.weekday() == 5

            bg = ui_theme.BG_INFO_SOFT if is_sel else (ui_theme.BG_WARN_SOFT if hols else (ui_theme.BG_PAGE if is_sat else ui_theme.BG_CARD))
            border = ui_theme.BG_PRIMARY if (is_sel or is_today) else ui_theme.BORDER_CARD
            cell = tk.Frame(cal_in, bg=bg, highlightbackground=border, highlightthickness=2 if is_sel else 1, cursor="hand2")
            cell.grid(row=row_i, column=col_i, sticky="nsew", padx=1, pady=1)
            cal_in.rowconfigure(row_i, weight=1)

            top_txt = f"{day_num}" + ("•" if is_today else "")
            lbl1 = tk.Label(cell, text=top_txt, bg=bg, fg=ui_theme.BG_PRIMARY if is_today else ui_theme.FG_TITLE, font=(ui_theme.FONT_UI, 9, "bold"), anchor="w", padx=2)
            lbl1.pack(fill=tk.X)
            lbl2 = tk.Label(cell, text=f"{hd.day} {hd.month_name_es()[:3]}", bg=bg, fg=ui_theme.FG_MUTED, font=(ui_theme.FONT_UI, 7), anchor="w", padx=2)
            lbl2.pack(fill=tk.X)
            if hols:
                lbl3 = tk.Label(cell, text=hols[0][:8], bg=bg, fg=ui_theme.FG_WARN, font=(ui_theme.FONT_UI, 6, "bold"), anchor="w", padx=2)
                lbl3.pack(fill=tk.X)
                lbl3.bind("<Button-1>", lambda _e, d=cur_d: _pick(d))
            for w_click in (cell, lbl1, lbl2):
                w_click.bind("<Button-1>", lambda _e, d=cur_d: _pick(d))

            col_i += 1
            if col_i > 6:
                col_i = 0
                row_i += 1

    def _pick(d: date) -> None:
        selected_date[0] = d
        jump_var.set(d.isoformat())
        render_calendar()
        render_day_details()

    def render_day_details() -> None:
        d = selected_date[0]
        hd = gregorian_to_hebrew(d)
        days_full = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Shabat (Sábado)", "Domingo"]
        sel_greg_var.set(f"{days_full[d.weekday()]}, {d.strftime('%d/%m/%Y')}")
        sel_heb_var.set(f"{hd.format_es()}  ·  {hd.format_he()}")
        parasha = get_parasha_for_shabbat(d, israel_var.get())
        sel_parasha_var.set(f"📖 Parashá de la semana: {parasha}")
        hols = get_jewish_holidays(d, israel_var.get())
        sel_hol_var.set("🎉 " + " · ".join(hols) if hols else "")

        city_sel = city_var.get()
        lat, lon, tz_std, c_mins = CITY_PRESETS.get(city_sel, (-34.6037, -58.3816, -3.0, 18))
        tz = resolve_tz_hours(city_sel, d, tz_std)
        zmanim = compute_zmanim_list(d, lat=lat, lon=lon, tz_hours=tz, candle_mins=c_mins, israel=israel_var.get())
        for item in tree_z.get_children():
            tree_z.delete(item)
        for name, t_str in zmanim:
            tree_z.insert("", tk.END, values=(name, t_str))

    city_var.trace_add("write", lambda *_a: render_day_details())
    root.bind("<Escape>", lambda _e: root.destroy())
    render_calendar()
    render_day_details()
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calendario Hebreo y Zmanim 100% offline.")
    parser.add_argument("--cli", action="store_true", help="Mostrar fecha hebrea y zmanim de hoy en terminal")
    parser.add_argument("--date", default="", help="Fecha gregoriana AAAA-MM-DD (solo --cli)")
    args = parser.parse_args(argv)

    if args.cli:
        d = date.fromisoformat(args.date) if args.date else date.today()
        hd = gregorian_to_hebrew(d)
        cname, lat, lon, tz_std, c_mins = detect_default_coords()
        tz = resolve_tz_hours(cname, d, tz_std)
        print(f"Fecha      : {d.isoformat()}")
        print(f"Hebreo     : {hd.format_es()} ({hd.format_he()})")
        print(f"Parashá    : {get_parasha_for_shabbat(d)}")
        hols = get_jewish_holidays(d)
        if hols:
            print(f"Festividad : {', '.join(hols)}")
        print(f"Zmanim ({cname}):")
        for n, t_str in compute_zmanim_list(d, lat, lon, tz, c_mins):
            print(f"  - {n:<34}: {t_str}")
        return 0

    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
