"""Settings API — read and update runtime configuration."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Response / Request schemas ─────────────────────────────────────────

class SettingsResponse(BaseModel):
    processing_mode: str
    gemini_api_key_set: bool
    gemini_model: str
    surya_ocr_url: str
    surya_ocr_api_key_set: bool
    surya_ocr_timeout: int
    indictrans_url: str
    indictrans_api_key_set: bool
    indictrans_timeout: int
    tesseract_cmd: str
    ocr_dpi: int
    max_ocr_pages: int
    surya_ocr_available: bool
    indictrans_available: bool


class SettingsUpdate(BaseModel):
    processing_mode: Optional[str] = None
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    surya_ocr_url: Optional[str] = None
    surya_ocr_api_key: Optional[str] = None
    surya_ocr_timeout: Optional[int] = None
    indictrans_url: Optional[str] = None
    indictrans_api_key: Optional[str] = None
    indictrans_timeout: Optional[int] = None
    tesseract_cmd: Optional[str] = None
    ocr_dpi: Optional[int] = None
    max_ocr_pages: Optional[int] = None


VALID_MODES = ("ocr+ai+translate", "ocr+ai", "ai")


# ── Endpoints ──────────────────────────────────────────────────────────

@router.get("/settings", response_model=SettingsResponse)
def get_settings():
    """Return current app settings (secrets are masked)."""
    surya_ok = _check_surya()
    indic_ok = _check_indictrans()

    return SettingsResponse(
        processing_mode=settings.PROCESSING_MODE,
        gemini_api_key_set=bool(settings.GEMINI_API_KEY),
        gemini_model=settings.GEMINI_MODEL,
        surya_ocr_url=settings.SURYA_OCR_URL,
        surya_ocr_api_key_set=bool(settings.SURYA_OCR_API_KEY),
        surya_ocr_timeout=settings.SURYA_OCR_TIMEOUT,
        indictrans_url=settings.INDICTRANS_URL,
        indictrans_api_key_set=bool(settings.INDICTRANS_API_KEY),
        indictrans_timeout=settings.INDICTRANS_TIMEOUT,
        tesseract_cmd=settings.TESSERACT_CMD,
        ocr_dpi=settings.OCR_DPI,
        max_ocr_pages=settings.MAX_OCR_PAGES,
        surya_ocr_available=surya_ok,
        indictrans_available=indic_ok,
    )


@router.put("/settings", response_model=SettingsResponse)
def update_settings(body: SettingsUpdate):
    """Update settings at runtime (in-memory only, does NOT persist to .env)."""
    changed_services: set[str] = set()

    if body.processing_mode is not None:
        if body.processing_mode not in VALID_MODES:
            raise HTTPException(400, f"Invalid mode. Must be one of: {VALID_MODES}")
        settings.PROCESSING_MODE = body.processing_mode

    if body.gemini_api_key is not None:
        settings.GEMINI_API_KEY = body.gemini_api_key
        changed_services.add("gemini")
    if body.gemini_model is not None:
        settings.GEMINI_MODEL = body.gemini_model
        changed_services.add("gemini")

    if body.surya_ocr_url is not None:
        settings.SURYA_OCR_URL = body.surya_ocr_url
        changed_services.add("surya")
    if body.surya_ocr_api_key is not None:
        settings.SURYA_OCR_API_KEY = body.surya_ocr_api_key
        changed_services.add("surya")
    if body.surya_ocr_timeout is not None:
        settings.SURYA_OCR_TIMEOUT = body.surya_ocr_timeout
        changed_services.add("surya")

    if body.indictrans_url is not None:
        settings.INDICTRANS_URL = body.indictrans_url
        changed_services.add("indictrans")
    if body.indictrans_api_key is not None:
        settings.INDICTRANS_API_KEY = body.indictrans_api_key
        changed_services.add("indictrans")
    if body.indictrans_timeout is not None:
        settings.INDICTRANS_TIMEOUT = body.indictrans_timeout
        changed_services.add("indictrans")

    if body.tesseract_cmd is not None:
        settings.TESSERACT_CMD = body.tesseract_cmd
    if body.ocr_dpi is not None:
        settings.OCR_DPI = body.ocr_dpi
    if body.max_ocr_pages is not None:
        settings.MAX_OCR_PAGES = body.max_ocr_pages

    # Reset service singletons so they pick up new config
    if "gemini" in changed_services:
        _reset_gemini()
    if "surya" in changed_services:
        _reset_surya()
    if "indictrans" in changed_services:
        _reset_indictrans()

    logger.info(f"Settings updated: {body.model_dump(exclude_none=True)}")
    return get_settings()


@router.post("/settings/test-connection")
def test_connections():
    """Test connectivity to Surya OCR and IndicTrans2 servers."""
    return {
        "surya_ocr": _check_surya_detail(),
        "indictrans": _check_indictrans_detail(),
    }


# ── Helpers ────────────────────────────────────────────────────────────

def _check_surya() -> bool:
    try:
        import requests as req
        r = req.get(f"{settings.SURYA_OCR_URL.rstrip('/')}/health", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def _check_indictrans() -> bool:
    try:
        import requests as req
        r = req.get(f"{settings.INDICTRANS_URL.rstrip('/')}/health", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def _check_surya_detail() -> dict:
    try:
        import requests as req
        r = req.get(f"{settings.SURYA_OCR_URL.rstrip('/')}/health", timeout=5)
        return {"available": r.status_code == 200, "status_code": r.status_code, "detail": r.json()}
    except Exception as e:
        return {"available": False, "error": str(e)}


def _check_indictrans_detail() -> dict:
    try:
        import requests as req
        r = req.get(f"{settings.INDICTRANS_URL.rstrip('/')}/health", timeout=5)
        return {"available": r.status_code == 200, "status_code": r.status_code, "detail": r.json()}
    except Exception as e:
        return {"available": False, "error": str(e)}


def _reset_gemini():
    try:
        from app.services.gemini_service import _gemini_service_lock
        import app.services.gemini_service as mod
        with _gemini_service_lock:
            mod._gemini_service_instance = None
    except Exception:
        pass


def _reset_surya():
    try:
        from app.services.surya_ocr_service import reset_surya_ocr_service
        reset_surya_ocr_service()
    except Exception:
        pass


def _reset_indictrans():
    try:
        from app.services.indictrans_service import reset_indictrans_service
        reset_indictrans_service()
    except Exception:
        pass
