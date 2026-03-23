"""Surya OCR GPU service client with Tesseract fallback."""

import io
import logging
import threading
from typing import List, Tuple

import requests
from PIL import Image

from app.config import settings

logger = logging.getLogger(__name__)


class SuryaOCRService:
    """Client for the remote Surya OCR GPU server (port 8010).

    Falls back to local Tesseract if the GPU server is unreachable.
    """

    def __init__(self):
        self.base_url = settings.SURYA_OCR_URL.rstrip("/")
        self.api_key = settings.SURYA_OCR_API_KEY
        self.timeout = settings.SURYA_OCR_TIMEOUT
        self._available: bool | None = None  # lazy health check
        logger.info(f"SuryaOCRService initialised → {self.base_url}")

    # ── helpers ────────────────────────────────────────────────────────

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"}

    def _check_health(self) -> bool:
        """Ping the /health endpoint once to see if the server is reachable."""
        try:
            r = requests.get(f"{self.base_url}/health", timeout=5)
            ok = r.status_code == 200
            if ok:
                logger.info("Surya OCR GPU server is reachable")
            return ok
        except Exception as e:
            logger.warning(f"Surya OCR GPU server unreachable: {e}")
            return False

    @property
    def is_available(self) -> bool:
        if self._available is None:
            self._available = self._check_health()
        return self._available

    def reset_availability(self):
        """Force re-check on next call (e.g. after config change)."""
        self._available = None

    # ── single image OCR ───────────────────────────────────────────────

    def ocr_image(self, image: Image.Image) -> Tuple[str, float]:
        """Send a single PIL image to Surya OCR, return (text, confidence)."""
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        buf.seek(0)

        r = requests.post(
            f"{self.base_url}/ocr/upload",
            headers=self._headers(),
            files={"file": ("page.png", buf, "image/png")},
            timeout=self.timeout,
        )
        r.raise_for_status()
        data = r.json()

        text = data.get("text", "")
        lines = data.get("lines", [])
        if lines:
            confs = [l.get("confidence", 0) for l in lines if "confidence" in l]
            confidence = sum(confs) / len(confs) if confs else 0.85
        else:
            confidence = 0.85

        return text, confidence

    # ── batch (multiple pages) ─────────────────────────────────────────

    def ocr_images(self, images: List[Image.Image]) -> Tuple[str, float]:
        """OCR a list of page images via Surya OCR batch endpoint.

        Falls back to sequential /ocr/upload if batch exceeds 6 (server limit).
        """
        if len(images) <= 6:
            return self._ocr_batch(images)

        # chunk into batches of 6
        all_text: list[str] = []
        all_conf: list[float] = []
        for i in range(0, len(images), 6):
            chunk = images[i : i + 6]
            text, conf = self._ocr_batch(chunk)
            all_text.append(text)
            all_conf.append(conf)

        combined = "\n\n".join(all_text)
        avg_conf = sum(all_conf) / len(all_conf) if all_conf else 0.0
        return combined, avg_conf

    def _ocr_batch(self, images: List[Image.Image]) -> Tuple[str, float]:
        files = []
        for idx, img in enumerate(images):
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            files.append(("files", (f"page_{idx}.png", buf, "image/png")))

        r = requests.post(
            f"{self.base_url}/ocr/batch",
            headers=self._headers(),
            files=files,
            timeout=self.timeout,
        )
        r.raise_for_status()
        data = r.json()

        results = data.get("results", [])
        pages: list[str] = []
        confs: list[float] = []
        for i, res in enumerate(results):
            pages.append(f"--- Page {i + 1} ---\n{res.get('text', '')}")
            lines = res.get("lines", [])
            if lines:
                c = [l.get("confidence", 0) for l in lines if "confidence" in l]
                confs.append(sum(c) / len(c) if c else 0.85)
            else:
                confs.append(0.85)

        combined = "\n\n".join(pages)
        avg = sum(confs) / len(confs) if confs else 0.0
        return combined, avg

    # ── high-level: OCR with automatic Tesseract fallback ──────────────

    def extract_text_from_images(
        self,
        images: List[Image.Image],
        languages: List[str] | None = None,
    ) -> Tuple[str, float]:
        """Try Surya OCR first; on failure fall back to Tesseract."""
        if self.is_available:
            try:
                text, conf = self.ocr_images(images)
                logger.info(
                    f"Surya OCR extracted {len(text)} chars "
                    f"({len(images)} pages, confidence={conf:.2%})"
                )
                return text, conf
            except Exception as e:
                logger.warning(f"Surya OCR failed, falling back to Tesseract: {e}")
                self._available = False  # skip health check next time

        return self._tesseract_fallback(images, languages)

    @staticmethod
    def _tesseract_fallback(
        images: List[Image.Image],
        languages: List[str] | None = None,
    ) -> Tuple[str, float]:
        from app.services.ocr_service import get_ocr_service, PYTESSERACT_AVAILABLE

        if not PYTESSERACT_AVAILABLE:
            raise RuntimeError(
                "Both Surya OCR and Tesseract are unavailable — cannot perform OCR"
            )

        logger.info("Using Tesseract OCR as fallback")
        ocr = get_ocr_service()
        return ocr.extract_text_from_images(images, languages=languages)


# ── singleton ──────────────────────────────────────────────────────────

_instance = None
_lock = threading.Lock()


def get_surya_ocr_service() -> SuryaOCRService:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = SuryaOCRService()
    return _instance


def reset_surya_ocr_service():
    """Recreate the singleton after config change."""
    global _instance
    with _lock:
        _instance = None
