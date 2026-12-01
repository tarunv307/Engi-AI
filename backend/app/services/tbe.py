from typing import Dict, List, Optional, Tuple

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


def evaluate_vendor_parameter(
    mds: MDSItem, vp: Optional[VendorParameter]
) -> Tuple[str, Optional[str], bool, str]:
    """
    Compare single vendor parameter against approved MDS requirement.
    Returns (status, deviation_type, undeclared_deviation, explanation).
    Statuses: Compliant | Deviating | Unclear | Missing.
    """
    if vp is None or not vp.offered_value or vp.offered_value.strip() == "":
        dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
        return "Missing", dev, False, f"Vendor omitted '{mds.parameter_name}' from technical offer."

    if vp.confidence_score < 0.70 or "unclear" in vp.offered_value.lower() or "tbd" in vp.offered_value.lower():
        return "Unclear", "Minor", False, f"Submitted value '{vp.offered_value}' is ambiguous or low confidence ({int(vp.confidence_score * 100)}%)."

    # Numeric + unit-aware comparison
    if mds.normalized_value is not None and vp.normalized_value is not None:
        if mds.normalized_unit != vp.normalized_unit and mds.normalized_unit and vp.normalized_unit:
            dev = "Critical" if mds.criticality == "Mandatory" else "Major"
            return "Deviating", dev, True, f"Incompatible units: required {mds.normalized_unit}, offered {vp.normalized_unit}."

        denom = abs(mds.normalized_value) if mds.normalized_value != 0 else 1.0
        diff_pct = abs(vp.normalized_value - mds.normalized_value) / denom * 100.0
        if diff_pct <= 2.0:
            return "Compliant", None, False, f"Matches MDS within 2% tolerance ({vp.normalized_value} {vp.normalized_unit or ''} vs {mds.normalized_value} {mds.normalized_unit or ''})."
        dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
        return "Deviating", dev, mds.criticality == "Mandatory", f"Numeric variance of {diff_pct:.1f}%: offered {vp.normalized_value} {vp.normalized_unit or ''} vs required {mds.normalized_value} {mds.normalized_unit or ''}."

    # Qualitative / semantic comparison
    m_low = mds.required_value.strip().lower()
    v_low = vp.offered_value.strip().lower()
    if m_low == v_low or m_low in v_low or v_low in m_low:
        return "Compliant", None, False, "Matches MDS qualitative specification."

    for eq in EQUIVALENT_SETS:
        if any(t in m_low for t in eq) and any(t in v_low for t in eq):
            return "Compliant", None, False, f"Equivalent material/standard: '{vp.offered_value}' satisfies '{mds.required_value}'."

    dev = "Critical" if mds.criticality == "Mandatory" else "Major" if mds.criticality == "Desired" else "Minor"
    return "Deviating", dev, mds.criticality == "Mandatory", f"Specification mismatch: offered '{vp.offered_value}' vs required '{mds.required_value}'."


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

    vendors = db.query(Vendor).filter(Vendor.project_id == project_id).all()
    if not vendors:
        raise ValueError("No vendors registered for this project.")

    run = ComparisonRun(
        project_id=project_id,
        mds_version_id=mds_version.id,
        scoring_profile_id=profile.id,
    )
    db.add(run)
    db.flush()

    weight_map = {
        "Mandatory": profile.mandatory_weight,
        "Desired": profile.desired_weight,
        "Optional": profile.optional_weight,
    }

    vendor_scores: Dict[str, Dict] = {}

    for vendor in vendors:
        offer = (
            db.query(VendorOffer)
            .filter(VendorOffer.project_id == project_id, VendorOffer.vendor_id == vendor.id)
            .order_by(VendorOffer.version_number.desc())
            .first()
        )
        vparams = (
            db.query(VendorParameter)
            .filter(VendorParameter.vendor_offer_id == offer.id)
            .all()
            if offer
            else []
        )
        vp_map = {vp.parameter_key: vp for vp in vparams}

        total_awarded = 0.0
        total_max = 0.0
        hard_failed = False
        counts = {"Compliant": 0, "Deviating": 0, "Unclear": 0, "Missing": 0}

        for mds in mds_items:
            vp = vp_map.get(mds.parameter_key)
            status, dev_type, undeclared, explanation = evaluate_vendor_parameter(mds, vp)
            counts[status] += 1

            max_pts = weight_map.get(mds.criticality, 1.0)
            total_max += max_pts

            if status == "Compliant":
                awarded = max_pts
            elif status == "Missing":
                awarded = max(0.0, -profile.missing_penalty)
            elif status == "Unclear":
                awarded = max_pts * 0.25
            else:
                awarded = 0.0
                if mds.criticality == "Mandatory" and profile.hard_fail_on_mandatory_deviation:
                    hard_failed = True

            total_awarded += awarded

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
                status=status,
                deviation_type=dev_type,
                undeclared_deviation=undeclared,
                score_awarded=round(awarded, 2),
                max_score=round(max_pts, 2),
                explanation=explanation,
            )
            db.add(res)

            if status != "Compliant":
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
                db.add(
                    ClarificationQuestion(
                        project_id=project_id,
                        vendor_name=vendor.name,
                        parameter_name=mds.parameter_name,
                        original_requirement=f"{mds.required_value} {mds.unit or ''}".strip(),
                        submitted_value=f"{vp.offered_value} {vp.unit or ''}".strip() if vp else "Not Submitted",
                        issue_description=explanation,
                        evidence_reference=f"Vendor Offer p.{vp.source_page}" if vp else "Omitted",
                        suggested_question=f"Please clarify or confirm compliance for '{mds.parameter_name}' (MDS requires {mds.required_value} {mds.unit or ''}; offer states {vp.offered_value if vp else 'none'}).",
                        review_status="Pending",
                    )
                )

        pct = round((total_awarded / total_max) * 100.0, 1) if total_max > 0 else 0.0
        vendor_scores[vendor.name] = {
            "vendor_id": vendor.id,
            "vendor_name": vendor.name,
            "score_pct": pct,
            "awarded": round(total_awarded, 2),
            "max_score": round(total_max, 2),
            "hard_failed": hard_failed,
            "counts": counts,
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
