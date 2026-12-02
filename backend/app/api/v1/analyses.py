"""Saved Analyses / Project History endpoints (list, reopen, delete including storage cleanup)."""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles, verify_project_access
from app.models import (
    ApprovalRecord,
    AuditEvent,
    ClarificationQuestion,
    ComparisonRun,
    ComplianceResult,
    DeviationRegister,
    Document,
    DocumentPage,
    DocumentVersion,
    Equipment,
    ExtractedParameter,
    MDSItem,
    MDSVersion,
    ParameterEvidence,
    ProcessingJob,
    Project,
    ProjectMember,
    ScoringProfile,
    TBEReport,
    User,
    ValidationIssue,
    ValidationRun,
    Vendor,
    VendorOffer,
    VendorParameter,
)
from app.services.storage import delete_stored_file, object_exists

router = APIRouter(prefix="/analyses", tags=["Saved Analyses & History"])


@router.get("")
def list_saved_analyses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Project)
    if current_user.organization_id is not None:
        q = q.filter(Project.organization_id == current_user.organization_id)
    projects = q.order_by(Project.created_at.desc()).all()

    out = []
    for p in projects:
        docs = db.query(Document).filter(Document.project_id == p.id).order_by(Document.created_at.asc()).all()
        ext_cnt = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == p.id).count()
        mds = (
            db.query(MDSVersion)
            .filter(MDSVersion.project_id == p.id)
            .order_by(MDSVersion.version_number.desc())
            .first()
        )
        comp = (
            db.query(ComparisonRun)
            .filter(ComparisonRun.project_id == p.id)
            .order_by(ComparisonRun.created_at.desc())
            .first()
        )
        if comp:
            analysis_status = "TBE Evaluated"
        elif mds and mds.status == "Locked":
            analysis_status = "MDS Approved"
        elif ext_cnt > 0:
            analysis_status = "Reviewed / Extracted"
        elif docs:
            analysis_status = "Uploaded"
        else:
            analysis_status = "Empty Project"

        reports = []
        if ext_cnt > 0:
            reports.extend(["extracted_data", "validation"])
        if mds:
            reports.append("mds")
        if comp:
            reports.extend(["tbe", "deviations", "clarifications", "complete"])

        out.append({
            "project_id": p.id,
            "code": p.code,
            "name": p.name,
            "equipment_type": p.equipment_type,
            "applicable_code": p.applicable_code,
            "analysis_status": analysis_status,
            "created_at": p.created_at.isoformat(),
            "parameter_count": ext_cnt,
            "mds_version": mds.version_number if mds else None,
            "mds_status": mds.status if mds else None,
            "has_tbe": comp is not None,
            "available_reports": reports,
            "documents": [
                {
                    "id": d.id,
                    "filename": d.filename,
                    "category": d.category,
                    "processing_status": d.processing_status,
                    "storage_backend": d.storage_backend or "local",
                    "file_available": (
                        bool(d.object_key)
                        if d.storage_backend in ("supabase_s3", "supabase_rest")
                        else bool(d.storage_path and os.path.exists(d.storage_path))
                    ),
                }
                for d in docs
            ],
        })
    return out


@router.get("/{project_id}")
def reopen_saved_analysis(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = verify_project_access(db, project_id, current_user)
    docs = db.query(Document).filter(Document.project_id == project_id).all()
    mds = (
        db.query(MDSVersion)
        .filter(MDSVersion.project_id == project_id)
        .order_by(MDSVersion.version_number.desc())
        .first()
    )
    comp = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.project_id == project_id)
        .order_by(ComparisonRun.created_at.desc())
        .first()
    )
    return {
        "project": {
            "id": proj.id,
            "code": proj.code,
            "name": proj.name,
            "equipment_type": proj.equipment_type,
            "applicable_code": proj.applicable_code,
            "created_at": proj.created_at.isoformat(),
        },
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "category": d.category,
                "processing_status": d.processing_status,
                "storage_backend": d.storage_backend or "local",
                "file_available": object_exists(d.storage_backend, d.storage_bucket, d.object_key, d.storage_path),
            }
            for d in docs
        ],
        "mds_status": mds.status if mds else None,
        "mds_version": mds.version_number if mds else None,
        "has_tbe": comp is not None,
    }


@router.delete("/{project_id}")
def delete_saved_analysis(
    project_id: int,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer", "Procurement Officer"])),
    db: Session = Depends(get_db),
):
    proj = verify_project_access(db, project_id, current_user)

    docs = db.query(Document).filter(Document.project_id == project_id).all()
    doc_ids = [d.id for d in docs]
    versions = (
        db.query(DocumentVersion).filter(DocumentVersion.document_id.in_(doc_ids)).all()
        if doc_ids
        else []
    )
    stored_objects = [(d.storage_backend, d.storage_bucket, d.object_key, d.storage_path) for d in docs] + [
        (v.storage_backend, v.storage_bucket, v.object_key, v.storage_path) for v in versions
    ]

    # Delete child rows in FK-safe order
    param_ids = [
        p.id for p in db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).all()
    ]
    if param_ids:
        db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id.in_(param_ids)).delete(synchronize_session=False)
    db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).delete(synchronize_session=False)

    if doc_ids:
        db.query(DocumentPage).filter(DocumentPage.document_id.in_(doc_ids)).delete(synchronize_session=False)
        db.query(DocumentVersion).filter(DocumentVersion.document_id.in_(doc_ids)).delete(synchronize_session=False)
    db.query(ProcessingJob).filter(ProcessingJob.project_id == project_id).delete(synchronize_session=False)

    db.query(ComplianceResult).filter(ComplianceResult.project_id == project_id).delete(synchronize_session=False)
    db.query(DeviationRegister).filter(DeviationRegister.project_id == project_id).delete(synchronize_session=False)
    db.query(TBEReport).filter(TBEReport.project_id == project_id).delete(synchronize_session=False)
    db.query(ComparisonRun).filter(ComparisonRun.project_id == project_id).delete(synchronize_session=False)
    db.query(ClarificationQuestion).filter(ClarificationQuestion.project_id == project_id).delete(synchronize_session=False)

    offer_ids = [o.id for o in db.query(VendorOffer).filter(VendorOffer.project_id == project_id).all()]
    if offer_ids:
        db.query(VendorParameter).filter(VendorParameter.vendor_offer_id.in_(offer_ids)).delete(synchronize_session=False)
    db.query(VendorOffer).filter(VendorOffer.project_id == project_id).delete(synchronize_session=False)

    db.query(Document).filter(Document.project_id == project_id).delete(synchronize_session=False)
    db.query(Vendor).filter(Vendor.project_id == project_id).delete(synchronize_session=False)
    db.query(ScoringProfile).filter(ScoringProfile.project_id == project_id).delete(synchronize_session=False)

    db.query(ValidationIssue).filter(ValidationIssue.project_id == project_id).delete(synchronize_session=False)
    db.query(ValidationRun).filter(ValidationRun.project_id == project_id).delete(synchronize_session=False)

    db.query(MDSItem).filter(MDSItem.project_id == project_id).delete(synchronize_session=False)
    db.query(ApprovalRecord).filter(ApprovalRecord.project_id == project_id).delete(synchronize_session=False)
    db.query(MDSVersion).filter(MDSVersion.project_id == project_id).delete(synchronize_session=False)

    db.query(Equipment).filter(Equipment.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectMember).filter(ProjectMember.project_id == project_id).delete(synchronize_session=False)
    db.query(AuditEvent).filter(AuditEvent.project_id == project_id).delete(synchronize_session=False)

    db.delete(proj)
    db.commit()

    for b, bkt, k, p in stored_objects:
        delete_stored_file(b, bkt, k, p)

    return {"deleted": True, "project_id": project_id}
