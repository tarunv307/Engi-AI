# EngiAI 3.0 — Technical Bid Evaluation (TBE) Audit

**Scope:** `app/services/tbe.py`, `app/api/v1/procurement.py`

## 1. Vendor Filtering & Registration
- `PLACEHOLDER_VENDOR_NAMES` (`tbe.py:41`): `{"vendor offer", "vendor technical", "vendor", "unknown"}` are excluded from TBE comparison (`tbe.py:216`).
- `run_tbe_comparison()` (`tbe.py:184-237`) requires each participating vendor to have a `VendorOffer` with non-empty `VendorParameter` rows.
- `POST /vendors` (`procurement.py:83-99`) blocks empty and case-insensitive duplicate vendor names per project.

## 2. Parameter-Aware Evaluation (`evaluate_vendor_parameter`, `tbe.py:55-182`)
- **Statuses:** `Compliant`, `Deviating`, `Unclear`, `Missing`.
- **NPSHa vs NPSHr Rule (`tbe.py:83-99`):** Compares MDS `npsh_available` against Vendor `npsh_required` with a minimum margin of `npsh_margin_min = 0.5` m.
- **Material & Seal Equivalence (`tbe.py:19-23`):** Uses `EQUIVALENT_SETS` (e.g., `SS316` ↔ `ASTM A351 CF8M`, `Carbon Steel` ↔ `ASTM A216 WCB`, `API 682 Plan 11/52` equivalents).
- **Pressure Basis Protection (`tbe.py:44-52`):** `_pressure_basis` distinguishes `gauge`, `absolute`, and `unspecified` so gauge and absolute pressures are not silently mixed.
- **Document Control Separation (`tbe.py:25-39, 271-275`):** Document-control and informational/illustrative keys are tracked separately from technical scoring.

## 3. Observed TBE Issues

| Severity | Area | Finding |
|---|---|---|
| **Medium** | Database Hygiene | Legacy placeholder vendor `(id=6, project_id=4, name='Vendor OFFER')` still resides in `engiai3.db` and appears in `GET /projects/{project_id}/vendors` unless manually deleted. |
| **Medium** | Clarification Lifecycle | `run_tbe_comparison()` deletes prior `"Draft"` clarification questions on re-run (`tbe.py:247-250`), but `"Reviewed"`/`"Sent"` clarifications from older runs remain even if a vendor later resolves the deviation in a revised offer. |
| **Low** | Tolerance Configurability | `tolerance_pct=2.0` and `npsh_margin_min=0.5` are default function arguments in `evaluate_vendor_parameter` (`tbe.py:58-59`) rather than configurable per-project in `ScoringProfile` UI. |
