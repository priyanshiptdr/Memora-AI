"""Celery tasks for asynchronous document extraction, OCR, chunking, and embedding."""

import uuid

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.services.document_service import embed_existing_document, process_document

logger = get_logger("document_tasks")


@celery_app.task(name="memora.process_document")
def process_document_task(document_id: str, user_id: str) -> dict[str, str]:
    """Extract text, chunk, and embed an uploaded document in the background worker."""
    doc_uuid = uuid.UUID(document_id)
    user_uuid = uuid.UUID(user_id)

    db = SessionLocal()
    try:
        doc = process_document(db, doc_uuid, user_uuid)
        return {"document_id": str(doc.id), "status": doc.status}
    except Exception as exc:
        logger.exception("Task error processing document id=%s: %s", document_id, type(exc).__name__)
        return {"document_id": document_id, "status": "Failed"}
    finally:
        db.close()


@celery_app.task(name="memora.reembed_document")
def reembed_document_task(document_id: str, user_id: str) -> dict[str, str]:
    """Re-chunk and re-embed an already-extracted document in the background worker."""
    doc_uuid = uuid.UUID(document_id)
    user_uuid = uuid.UUID(user_id)

    db = SessionLocal()
    try:
        doc = embed_existing_document(db, doc_uuid, user_uuid)
        return {"document_id": str(doc.id), "status": doc.status}
    except Exception as exc:
        logger.exception("Task error re-embedding document id=%s: %s", document_id, type(exc).__name__)
        return {"document_id": document_id, "status": "Failed"}
    finally:
        db.close()
