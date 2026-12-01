from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "engiai3_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)


@celery_app.task(name="process_document_task")
def process_document_task(document_id: int, job_id: str) -> dict:
    """
    Asynchronous Celery task for document parsing, extraction, and validation.
    """
    from app.core.database import SessionLocal
    from app.services.pipeline import execute_document_pipeline

    db = SessionLocal()
    try:
        return execute_document_pipeline(db, document_id=document_id, job_id=job_id)
    finally:
        db.close()
