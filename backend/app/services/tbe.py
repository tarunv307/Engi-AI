from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.models import (
    ClarificationQuestion,
    ComparisonRun,
    ComplianceResult,
    DeviationRegister,
    MDSItem,
    MDSVersion,
    ScoringProfile,
    TBEReport,
    Vendor,
    VendorOffer,
    VendorParameter,
)

EQUIVALENT_SETS = [
    {"ss316", "stainless steel 316", "aisi 316", "astm a351 cf8m", "cf8m", "316ss"},
    {"carbon steel", "cs", "astm a216 wcb", "astm a216 gr. wcb", "wcb"},
    {"api 682 plan 11/52", "plan 11/52", "api 682 dual seal plan 11/52"},
]

DOCUMENT_CONTROL_KEYS: Set[str] = {
    "project",
    "equipment_tag",
    "document_no",
    "revision",
    "offer_reference",
    "vendor",
    "design_reference",
    "quantity",
    "technical_datasheet",
    "performance_curve",
    "general_arrangement_drawing",
    "material_details",
    "npsh_data",
}

PLACEHOLDER_VENDOR_NAMES = {"vendor offer", "vendor technical", "vendor", "unknown"}


def _pressure_basis(unit: Optional[str]) -> Optional[str]:
    if not unit:
        return None
    u = unit.strip().lower().replace(" ", "")
    if "(g)" in u or u.endswith("g"):
        return "gauge"
    if "(a)" in u or u.endswith("a"):
        return "absolute"
    return "unspecified"


def evaluate_vendor_parameter(
    mds: MDSItem,
    vp: Optional[VendorParameter],
    tolerance_pct: float = 2.0,
    npsh_margin_min: float = 0.5,
) -> Tuple[str, Optional[str], bool, str]:
    """
    Parameter-aware comparison against approved MDS requirement.
    Returns (status, deviation_type, undeclared_deviation, explanation).
    Statuses: Compliant | Deviating | Unclear | Missing.
    """
    if (
        vp is None
        or not vp.offered_value
        or vp.offered_value.strip().lower() in ("", "not stated", "not provided", "missing", "—", "-")
    ):
        dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
        return "Missing", dev, False, f"Vendor did not state '{mds.parameter_name}' in technical offer."

    if vp.confidence_score < 0.70 or "unclear" in vp.offered_value.lower() or "tbd" in vp.offered_value.lower():
        return (
            "Unclear",
            "Minor",
            False,
            f"Submitted value '{vp.offered_value}' is ambiguous or low confidence ({int(vp.confidence_score * 100)}%).",
        )

    # Special Rule 1: NPSHa (MDS) vs NPSHr (Vendor Offer)
    if mds.parameter_key == "npsh_available":
        if mds.normalized_value is not None and vp.normalized_value is not None:
            margin = round(mds.normalized_value - vp.normalized_value, 2)
            if margin >= npsh_margin_min:
                return (
                    "Compliant",
                    None,
                    False,
                    f"NPSHr ({vp.offered_value} {vp.unit or 'm'}) satisfies NPSHa ({mds.required_value} {mds.unit or 'm'}) with +{margin} m margin (>= {npsh_margin_min} m).",
                )
            dev = "Critical" if mds.criticality == "Mandatory" else "Major"
            return (
                "Deviating",
                dev,
                mds.criticality == "Mandatory",
                f"Insufficient NPSH margin: NPSHa {mds.normalized_value} m - NPSHr {vp.normalized_value} m = {margin} m (min {npsh_margin_min} m).",
            )

    # Special Rule 2: Minimum Efficiency (lower-bound: offered >= required)
    if mds.parameter_key == "minimum_efficiency":
        if mds.normalized_value is not None and vp.normalized_value is not None:
            if vp.normalized_value >= mds.normalized_value:
                return (
                    "Compliant",
                    None,
                    False,
                    f"Offered efficiency {vp.normalized_value}% meets or exceeds minimum {mds.normalized_value}% (subject to rated operating conditions).",
                )
            dev = "Critical" if mds.criticality == "Mandatory" else "Major"
            return (
                "Deviating",
                dev,
                mds.criticality == "Mandatory",
                f"Offered efficiency {vp.normalized_value}% is below required minimum {mds.normalized_value}%.",
            )

    # Special Rule 3: Pressure basis check (gauge vs absolute)
    if mds.parameter_key in ("discharge_pressure", "suction_pressure"):
        req_basis = _pressure_basis(mds.normalized_unit or mds.unit)
        off_basis = _pressure_basis(vp.normalized_unit or vp.unit)
        if req_basis in ("gauge", "absolute") and off_basis in ("gauge", "absolute") and req_basis != off_basis:
            dev = "Critical" if mds.criticality == "Mandatory" else "Major"
            return (
                "Deviating",
                dev,
                True,
                f"Pressure basis mismatch: MDS specifies {req_basis} ({mds.unit}) whereas offer specifies {off_basis} ({vp.unit}).",
            )

    # General numeric + unit-aware comparison
    if mds.normalized_value is not None and vp.normalized_value is not None:
        if mds.normalized_unit != vp.normalized_unit and mds.normalized_unit and vp.normalized_unit:
            dev = "Critical" if mds.criticality == "Mandatory" else "Major"
            return (
                "Deviating",
                dev,
                True,
                f"Incompatible units: required {mds.normalized_unit}, offered {vp.normalized_unit}.",
            )

        denom = abs(mds.normalized_value) if mds.normalized_value != 0 else 1.0
        diff_pct = abs(vp.normalized_value - mds.normalized_value) / denom * 100.0
        if diff_pct <= tolerance_pct:
            return (
                "Compliant",
                None,
                False,
                f"Matches MDS within ±{tolerance_pct}% tolerance ({vp.offered_value} {vp.unit or ''} -> {vp.normalized_value} {vp.normalized_unit or ''}).",
            )
        dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
        return (
            "Deviating",
            dev,
            mds.criticality == "Mandatory",
            f"Variance of {diff_pct:.1f}% exceeds ±{tolerance_pct}% tolerance: offered {vp.offered_value} {vp.unit or ''} vs required {mds.required_value} {mds.unit or ''}.",
        )

    # Material & qualitative text comparison (never numeric)
    m_low = mds.required_value.strip().lower()
    v_low = vp.offered_value.strip().lower()
    if m_low == v_low or m_low in v_low or v_low in m_low:
        return "Compliant", None, False, f"Matches MDS specification ('{vp.offered_value}')."

    for eq in EQUIVALENT_SETS:
        if any(t in m_low for t in eq) and any(t in v_low for t in eq):
            return (
                "Compliant",
                None,
                False,
                f"Engineer-approved equivalent material/standard: '{vp.offered_value}' satisfies '{mds.required_value}'.",
            )

    dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
    return (
        "Deviating",
        dev,
        mds.criticality == "Mandatory",
        f"Specification mismatch: offered '{vp.offered_value}' vs required '{mds.required_value}'.",
    )


def run_tbe_comparison(db: Session, project_id: int) -> ComparisonRun:
    mds_version = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    if not mds_version:
        raise ValueError("No MDS version exists for this project. Create and approve an MDS first.")

    mds_items = (
        db.query(MDSItem)
        .filter(MDSItem.mds_version_id == mds_version.id)
        .all()
    )
    if not mds_items:
        raise ValueError("MDS contains no parameters.")

    profile = (
        db.query(ScoringProfile)
        .filter(ScoringProfile.project_id == project_id)
        .first()
    )
    if not profile:
        profile = ScoringProfile(project_id=project_id)
        db.add(profile)
        db.flush()

    all_vendors = db.query(Vendor).filter(Vendor.project_id == project_id).all()
    # Filter to real vendors with an actual uploaded offer containing parameters
    valid_vendors: List[Tuple[Vendor, VendorOffer, List[VendorParameter]]] = []
    for v in all_vendors:
        if v.name.strip().lower() in PLACEHOLDER_VENDOR_NAMES:
            continue
        offer = (
            db.query(VendorOffer)
            .filter(VendorOffer.project_id == project_id, VendorOffer.vendor_id == v.id)
            .order_by(VendorOffer.version_number.desc())
            .first()
        )
        if not offer:
            continue
        vparams = (
            db.query(VendorParameter)
            .filter(VendorParameter.vendor_offer_id == offer.id)
            .all()
        )
        if not vparams:
            continue
        valid_vendors.append((v, offer, vparams))

    if not valid_vendors:
        raise ValueError("No valid vendors with processed technical offers found for this project.")

    run = ComparisonRun(
        project_id=project_id,
        mds_version_id=mds_version.id,
        scoring_profile_id=profile.id,
    )
    db.add(run)
    db.flush()

    # Clear previous Draft clarifications for this project so re-runs don't duplicate
    db.query(ClarificationQuestion).filter(
        ClarificationQuestion.project_id == project_id,
        ClarificationQuestion.review_status == "Draft",
    ).delete()

    weight_map = {
        "Mandatory": profile.mandatory_weight,
        "Desired": profile.desired_weight,
        "Optional": profile.optional_weight,
    }

    vendor_scores: Dict[str, Dict] = {}
    seen_clarifications: Set[Tuple[str, str]] = set()

    for vendor, offer, vparams in valid_vendors:
        vp_map = {vp.parameter_key: vp for vp in vparams}

        total_awarded = 0.0
        total_max = 0.0
        hard_failed = False
        counts = {"Compliant": 0, "Deviating": 0, "Unclear": 0, "Missing": 0}
        doc_warnings = 0

        for mds in mds_items:
            is_doc_ctrl = (
                mds.parameter_key in DOCUMENT_CONTROL_KEYS
                or mds.criticality in ("Informational", "Illustrative")
            )
            param_category = "Document-Control" if mds.parameter_key in DOCUMENT_CONTROL_KEYS else ("Informational" if is_doc_ctrl else "Technical")

            # Match NPSHa in MDS against NPSHr in Vendor Offer
            if mds.parameter_key == "npsh_available":
                vp = vp_map.get("npsh_required") or vp_map.get("npsh_available")
            else:
                vp = vp_map.get(mds.parameter_key)

            status, dev_type, undeclared, explanation = evaluate_vendor_parameter(
                mds,
                vp,
                tolerance_pct=profile.numeric_tolerance_pct,
                npsh_margin_min=profile.npsh_margin_min,
            )

            if is_doc_ctrl:
                # Document-control items never count toward technical score or mandatory hard-fail
                awarded = 0.0
                max_pts = 0.0
                if status != "Compliant":
                    doc_warnings += 1
                    dev_type = "Minor"
                    undeclared = False
            else:
                counts[status] += 1
                max_pts = weight_map.get(mds.criticality, 1.0)
                total_max += max_pts

                if status == "Compliant":
                    awarded = max_pts
                elif status == "Missing":
                    awarded = 0.0
                elif status == "Unclear":
                    awarded = round(max_pts * 0.25, 2)
                else:
                    awarded = 0.0
                    if mds.criticality == "Mandatory" and profile.hard_fail_on_mandatory_deviation:
                        hard_failed = True

                total_awarded += awarded

            deducted = round(max_pts - awarded, 2) if not is_doc_ctrl else 0.0
            src_ref = f"Vendor Offer p.{vp.source_page}" if vp else "Omitted in Offer"

            res = ComplianceResult(
                comparison_run_id=run.id,
                project_id=project_id,
                vendor_id=vendor.id,
                vendor_name=vendor.name,
                parameter_key=mds.parameter_key,
                parameter_name=mds.parameter_name,
                required_value=f"{mds.required_value} {mds.unit or ''}".strip(),
                offered_value=f"{vp.offered_value} {vp.unit or ''}".strip() if vp else None,
                unit=vp.unit if vp else None,
                criticality=mds.criticality,
                category=param_category,
                status=status,
                deviation_type=dev_type,
                undeclared_deviation=undeclared,
                score_awarded=round(awarded, 2),
                deducted_points=deducted,
                max_score=round(max_pts, 2),
                source_reference=src_ref,
                explanation=explanation,
            )
            db.add(res)

            existing_non_draft = (
                db.query(ClarificationQuestion)
                .filter(
                    ClarificationQuestion.project_id == project_id,
                    ClarificationQuestion.vendor_name == vendor.name,
                    ClarificationQuestion.parameter_name == mds.parameter_name,
                    ClarificationQuestion.review_status != "Draft",
                )
                .all()
            )
            for ec in existing_non_draft:
                ec.latest_tbe_status = status

            if status != "Compliant":
                if not is_doc_ctrl:
                    db.add(
                        DeviationRegister(
                            comparison_run_id=run.id,
                            project_id=project_id,
                            vendor_name=vendor.name,
                            parameter_name=mds.parameter_name,
                            severity=dev_type or "Minor",
                            description=explanation,
                        )
                    )

                c_key = (vendor.name, mds.parameter_name)
                if c_key not in seen_clarifications and not existing_non_draft:
                    seen_clarifications.add(c_key)
                    db.add(
                        ClarificationQuestion(
                            project_id=project_id,
                            vendor_name=vendor.name,
                            parameter_name=mds.parameter_name,
                            original_requirement=f"{mds.required_value} {mds.unit or ''}".strip(),
                            submitted_value=f"{vp.offered_value} {vp.unit or ''}".strip() if vp else "Not Submitted",
                            issue_description=explanation,
                            evidence_reference=f"Vendor Offer p.{vp.source_page}" if vp else "Omitted",
                            clarification_type=param_category,
                            suggested_question=(
                                f"For '{mds.parameter_name}', MDS requires {mds.required_value} {mds.unit or ''}, "
                                f"whereas {vendor.name}'s offer states '{vp.offered_value if vp else 'Not Submitted'}'. "
                                "Please clarify or confirm technical compliance."
                            ),
                            review_status="Draft",
                            latest_tbe_status=status,
                        )
                    )

        pct = round((total_awarded / total_max) * 100.0, 1) if total_max > 0 else 0.0
        eval_status = "Incomplete (Missing Mandatory Data)" if counts["Missing"] > 0 else "Complete"
        vendor_scores[vendor.name] = {
            "vendor_id": vendor.id,
            "vendor_name": vendor.name,
            "score_pct": pct,
            "awarded": round(total_awarded, 2),
            "deducted": round(total_max - total_awarded, 2),
            "max_score": round(total_max, 2),
            "evaluation_status": eval_status,
            "hard_failed": hard_failed,
            "counts": counts,
            "doc_control_warnings": doc_warnings,
            "scoring_formula": (
                f"Score = (Earned {round(total_awarded, 2)} / Max Technical {round(total_max, 2)}) × 100 "
                f"[Weights: Mandatory={profile.mandatory_weight}, Desired={profile.desired_weight}, Optional={profile.optional_weight}; "
                f"Tolerance=±{profile.numeric_tolerance_pct}%; Min NPSH Margin={profile.npsh_margin_min} m]"
            ),
        }

    ranked = sorted(
        vendor_scores.values(),
        key=lambda x: (not x["hard_failed"], x["score_pct"]),
        reverse=True,
    )
    run.summary_json = {"ranking": ranked}

    db.add(
        TBEReport(
            project_id=project_id,
            comparison_run_id=run.id,
            title=f"Technical Bid Evaluation Report — Run #{run.id}",
            payload_json={"ranking": ranked, "mds_version": mds_version.version_number},
        )
    )
    db.commit()
    db.refresh(run)
    return run
