"""Document model - individual uploaded file within a case."""

import enum

from sqlalchemy import Column, Integer, String, Text, Enum, DateTime, Float, ForeignKey, JSON, func
from app.core.database import Base


class DocType(str, enum.Enum):
    SALE_DEED = "sale_deed"
    ENCUMBRANCE_CERTIFICATE = "encumbrance_certificate"


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("property_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    doc_type = Column(Enum(DocType), nullable=False)
    filename = Column(String(500), nullable=False)
    file_path = Column(String(1000), nullable=False)
    page_count = Column(Integer, default=0)
    extracted_text = Column(Text, nullable=True)
    extracted_fields = Column(JSON, nullable=True)
    sections = Column(JSON, nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "doc_type": self.doc_type.value if self.doc_type else None,
            "filename": self.filename,
            "page_count": self.page_count,
            "extracted_fields": self.extracted_fields,
            "sections": self.sections,
            "ocr_confidence": self.ocr_confidence,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
