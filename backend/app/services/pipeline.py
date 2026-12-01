from datetime import datetime, timezone
from typing import Dict

from sqlalchemy.orm import Session

from app.models import (
    AuditEvent,
    Document,
    DocumentPage,
    ExtractedParameter,
    ParameterEvidence,
    ProcessingJob,
    Vendor,
    VendorOffer,
    VendorParameter,
)
from app.services.extraction import extract_structured_parameters, parse_document_pages
from app.services.validation import run_deterministic_validation


def execute_document_pipeline(db: Session, document_id: int, job_id: str) -> Dict:
    doc = db.query(Document).filter(Document.id == document_id).first()
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not doc or not job:
        return {"status": "Failed", "reason": "Document or job not found"}

    try:
        job.status = "Running"
        job.stage = "Parsing"
        doc.processing_status = "Processing"
        db.commit()

        # 1. Parse pages/sheets
        pages = parse_document_pages(doc.storage_path, doc.filename)
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        for p in pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=p["page_number"],
                    sheet_name=p.get("sheet_name"),
                    raw_text=p.get("raw_text"),
                    tables_json=p.get("tables_json"),
                )
            )
        doc.page_count = len(pages)
        job.stage = "AI Extraction"
        db.commit()

        # 2. Extract structured parameters
        extracted = extract_structured_parameters(pages, doc.category)

        if doc.category == "Vendor Technical Offer" and doc.vendor_id:
            offer = (
                db.query(VendorOffer)
                .filter(VendorOffer.document_id == doc.id)
                .first()
            )
            if not offer:
                offer = VendorOffer(
                    project_id=doc.project_id,
                    vendor_id=doc.vendor_id,
                    document_id=doc.id,
                    version_number=1,
                )
                db.add(offer)
                db.flush()
            db.query(VendorParameter).filter(VendorParameter.vendor_offer_id == offer.id).delete()
            for item in extracted:
                db.add(
                    VendorParameter(
                        vendor_offer_id=offer.id,
                        parameter_key=item["parameter_key"],
                        parameter_name=item["parameter_name"],
                        offered_value=item["value"],
                        unit=item["original_unit"],
                        normalized_value=item["normalized_value"],
                        normalized_unit=item["normalized_unit"],
                        source_page=item["page_number"],
                        confidence_score=item["confidence_score"],
                    )
                )
        else:
            db.query(ExtractedParameter).filter(ExtractedParameter.document_id == doc.id).delete()
            for item in extracted:
                ep = ExtractedParameter(
                    project_id=doc.project_id,
                    document_id=doc.id,
                    parameter_key=item["parameter_key"],
                    parameter_name=item["parameter_name"],
                    value=item["value"],
                    original_value=item["original_value"],
                    original_unit=item["original_unit"],
                    normalized_value=item["normalized_value"],
                    normalized_unit=item["normalized_unit"],
                    extraction_method=item["extraction_method"],
                    confidence_score=item["confidence_score"],
                    review_status="Needs Review" if item["confidence_score"] < 0.80 else "Pending",
                )
                db.add(ep)
                db.flush()
                db.add(
                    ParameterEvidence(
                        parameter_id=ep.id,
                        document_id=doc.id,
                        page_number=item["page_number"],
                        sheet_name=item.get("sheet_name"),
                        cell_reference=item.get("cell_reference"),
                        bbox_json=item.get("bbox_json"),
                        snippet=item.get("snippet"),
                    )
                )

        # 3. Run deterministic validation
        job.stage = "Engineering Validation"
        db.commit()
        run_deterministic_validation(db, doc.project_id)

        doc.processing_status = "Completed"
        job.status = "Completed"
        job.stage = "Completed"
        job.updated_at = datetime.now(timezone.utc)
        db.add(
            AuditEvent(
                project_id=doc.project_id,
                actor_role="System",
                action="DOCUMENT_PROCESSED",
                entity_type="Document",
                entity_id=doc.id,
                details=f"Processed '{doc.filename}' ({len(extracted)} parameters extracted)",
            )
        )
        db.commit()
        return {"status": "Completed", "extracted_count": len(extracted)}
    except Exception as exc:
        doc.processing_status = "Failed"
        job.status = "Failed"
        job.error_message = str(exc)
        job.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "Failed", "error": str(exc)}
