# EngiAI 3.0 — Engineering Logic & Normalization Audit

**Scope:** `app/services/units.py`, `app/services/extraction.py`, `app/services/validation.py`, `app/api/v1/engineering.py`

## 1. Unit Normalization (`app/services/units.py`)
- **Parameter-Aware Typing:**
  - `PHYSICAL_MEASUREMENT_KEYS` (11 keys): `flow_rate`, `differential_head`, `suction_pressure`, `discharge_pressure`, `operating_temperature`, `specific_gravity`, `minimum_efficiency`, `npsh_available`, `npsh_required`, `driver_power`, `pump_speed`.
  - `TEXT_ONLY_KEYS` (18 keys): `project`, `equipment_tag`, `document_no`, `revision`, `service`, `equipment_type`, `quantity`, `liquid`, `process_fluid`, `pump_arrangement`, `driver`, `power_supply`, `casing_material`, `impeller_material`, `seal_arrangement`, `vendor`, `offer_reference`, `design_reference`.
- **`parse_numeric()` (`units.py:40-54`):** Uses strict `re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned)` so identifiers (`P-101A`, `ENGIAI-DEMO-001`), material grades (`ASTM A216 WCB`, `SS316`), and descriptive quantities (`1 operating + 1 standby`) return `None` instead of arbitrary numbers.
- **Gauge vs Absolute Pressure:** Preserves `kPa(g)` vs `kPa(a)` vs `kPa` (`units.py:94-99`). Verified by `test_unit_conversions` and `test_pressure_basis_not_silently_mixed`.

## 2. Deterministic Validation (`app/services/validation.py`)
- Filters out `"Vendor Technical Offer"` documents (`validation.py:34-42`) so vendor bids do not trigger false cross-document conflicts against PDS/Spec documents.
- Checks 5 `DEFAULT_REQUIRED_KEYS` (`flow_rate`, `differential_head`, `discharge_pressure`, `operating_temperature`, `casing_material`), cross-document conflicts, and `EngineeringRule` ranges.

## 3. MDS Generation (`app/api/v1/engineering.py:173-250`)
- Excludes `"Vendor Technical Offer"` documents from MDS generation (`engineering.py:186`).
- Prefers `"Approved"` / `"Engineer Verified"` parameters when available; otherwise falls back to all non-vendor extracted parameters (`engineering.py:190-206`).

## 4. Observed Gaps

| Severity | Area | Finding |
|---|---|---|
| **Medium** | Validation Rules | `DEFAULT_REQUIRED_KEYS` only enforces 5 keys, whereas a full centrifugal pump PDS/MDS expects ~20 fields (`suction_pressure`, `operating_temperature`, `specific_gravity`, `npsh_available`, `impeller_material`, `seal_arrangement`, `driver`, `power_supply`, etc.). |
| **Medium** | MDS Fallback | `generate_mds_from_extractions` (`engineering.py:199`) silently falls back to unapproved extractions if `approved_only` is empty, allowing unreviewed values into MDS Drafts without explicit warning. |
| **Low** | Normalization Coverage | `PHYSICAL_MEASUREMENT_KEYS` covers 11 pump keys; additional balance-of-plant parameters (e.g., viscosity, vapor pressure, noise limit dBA) are not yet in `PHYSICAL_MEASUREMENT_KEYS` or `normalize_unit`. |
