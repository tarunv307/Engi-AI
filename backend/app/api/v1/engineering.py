from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles, verify_project_access
from app.models import (
    ApprovalRecord,
    AuditEvent,
    ExtractedParameter,
    MDSItem,
    MDSVersion,
    ParameterEvidence,
    User,
    ValidationIssue,
    ValidationRun,
)
from app.services.units import normalize_unit
from app.services.validation import run_deterministic_validation

router = APIRouter(tags=["Validation & MDS"])


@router.post("/validations/run/{project_id}")
def trigger_validation(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    run = run_deterministic_validation(db, project_id=project_id, triggered_by_id=current_user.id)
    issues = db.query(ValidationIssue).filter(ValidationIssue.validation_run_id == run.id).all()
    return {
        "validation_run_id": run.id,
        "total_checks": run.total_checks,
        "passed_checks": run.passed_checks,
        "issue_count": run.issue_count,
        "issues": [
            {
                "id": i.id,
                "rule_id": i.rule_id,
                "parameter_key": i.parameter_key,
                "severity": i.severity,
                "input_values": i.input_values,
                "expected_criteria": i.expected_criteria,
                "explanation": i.explanation,
                "overridden": i.overridden,
                "override_reason": i.override_reason,
            }
            for i in issues
        ],
    }


@router.get("/projects/{project_id}/validations")
def get_latest_validations(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    run = (
        db.query(ValidationRun)
        .filter(ValidationRun.project_id == project_id)
        .order_by(ValidationRun.created_at.desc())
        .first()
    )
    if not run:
        return {"validation_run_id": None, "issues": []}
    issues = db.query(ValidationIssue).filter(ValidationIssue.validation_run_id == run.id).all()
    return {
        "validation_run_id": run.id,
        "total_checks": run.total_checks,
        "passed_checks": run.passed_checks,
        "issue_count": run.issue_count,
        "issues": [
            {
                "id": i.id,
                "rule_id": i.rule_id,
                "parameter_key": i.parameter_key,
                "severity": i.severity,
                "input_values": i.input_values,
                "expected_criteria": i.expected_criteria,
                "explanation": i.explanation,
                "overridden": i.overridden,
                "override_reason": i.override_reason,
            }
            for i in issues
        ],
    }


class OverrideRequest(BaseModel):
    reason: str


@router.post("/validations/issues/{issue_id}/override")
def override_validation_issue(
    issue_id: int,
    payload: OverrideRequest,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer"])),
    db: Session = Depends(get_db),
):
    issue = db.query(ValidationIssue).filter(ValidationIssue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Validation issue not found")
    verify_project_access(db, issue.project_id, current_user)
    issue.overridden = True
    issue.override_reason = payload.reason
    issue.overridden_by_id = current_user.id
    db.add(
        AuditEvent(
            project_id=issue.project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="VALIDATION_OVERRIDDEN",
            entity_type="ValidationIssue",
            entity_id=issue.id,
            details=f"Overrode {issue.parameter_key}: {payload.reason}",
        )
    )
    db.commit()
    return {"status": "overridden", "id": issue.id}


class MDSItemPayload(BaseModel):
    parameter_group: str = "Operating Conditions"
    parameter_key: str
    parameter_name: str
    required_value: str
    unit: Optional[str] = None
    criticality: str = "Mandatory"
    comparison_operator: str = "TOLERANCE"
    source_document_id: Optional[int] = None
    source_page: Optional[int] = 1
    engineer_comment: Optional[str] = None


@router.get("/mds/{project_id}/readiness")
def get_mds_readiness(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import Document

    verify_project_access(db, project_id, current_user)
    docs = db.query(Document).filter(Document.project_id == project_id).all()
    has_pds = any(d.category == "Process Data Sheet" for d in docs)
    unresolved_conflicts = (
        db.query(ValidationIssue)
        .filter(
            ValidationIssue.project_id == project_id,
            ValidationIssue.severity == "Conflict",
            ValidationIssue.overridden.is_(False),
        )
        .count()
    )
    approved_params = (
        db.query(ExtractedParameter)
        .filter(
            ExtractedParameter.project_id == project_id,
            ExtractedParameter.review_status.in_(["Approved", "Engineer Verified"]),
        )
        .count()
    )
    return {
        "has_pds": has_pds,
        "unresolved_conflicts": unresolved_conflicts,
        "approved_parameters": approved_params,
        "ready": has_pds and unresolved_conflicts == 0,
    }


@router.post("/mds/{project_id}/generate")
def generate_mds_from_extractions(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import Document

    verify_project_access(db, project_id, current_user)
    source_doc_ids = [
        d.id
        for d in db.query(Document)
        .filter(
            Document.project_id == project_id,
            Document.category != "Vendor Technical Offer",
        )
        .all()
    ]
    approved_only = (
        db.query(ExtractedParameter)
        .filter(
            ExtractedParameter.project_id == project_id,
            ExtractedParameter.document_id.in_(source_doc_ids) if source_doc_ids else True,
            ExtractedParameter.review_status.in_(["Approved", "Engineer Verified"]),
        )
        .all()
    )
    params = approved_only or (
        db.query(ExtractedParameter)
        .filter(
            ExtractedParameter.project_id == project_id,
            ExtractedParameter.document_id.in_(source_doc_ids) if source_doc_ids else True,
        )
        .all()
    )
    if not params:
        raise HTTPException(status_code=400, detail="No extracted parameters found for project")

    latest = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    next_ver = (latest.version_number + 1) if latest else 1
    mds_ver = MDSVersion(
        project_id=project_id,
        version_number=next_ver,
        status="Draft",
        created_by_id=current_user.id,
    )
    db.add(mds_ver)
    db.flush()

    from app.services.tbe import DOCUMENT_CONTROL_KEYS

    seen_keys = set()
    for p in params:
        if p.parameter_key in seen_keys:
            continue
        seen_keys.add(p.parameter_key)
        ev = db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id == p.id).first()
        is_doc_ctrl = p.parameter_key in DOCUMENT_CONTROL_KEYS
        if is_doc_ctrl:
            group = "Document Control & Identification"
        elif "material" in p.parameter_key or "seal" in p.parameter_key:
            group = "Materials & Construction"
        else:
            group = "Operating Conditions"

        if "illustrative" in (p.notes or "").lower() or "illustrative" in (p.value or "").lower() or p.parameter_key == "quantity":
            crit = "Illustrative"
        elif is_doc_ctrl:
            crit = "Informational"
        else:
            crit = "Mandatory"

        if p.parameter_key in ("minimum_efficiency", "npsh_available"):
            op = "MINIMUM_VALUE"
        elif p.parameter_key in ("casing_material", "impeller_material"):
            op = "MATERIAL_EQUIVALENCE"
        elif p.numeric_value is not None:
            op = "TOLERANCE"
        else:
            op = "TEXT_MATCH"

        db.add(
            MDSItem(
                mds_version_id=mds_ver.id,
                project_id=project_id,
                parameter_group=group,
                parameter_key=p.parameter_key,
                parameter_name=p.parameter_name,
                required_value=p.value,
                unit=p.original_unit,
                normalized_value=p.normalized_value,
                normalized_unit=p.normalized_unit,
                criticality=crit,
                comparison_operator=op,
                source_document_id=p.document_id,
                source_page=ev.page_number if ev else 1,
                approved=False,
            )
        )

    db.commit()
    return {"mds_version_id": mds_ver.id, "version_number": next_ver, "status": "Draft"}


@router.get("/mds/{project_id}")
def get_mds(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    versions = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .all()
    )
    if not versions:
        return {"versions": [], "active_version": None, "items": []}

    active = versions[0]
    items = db.query(MDSItem).filter(MDSItem.mds_version_id == active.id).all()
    return {
        "versions": [
            {"id": v.id, "version_number": v.version_number, "status": v.status, "created_at": v.created_at.isoformat()}
            for v in versions
        ],
        "active_version": {"id": active.id, "version_number": active.version_number, "status": active.status},
        "items": [
            {
                "id": i.id,
                "parameter_group": i.parameter_group,
                "parameter_key": i.parameter_key,
                "parameter_name": i.parameter_name,
                "required_value": i.required_value,
                "unit": i.unit,
                "normalized_value": i.normalized_value,
                "normalized_unit": i.normalized_unit,
                "criticality": i.criticality,
                "comparison_operator": i.comparison_operator,
                "source_document_id": i.source_document_id,
                "source_page": i.source_page,
                "approved": i.approved,
                "engineer_comment": i.engineer_comment,
            }
            for i in items
        ],
    }


@router.put("/mds/{project_id}/items")
def save_mds_items(
    project_id: int,
    items: List[MDSItemPayload],
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer"])),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    active = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    if not active or active.status == "Locked":
        next_ver = (active.version_number + 1) if active else 1
        active = MDSVersion(project_id=project_id, version_number=next_ver, status="Draft", created_by_id=current_user.id)
        db.add(active)
        db.flush()
    else:
        db.query(MDSItem).filter(MDSItem.mds_version_id == active.id).delete()

    for item in items:
        norm_val, norm_unit = normalize_unit(item.required_value, item.unit, parameter_key=item.parameter_key)
        db.add(
            MDSItem(
                mds_version_id=active.id,
                project_id=project_id,
                parameter_group=item.parameter_group,
                parameter_key=item.parameter_key,
                parameter_name=item.parameter_name,
                required_value=item.required_value,
                unit=item.unit,
                normalized_value=norm_val,
                normalized_unit=norm_unit,
                criticality=item.criticality,
                comparison_operator=item.comparison_operator,
                source_document_id=item.source_document_id,
                source_page=item.source_page or 1,
                approved=False,
                engineer_comment=item.engineer_comment,
            )
        )
    db.commit()
    return {"mds_version_id": active.id, "version_number": active.version_number}


@router.get("/mds/{project_id}/export/csv")
def export_mds_csv(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import csv
    import io
    from fastapi.responses import StreamingResponse
    from app.models import Document

    verify_project_access(db, project_id, current_user)
    ver = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="No MDS version found")

    items = db.query(MDSItem).filter(MDSItem.mds_version_id == ver.id).all()
    docs = {d.id: d.filename for d in db.query(Document).filter(Document.project_id == project_id).all()}
    ext_params = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).all()
    ext_by_key = {p.parameter_key: p for p in ext_params}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Group",
        "Parameter",
        "Required Value",
        "Unit",
        "Normalized Value",
        "Normalized Unit",
        "Source Document",
        "Source Page",
        "Source Evidence",
        "Confidence",
        "Criticality",
        "Review Status",
        "Engineer Remarks",
    ])
    for i in items:
        ep = ext_by_key.get(i.parameter_key)
        ev = db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id == ep.id).first() if ep else None
        norm_val, norm_unit = normalize_unit(i.required_value, i.unit, parameter_key=i.parameter_key)
        writer.writerow([
            i.parameter_group,
            i.parameter_name,
            i.required_value,
            i.unit or "",
            norm_val if norm_val is not None else "",
            norm_unit or "",
            docs.get(i.source_document_id, "") if i.source_document_id else "",
            i.source_page or "",
            ev.snippet if ev and ev.snippet else "",
            f"{int(ep.confidence_score * 100)}%" if ep else "",
            i.criticality,
            "Approved" if i.approved else (ep.review_status if ep else "Draft"),
            i.engineer_comment or (ep.notes if ep and ep.notes else ""),
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="engiai-mds-project-{project_id}.csv"'},
    )


@router.post("/mds/{project_id}/approve")
def approve_mds_version(
    project_id: int,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Reviewer"])),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    active = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    if not active:
        raise HTTPException(status_code=404, detail="No MDS version found")

    items = db.query(MDSItem).filter(MDSItem.mds_version_id == active.id).all()
    for item in items:
        item.approved = True
    active.status = "Locked"

    db.add(
        ApprovalRecord(
            project_id=project_id,
            entity_type="MDSVersion",
            entity_id=active.id,
            decision="Approved",
            approver_id=current_user.id,
            approver_name=current_user.full_name,
            approver_role=current_user.role_name,
            comments=f"MDS v{active.version_number} approved and locked for procurement.",
        )
    )
    db.add(
        AuditEvent(
            project_id=project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="MDS_APPROVED",
            entity_type="MDSVersion",
            entity_id=active.id,
            details=f"Approved MDS v{active.version_number} ({len(items)} fields)",
        )
    )
    db.commit()
    return {"status": "Locked", "version_number": active.version_number}
