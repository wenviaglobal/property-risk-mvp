"""Upload API - create case and upload documents."""

import os
import re
import logging
import shutil
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Request, UploadFile, File, Form, HTTPException
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.config import settings
from app.core.database import get_db
from app.models.property_case import PropertyCase, CaseStatus
from app.models.document import Document, DocType

logger = logging.getLogger(__name__)
router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


def _sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal and other attacks."""
    # Strip directory components
    filename = os.path.basename(filename)
    # Remove any path separators that survived
    filename = filename.replace("..", "").replace("/", "").replace("\\", "")
    # Remove non-printable and control characters, keep Unicode letters for regional names
    filename = re.sub(r'[\x00-\x1f\x7f]', '', filename)
    # If filename is empty after sanitization, generate a safe one
    if not filename or filename == '.pdf':
        filename = f"{uuid.uuid4().hex[:8]}.pdf"
    return filename


async def _validate_and_save_file(
    upload: UploadFile, case_dir: str, prefix: str
) -> str:
    """Validate file size/type and save to disk. Returns the saved file path."""
    if not upload.filename or not upload.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    # Enforce file size limit
    content = await upload.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        max_mb = settings.MAX_UPLOAD_SIZE // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {max_mb} MB",
        )

    safe_name = _sanitize_filename(upload.filename)
    file_path = os.path.join(case_dir, f"{prefix}_{safe_name}")

    with open(file_path, "wb") as f:
        f.write(content)

    return file_path


@router.post("/cases")
@limiter.limit("10/minute")
async def create_case(
    request: Request,
    sale_deed: Optional[UploadFile] = File(None),
    encumbrance_certificate: Optional[UploadFile] = File(None),
    languages: str = Form("eng"),
    db: Session = Depends(get_db),
):
    """Create a new property case and upload documents for analysis."""
    if not sale_deed and not encumbrance_certificate:
        raise HTTPException(status_code=400, detail="At least one document is required")

    # Validate language codes
    lang_list = [l.strip() for l in languages.split(",")]
    invalid = [l for l in lang_list if l not in settings.SUPPORTED_OCR_LANGUAGES]
    if invalid:
        supported = list(settings.SUPPORTED_OCR_LANGUAGES.keys())
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported languages: {invalid}. Supported: {supported}",
        )

    try:
        # Create case
        case = PropertyCase(languages=languages)
        db.add(case)
        db.commit()
        db.refresh(case)

        case_dir = os.path.join(settings.UPLOAD_DIR, str(case.id))
        os.makedirs(case_dir, exist_ok=True)

        documents = []

        # Save sale deed
        if sale_deed:
            file_path = await _validate_and_save_file(sale_deed, case_dir, "sale_deed")
            doc = Document(
                case_id=case.id,
                doc_type=DocType.SALE_DEED,
                filename=_sanitize_filename(sale_deed.filename or "document.pdf"),
                file_path=file_path,
            )
            db.add(doc)
            documents.append("sale_deed")

        # Save encumbrance certificate
        if encumbrance_certificate:
            file_path = await _validate_and_save_file(encumbrance_certificate, case_dir, "ec")
            doc = Document(
                case_id=case.id,
                doc_type=DocType.ENCUMBRANCE_CERTIFICATE,
                filename=_sanitize_filename(encumbrance_certificate.filename or "document.pdf"),
                file_path=file_path,
            )
            db.add(doc)
            documents.append("encumbrance_certificate")

        db.commit()

        # Trigger processing
        if settings.SYNC_PROCESSING:
            # Synchronous — no Celery worker needed (ideal for demo)
            logger.info(f"Case {case.id} — sync processing start")
            from app.workers.tasks import process_case_sync
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(process_case_sync, case.id)
                # Block until processing finishes
                future.result(timeout=300)
            logger.info(f"Case {case.id} — sync processing done")
        else:
            from app.workers.tasks import process_case
            process_case.delay(case.id)

        logger.info(f"Case {case.id} created with documents: {documents}")

        return {
            "id": case.id,
            "status": "pending",
            "documents": documents,
            "message": "Case created. Processing will begin shortly.",
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating case: {e}")
        raise HTTPException(status_code=500, detail="Failed to create case")
