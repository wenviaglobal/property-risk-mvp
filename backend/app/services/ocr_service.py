"""OCR service using pytesseract for text extraction from images."""

import logging
import threading
from typing import List
from PIL import Image

try:
    import pytesseract
    PYTESSERACT_AVAILABLE = True
except ImportError:
    PYTESSERACT_AVAILABLE = False

from app.config import settings

logger = logging.getLogger(__name__)

MAX_IMAGE_DIMENSION = 4000


class OCRService:
    def __init__(self):
        if not PYTESSERACT_AVAILABLE:
            raise RuntimeError("pytesseract is not installed")

        if settings.TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

        try:
            version = pytesseract.get_tesseract_version()
            logger.info(f"Tesseract OCR initialized (version: {version})")
        except Exception as e:
            logger.warning(f"Tesseract not found: {e}")

    def _preprocess_image(self, image: Image.Image) -> Image.Image:
        if image.mode != 'RGB':
            image = image.convert('RGB')

        width, height = image.size
        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
            ratio = min(MAX_IMAGE_DIMENSION / width, MAX_IMAGE_DIMENSION / height)
            new_size = (int(width * ratio), int(height * ratio))
            image = image.resize(new_size, Image.Resampling.LANCZOS)

        return image

    def extract_text_from_image(
        self,
        image: Image.Image,
        languages: List[str] = None,
        psm: int = 6,
    ) -> tuple[str, float]:
        if not languages:
            languages = settings.DEFAULT_OCR_LANGUAGES

        valid_langs = [l for l in languages if l in settings.SUPPORTED_OCR_LANGUAGES]
        if not valid_langs:
            valid_langs = settings.DEFAULT_OCR_LANGUAGES

        processed_image = self._preprocess_image(image)
        lang_param = '+'.join(valid_langs)
        config = f'--psm {psm}'

        try:
            text = pytesseract.image_to_string(processed_image, lang=lang_param, config=config)

            data = pytesseract.image_to_data(
                processed_image, lang=lang_param, config=config,
                output_type=pytesseract.Output.DICT
            )

            confidences = [float(conf) for conf in data['conf'] if conf != '-1']
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            confidence_score = avg_confidence / 100.0

            logger.info(f"OCR extracted {len(text)} chars (confidence: {confidence_score:.2%})")
            return text.strip(), confidence_score

        except Exception as e:
            logger.error(f"OCR failed: {e}")
            raise RuntimeError(f"OCR extraction failed: {str(e)}")

    def extract_text_from_images(
        self,
        images: List[Image.Image],
        languages: List[str] = None,
        psm: int = 6,
    ) -> tuple[str, float]:
        all_text = []
        all_confidences = []

        for i, image in enumerate(images):
            logger.info(f"Processing image {i+1}/{len(images)}")
            text, confidence = self.extract_text_from_image(image, languages, psm)
            all_text.append(f"--- Page {i+1} ---\n{text}")
            all_confidences.append(confidence)

        combined_text = "\n\n".join(all_text)
        avg_confidence = sum(all_confidences) / len(all_confidences) if all_confidences else 0.0

        logger.info(
            f"Total: {len(combined_text)} chars from {len(images)} images "
            f"(avg confidence: {avg_confidence:.2%})"
        )
        return combined_text, avg_confidence


_ocr_service_instance = None
_ocr_service_lock = threading.Lock()


def get_ocr_service() -> OCRService:
    global _ocr_service_instance
    if _ocr_service_instance is None:
        with _ocr_service_lock:
            if _ocr_service_instance is None:
                _ocr_service_instance = OCRService()
    return _ocr_service_instance
