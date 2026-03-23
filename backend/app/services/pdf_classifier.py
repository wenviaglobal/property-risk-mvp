"""PDF classification service to determine processing strategy."""

import logging
import threading
from pathlib import Path
from typing import List, Optional, Dict
from dataclasses import dataclass
from enum import Enum

import fitz  # PyMuPDF
from PIL import Image
import io

logger = logging.getLogger(__name__)


class PDFType(str, Enum):
    TEXT_ONLY = "text_only"
    IMAGE_HEAVY = "image_heavy"
    IMAGE_LIGHT = "image_light"
    MIXED = "mixed"


@dataclass
class PDFClassification:
    pdf_type: PDFType
    page_count: int
    image_count: int
    has_text: bool
    text_length: int
    images: List[Image.Image]
    text_content: str


class PDFClassifier:
    def __init__(
        self,
        image_threshold: int = 2,
        min_image_width: int = 200,
        min_image_height: int = 200,
        min_image_area: int = 40000,
    ):
        self.image_threshold = image_threshold
        self.min_image_width = min_image_width
        self.min_image_height = min_image_height
        self.min_image_area = min_image_area

    def classify_pdf(self, pdf_path: Path) -> PDFClassification:
        logger.info(f"Classifying PDF: {pdf_path}")

        doc = fitz.open(pdf_path)
        page_count = len(doc)

        text_content = ""
        for page in doc:
            text_content += page.get_text()

        has_text = len(text_content.strip()) > 50
        text_length = len(text_content.strip())

        images = []
        real_image_count = 0

        for page_num in range(len(doc)):
            page = doc[page_num]
            image_list = page.get_images()

            for img_index, img in enumerate(image_list):
                try:
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    pil_image = Image.open(io.BytesIO(image_bytes))
                    width, height = pil_image.size
                    area = width * height

                    if (width >= self.min_image_width and
                        height >= self.min_image_height and
                        area >= self.min_image_area):
                        if pil_image.mode != 'RGB':
                            pil_image = pil_image.convert('RGB')
                        images.append(pil_image)
                        real_image_count += 1
                except Exception as e:
                    logger.warning(f"Failed to extract image {img_index} from page {page_num}: {e}")

        doc.close()
        image_count = real_image_count

        if image_count == 0 and has_text:
            pdf_type = PDFType.TEXT_ONLY
        elif image_count > self.image_threshold and not has_text:
            pdf_type = PDFType.IMAGE_HEAVY
        elif image_count <= self.image_threshold and not has_text and page_count <= 5:
            pdf_type = PDFType.IMAGE_LIGHT
        elif image_count <= self.image_threshold and not has_text and page_count > 5:
            pdf_type = PDFType.IMAGE_HEAVY
        else:
            if has_text and text_length > 500:
                pdf_type = PDFType.TEXT_ONLY
            elif image_count <= self.image_threshold and page_count <= 5:
                pdf_type = PDFType.IMAGE_LIGHT
            elif image_count <= self.image_threshold and page_count > 5:
                pdf_type = PDFType.IMAGE_HEAVY
            else:
                pdf_type = PDFType.MIXED

        logger.info(
            f"PDF classified: type={pdf_type.value}, pages={page_count}, "
            f"images={image_count}, has_text={has_text}, text_len={text_length}"
        )

        return PDFClassification(
            pdf_type=pdf_type,
            page_count=page_count,
            image_count=image_count,
            has_text=has_text,
            text_length=text_length,
            images=images,
            text_content=text_content,
        )

    def render_all_pages_to_images(self, pdf_path: Path, dpi: int = 250) -> List[Image.Image]:
        doc = fitz.open(pdf_path)
        images = []
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)

        for page_num in range(len(doc)):
            page = doc[page_num]
            pix = page.get_pixmap(matrix=mat)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            images.append(img)

        doc.close()
        logger.info(f"Rendered {len(images)} pages at {dpi} DPI")
        return images


_pdf_classifier_instance = None
_pdf_classifier_lock = threading.Lock()


def get_pdf_classifier() -> PDFClassifier:
    global _pdf_classifier_instance
    if _pdf_classifier_instance is None:
        with _pdf_classifier_lock:
            if _pdf_classifier_instance is None:
                _pdf_classifier_instance = PDFClassifier(image_threshold=2)
    return _pdf_classifier_instance
