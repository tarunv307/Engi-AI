import os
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
from app.services.storage import download_file_bytes, materialize_temp_file
from app.services.validation import run_deterministic_validation


def execute_document_pipeline(db: Session, document_id: int, job_id: str) -> Dict:
    doc = db.query(Document).filter(Document.id == document_id).first()
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not doc or not job:
        return {"status": "Failed", "reason": "Document or job not found"}

    try:
        job.status = "Running"
        job.stage = "Reading documents"
        doc.processing_status = "Processing"
        db.commit()

        # 1. Fetch file bytes from persistent storage and parse pages/sheets
        raw_bytes = download_file_bytes(
            doc.storage_backend,
            doc.storage_bucket,
            doc.object_key,
            doc.storage_path,
        )
        with materialize_temp_file(raw_bytes, doc.filename) as local_path:
            pages = parse_document_pages(local_path, doc.filename)
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        total_chars = 0
        for p in pages:
            txt = p.get("raw_text") or ""
            total_chars += len(txt.strip())
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=p["page_number"],
                    sheet_name=p.get("sheet_name"),
                    raw_text=txt,
                    tables_json=p.get("tables_json"),
                )
            )
        doc.page_count = len(pages)

        if total_chars == 0:
            doc.processing_status = "Failed"
            job.status = "Failed"
            job.stage = "Reading documents"
            job.error_message = (
                f"No readable text could be extracted from '{doc.filename}'. "
                "If this is a scanned PDF, please provide a text-searchable PDF, Excel, or Word file."
            )
            job.updated_at = datetime.now(timezone.utc)
            db.commit()
            return {"status": "Failed", "error": job.error_message}

        job.stage = "Extracting engineering parameters"
        db.commit()

        # 2. Extract structured parameters
        extracted = extract_structured_parameters(pages, doc.category)

        # Always persist ExtractedParameter + ParameterEvidence so Engineering Review shows every document
        db.query(ExtractedParameter).filter(ExtractedParameter.document_id == doc.id).delete()
        for item in extracted:
            if item["value"].lower() in ("not stated", "missing", "not provided"):
                rev_status = "Missing"
            elif item["confidence_score"] < 0.80:
                rev_status = "Needs Review"
            else:
                rev_status = "AI Extracted"

            ep = ExtractedParameter(
                project_id=doc.project_id,
                document_id=doc.id,
                parameter_key=item["parameter_key"],
                parameter_name=item["parameter_name"],
                value=item["value"],
                numeric_value=item.get("numeric_value"),
                original_value=item["original_value"],
                original_unit=item["original_unit"],
                normalized_value=item["normalized_value"],
                normalized_unit=item["normalized_unit"],
                notes=item.get("notes"),
                extraction_method=item["extraction_method"],
                confidence_score=item["confidence_score"],
                review_status=rev_status,
            )
            db.add(ep)
            db.flush()
            db.add(
                ParameterEvidence(
                    parameter_id=ep.id,
                    document_id=doc.id,
                    page_number=item["page_number"],
                    sheet_name=item.get("sheet_name"),
                    section_name=item.get("section_name"),
                    cell_reference=item.get("cell_reference"),
                    bbox_json=item.get("bbox_json"),
                    snippet=item.get("snippet"),
                )
            )

        # If Vendor Technical Offer, also map to Vendor & VendorParameter
        if doc.category == "Vendor Technical Offer":
            if not doc.vendor_id:
                base_name = os.path.splitext(doc.filename)[0].replace("_", " ").replace("-", " ").strip().title()[:60]
                vendor = (
                    db.query(Vendor)
                    .filter(Vendor.project_id == doc.project_id, Vendor.name == base_name)
                    .first()
                )
                if not vendor:
                    vendor = Vendor(project_id=doc.project_id, name=base_name or f"Vendor #{doc.id}")
                    db.add(vendor)
                    db.flush()
                doc.vendor_id = vendor.id

            offer = db.query(VendorOffer).filter(VendorOffer.document_id == doc.id).first()
            if not offer:
                latest_offer = (
                    db.query(VendorOffer)
                    .filter(
                        VendorOffer.project_id == doc.project_id,
                        VendorOffer.vendor_id == doc.vendor_id,
                    )
                    .order_by(VendorOffer.version_number.desc())
                    .first()
                )
                next_offer_ver = (latest_offer.version_number + 1) if latest_offer else 1
                offer = VendorOffer(
                    project_id=doc.project_id,
                    vendor_id=doc.vendor_id,
                    document_id=doc.id,
                    version_number=next_offer_ver,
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

        if len(extracted) == 0:
            doc.processing_status = "Failed"
            job.status = "Failed"
            job.stage = "Extracting engineering parameters"
            job.error_message = (
                f"Document '{doc.filename}' was read ({total_chars} chars), but 0 structured engineering parameters matched. "
                "Verify the document contains labeled pump parameters (e.g. Flow Rate, Head, Pressure, Material)."
            )
            job.updated_at = datetime.now(timezone.utc)
            db.commit()
            return {"status": "Failed", "error": job.error_message}

        # 3. Run deterministic validation
        job.stage = "Validating extracted data"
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
