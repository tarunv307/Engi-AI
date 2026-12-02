"""Pure, database-free & storage-free engineering analysis engine used by Temporary Mode and Save Analysis."""
import base64
import re
from typing import Any, Dict, List, Optional, Tuple

from app.models import MDSItem, VendorParameter
from app.services.extraction import (
    CANONICAL_FIELD_MAP,
    classify_document,
    extract_structured_parameters,
    parse_document_pages,
)
from app.services.storage import materialize_temp_file
from app.services.tbe import DOCUMENT_CONTROL_KEYS, PLACEHOLDER_VENDOR_NAMES, evaluate_vendor_parameter
from app.services.units import normalize_unit

REQUIRED_PUMP_FIELDS = [
    ("flow_rate", "Rated Flow Rate"),
    ("differential_head", "Differential Head"),
    ("discharge_pressure", "Discharge Pressure"),
    ("operating_temperature", "Operating Temperature"),
    ("casing_material", "Casing Material"),
    ("impeller_material", "Impeller Material"),
]

DEFAULT_MDS_TEMPLATE_FIELDS = [
    {"group": "Document Control & Identification", "key": "project", "name": "Project"},
    {"group": "Document Control & Identification", "key": "equipment_tag", "name": "Equipment Tag"},
    {"group": "Document Control & Identification", "key": "service", "name": "Service"},
    {"group": "Document Control & Identification", "key": "equipment_type", "name": "Equipment Type"},
    {"group": "Document Control & Identification", "key": "quantity", "name": "Quantity"},
    {"group": "Operating Conditions", "key": "flow_rate", "name": "Rated Flow Rate"},
    {"group": "Operating Conditions", "key": "differential_head", "name": "Differential Head"},
    {"group": "Operating Conditions", "key": "suction_pressure", "name": "Suction Pressure"},
    {"group": "Operating Conditions", "key": "discharge_pressure", "name": "Discharge Pressure"},
    {"group": "Operating Conditions", "key": "operating_temperature", "name": "Operating Temperature"},
    {"group": "Operating Conditions", "key": "specific_gravity", "name": "Specific Gravity"},
    {"group": "Operating Conditions", "key": "minimum_efficiency", "name": "Minimum Efficiency"},
    {"group": "Operating Conditions", "key": "npsh_available", "name": "NPSH Available"},
    {"group": "Operating Conditions", "key": "liquid", "name": "Liquid"},
    {"group": "Mechanical & Driver", "key": "pump_arrangement", "name": "Pump Arrangement"},
    {"group": "Mechanical & Driver", "key": "driver", "name": "Driver"},
    {"group": "Mechanical & Driver", "key": "power_supply", "name": "Power Supply"},
    {"group": "Materials & Construction", "key": "casing_material", "name": "Casing Material"},
    {"group": "Materials & Construction", "key": "impeller_material", "name": "Impeller Material"},
    {"group": "Materials & Construction", "key": "seal_arrangement", "name": "Seal Arrangement"},
]


def extract_template_fields(extracted: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    fields = []
    seen = set()
    for item in extracted:
        k = item["parameter_key"]
        if k in seen:
            continue
        seen.add(k)
        is_doc_ctrl = k in DOCUMENT_CONTROL_KEYS
        if is_doc_ctrl:
            grp = "Document Control & Identification"
        elif "material" in k or "seal" in k:
            grp = "Materials & Construction"
        else:
            grp = "Operating Conditions"
        fields.append({"group": grp, "key": k, "name": item["parameter_name"]})
    return fields


def parse_uploaded_document_in_memory(
    filename: str,
    content: bytes,
    category_override: Optional[str] = None,
    vendor_name_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Parse & extract a document strictly inside a temporary directory that is
    automatically removed on exit (success or failure).
    """
    with materialize_temp_file(content, filename) as tmp_path:
        pages = parse_document_pages(tmp_path, filename)

    total_chars = sum(len((p.get("raw_text") or "").strip()) for p in pages)
    if category_override and category_override.strip() and category_override != "Auto":
        resolved_cat = category_override
        detected_vendor = vendor_name_override
    else:
        resolved_cat, detected_vendor = classify_document(filename, pages)
        if vendor_name_override:
            detected_vendor = vendor_name_override

    extracted = extract_structured_parameters(pages, resolved_cat) if total_chars > 0 else []
    for idx, item in enumerate(extracted, start=1):
        val_low = (item.get("value") or "").lower()
        if val_low in ("not stated", "missing", "not provided"):
            rev_status = "Missing"
        elif item.get("confidence_score", 0.0) < 0.80 or item.get("flag_reason"):
            rev_status = "Needs Review"
        else:
            rev_status = "AI Extracted"
        item["temp_id"] = f"{filename}::{idx}"
        item["document_filename"] = filename
        item["document_category"] = resolved_cat
        item["review_status"] = rev_status
        item["validation_status"] = "Pending"
        item["engineer_comment"] = None

    template_fields = extract_template_fields(extracted) if resolved_cat == "MDS Template" else []

    return {
        "filename": filename,
        "category": resolved_cat,
        "vendor_name": detected_vendor,
        "file_size": len(content),
        "page_count": len(pages),
        "total_chars": total_chars,
        "status": "Failed" if total_chars == 0 else "Completed",
        "error": (
            f"No readable text extracted from '{filename}' (scanned PDF without OCR binary or empty file)."
            if total_chars == 0
            else None
        ),
        "pages": pages,
        "extracted": extracted,
        "template_fields": template_fields,
    }


def validate_in_memory_parameters(extracted: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Run deterministic validation across non-vendor extracted parameters:
    - Required fields
    - Cross-document conflicts (after SI normalization)
    Updates validation_status / review_status / flag_reason cleanly.
    """
    source_items = [
        p for p in extracted if p.get("document_category") != "Vendor Technical Offer"
    ]
    for p in extracted:
        nv, nu = normalize_unit(str(p.get("value", "")), p.get("original_unit"), parameter_key=p.get("parameter_key"))
        p["normalized_value"] = nv
        p["normalized_unit"] = nu
    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for p in source_items:
        by_key.setdefault(p["parameter_key"], []).append(p)

    issues: List[Dict[str, Any]] = []
    checks = 0

    for req_key, req_name in REQUIRED_PUMP_FIELDS:
        checks += 1
        vals = by_key.get(req_key, [])
        if not vals or all((v.get("value") or "").lower() in ("not stated", "missing", "") for v in vals):
            issues.append({
                "rule_id": "RULE_REQ_001",
                "parameter_key": req_key,
                "severity": "Missing",
                "input_values": "None",
                "expected_criteria": f"{req_name} must be provided in PDS or Project Specification",
                "explanation": f"Required parameter '{req_name}' is missing or not stated.",
                "overridden": False,
            })

    for key, items in by_key.items():
        checks += 1
        if len(items) > 1:
            norm_vals = {
                (i.get("normalized_value"), i.get("normalized_unit"))
                for i in items
                if i.get("normalized_value") is not None
            }
            text_vals = {str(i.get("value", "")).strip().lower() for i in items if i.get("value")}
            has_conflict = (len(norm_vals) > 1) or (len(norm_vals) == 0 and len(text_vals) > 1)
            if has_conflict:
                for i in items:
                    i["validation_status"] = "Conflict"
                    if i.get("review_status") not in ("Approved", "Engineer Verified"):
                        i["review_status"] = "Needs Review"
                    i["flag_reason"] = (
                        f"Cross-document conflict for '{i['parameter_name']}' across uploaded documents."
                    )
                issues.append({
                    "rule_id": "RULE_CONFLICT_001",
                    "parameter_key": key,
                    "severity": "Conflict",
                    "input_values": ", ".join(
                        f"{i.get('document_filename')} p.{i.get('page_number')}: {i.get('original_value')} {i.get('original_unit') or ''}".strip()
                        for i in items
                    ),
                    "expected_criteria": "All project source documents must agree after SI normalization",
                    "explanation": f"Conflicting values detected for '{items[0]['parameter_name']}'. Engineer review required.",
                    "overridden": False,
                })
            else:
                for i in items:
                    i["validation_status"] = "Valid"
        else:
            if (items[0].get("value") or "").lower() in ("not stated", "missing", ""):
                items[0]["validation_status"] = "Missing"
            else:
                items[0]["validation_status"] = "Valid"

    return extracted, issues


def build_draft_mds_items(
    extracted: List[Dict[str, Any]],
    template_fields: Optional[List[Dict[str, str]]] = None,
) -> List[Dict[str, Any]]:
    source_items = [
        p for p in extracted if p.get("document_category") != "Vendor Technical Offer"
    ]
    # Prefer Engineer Verified / Approved entries over AI Extracted
    by_key: Dict[str, Dict[str, Any]] = {}
    for p in source_items:
        k = p["parameter_key"]
        prev = by_key.get(k)
        if not prev or p.get("review_status") in ("Approved", "Engineer Verified"):
            by_key[k] = p

    ordered_fields = list(template_fields or DEFAULT_MDS_TEMPLATE_FIELDS)
    known_keys = {f["key"] for f in ordered_fields}
    for k, p in by_key.items():
        if k not in known_keys:
            is_doc_ctrl = k in DOCUMENT_CONTROL_KEYS
            grp = (
                "Document Control & Identification"
                if is_doc_ctrl
                else ("Materials & Construction" if ("material" in k or "seal" in k) else "Operating Conditions")
            )
            ordered_fields.append({"group": grp, "key": k, "name": p["parameter_name"]})
            known_keys.add(k)

    mds_items: List[Dict[str, Any]] = []
    for f in ordered_fields:
        k = f["key"]
        p = by_key.get(k)
        is_doc_ctrl = k in DOCUMENT_CONTROL_KEYS
        if p and "illustrative" in f"{p.get('notes') or ''} {p.get('value') or ''}".lower() or k == "quantity":
            crit = "Illustrative"
        elif is_doc_ctrl:
            crit = "Informational"
        else:
            crit = "Mandatory"

        if k in ("minimum_efficiency", "npsh_available"):
            op = "MINIMUM_VALUE"
        elif k in ("casing_material", "impeller_material", "seal_arrangement"):
            op = "EQUIVALENT_MATERIAL"
        elif is_doc_ctrl or crit == "Illustrative":
            op = "EXACT_MATCH"
        else:
            op = "TOLERANCE"

        req_val = p["value"] if p else "Not Stated"
        unit = p.get("original_unit") if p else None
        norm_val, norm_unit = normalize_unit(req_val, unit, parameter_key=k)
        mds_items.append({
            "parameter_group": f["group"],
            "parameter_key": k,
            "parameter_name": f["name"],
            "required_value": req_val,
            "unit": unit,
            "normalized_value": norm_val,
            "normalized_unit": norm_unit,
            "criticality": crit,
            "comparison_operator": op,
            "source_document": p.get("document_filename") if p else None,
            "source_page": p.get("page_number") if p else None,
            "source_section": p.get("section_name") if p else None,
            "confidence_score": p.get("confidence_score") if p else 0.0,
            "review_status": p.get("review_status") if p else "Missing",
            "approved": False,
            "engineer_comment": p.get("engineer_comment") if p else None,
        })
    return mds_items


def evaluate_temporary_vendors(
    mds_items: List[Dict[str, Any]],
    vendor_parsed_docs: List[Dict[str, Any]],
    scoring_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = scoring_config or {}
    mandatory_w = float(cfg.get("mandatory_weight", 3.0))
    desired_w = float(cfg.get("desired_weight", 2.0))
    optional_w = float(cfg.get("optional_weight", 1.0))
    tolerance_pct = float(cfg.get("numeric_tolerance_pct", 2.0))
    npsh_margin_min = float(cfg.get("npsh_margin_min", 0.5))
    hard_fail_enabled = bool(cfg.get("hard_fail_on_mandatory_deviation", True))

    weight_map = {
        "Mandatory": mandatory_w,
        "Desired": desired_w,
        "Optional": optional_w,
    }

    ranking: List[Dict[str, Any]] = []
    results: List[Dict[str, Any]] = []
    deviations: List[Dict[str, Any]] = []
    clarifications: List[Dict[str, Any]] = []
    seen_clar: set = set()

    for vdoc in vendor_parsed_docs:
        vname = (vdoc.get("vendor_name") or vdoc.get("filename") or "Vendor").strip()
        if vname.lower() in PLACEHOLDER_VENDOR_NAMES:
            continue
        vp_map: Dict[str, VendorParameter] = {}
        for item in vdoc.get("extracted", []):
            k = item["parameter_key"]
            vp_map[k] = VendorParameter(
                parameter_key=k,
                parameter_name=item["parameter_name"],
                offered_value=item["value"],
                unit=item.get("original_unit"),
                normalized_value=item.get("normalized_value"),
                normalized_unit=item.get("normalized_unit"),
                source_page=item.get("page_number", 1),
                confidence_score=float(item.get("confidence_score", 0.85)),
            )

        total_awarded = 0.0
        total_max = 0.0
        hard_failed = False
        counts = {"Compliant": 0, "Deviating": 0, "Unclear": 0, "Missing": 0}
        doc_warnings = 0

        for m in mds_items:
            mk = m["parameter_key"]
            is_doc_ctrl = mk in DOCUMENT_CONTROL_KEYS or m.get("criticality") in ("Informational", "Illustrative")
            param_category = (
                "Document-Control"
                if mk in DOCUMENT_CONTROL_KEYS
                else ("Informational" if is_doc_ctrl else "Technical")
            )
            nv, nu = normalize_unit(str(m["required_value"]), m.get("unit"), parameter_key=mk)
            m["normalized_value"] = nv
            m["normalized_unit"] = nu
            mds_obj = MDSItem(
                parameter_group=m.get("parameter_group", "Operating Conditions"),
                parameter_key=mk,
                parameter_name=m["parameter_name"],
                required_value=str(m["required_value"]),
                unit=m.get("unit"),
                normalized_value=nv,
                normalized_unit=nu,
                criticality=m.get("criticality", "Mandatory"),
                comparison_operator=m.get("comparison_operator", "TOLERANCE"),
                source_page=m.get("source_page") or 1,
                approved=bool(m.get("approved", True)),
            )
            if mk == "npsh_available":
                vp = vp_map.get("npsh_required") or vp_map.get("npsh_available")
            else:
                vp = vp_map.get(mk)

            status, dev_type, undeclared, explanation = evaluate_vendor_parameter(
                mds_obj,
                vp,
                tolerance_pct=tolerance_pct,
                npsh_margin_min=npsh_margin_min,
            )

            if is_doc_ctrl:
                awarded = 0.0
                max_pts = 0.0
                if status != "Compliant":
                    doc_warnings += 1
                    dev_type = "Minor"
                    undeclared = False
            else:
                counts[status] += 1
                max_pts = weight_map.get(m.get("criticality", "Mandatory"), 1.0)
                total_max += max_pts
                if status == "Compliant":
                    awarded = max_pts
                elif status == "Missing":
                    awarded = 0.0
                elif status == "Unclear":
                    awarded = round(max_pts * 0.25, 2)
                else:
                    awarded = 0.0
                    if m.get("criticality") == "Mandatory" and hard_fail_enabled:
                        hard_failed = True
                total_awarded += awarded

            deducted = round(max_pts - awarded, 2) if not is_doc_ctrl else 0.0
            results.append({
                "vendor_name": vname,
                "parameter_key": mk,
                "parameter_name": m["parameter_name"],
                "required_value": f"{m['required_value']} {m.get('unit') or ''}".strip(),
                "offered_value": f"{vp.offered_value} {vp.unit or ''}".strip() if vp else None,
                "criticality": m.get("criticality", "Mandatory"),
                "category": param_category,
                "status": status,
                "deviation_type": dev_type,
                "undeclared_deviation": undeclared,
                "score_awarded": round(awarded, 2),
                "deducted_points": deducted,
                "max_score": round(max_pts, 2),
                "source_reference": f"{vdoc['filename']} p.{vp.source_page}" if vp else "Omitted in Offer",
                "explanation": explanation,
            })

            if status != "Compliant":
                if not is_doc_ctrl:
                    deviations.append({
                        "vendor_name": vname,
                        "parameter_name": m["parameter_name"],
                        "severity": dev_type or "Minor",
                        "description": explanation,
                    })
                ckey = (vname, m["parameter_name"])
                if ckey not in seen_clar:
                    seen_clar.add(ckey)
                    clarifications.append({
                        "vendor_name": vname,
                        "parameter_name": m["parameter_name"],
                        "original_requirement": f"{m['required_value']} {m.get('unit') or ''}".strip(),
                        "submitted_value": f"{vp.offered_value} {vp.unit or ''}".strip() if vp else "Not Submitted",
                        "issue_description": explanation,
                        "evidence_reference": f"{vdoc['filename']} p.{vp.source_page}" if vp else "Omitted",
                        "clarification_type": param_category,
                        "suggested_question": (
                            f"For '{m['parameter_name']}', MDS requires {m['required_value']} {m.get('unit') or ''}, "
                            f"whereas {vname}'s offer states '{vp.offered_value if vp else 'Not Submitted'}'. "
                            "Please clarify or confirm technical compliance."
                        ),
                        "review_status": "Draft",
                    })

        pct = round((total_awarded / total_max) * 100.0, 1) if total_max > 0 else 0.0
        ranking.append({
            "vendor_name": vname,
            "score_pct": pct,
            "awarded": round(total_awarded, 2),
            "deducted": round(total_max - total_awarded, 2),
            "max_score": round(total_max, 2),
            "evaluation_status": "Incomplete (Missing Mandatory Data)" if counts["Missing"] > 0 else "Complete",
            "hard_failed": hard_failed,
            "counts": counts,
            "doc_control_warnings": doc_warnings,
            "scoring_formula": (
                f"Weighted Technical Compliance: Mandatory ({mandatory_w}x), Desired ({desired_w}x), "
                f"Optional ({optional_w}x); Numeric tolerance ±{tolerance_pct}%, Min NPSH margin {npsh_margin_min} m."
            ),
        })

    ranking.sort(key=lambda r: (not r["hard_failed"], r["score_pct"]), reverse=True)
    return {
        "ranking": ranking,
        "results": results,
        "deviations": deviations,
        "clarifications": clarifications,
    }


def encode_file_b64(content: bytes) -> str:
    return base64.b64encode(content).decode("ascii")


def decode_file_b64(data_b64: str) -> bytes:
    return base64.b64decode(data_b64.encode("ascii"))
