import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user, require_roles, verify_project_access
from app.models import (
    AuditEvent,
    ClarificationQuestion,
    ComparisonRun,
    ComplianceResult,
    DeviationRegister,
    DocumentPage,
    ExtractedParameter,
    User,
    ValidationIssue,
    Vendor,
)
from app.services.tbe import run_tbe_comparison

router = APIRouter(tags=["Vendors, TBE & AI Assistant"])


class VendorCreate(BaseModel):
    project_id: int
    name: str
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None


class ClarificationDecision(BaseModel):
    review_status: Optional[str] = None  # Draft | Reviewed | Sent | Responded | Resolved | Not Applicable
    suggested_question: Optional[str] = None
    not_applicable_reason: Optional[str] = None
    resolution_explanation: Optional[str] = None


class VendorUpdate(BaseModel):
    name: str
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None


class AssistantQuery(BaseModel):
    project_id: int
    question: str


@router.get("/projects/{project_id}/vendors")
def list_vendors(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import Document, VendorOffer, VendorParameter

    verify_project_access(db, project_id, current_user)
    vendors = db.query(Vendor).filter(Vendor.project_id == project_id).all()
    out = []
    for v in vendors:
        offer = (
            db.query(VendorOffer)
            .filter(VendorOffer.project_id == project_id, VendorOffer.vendor_id == v.id)
            .order_by(VendorOffer.version_number.desc())
            .first()
        )
        doc = db.query(Document).filter(Document.id == offer.document_id).first() if offer and offer.document_id else None
        param_count = db.query(VendorParameter).filter(VendorParameter.vendor_offer_id == offer.id).count() if offer else 0
        out.append({
            "id": v.id,
            "name": v.name,
            "contact_name": v.contact_name,
            "contact_email": v.contact_email,
            "has_offer": offer is not None and param_count > 0,
            "upload_status": "Uploaded" if doc else "Not Uploaded",
            "processing_status": doc.processing_status if doc else "Pending",
            "parameter_count": param_count,
        })
    return out


@router.post("/vendors")
def create_vendor(
    payload: VendorCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, payload.project_id, current_user)
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Vendor name cannot be empty")
    existing = (
        db.query(Vendor)
        .filter(Vendor.project_id == payload.project_id)
        .all()
    )
    if any(v.name.strip().lower() == clean_name.lower() for v in existing):
        raise HTTPException(status_code=400, detail=f"Vendor '{clean_name}' already exists in this project")

    v = Vendor(
        project_id=payload.project_id,
        name=clean_name,
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {"id": v.id, "name": v.name, "project_id": v.project_id}


@router.patch("/vendors/{vendor_id}")
def update_vendor(
    vendor_id: int,
    payload: VendorUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    v = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    verify_project_access(db, v.project_id, current_user)
    v.name = payload.name.strip()
    if payload.contact_name is not None:
        v.contact_name = payload.contact_name
    if payload.contact_email is not None:
        v.contact_email = payload.contact_email
    db.commit()
    return {"id": v.id, "name": v.name}


@router.delete("/vendors/{vendor_id}")
def delete_vendor(
    vendor_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import VendorOffer

    v = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    verify_project_access(db, v.project_id, current_user)
    has_offers = db.query(VendorOffer).filter(VendorOffer.vendor_id == vendor_id).count()
    if has_offers > 0:
        raise HTTPException(status_code=400, detail="Cannot delete a vendor that has uploaded bid offers. Delete the bid document first.")
    db.delete(v)
    db.commit()
    return {"deleted": True, "id": vendor_id}


@router.post("/comparisons/run/{project_id}")
def run_comparison(
    project_id: int,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer", "Procurement Officer"])),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    try:
        run = run_tbe_comparison(db, project_id=project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.add(
        AuditEvent(
            project_id=project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="TBE_COMPARISON_RUN",
            entity_type="ComparisonRun",
            entity_id=run.id,
            details=f"Executed TBE Comparison Run #{run.id}",
        )
    )
    db.commit()
    return get_comparison_results(project_id, current_user, db)


@router.get("/comparisons/{project_id}/latest")
def get_comparison_results(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    run = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.project_id == project_id)
        .order_by(ComparisonRun.created_at.desc())
        .first()
    )
    if not run:
        return {"comparison_run_id": None, "ranking": [], "results": [], "deviations": []}

    results = (
        db.query(ComplianceResult)
        .filter(ComplianceResult.comparison_run_id == run.id)
        .all()
    )
    deviations = (
        db.query(DeviationRegister)
        .filter(DeviationRegister.comparison_run_id == run.id)
        .all()
    )
    return {
        "comparison_run_id": run.id,
        "ranking": (run.summary_json or {}).get("ranking", []),
        "results": [
            {
                "id": r.id,
                "vendor_name": r.vendor_name,
                "parameter_key": r.parameter_key,
                "parameter_name": r.parameter_name,
                "required_value": r.required_value,
                "offered_value": r.offered_value,
                "criticality": r.criticality,
                "category": r.category,
                "status": r.status,
                "deviation_type": r.deviation_type,
                "undeclared_deviation": r.undeclared_deviation,
                "score_awarded": r.score_awarded,
                "deducted_points": r.deducted_points,
                "max_score": r.max_score,
                "source_reference": r.source_reference,
                "explanation": r.explanation,
            }
            for r in results
        ],
        "deviations": [
            {
                "id": d.id,
                "vendor_name": d.vendor_name,
                "parameter_name": d.parameter_name,
                "severity": d.severity,
                "description": d.description,
            }
            for d in deviations
        ],
    }


@router.get("/projects/{project_id}/clarifications")
def list_clarifications(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    items = (
        db.query(ClarificationQuestion)
        .filter(ClarificationQuestion.project_id == project_id)
        .order_by(ClarificationQuestion.created_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "vendor_name": c.vendor_name,
            "parameter_name": c.parameter_name,
            "original_requirement": c.original_requirement,
            "submitted_value": c.submitted_value,
            "issue_description": c.issue_description,
            "evidence_reference": c.evidence_reference,
            "clarification_type": c.clarification_type,
            "suggested_question": c.suggested_question,
            "review_status": c.review_status,
            "latest_tbe_status": c.latest_tbe_status,
            "not_applicable_reason": c.not_applicable_reason,
            "resolved_by_email": c.resolved_by_email,
            "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
            "resolution_explanation": c.resolution_explanation,
        }
        for c in items
    ]


@router.patch("/clarifications/{question_id}")
def decide_clarification(
    question_id: int,
    payload: ClarificationDecision,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer"])),
    db: Session = Depends(get_db),
):
    from app.models import utc_now

    q = db.query(ClarificationQuestion).filter(ClarificationQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Clarification question not found")
    verify_project_access(db, q.project_id, current_user)

    valid_statuses = {"Draft", "Reviewed", "Sent", "Responded", "Resolved", "Not Applicable"}
    if payload.review_status is not None:
        if payload.review_status not in valid_statuses:
            raise HTTPException(status_code=400, detail=f"Invalid clarification status '{payload.review_status}'")
        if payload.review_status == "Resolved":
            expl = (payload.resolution_explanation or "").strip()
            if not expl:
                raise HTTPException(
                    status_code=400,
                    detail="Explicit resolution_explanation is required to mark a clarification as Resolved.",
                )
            q.resolved_by_id = current_user.id
            q.resolved_by_email = current_user.email
            q.resolved_at = utc_now()
            q.resolution_explanation = expl
        q.review_status = payload.review_status
    if payload.suggested_question is not None:
        q.suggested_question = payload.suggested_question
    if payload.not_applicable_reason is not None:
        q.not_applicable_reason = payload.not_applicable_reason

    db.add(
        AuditEvent(
            project_id=q.project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="CLARIFICATION_RESOLVED" if q.review_status == "Resolved" else "CLARIFICATION_UPDATED",
            entity_type="ClarificationQuestion",
            entity_id=q.id,
            details=f"{q.vendor_name} / {q.parameter_name} -> {q.review_status}"
            + (f" ({q.resolution_explanation})" if q.resolution_explanation else ""),
        )
    )
    db.commit()
    return {
        "id": q.id,
        "review_status": q.review_status,
        "latest_tbe_status": q.latest_tbe_status,
        "suggested_question": q.suggested_question,
        "not_applicable_reason": q.not_applicable_reason,
        "resolved_by_email": q.resolved_by_email,
        "resolved_at": q.resolved_at.isoformat() if q.resolved_at else None,
        "resolution_explanation": q.resolution_explanation,
    }


@router.post("/assistant/query")
def query_engineering_assistant(
    payload: AssistantQuery,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Project-aware RAG Engineering Document Assistant.
    Explicitly separates:
    1. Retrieved Document Evidence (full-project parameter search)
    2. Deterministic Engineering Validation
    3. AI-Generated Interpretation (with explicit error/status reporting)
    """
    from app.services.ai_service import ask_engineering_assistant

    verify_project_access(db, payload.project_id, current_user)
    q_words = [w for w in payload.question.lower().split() if len(w) > 2]
    params = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == payload.project_id).all()
    issues = db.query(ValidationIssue).filter(ValidationIssue.project_id == payload.project_id).all()
    comps = db.query(ComplianceResult).filter(ComplianceResult.project_id == payload.project_id).all()

    scored_evidence = []
    for p in params:
        haystack = f"{p.parameter_name} {p.parameter_key} {p.value} {p.original_unit or ''} {p.notes or ''}".lower()
        hits = sum(1 for w in q_words if w in haystack)
        if hits > 0 or "all" in payload.question.lower() or "evidence" in payload.question.lower():
            scored_evidence.append((hits, f"{p.parameter_name}: {p.original_value} {p.original_unit or ''} (Confidence {int(p.confidence_score*100)}%, Review: {p.review_status})"))
    scored_evidence.sort(key=lambda x: x[0], reverse=True)
    evidence = [item for _, item in scored_evidence[:12]]
    if not evidence:
        evidence = [f"{p.parameter_name}: {p.original_value} {p.original_unit or ''}" for p in params[:10]]

    validation_notes = [f"[{i.severity}] {i.parameter_key}: {i.explanation}" for i in issues[:10]]
    if comps:
        deviating = [c for c in comps if c.status != "Compliant"]
        for d in deviating[:10]:
            validation_notes.append(f"[{d.vendor_name} - {d.status}] {d.parameter_name}: {d.explanation}")

    ai_res = ask_engineering_assistant(payload.question, evidence, validation_notes)
    if ai_res["status"] == "ok" and ai_res["answer"]:
        interpretation = ai_res["answer"]
    else:
        reason = ai_res.get("error_detail") or "AI service unavailable"
        interpretation = (
            f"Deterministic Summary (AI unavailable: {reason}): "
            f"Found {len(params)} extracted parameters, {len(issues)} validation findings, and {len(comps)} vendor compliance checks. "
            "All missing or deviating items require engineer review before MDS approval or vendor award."
        )

    return {
        "question": payload.question,
        "ai_status": ai_res["status"],
        "ai_model": ai_res.get("model"),
        "ai_error": ai_res.get("error_detail"),
        "retrieved_evidence": evidence,
        "deterministic_validation": validation_notes or ["No validation issues currently recorded."],
        "ai_interpretation": interpretation,
    }


@router.get("/projects/{project_id}/reports/{report_type}")
def generate_project_report(
    project_id: int,
    report_type: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Unified Reports Center endpoint supporting:
    extracted_data, validation, mds, vendor_comparison, tbe, deviations, clarifications
    """
    from app.models import Document, MDSItem, MDSVersion, ValidationRun

    verify_project_access(db, project_id, current_user)
    if report_type == "extracted_data":
        params = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).all()
        docs = {d.id: d.filename for d in db.query(Document).filter(Document.project_id == project_id).all()}
        return {
            "title": "Extracted Engineering Data Report",
            "rows": [
                {
                    "Document": docs.get(p.document_id, str(p.document_id)),
                    "Parameter": p.parameter_name,
                    "Value": p.value,
                    "Unit": p.original_unit or "",
                    "SI Normalized": f"{p.normalized_value} {p.normalized_unit or ''}".strip() if p.normalized_value is not None else "",
                    "Confidence": f"{int(p.confidence_score * 100)}%",
                    "Review Status": p.review_status,
                }
                for p in params
            ],
        }

    if report_type == "validation":
        run = db.query(ValidationRun).filter(ValidationRun.project_id == project_id).order_by(ValidationRun.created_at.desc()).first()
        issues = db.query(ValidationIssue).filter(ValidationIssue.validation_run_id == run.id).all() if run else []
        return {
            "title": "Engineering Validation Report",
            "rows": [
                {
                    "Rule ID": i.rule_id,
                    "Parameter": i.parameter_key,
                    "Severity": i.severity,
                    "Inputs": i.input_values or "",
                    "Expected": i.expected_criteria or "",
                    "Explanation": i.explanation,
                    "Overridden": "Yes" if i.overridden else "No",
                }
                for i in issues
            ],
        }

    if report_type == "mds":
        ver = db.query(MDSVersion).filter(MDSVersion.project_id == project_id).order_by(MDSVersion.version_number.desc()).first()
        items = db.query(MDSItem).filter(MDSItem.mds_version_id == ver.id).all() if ver else []
        return {
            "title": f"Mechanical Data Sheet (v{ver.version_number if ver else 1})",
            "rows": [
                {
                    "Group": i.parameter_group,
                    "Parameter": i.parameter_name,
                    "Required Value": i.required_value,
                    "Unit": i.unit or "",
                    "Criticality": i.criticality,
                    "Approved": "Yes" if i.approved else "No",
                }
                for i in items
            ],
        }

    verify_project_access(db, project_id, current_user)
    run = db.query(ComparisonRun).filter(ComparisonRun.project_id == project_id).order_by(ComparisonRun.created_at.desc()).first()
    if report_type in ("vendor_comparison", "tbe", "complete"):
        comps = db.query(ComplianceResult).filter(ComplianceResult.comparison_run_id == run.id).all() if run else []
        title = (
            "Complete Project Engineering & Procurement Report"
            if report_type == "complete"
            else ("Technical Bid Evaluation (TBE) & Vendor Comparison Report" if report_type == "tbe" else "Vendor Comparison Report")
        )
        return {
            "title": title,
            "ranking": (run.summary_json or {}).get("ranking", []) if run else [],
            "rows": [
                {
                    "Vendor": c.vendor_name,
                    "Parameter": c.parameter_name,
                    "Criticality": c.criticality,
                    "Required": c.required_value,
                    "Offered": c.offered_value or "Not Specified",
                    "Classification": c.status,
                    "Deviation Type": c.deviation_type or "",
                    "Explanation": c.explanation or "",
                }
                for c in comps
            ],
        }

    if report_type == "deviations":
        devs = db.query(DeviationRegister).filter(DeviationRegister.comparison_run_id == run.id).all() if run else []
        return {
            "title": "Vendor Deviation Register",
            "rows": [
                {
                    "Vendor": d.vendor_name,
                    "Parameter": d.parameter_name,
                    "Severity": d.severity,
                    "Description": d.description,
                }
                for d in devs
            ],
        }

    if report_type == "clarifications":
        clars = db.query(ClarificationQuestion).filter(ClarificationQuestion.project_id == project_id).all()
        return {
            "title": "Vendor Clarification Questions Report",
            "rows": [
                {
                    "Vendor": c.vendor_name,
                    "Parameter": c.parameter_name,
                    "Requirement": c.original_requirement,
                    "Submitted": c.submitted_value or "Not Submitted",
                    "Question": c.suggested_question,
                    "Status": c.review_status,
                }
                for c in clars
            ],
        }

    raise HTTPException(status_code=400, detail=f"Unknown report type '{report_type}'")


@router.get("/projects/{project_id}/reports/{report_type}/pdf")
def download_project_report_pdf(
    project_id: int,
    report_type: str,
    download: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from fastapi.responses import Response
    from app.services.pdf_reports import generate_engineering_pdf

    verify_project_access(db, project_id, current_user)
    try:
        pdf_bytes = generate_engineering_pdf(db, project_id=project_id, report_type=report_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    disposition = "attachment" if download else "inline"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="engiai-{report_type}-project-{project_id}.pdf"'},
    )
