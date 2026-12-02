"""Stateless Temporary Analysis endpoints & explicit Save Analysis persistence."""
import hashlib
import json
import os
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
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
    ExtractedParameter,
    MDSItem,
    MDSVersion,
    ParameterEvidence,
    Project,
    ProjectMember,
    ScoringProfile,
    User,
    ValidationIssue,
    ValidationRun,
    Vendor,
    VendorOffer,
    VendorParameter,
)
from app.services.analysis_engine import (
    build_draft_mds_items,
    decode_file_b64,
    encode_file_b64,
    evaluate_temporary_vendors,
    parse_uploaded_document_in_memory,
    validate_in_memory_parameters,
)
from app.services.pdf_reports import generate_temporary_engineering_pdf
from app.services.storage import StorageError, build_object_key, delete_stored_file, upload_file_bytes
from app.services.units import normalize_unit

router = APIRouter(prefix="/temporary", tags=["Temporary & Dual-Mode Analysis"])
settings = get_settings()


@router.post("/extract")
async def temporary_extract_documents(
    files: List[UploadFile] = File(...),
    categories_json: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """
    Temporary Mode: Parse and extract engineering data strictly in temporary storage/memory.
    Does NOT persist anything to PostgreSQL, local disk, or Supabase Storage.
    """
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one engineering document.")

    cat_map: Dict[str, str] = {}
    if categories_json:
        try:
            cat_map = json.loads(categories_json)
        except Exception:
            cat_map = {}

    parsed_docs = []
    all_extracted: List[Dict[str, Any]] = []
    template_fields: List[Dict[str, str]] = []

    for f in files:
        safe_name = os.path.basename(f.filename or "upload.pdf")
        ext = os.path.splitext(safe_name.lower())[1]
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported file extension '{ext}' for {safe_name}")
        content = await f.read()
        if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(status_code=413, detail=f"File '{safe_name}' exceeds 25 MB limit")

        cat_override = cat_map.get(safe_name)
        parsed = parse_uploaded_document_in_memory(safe_name, content, category_override=cat_override)
        all_extracted.extend(parsed["extracted"])
        if parsed["template_fields"] and not template_fields:
            template_fields = parsed["template_fields"]

        parsed_docs.append({
            "filename": safe_name,
            "category": parsed["category"],
            "vendor_name": parsed["vendor_name"],
            "mime_type": f.content_type or "application/octet-stream",
            "file_size": parsed["file_size"],
            "page_count": parsed["page_count"],
            "status": parsed["status"],
            "error": parsed["error"],
            "pages": parsed["pages"],
            "content_b64": encode_file_b64(content),
        })

    all_extracted, val_issues = validate_in_memory_parameters(all_extracted)
    mds_items = build_draft_mds_items(all_extracted, template_fields=template_fields or None)

    return {
        "mode": "temporary",
        "retained": False,
        "notice": (
            "Temporary Analysis Mode: Uploaded files and results are NOT saved to persistent storage or database. "
            "Download your reports before leaving, or click 'Save Analysis' to store them."
        ),
        "documents": parsed_docs,
        "extracted": all_extracted,
        "validation_issues": val_issues,
        "template_fields": template_fields,
        "mds_items": mds_items,
    }


class MDSDraftRequest(BaseModel):
    extracted: List[Dict[str, Any]]
    template_fields: Optional[List[Dict[str, str]]] = None


@router.post("/mds-draft")
def rebuild_temporary_mds_draft(
    payload: MDSDraftRequest,
    current_user: User = Depends(get_current_user),
):
    updated_ext, val_issues = validate_in_memory_parameters(payload.extracted)
    mds_items = build_draft_mds_items(updated_ext, template_fields=payload.template_fields)
    return {
        "extracted": updated_ext,
        "validation_issues": val_issues,
        "mds_items": mds_items,
    }


@router.post("/evaluate-vendors")
async def temporary_evaluate_vendors(
    mds_items_json: str = Form(...),
    mds_approved: bool = Form(...),
    scoring_config_json: Optional[str] = Form(None),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
):
    if not mds_approved:
        raise HTTPException(
            status_code=400,
            detail="MDS must be reviewed and approved by an engineer before uploading/evaluating vendor offers.",
        )
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one vendor offer document.")

    try:
        mds_items = json.loads(mds_items_json)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid mds_items_json payload") from exc

    scoring_config = {}
    if scoring_config_json:
        try:
            scoring_config = json.loads(scoring_config_json)
        except Exception:
            scoring_config = {}

    vendor_docs = []
    vendor_saved_docs = []
    for f in files:
        safe_name = os.path.basename(f.filename or "vendor_offer.pdf")
        ext = os.path.splitext(safe_name.lower())[1]
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported file extension '{ext}' for {safe_name}")
        content = await f.read()
        if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(status_code=413, detail=f"File '{safe_name}' exceeds 25 MB limit")

        parsed = parse_uploaded_document_in_memory(
            safe_name,
            content,
            category_override="Vendor Technical Offer",
        )
        if not parsed.get("vendor_name"):
            parsed["vendor_name"] = os.path.splitext(safe_name)[0].replace("_", " ").replace("-", " ").title()[:40]
        vendor_docs.append(parsed)
        vendor_saved_docs.append({
            "filename": safe_name,
            "category": "Vendor Technical Offer",
            "vendor_name": parsed["vendor_name"],
            "mime_type": f.content_type or "application/octet-stream",
            "file_size": parsed["file_size"],
            "page_count": parsed["page_count"],
            "status": parsed["status"],
            "error": parsed["error"],
            "pages": parsed["pages"],
            "extracted": parsed["extracted"],
            "content_b64": encode_file_b64(content),
        })

    tbe = evaluate_temporary_vendors(mds_items, vendor_docs, scoring_config=scoring_config)
    return {
        "mode": "temporary",
        "retained": False,
        "vendor_documents": vendor_saved_docs,
        "tbe": tbe,
    }


class TemporaryReportRequest(BaseModel):
    report_type: str = "complete"
    session: Dict[str, Any]


@router.post("/report/pdf")
def generate_temporary_pdf_report(
    payload: TemporaryReportRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        pdf_bytes = generate_temporary_engineering_pdf(payload.session, payload.report_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="engiai-temp-{payload.report_type}.pdf"'},
    )


class SaveAnalysisRequest(BaseModel):
    project_code: Optional[str] = None
    project_name: str
    equipment_type: str = "Centrifugal Pump"
    applicable_code: str = "API 610 (Configurable)"
    documents: List[Dict[str, Any]] = []
    vendor_documents: List[Dict[str, Any]] = []
    extracted: List[Dict[str, Any]] = []
    validation_issues: List[Dict[str, Any]] = []
    mds_items: List[Dict[str, Any]] = []
    mds_approved: bool = False
    tbe: Optional[Dict[str, Any]] = None
    scoring_config: Optional[Dict[str, Any]] = None


@router.post("/save")
def save_temporary_analysis(
    payload: SaveAnalysisRequest,
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer", "Mechanical Engineer", "Procurement Officer"])),
    db: Session = Depends(get_db),
):
    """
    Explicitly persist a Temporary Analysis session (documents, extracted parameters,
    validation findings, MDS, vendor evaluation, and reports) into PostgreSQL and modular storage.
    """
    code = (payload.project_code or f"SAV-{int(time.time())}").strip()
    if db.query(Project).filter(Project.code == code).first():
        code = f"{code}-{int(time.time() * 1000) % 10000}"

    uploaded_objects = []
    try:
        proj = Project(
            organization_id=current_user.organization_id,
            code=code,
            name=payload.project_name.strip() or f"Centrifugal Pump Analysis ({code})",
            description="Saved EngiAI 3.0 Centrifugal Pump PDS-to-MDS & TBE Analysis",
            equipment_type=payload.equipment_type,
            applicable_code=payload.applicable_code,
            created_by_id=current_user.id,
        )
        db.add(proj)
        db.flush()

        db.add(
            ProjectMember(
                project_id=proj.id,
                user_id=current_user.id,
                project_role=current_user.role_name,
            )
        )

        # Save source + vendor documents
        doc_by_filename: Dict[str, Document] = {}
        vendor_by_name: Dict[str, Vendor] = {}

        all_docs = list(payload.documents) + list(payload.vendor_documents)
        for d in all_docs:
            fname = os.path.basename(d.get("filename") or "document.pdf")
            ext = os.path.splitext(fname.lower())[1] or ".bin"
            raw_b64 = d.get("content_b64")
            if not raw_b64:
                continue
            raw_bytes = decode_file_b64(raw_b64)
            sha256 = hashlib.sha256(raw_bytes).hexdigest()
            obj_key = build_object_key(proj.id, ext)
            stored = upload_file_bytes(obj_key, raw_bytes, d.get("mime_type"))
            uploaded_objects.append((stored["storage_backend"], stored["storage_bucket"], stored["object_key"], stored["storage_path"]))

            v_id = None
            if d.get("category") == "Vendor Technical Offer":
                vname = (d.get("vendor_name") or os.path.splitext(fname)[0]).strip()
                if vname not in vendor_by_name:
                    v_row = Vendor(project_id=proj.id, name=vname)
                    db.add(v_row)
                    db.flush()
                    vendor_by_name[vname] = v_row
                v_id = vendor_by_name[vname].id

            doc_row = Document(
                project_id=proj.id,
                filename=fname,
                category=d.get("category") or "Supporting Document",
                mime_type=d.get("mime_type"),
                file_size=len(raw_bytes),
                sha256_hash=sha256,
                storage_backend=stored["storage_backend"],
                storage_bucket=stored["storage_bucket"],
                object_key=stored["object_key"],
                storage_path=stored["storage_path"] or "",
                vendor_id=v_id,
                processing_status=d.get("status") or "Completed",
                page_count=int(d.get("page_count") or 1),
                uploaded_by_id=current_user.id,
            )
            db.add(doc_row)
            db.flush()
            doc_by_filename[fname] = doc_row

            db.add(
                DocumentVersion(
                    document_id=doc_row.id,
                    version_number=1,
                    sha256_hash=sha256,
                    storage_backend=stored["storage_backend"],
                    storage_bucket=stored["storage_bucket"],
                    object_key=stored["object_key"],
                    storage_path=stored["storage_path"] or "",
                )
            )
            for pg in d.get("pages") or []:
                db.add(
                    DocumentPage(
                        document_id=doc_row.id,
                        page_number=int(pg.get("page_number") or 1),
                        sheet_name=pg.get("sheet_name"),
                        raw_text=pg.get("raw_text"),
                        tables_json=pg.get("tables_json"),
                    )
                )

            if d.get("category") == "Vendor Technical Offer" and v_id is not None:
                offer = VendorOffer(
                    project_id=proj.id,
                    vendor_id=v_id,
                    document_id=doc_row.id,
                    version_number=1,
                )
                db.add(offer)
                db.flush()
                for vp in d.get("extracted") or []:
                    db.add(
                        VendorParameter(
                            vendor_offer_id=offer.id,
                            parameter_key=vp["parameter_key"],
                            parameter_name=vp["parameter_name"],
                            offered_value=str(vp["value"]),
                            unit=vp.get("original_unit"),
                            normalized_value=vp.get("normalized_value"),
                            normalized_unit=vp.get("normalized_unit"),
                            source_page=int(vp.get("page_number") or 1),
                            confidence_score=float(vp.get("confidence_score") or 0.85),
                        )
                    )

        # Save extracted parameters & evidence
        for p in payload.extracted:
            doc_row = doc_by_filename.get(p.get("document_filename") or "")
            if not doc_row and doc_by_filename:
                doc_row = next(iter(doc_by_filename.values()))
            if not doc_row:
                continue
            ep = ExtractedParameter(
                project_id=proj.id,
                document_id=doc_row.id,
                parameter_key=p["parameter_key"],
                parameter_name=p["parameter_name"],
                value=str(p["value"]),
                numeric_value=p.get("numeric_value"),
                original_value=str(p.get("original_value") or p["value"]),
                original_unit=p.get("original_unit"),
                normalized_value=p.get("normalized_value"),
                normalized_unit=p.get("normalized_unit"),
                notes=p.get("notes"),
                extraction_method=p.get("extraction_method") or "table_parser",
                confidence_score=float(p.get("confidence_score") or 0.85),
                validation_status=p.get("validation_status") or "Valid",
                review_status=p.get("review_status") or "AI Extracted",
                engineer_comment=p.get("engineer_comment"),
            )
            db.add(ep)
            db.flush()
            db.add(
                ParameterEvidence(
                    parameter_id=ep.id,
                    document_id=doc_row.id,
                    page_number=int(p.get("page_number") or 1),
                    sheet_name=p.get("sheet_name"),
                    cell_reference=p.get("cell_reference"),
                    section_name=p.get("section_name"),
                    bbox_json=p.get("bbox_json"),
                    snippet=p.get("snippet"),
                )
            )

        # Validation run + issues
        vrun = ValidationRun(
            project_id=proj.id,
            triggered_by_id=current_user.id,
            total_checks=max(len(payload.validation_issues), len(payload.extracted)),
            issue_count=len(payload.validation_issues),
            passed_checks=max(0, len(payload.extracted) - len(payload.validation_issues)),
        )
        db.add(vrun)
        db.flush()
        for vi in payload.validation_issues:
            db.add(
                ValidationIssue(
                    validation_run_id=vrun.id,
                    project_id=proj.id,
                    rule_id=vi.get("rule_id") or "RULE_SAVED",
                    parameter_key=vi["parameter_key"],
                    severity=vi.get("severity") or "Missing",
                    input_values=vi.get("input_values"),
                    expected_criteria=vi.get("expected_criteria"),
                    explanation=vi.get("explanation") or "",
                    overridden=bool(vi.get("overridden", False)),
                )
            )

        # MDS version + items + optional approval
        mds_ver = None
        if payload.mds_items:
            mds_ver = MDSVersion(
                project_id=proj.id,
                version_number=1,
                status="Locked" if payload.mds_approved else "Draft",
                created_by_id=current_user.id,
            )
            db.add(mds_ver)
            db.flush()
            for m in payload.mds_items:
                src_doc = doc_by_filename.get(m.get("source_document") or "")
                nv, nu = normalize_unit(str(m.get("required_value", "")), m.get("unit"), parameter_key=m.get("parameter_key"))
                db.add(
                    MDSItem(
                        mds_version_id=mds_ver.id,
                        project_id=proj.id,
                        parameter_group=m.get("parameter_group") or "Operating Conditions",
                        parameter_key=m["parameter_key"],
                        parameter_name=m["parameter_name"],
                        required_value=str(m["required_value"]),
                        unit=m.get("unit"),
                        normalized_value=nv,
                        normalized_unit=nu,
                        criticality=m.get("criticality") or "Mandatory",
                        comparison_operator=m.get("comparison_operator") or "TOLERANCE",
                        source_document_id=src_doc.id if src_doc else None,
                        source_page=int(m.get("source_page") or 1),
                        approved=bool(payload.mds_approved or m.get("approved")),
                        engineer_comment=m.get("engineer_comment"),
                    )
                )
            if payload.mds_approved:
                db.add(
                    ApprovalRecord(
                        project_id=proj.id,
                        entity_type="MDSVersion",
                        entity_id=mds_ver.id,
                        decision="Approved",
                        approver_id=current_user.id,
                        approver_name=current_user.full_name,
                        approver_role=current_user.role_name,
                        comments="Approved during guided workflow before Save Analysis.",
                    )
                )

        # TBE comparison + deviations + clarifications
        if payload.tbe and mds_ver is not None:
            sc = payload.scoring_config or {}
            profile = ScoringProfile(
                project_id=proj.id,
                mandatory_weight=float(sc.get("mandatory_weight", 3.0)),
                desired_weight=float(sc.get("desired_weight", 2.0)),
                optional_weight=float(sc.get("optional_weight", 1.0)),
                numeric_tolerance_pct=float(sc.get("numeric_tolerance_pct", 2.0)),
                npsh_margin_min=float(sc.get("npsh_margin_min", 0.5)),
            )
            db.add(profile)
            db.flush()

            crun = ComparisonRun(
                project_id=proj.id,
                mds_version_id=mds_ver.id,
                scoring_profile_id=profile.id,
                summary_json={"ranking": payload.tbe.get("ranking") or []},
            )
            db.add(crun)
            db.flush()

            for cr in payload.tbe.get("results") or []:
                v_row = vendor_by_name.get(cr["vendor_name"])
                if not v_row:
                    continue
                db.add(
                    ComplianceResult(
                        comparison_run_id=crun.id,
                        project_id=proj.id,
                        vendor_id=v_row.id,
                        vendor_name=cr["vendor_name"],
                        parameter_key=cr["parameter_key"],
                        parameter_name=cr["parameter_name"],
                        required_value=cr["required_value"],
                        offered_value=cr.get("offered_value"),
                        criticality=cr.get("criticality") or "Mandatory",
                        category=cr.get("category") or "Technical",
                        status=cr["status"],
                        deviation_type=cr.get("deviation_type"),
                        undeclared_deviation=bool(cr.get("undeclared_deviation", False)),
                        score_awarded=float(cr.get("score_awarded") or 0.0),
                        deducted_points=float(cr.get("deducted_points") or 0.0),
                        max_score=float(cr.get("max_score") or 0.0),
                        source_reference=cr.get("source_reference"),
                        explanation=cr.get("explanation"),
                    )
                )
            for dv in payload.tbe.get("deviations") or []:
                db.add(
                    DeviationRegister(
                        comparison_run_id=crun.id,
                        project_id=proj.id,
                        vendor_name=dv["vendor_name"],
                        parameter_name=dv["parameter_name"],
                        severity=dv.get("severity") or "Minor",
                        description=dv["description"],
                    )
                )
            for cl in payload.tbe.get("clarifications") or []:
                db.add(
                    ClarificationQuestion(
                        project_id=proj.id,
                        vendor_name=cl["vendor_name"],
                        parameter_name=cl["parameter_name"],
                        original_requirement=cl["original_requirement"],
                        submitted_value=cl.get("submitted_value"),
                        issue_description=cl["issue_description"],
                        evidence_reference=cl.get("evidence_reference"),
                        clarification_type=cl.get("clarification_type") or "Technical",
                        suggested_question=cl["suggested_question"],
                        review_status=cl.get("review_status") or "Draft",
                    )
                )

        db.add(
            AuditEvent(
                project_id=proj.id,
                actor_id=current_user.id,
                actor_email=current_user.email,
                actor_role=current_user.role_name,
                action="ANALYSIS_SAVED",
                entity_type="Project",
                entity_id=proj.id,
                details=f"Saved complete engineering analysis '{proj.name}' ({len(doc_by_filename)} files)",
            )
        )
        db.commit()
        return {"saved": True, "project_id": proj.id, "code": proj.code, "name": proj.name}
    except StorageError as exc:
        db.rollback()
        for b, bkt, k, p in uploaded_objects:
            delete_stored_file(b, bkt, k, p)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        for b, bkt, k, p in uploaded_objects:
            delete_stored_file(b, bkt, k, p)
        raise HTTPException(status_code=500, detail=f"Failed to save analysis: {str(exc)}") from exc
