import re
from typing import Optional, Set, Tuple

PHYSICAL_MEASUREMENT_KEYS: Set[str] = {
    "flow_rate",
    "differential_head",
    "suction_pressure",
    "discharge_pressure",
    "operating_temperature",
    "specific_gravity",
    "minimum_efficiency",
    "npsh_available",
    "npsh_required",
    "driver_power",
    "pump_speed",
}

TEXT_ONLY_KEYS: Set[str] = {
    "project",
    "equipment_tag",
    "document_no",
    "revision",
    "service",
    "equipment_type",
    "quantity",
    "liquid",
    "process_fluid",
    "pump_arrangement",
    "driver",
    "power_supply",
    "casing_material",
    "impeller_material",
    "seal_arrangement",
    "vendor",
    "offer_reference",
    "design_reference",
}


def parse_numeric(value_str: Optional[str]) -> Optional[float]:
    """
    Strictly parse numeric strings only.
    Never extracts arbitrary numbers from identifiers like 'P-101A', 'ENGIAI-DEMO-001',
    'ASTM A216 WCB', 'SS316', or '1 operating + 1 standby'.
    """
    if value_str is None:
        return None
    cleaned = str(value_str).strip().replace(",", "")
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_unit(
    value_str: Optional[str],
    unit_str: Optional[str],
    parameter_key: Optional[str] = None,
) -> Tuple[Optional[float], Optional[str]]:
    """
    Parameter-aware deterministic SI unit normalization:
    - Categorical/identifier/material/quantity/electrical keys -> (None, None)
    - Flow Rate -> L/s (m3/h, m³/h, m³/hr, gpm, L/min, L/s)
    - Pressure -> kPa(g) for gauge, kPa(a) for absolute, kPa for unspecified
    - Temperature -> K (°C, °F, K)
    - Head / Length -> m (ft, mm, cm, m)
    - Power -> kW (hp, BHP, W, kW)
    - Specific Gravity -> dimensionless
    - Efficiency -> %
    - Speed -> rpm
    """
    if parameter_key:
        k = parameter_key.strip().lower()
        if k in TEXT_ONLY_KEYS:
            return None, None
        if k not in PHYSICAL_MEASUREMENT_KEYS and not unit_str:
            return None, None

    num = parse_numeric(value_str)
    if num is None:
        return None, None

    if parameter_key == "specific_gravity" and not unit_str:
        return round(num, 4), "dimensionless"

    if not unit_str or not str(unit_str).strip():
        return round(num, 4), None

    u = unit_str.strip().lower().replace(" ", "")

    # Pressure (preserve gauge vs absolute designation)
    if u in ("bar(g)", "barg"):
        return round(num * 100.0, 4), "kPa(g)"
    if u in ("bar(a)", "bara"):
        return round(num * 100.0, 4), "kPa(a)"
    if u in ("bar",):
        return round(num * 100.0, 4), "kPa"
    if u in ("mpa",):
        return round(num * 1000.0, 4), "kPa"
    if u in ("psig",):
        return round(num * 6.89476, 4), "kPa(g)"
    if u in ("psia",):
        return round(num * 6.89476, 4), "kPa(a)"
    if u in ("psi",):
        return round(num * 6.89476, 4), "kPa"
    if u in ("kpag", "kpa(g)"):
        return round(num, 4), "kPa(g)"
    if u in ("kpaa", "kpa(a)"):
        return round(num, 4), "kPa(a)"
    if u in ("kpa",):
        return round(num, 4), "kPa"

    # Flow Rate -> L/s
    if u in ("m3/hr", "m³/hr", "m3/h", "m³/h", "m^3/hr", "m^3/h"):
        return round(num / 3.6, 4), "L/s"
    if u in ("gpm", "usgpm"):
        return round(num * 0.0630902, 4), "L/s"
    if u in ("l/min", "lpm"):
        return round(num / 60.0, 4), "L/s"
    if u in ("l/s", "lps"):
        return round(num, 4), "L/s"

    # Temperature -> K (SI thermodynamic temperature)
    if u in ("°c", "c", "degc"):
        return round(num + 273.15, 4), "K"
    if u in ("°f", "f", "degf"):
        return round((num - 32.0) * 5.0 / 9.0 + 273.15, 4), "K"
    if u in ("k", "kelvin"):
        return round(num, 4), "K"

    # Power -> kW
    if u in ("hp", "bhp"):
        return round(num * 0.7457, 4), "kW"
    if u in ("w", "watt", "watts"):
        return round(num * 0.001, 4), "kW"
    if u in ("kw",):
        return round(num, 4), "kW"

    # Head / Length -> m
    if u in ("ft", "feet"):
        return round(num * 0.3048, 4), "m"
    if u in ("mm",):
        return round(num * 0.001, 4), "m"
    if u in ("cm",):
        return round(num * 0.01, 4), "m"
    if u in ("m", "meter", "meters"):
        return round(num, 4), "m"

    # Efficiency -> %
    if u in ("%", "percent"):
        return round(num, 4), "%"

    # Speed -> rpm
    if u in ("rpm",):
        return round(num, 4), "rpm"

    return round(num, 4), unit_str.strip()
