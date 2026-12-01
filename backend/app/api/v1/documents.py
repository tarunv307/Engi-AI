import hashlib
import os
import uuid
from datetime import datetime, timezone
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
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.security import get_current_user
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
)
from app.services.pipeline import execute_document_pipeline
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
    category: str = Form("Process Data Sheet"),
    vendor_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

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
            Document.category == category,
        )
        .first()
    )
    if existing:
        return {
            "document_id": existing.id,
            "filename": existing.filename,
            "sha256_hash": existing.sha256_hash,
            "deduplicated": True,
            "processing_status": existing.processing_status,
        }

    generated_name = f"{project_id}_{uuid.uuid4().hex}{ext}"
    dest = os.path.join(settings.STORAGE_DIR, generated_name)
    with open(dest, "wb") as f:
        f.write(content)

    doc = Document(
        project_id=project_id,
        filename=safe_name,
        category=category,
        mime_type=file.content_type,
        file_size=len(content),
        sha256_hash=sha256,
        storage_path=dest,
        vendor_id=vendor_id,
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
            storage_path=dest,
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
            details=f"Uploaded {category} '{safe_name}' (SHA-256: {sha256[:12]}...)",
        )
    )
    db.commit()
    db.refresh(doc)

    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "sha256_hash": doc.sha256_hash,
        "deduplicated": False,
        "processing_status": doc.processing_status,
    }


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

    # Try Celery worker first if Redis is available; fallback to FastAPI BackgroundTasks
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
    docs = (
        db.query(Document)
        .filter(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "project_id": d.project_id,
            "filename": d.filename,
            "category": d.category,
            "sha256_hash": d.sha256_hash,
            "processing_status": d.processing_status,
            "page_count": d.page_count,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.get("/documents/{document_id}/pages")
def get_document_pages(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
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
