import re
from typing import Optional, Tuple


def parse_numeric(value_str: Optional[str]) -> Optional[float]:
    if value_str is None:
        return None
    cleaned = str(value_str).strip().replace(",", "")
    match = re.search(r"[-+]?\d*\.?\d+", cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def normalize_unit(value_str: Optional[str], unit_str: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    """
    Deterministic unit normalization to SI canonical units while preserving originals:
    - Pressure -> kPa (bar, barg, bara, MPa, psi, kPa)
    - Flow Rate -> L/s (m3/hr, m³/hr, gpm, L/min, L/s)
    - Temperature -> °C (°F, K, °C)
    - Power -> kW (hp, BHP, W, kW)
    - Head / Length -> m (ft, mm, cm, m)
    - Speed -> rpm
    """
    num = parse_numeric(value_str)
    if num is None:
        return None, unit_str

    if not unit_str or not str(unit_str).strip():
        return round(num, 4), None

    u = unit_str.strip().lower().replace(" ", "")

    if u in ("bar", "barg", "bara", "bar(g)", "bar(a)"):
        return round(num * 100.0, 4), "kPa"
    if u in ("mpa",):
        return round(num * 1000.0, 4), "kPa"
    if u in ("psi", "psig", "psia"):
        return round(num * 6.89476, 4), "kPa"
    if u in ("kpa", "kpag"):
        return round(num, 4), "kPa"

    if u in ("m3/hr", "m³/hr", "m3/h", "m³/h", "m^3/hr", "m^3/h"):
        return round(num / 3.6, 4), "L/s"
    if u in ("%", "percent"):
        return round(num, 4), "%"
    if u in ("gpm", "usgpm"):
        return round(num * 0.0630902, 4), "L/s"
    if u in ("l/min", "lpm"):
        return round(num / 60.0, 4), "L/s"
    if u in ("l/s", "lps"):
        return round(num, 4), "L/s"

    if u in ("°f", "f", "degf"):
        return round((num - 32.0) * 5.0 / 9.0, 4), "°C"
    if u in ("k", "kelvin"):
        return round(num - 273.15, 4), "°C"
    if u in ("°c", "c", "degc"):
        return round(num, 4), "°C"

    if u in ("hp", "bhp"):
        return round(num * 0.7457, 4), "kW"
    if u in ("w", "watt", "watts"):
        return round(num * 0.001, 4), "kW"
    if u in ("kw",):
        return round(num, 4), "kW"

    if u in ("ft", "feet"):
        return round(num * 0.3048, 4), "m"
    if u in ("mm",):
        return round(num * 0.001, 4), "m"
    if u in ("cm",):
        return round(num * 0.01, 4), "m"
    if u in ("m", "meter", "meters"):
        return round(num, 4), "m"

    if u in ("rpm",):
        return round(num, 4), "rpm"

    return round(num, 4), unit_str.strip()
