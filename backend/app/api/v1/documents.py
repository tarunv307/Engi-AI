import hashlib
import os
import uuid
from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.security import get_current_user, verify_project_access
from app.models import (
    AuditEvent,
    Document,
    DocumentPage,
    DocumentVersion,
    ExtractedParameter,
    ParameterEvidence,
    ProcessingJob,
    Project,
    User,
    Vendor,
    VendorOffer,
    VendorParameter,
)
from app.services.extraction import classify_document, parse_document_pages
from app.services.pipeline import execute_document_pipeline
from app.services.storage import (
    StorageError,
    build_object_key,
    delete_stored_file,
    download_file_bytes,
    materialize_temp_file,
    object_exists,
    upload_file_bytes,
)
from app.services.units import normalize_unit

router = APIRouter(tags=["Documents & Extraction"])
settings = get_settings()


def _run_background_pipeline(document_id: int, job_id: str):
    db = SessionLocal()
    try:
        execute_document_pipeline(db, document_id=document_id, job_id=job_id)
    finally:
        db.close()


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    project_id: int = Form(...),
    category: str = Form("Auto"),
    vendor_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = verify_project_access(db, project_id, current_user)

    safe_name = os.path.basename(file.filename or "upload.pdf")
    ext = os.path.splitext(safe_name.lower())[1]
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file extension '{ext}'")

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 25 MB limit")

    sha256 = hashlib.sha256(content).hexdigest()
    existing = (
        db.query(Document)
        .filter(
            Document.project_id == project_id,
            Document.sha256_hash == sha256,
        )
        .first()
    )
    if existing:
        if object_exists(
            existing.storage_backend,
            existing.storage_bucket,
            existing.object_key,
            existing.storage_path,
        ):
            return {
                "document_id": existing.id,
                "filename": existing.filename,
                "category": existing.category,
                "file_size": existing.file_size,
                "sha256_hash": existing.sha256_hash,
                "deduplicated": True,
                "processing_status": existing.processing_status,
            }

        # Repair legacy/stale document whose underlying file was lost from ephemeral storage
        repaired_key = build_object_key(project_id, ext)
        try:
            stored = upload_file_bytes(repaired_key, content, file.content_type)
        except StorageError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        latest_ver = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == existing.id)
            .order_by(DocumentVersion.version_number.desc())
            .first()
        )
        next_ver_num = (latest_ver.version_number + 1) if latest_ver else 1

        existing.storage_backend = stored["storage_backend"]
        existing.storage_bucket = stored["storage_bucket"]
        existing.object_key = stored["object_key"]
        existing.storage_path = stored["storage_path"] or existing.storage_path
        existing.file_size = len(content)
        existing.mime_type = file.content_type or existing.mime_type
        existing.processing_status = "Uploaded"

        db.add(
            DocumentVersion(
                document_id=existing.id,
                version_number=next_ver_num,
                sha256_hash=sha256,
                storage_backend=stored["storage_backend"],
                storage_bucket=stored["storage_bucket"],
                object_key=stored["object_key"],
                storage_path=stored["storage_path"] or existing.storage_path,
            )
        )
        db.add(
            AuditEvent(
                project_id=project_id,
                actor_id=current_user.id,
                actor_email=current_user.email,
                actor_role=current_user.role_name,
                action="DOCUMENT_REPAIRED",
                entity_type="Document",
                entity_id=existing.id,
                details=f"Repaired missing storage object for '{safe_name}' ({stored['storage_backend']})",
            )
        )
        db.commit()
        db.refresh(existing)
        return {
            "document_id": existing.id,
            "filename": existing.filename,
            "category": existing.category,
            "file_size": existing.file_size,
            "sha256_hash": existing.sha256_hash,
            "deduplicated": False,
            "repaired": True,
            "processing_status": existing.processing_status,
        }

    obj_key = build_object_key(project_id, ext)
    try:
        stored = upload_file_bytes(obj_key, content, file.content_type)
    except StorageError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    detected_vendor_name: Optional[str] = None
    resolved_category = category
    if category == "Auto" or not category.strip():
        try:
            with materialize_temp_file(content, safe_name) as preview_path:
                preview_pages = parse_document_pages(preview_path, safe_name)
        except Exception:
            preview_pages = []
        resolved_category, detected_vendor_name = classify_document(safe_name, preview_pages)

    resolved_vendor_id = vendor_id
    if resolved_category == "Vendor Technical Offer" and not resolved_vendor_id and detected_vendor_name:
        vendor = (
            db.query(Vendor)
            .filter(Vendor.project_id == project_id, Vendor.name == detected_vendor_name)
            .first()
        )
        if not vendor:
            vendor = Vendor(project_id=project_id, name=detected_vendor_name)
            db.add(vendor)
            db.flush()
        resolved_vendor_id = vendor.id

    doc = Document(
        project_id=project_id,
        filename=safe_name,
        category=resolved_category,
        mime_type=file.content_type,
        file_size=len(content),
        sha256_hash=sha256,
        storage_backend=stored["storage_backend"],
        storage_bucket=stored["storage_bucket"],
        object_key=stored["object_key"],
        storage_path=stored["storage_path"] or "",
        vendor_id=resolved_vendor_id,
        processing_status="Uploaded",
        uploaded_by_id=current_user.id,
    )
    db.add(doc)
    db.flush()
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_number=1,
            sha256_hash=sha256,
            storage_backend=stored["storage_backend"],
            storage_bucket=stored["storage_bucket"],
            object_key=stored["object_key"],
            storage_path=stored["storage_path"] or "",
        )
    )
    db.add(
        AuditEvent(
            project_id=project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="DOCUMENT_UPLOADED",
            entity_type="Document",
            entity_id=doc.id,
            details=f"Uploaded {resolved_category} '{safe_name}' (SHA-256: {sha256[:12]}...)",
        )
    )
    db.commit()
    db.refresh(doc)

    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "category": doc.category,
        "vendor_name": detected_vendor_name,
        "file_size": doc.file_size,
        "sha256_hash": doc.sha256_hash,
        "deduplicated": False,
        "processing_status": doc.processing_status,
    }


class CategoryUpdate(BaseModel):
    category: str
    vendor_name: Optional[str] = None


@router.patch("/documents/{document_id}/category")
def update_document_category(
    document_id: int,
    payload: CategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_project_access(db, doc.project_id, current_user)
    doc.category = payload.category
    if payload.category == "Vendor Technical Offer":
        vname = (payload.vendor_name or os.path.splitext(doc.filename)[0]).strip()
        vendor = (
            db.query(Vendor)
            .filter(Vendor.project_id == doc.project_id, Vendor.name == vname)
            .first()
        )
        if not vendor:
            vendor = Vendor(project_id=doc.project_id, name=vname)
            db.add(vendor)
            db.flush()
        doc.vendor_id = vendor.id
    db.commit()
    return {"id": doc.id, "category": doc.category, "vendor_id": doc.vendor_id}


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_project_access(db, doc.project_id, current_user)

    versions = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).all()
    objects_to_delete = [(doc.storage_backend, doc.storage_bucket, doc.object_key, doc.storage_path)] + [
        (v.storage_backend, v.storage_bucket, v.object_key, v.storage_path) for v in versions
    ]

    param_ids = [
        p.id for p in db.query(ExtractedParameter).filter(ExtractedParameter.document_id == doc.id).all()
    ]
    if param_ids:
        db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id.in_(param_ids)).delete(synchronize_session=False)
    db.query(ExtractedParameter).filter(ExtractedParameter.document_id == doc.id).delete()
    db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
    db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).delete()
    db.query(ProcessingJob).filter(ProcessingJob.document_id == doc.id).delete()

    offers = db.query(VendorOffer).filter(VendorOffer.document_id == doc.id).all()
    for o in offers:
        db.query(VendorParameter).filter(VendorParameter.vendor_offer_id == o.id).delete()
    db.query(VendorOffer).filter(VendorOffer.document_id == doc.id).delete()

    db.delete(doc)
    db.commit()
    for backend, bucket, key, path in objects_to_delete:
        delete_stored_file(backend, bucket, key, path)
    return {"deleted": True, "id": document_id}


@router.post("/projects/{project_id}/process-all")
def process_all_documents(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    docs = (
        db.query(Document)
        .filter(Document.project_id == project_id)
        .order_by(Document.created_at.asc())
        .all()
    )
    if not docs:
        raise HTTPException(status_code=400, detail="No documents uploaded in this project.")

    results = []
    for doc in docs:
        if doc.processing_status == "Completed":
            ext_count = db.query(ExtractedParameter).filter(ExtractedParameter.document_id == doc.id).count()
            if ext_count > 0:
                results.append({"document_id": doc.id, "filename": doc.filename, "status": "Completed", "extracted_count": ext_count})
                continue

        job_id = uuid.uuid4().hex
        job = ProcessingJob(
            id=job_id,
            project_id=doc.project_id,
            document_id=doc.id,
            status="Queued",
            stage="Queued",
        )
        db.add(job)
        db.commit()
        res = execute_document_pipeline(db, document_id=doc.id, job_id=job_id)
        results.append(
            {
                "document_id": doc.id,
                "filename": doc.filename,
                "job_id": job_id,
                "status": res.get("status"),
                "extracted_count": res.get("extracted_count", 0),
                "error": res.get("error"),
            }
        )

    return {"project_id": project_id, "processed": results}


@router.post("/documents/{document_id}/process", status_code=status.HTTP_202_ACCEPTED)
def process_document(
    document_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_project_access(db, doc.project_id, current_user)

    job_id = uuid.uuid4().hex
    job = ProcessingJob(
        id=job_id,
        project_id=doc.project_id,
        document_id=doc.id,
        status="Queued",
        stage="Queued",
    )
    doc.processing_status = "Queued"
    db.add(job)
    db.commit()

    dispatched = False
    try:
        from app.workers.celery_app import process_document_task
        import redis

        r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.3)
        r.ping()
        process_document_task.delay(doc.id, job_id)
        dispatched = True
    except Exception:
        dispatched = False

    if not dispatched:
        background_tasks.add_task(_run_background_pipeline, doc.id, job_id)

    return {
        "job_id": job_id,
        "document_id": doc.id,
        "status": "Queued",
        "mode": "celery" if dispatched else "background_worker",
    }


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    verify_project_access(db, job.project_id, current_user)
    return {
        "job_id": job.id,
        "document_id": job.document_id,
        "status": job.status,
        "stage": job.stage,
        "error_message": job.error_message,
    }


@router.get("/projects/{project_id}/documents")
def list_documents(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    docs = (
        db.query(Document)
        .filter(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
        .all()
    )
    out = []
    for d in docs:
        ext_count = db.query(ExtractedParameter).filter(ExtractedParameter.document_id == d.id).count()
        latest_job = (
            db.query(ProcessingJob)
            .filter(ProcessingJob.document_id == d.id)
            .order_by(ProcessingJob.created_at.desc())
            .first()
        )
        vendor_name = None
        if d.vendor_id:
            v = db.query(Vendor).filter(Vendor.id == d.vendor_id).first()
            vendor_name = v.name if v else None
        out.append(
            {
                "id": d.id,
                "project_id": d.project_id,
                "filename": d.filename,
                "category": d.category,
                "vendor_name": vendor_name,
                "file_size": d.file_size,
                "sha256_hash": d.sha256_hash,
                "processing_status": d.processing_status,
                "extracted_count": ext_count,
                "error_message": latest_job.error_message if latest_job and latest_job.status == "Failed" else None,
                "page_count": d.page_count,
                "created_at": d.created_at.isoformat(),
            }
        )
    return out


@router.get("/projects/{project_id}/extractions")
def get_project_extractions(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    params = (
        db.query(ExtractedParameter)
        .filter(ExtractedParameter.project_id == project_id)
        .order_by(ExtractedParameter.id.asc())
        .all()
    )
    docs_map = {
        d.id: d for d in db.query(Document).filter(Document.project_id == project_id).all()
    }
    out = []
    for p in params:
        ev = db.query(ParameterEvidence).filter(ParameterEvidence.parameter_id == p.id).first()
        doc = docs_map.get(p.document_id)
        out.append(
            {
                "id": p.id,
                "document_id": p.document_id,
                "document_filename": doc.filename if doc else f"Doc #{p.document_id}",
                "document_category": doc.category if doc else "Unknown",
                "parameter_key": p.parameter_key,
                "parameter_name": p.parameter_name,
                "value": p.value,
                "numeric_value": p.numeric_value,
                "original_value": p.original_value,
                "original_unit": p.original_unit,
                "normalized_value": p.normalized_value,
                "normalized_unit": p.normalized_unit,
                "notes": p.notes,
                "extraction_method": p.extraction_method,
                "confidence_score": p.confidence_score,
                "validation_status": p.validation_status,
                "review_status": p.review_status,
                "engineer_comment": p.engineer_comment,
                "evidence": {
                    "page_number": ev.page_number if ev else 1,
                    "sheet_name": ev.sheet_name if ev else None,
                    "section_name": ev.section_name if ev else None,
                    "cell_reference": ev.cell_reference if ev else None,
                    "snippet": ev.snippet if ev else None,
                },
            }
        )
    return out


EXPECTED_PDS_FIELDS = [
    ("project", "Project"),
    ("equipment_tag", "Equipment Tag"),
    ("service", "Service"),
    ("equipment_type", "Equipment Type"),
    ("quantity", "Quantity"),
    ("flow_rate", "Rated Flow Rate"),
    ("differential_head", "Differential Head"),
    ("suction_pressure", "Suction Pressure"),
    ("discharge_pressure", "Discharge Pressure"),
    ("operating_temperature", "Operating Temperature"),
    ("specific_gravity", "Specific Gravity"),
    ("minimum_efficiency", "Minimum Efficiency"),
    ("npsh_available", "NPSH Available"),
    ("liquid", "Liquid"),
    ("pump_arrangement", "Pump Arrangement"),
    ("driver", "Driver"),
    ("power_supply", "Power Supply"),
    ("casing_material", "Casing Material"),
    ("impeller_material", "Impeller Material"),
    ("seal_arrangement", "Seal Arrangement"),
]


@router.get("/projects/{project_id}/completeness")
def get_project_completeness(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    params = db.query(ExtractedParameter).filter(ExtractedParameter.project_id == project_id).all()
    by_key = {}
    for p in params:
        by_key.setdefault(p.parameter_key, []).append(p)

    present = []
    missing = []
    conflicting = []
    approved_count = 0

    for key, label in EXPECTED_PDS_FIELDS:
        items = by_key.get(key, [])
        if not items or all(i.review_status == "Missing" for i in items):
            missing.append({"key": key, "label": label})
        else:
            present.append({"key": key, "label": label, "count": len(items)})
            if any(i.validation_status == "Conflict" for i in items):
                conflicting.append({"key": key, "label": label})
            if any(i.review_status in ("Approved", "Engineer Verified") for i in items):
                approved_count += 1

    total = len(EXPECTED_PDS_FIELDS)
    pct = round((len(present) / total) * 100.0, 1) if total else 0.0
    return {
        "total_expected": total,
        "present_count": len(present),
        "missing_count": len(missing),
        "conflicting_count": len(conflicting),
        "approved_count": approved_count,
        "completeness_pct": pct,
        "missing_fields": missing,
        "conflicting_fields": conflicting,
    }


@router.get("/documents/{document_id}/file")
def download_original_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document file not found")
    verify_project_access(db, doc.project_id, current_user)
    try:
        raw_bytes = download_file_bytes(
            doc.storage_backend,
            doc.storage_bucket,
            doc.object_key,
            doc.storage_path,
        )
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=raw_bytes,
        media_type=doc.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{doc.filename}"'},
    )


@router.get("/documents/{document_id}/pages")
def get_document_pages(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_project_access(db, doc.project_id, current_user)
    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    return [
        {
            "page_number": p.page_number,
            "sheet_name": p.sheet_name,
            "raw_text": p.raw_text,
            "tables_json": p.tables_json,
        }
        for p in pages
    ]


@router.get("/documents/{document_id}/extractions")
def get_document_extractions(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    verify_project_access(db, doc.project_id, current_user)
    params = (
        db.query(ExtractedParameter)
        .filter(ExtractedParameter.document_id == document_id)
        .all()
    )
    out = []
    for p in params:
        ev = (
            db.query(ParameterEvidence)
            .filter(ParameterEvidence.parameter_id == p.id)
            .first()
        )
        out.append(
            {
                "id": p.id,
                "parameter_key": p.parameter_key,
                "parameter_name": p.parameter_name,
                "value": p.value,
                "original_value": p.original_value,
                "original_unit": p.original_unit,
                "normalized_value": p.normalized_value,
                "normalized_unit": p.normalized_unit,
                "extraction_method": p.extraction_method,
                "confidence_score": p.confidence_score,
                "validation_status": p.validation_status,
                "review_status": p.review_status,
                "engineer_comment": p.engineer_comment,
                "evidence": {
                    "page_number": ev.page_number if ev else 1,
                    "sheet_name": ev.sheet_name if ev else None,
                    "cell_reference": ev.cell_reference if ev else None,
                    "bbox": ev.bbox_json if ev else None,
                    "snippet": ev.snippet if ev else None,
                },
            }
        )
    return out


class ParameterUpdate(BaseModel):
    value: Optional[str] = None
    original_unit: Optional[str] = None
    review_status: Optional[str] = None
    engineer_comment: Optional[str] = None


@router.patch("/extractions/{parameter_id}")
def update_extraction(
    parameter_id: int,
    payload: ParameterUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    param = db.query(ExtractedParameter).filter(ExtractedParameter.id == parameter_id).first()
    if not param:
        raise HTTPException(status_code=404, detail="Extracted parameter not found")
    verify_project_access(db, param.project_id, current_user)

    if payload.value is not None:
        param.value = payload.value
        unit = payload.original_unit if payload.original_unit is not None else param.original_unit
        norm_val, norm_unit = normalize_unit(payload.value, unit)
        param.normalized_value = norm_val
        param.normalized_unit = norm_unit
    if payload.original_unit is not None:
        param.original_unit = payload.original_unit
    if payload.review_status is not None:
        param.review_status = payload.review_status
    if payload.engineer_comment is not None:
        param.engineer_comment = payload.engineer_comment

    db.add(
        AuditEvent(
            project_id=param.project_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="EXTRACTION_REVIEWED",
            entity_type="ExtractedParameter",
            entity_id=param.id,
            details=f"Updated '{param.parameter_name}' -> {param.value} ({param.review_status})",
        )
    )
    db.commit()
    return {"status": "updated", "id": param.id}
