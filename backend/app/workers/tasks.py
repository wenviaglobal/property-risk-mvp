"""Celery tasks for async document processing."""

import logging
import time
from pathlib import Path

from celery import Celery

from app.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "property_risk",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


MAX_OCR_PAGES = 50


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    retry_backoff_max=600,
)
def process_case(self, case_id: int):
    """Process all documents in a case: OCR → Extract Fields → Risk Analysis → Score."""
    from app.core.database import SessionLocal
    from app.models.property_case import PropertyCase, CaseStatus, RiskLevel
    from app.models.document import Document
    from app.models.risk_finding import RiskFinding

    start_time = time.time()
    db = SessionLocal()

    try:
        case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
        if not case:
            logger.error(f"Case {case_id} not found")
            return

        case.status = CaseStatus.PROCESSING
        db.commit()

        documents = db.query(Document).filter(Document.case_id == case_id).all()
        logger.info(f"Processing case {case_id} with {len(documents)} documents")

        all_text = ""
        all_fields = {}
        total_confidence = 0.0

        for doc in documents:
            try:
                doc_text, doc_fields, confidence = _process_document(doc, case.languages)

                doc.extracted_text = doc_text
                doc.extracted_fields = doc_fields
                doc.ocr_confidence = confidence
                db.commit()

                all_text += f"\n\n--- {doc.doc_type.value}: {doc.filename} ---\n{doc_text}"
                all_fields[doc.doc_type.value] = doc_fields
                total_confidence += confidence

                # Convert Gemini risk_flags to RiskFindings if present
                if isinstance(doc_fields, dict):
                    _convert_gemini_risk_flags(case_id, doc.id, doc_fields, db)

            except Exception as e:
                logger.error(f"Error processing document {doc.id}: {e}")
                # Create a RiskFinding to record the failure
                failed_finding = RiskFinding(
                    case_id=case_id,
                    document_id=doc.id,
                    finding_type="missing_field",
                    severity="medium",
                    title=f"Document Processing Failed: {doc.filename}",
                    description=(
                        f"Could not process document '{doc.filename}': {str(e)}. "
                        f"Risk analysis for this document is incomplete."
                    ),
                    extra_data={"recommendation": "Re-upload the document or try with different language settings."},
                )
                db.add(failed_finding)
                db.commit()
                continue

        avg_confidence = total_confidence / len(documents) if documents else 0.0

        # Run risk analysis (pass languages for multilingual keyword scanning)
        lang_list = [l.strip() for l in (case.languages or "eng").split(",")]
        findings = _run_risk_analysis(case_id, all_text, all_fields, db, lang_list)

        # Calculate risk score
        risk_score, risk_level, risk_explanation = _calculate_risk_score(findings)

        # Update case
        elapsed_ms = int((time.time() - start_time) * 1000)
        case.status = CaseStatus.COMPLETED
        case.risk_score = risk_score
        case.risk_level = risk_level
        case.risk_explanation = risk_explanation
        case.ocr_confidence = avg_confidence
        case.processing_time_ms = elapsed_ms
        db.commit()

        logger.info(
            f"Case {case_id} completed: score={risk_score}, level={risk_level.value}, "
            f"findings={len(findings)}, time={elapsed_ms}ms"
        )

    except Exception as e:
        logger.error(f"Case {case_id} processing failed: {e}", exc_info=True)
        # Only mark as FAILED if we've exhausted all retries
        if self.request.retries >= self.max_retries:
            case.status = CaseStatus.FAILED
            case.risk_explanation = f"Processing error: {str(e)}"
            db.commit()
        else:
            # Keep as PROCESSING so frontend doesn't show premature failure
            case.risk_explanation = f"Retrying after error: {str(e)}"
            db.commit()
            db.close()
            raise self.retry(exc=e)
    finally:
        db.close()


def process_case_sync(case_id: int):
    """Synchronous version of process_case — runs inline without Celery.

    Used when SYNC_PROCESSING=True (default for dev/demo) so no
    separate Celery worker process is required.
    """
    from app.core.database import SessionLocal
    from app.models.property_case import PropertyCase, CaseStatus, RiskLevel
    from app.models.document import Document
    from app.models.risk_finding import RiskFinding

    start_time = time.time()
    db = SessionLocal()

    try:
        case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
        if not case:
            logger.error(f"Case {case_id} not found")
            return

        case.status = CaseStatus.PROCESSING
        db.commit()

        documents = db.query(Document).filter(Document.case_id == case_id).all()
        logger.info(f"[sync] Processing case {case_id} with {len(documents)} documents")

        all_text = ""
        all_fields = {}
        total_confidence = 0.0

        for doc in documents:
            try:
                doc_text, doc_fields, confidence = _process_document(doc, case.languages)

                doc.extracted_text = doc_text
                doc.extracted_fields = doc_fields
                doc.ocr_confidence = confidence
                db.commit()

                all_text += f"\n\n--- {doc.doc_type.value}: {doc.filename} ---\n{doc_text}"
                all_fields[doc.doc_type.value] = doc_fields
                total_confidence += confidence

                if isinstance(doc_fields, dict):
                    _convert_gemini_risk_flags(case_id, doc.id, doc_fields, db)

            except Exception as e:
                logger.error(f"Error processing document {doc.id}: {e}", exc_info=True)
                failed_finding = RiskFinding(
                    case_id=case_id,
                    document_id=doc.id,
                    finding_type="missing_field",
                    severity="medium",
                    title=f"Document Processing Failed: {doc.filename}",
                    description=(
                        f"Could not process document '{doc.filename}': {str(e)}. "
                        f"Risk analysis for this document is incomplete."
                    ),
                    extra_data={"recommendation": "Re-upload the document or try with different language settings."},
                )
                db.add(failed_finding)
                db.commit()
                continue

        avg_confidence = total_confidence / len(documents) if documents else 0.0

        lang_list = [l.strip() for l in (case.languages or "eng").split(",")]
        findings = _run_risk_analysis(case_id, all_text, all_fields, db, lang_list)

        risk_score, risk_level, risk_explanation = _calculate_risk_score(findings)

        elapsed_ms = int((time.time() - start_time) * 1000)
        case.status = CaseStatus.COMPLETED
        case.risk_score = risk_score
        case.risk_level = risk_level
        case.risk_explanation = risk_explanation
        case.ocr_confidence = avg_confidence
        case.processing_time_ms = elapsed_ms
        db.commit()

        logger.info(
            f"[sync] Case {case_id} completed: score={risk_score}, level={risk_level.value}, "
            f"findings={len(findings)}, time={elapsed_ms}ms"
        )

    except Exception as e:
        logger.error(f"[sync] Case {case_id} failed: {e}", exc_info=True)
        try:
            case.status = CaseStatus.FAILED
            case.risk_explanation = f"Processing error: {str(e)}"
            db.commit()
        except Exception:
            pass
    finally:
        db.close()


def _process_document(doc, languages: str) -> tuple:
    """Process a single document based on the configured PROCESSING_MODE.

    Modes:
      "ocr+ai+translate" — Surya OCR → Gemini AI → IndicTrans2 (translate non-English fields)
      "ocr+ai"           — Surya OCR → Gemini AI
      "ai"               — PyMuPDF text only → Gemini AI (no OCR step)
    """
    from app.services.pdf_classifier import get_pdf_classifier, PDFType
    from app.services.gemini_service import get_gemini_service
    from app.services.field_extractor import get_extraction_prompt

    mode = settings.PROCESSING_MODE
    pdf_path = Path(doc.file_path)
    classifier = get_pdf_classifier()
    classification = classifier.classify_pdf(pdf_path)

    doc.page_count = classification.page_count

    if classification.page_count > MAX_OCR_PAGES:
        raise ValueError(
            f"Document has {classification.page_count} pages, exceeding the "
            f"{MAX_OCR_PAGES}-page limit. Split into smaller documents."
        )

    lang_list = [l.strip() for l in languages.split(",")]

    # ── Step 1: Text extraction (depends on mode) ──────────────────────

    if mode == "ai":
        # AI-only: use embedded PDF text, no OCR
        text = classification.text_content or ""
        confidence = 1.0 if text.strip() else 0.0

        # If no embedded text at all, fall back to OCR automatically
        if not text.strip():
            logger.info("AI mode but PDF has no embedded text — falling back to OCR")
            text, confidence = _ocr_extract(
                classifier, classification, pdf_path, lang_list, doc.doc_type.value
            )

    elif mode in ("ocr+ai", "ocr+ai+translate"):
        # OCR modes: use Surya OCR (→ Tesseract fallback) for scanned pages
        if classification.pdf_type == PDFType.TEXT_ONLY:
            text = classification.text_content
            confidence = 1.0
        else:
            text, confidence = _ocr_extract(
                classifier, classification, pdf_path, lang_list, doc.doc_type.value
            )

    else:
        logger.warning(f"Unknown PROCESSING_MODE '{mode}', treating as 'ocr+ai'")
        text = classification.text_content or ""
        confidence = 0.5

    # ── Step 2: Field extraction via Gemini AI ─────────────────────────

    # IMAGE_LIGHT: direct Gemini Vision extraction (unchanged)
    if classification.pdf_type == PDFType.IMAGE_LIGHT and mode != "ai":
        gemini = get_gemini_service()
        page_images = classifier.render_all_pages_to_images(pdf_path, dpi=250)
        prompt = get_extraction_prompt(doc.doc_type.value)
        result = gemini.extract_fields_from_images(page_images, prompt)
        text = text or classification.text_content or ""
        confidence = result.get("confidence", 0.8) if isinstance(result, dict) else 0.8
        fields = result if isinstance(result, dict) and "error" not in result else {}
    else:
        # Primary: fast regex parser
        from app.services.ocr_field_parser import parse_sale_deed_fields, parse_ec_fields
        if doc.doc_type.value == "encumbrance_certificate":
            fields = parse_ec_fields(text)
        else:
            fields = parse_sale_deed_fields(text)
        logger.info(f"OCR parser extracted fields: confidence={fields.get('confidence', 0)}")

        # Fallback: Gemini text extraction if regex confidence is low
        if fields.get("confidence", 0) < 0.3:
            logger.info("Low OCR parser confidence, trying Gemini extraction")
            gemini = get_gemini_service()
            prompt = get_extraction_prompt(doc.doc_type.value)
            gemini_fields = gemini.extract_fields_from_text(text, prompt)
            if isinstance(gemini_fields, dict) and not gemini_fields.get("error"):
                fields = gemini_fields
            else:
                logger.warning(
                    f"Gemini fallback also failed: {gemini_fields.get('error', 'unknown')}"
                )

    # ── Step 3: Post-Gemini translation (only in ocr+ai+translate mode) ─
    if mode == "ocr+ai+translate" and isinstance(fields, dict):
        try:
            from app.services.indictrans_service import get_indictrans_service
            trans = get_indictrans_service()
            fields = trans.translate_fields(fields, languages=lang_list)
            logger.info("IndicTrans2 post-Gemini field translation completed")
        except Exception as e:
            logger.warning(f"IndicTrans2 translation failed (non-fatal): {e}")

    return text, fields, confidence


def _ocr_extract(classifier, classification, pdf_path, lang_list, doc_type) -> tuple:
    """Run OCR: Surya OCR → Tesseract fallback → Gemini Vision fallback."""
    from app.services.pdf_classifier import PDFType

    if classification.pdf_type == PDFType.TEXT_ONLY:
        return classification.text_content, 1.0

    page_images = classifier.render_all_pages_to_images(pdf_path, dpi=settings.OCR_DPI)

    # Try Surya OCR first (with built-in Tesseract fallback)
    try:
        from app.services.surya_ocr_service import get_surya_ocr_service
        surya = get_surya_ocr_service()
        return surya.extract_text_from_images(page_images, languages=lang_list)
    except Exception as e:
        logger.warning(f"All OCR methods failed, trying Gemini Vision: {e}")
        return _gemini_vision_fallback(page_images, doc_type)


def _gemini_vision_fallback(page_images, doc_type: str) -> tuple:
    """Use Gemini Vision as OCR fallback when Tesseract is unavailable."""
    from app.services.gemini_service import get_gemini_service

    gemini = get_gemini_service()
    ocr_prompt = (
        "Extract ALL text from this document image exactly as written, "
        "preserving the original layout and language. Include text in all languages present. "
        "Return only the extracted text, no JSON or formatting."
    )

    all_text = []
    for i, img in enumerate(page_images):
        try:
            response = gemini.circuit_breaker.call(
                gemini.model.generate_content, [ocr_prompt, img]
            )
            text = gemini._validate_response(response, "vision_ocr_fallback")
            all_text.append(f"--- Page {i + 1} ---\n{text}")
        except Exception as e:
            logger.warning(f"Gemini Vision OCR failed for page {i + 1}: {e}")
            all_text.append(f"--- Page {i + 1} ---\n[OCR failed]")

    combined = "\n\n".join(all_text)
    # Gemini Vision confidence is generally good but lower than native text
    confidence = 0.75
    return combined, confidence


def _convert_gemini_risk_flags(case_id: int, document_id: int, fields: dict, db):
    """Convert Gemini-extracted risk_flags into RiskFinding records."""
    from app.models.risk_finding import RiskFinding

    risk_flags = fields.get("risk_flags", [])
    if not isinstance(risk_flags, list):
        return

    # Phrases in the Gemini assessment that indicate the keyword is a safe/negative mention
    _SAFE_ASSESSMENT_PHRASES = (
        "negative mention", "negative context", "negat",
        "declares property is free", "free from", "free of",
        "no encumbrance", "no mortgage", "no lien", "no charge",
        "standard clause", "standard legal", "boilerplate",
        "disclaimer", "not a risk", "not an actual risk",
        "routine", "safe mention", "positive",
        "property is clear", "property is free",
    )

    for flag in risk_flags:
        if not isinstance(flag, dict):
            continue

        keyword = flag.get("keyword", "")
        assessment = flag.get("assessment", "")
        context = flag.get("context", "")
        english_meaning = flag.get("english_meaning", keyword)
        page_est = flag.get("page_estimate")

        # Skip flags that Gemini itself assessed as safe/negative mentions
        assessment_lower = (assessment or "").lower()
        if any(phrase in assessment_lower for phrase in _SAFE_ASSESSMENT_PHRASES):
            logger.debug(f"Skipping safe Gemini risk flag: '{keyword}' — assessment: {assessment}")
            continue

        # Determine severity from assessment text
        if any(w in assessment_lower for w in ("critical", "high", "serious", "fraud", "illegal")):
            severity = "high"
        elif any(w in assessment_lower for w in ("moderate", "medium", "verify", "check")):
            severity = "medium"
        else:
            severity = "low"

        finding = RiskFinding(
            case_id=case_id,
            document_id=document_id,
            finding_type="keyword",
            severity=severity,
            title=f"AI-Flagged Risk: {english_meaning}",
            description=f"Gemini AI flagged '{keyword}' in the document. Assessment: {assessment}",
            page_number=page_est if isinstance(page_est, int) else None,
            clause_text=context[:150] if context else None,
            extra_data={
                "recommendation": f"Verify the AI-flagged risk indicator: {english_meaning}.",
                "keyword": keyword,
                "source": "gemini_extraction",
            },
        )
        db.add(finding)

    if risk_flags:
        db.commit()
        logger.info(f"Converted {len(risk_flags)} Gemini risk_flags to RiskFindings for case {case_id}")


def _run_risk_analysis(case_id: int, text: str, fields: dict, db, languages: list = None) -> list:
    """Run risk detection and save findings to database."""
    from app.services.risk_engine import RiskEngine
    from app.models.risk_finding import RiskFinding

    engine = RiskEngine()
    raw_findings = engine.analyze(text, fields, languages=languages)

    db_findings = []
    for f in raw_findings:
        # Store recommendation inside metadata JSON
        meta = f.get("metadata") or {}
        if f.get("recommendation"):
            meta["recommendation"] = f["recommendation"]

        finding = RiskFinding(
            case_id=case_id,
            document_id=f.get("document_id"),
            finding_type=f["finding_type"],
            severity=f["severity"],
            title=f["title"],
            description=f.get("description"),
            page_number=f.get("page_number"),
            clause_text=f.get("clause_text"),
            extra_data=meta,
        )
        db.add(finding)
        db_findings.append(finding)

    db.commit()
    return db_findings


def _calculate_risk_score(findings: list) -> tuple:
    """Calculate risk score from findings."""
    from app.services.risk_scorer import calculate_score
    return calculate_score(findings)
