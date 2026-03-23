"""PropertyCase model - groups documents for a single property analysis."""

import enum

from sqlalchemy import Column, Integer, String, Text, Enum, DateTime, Float, func
from app.core.database import Base


class CaseStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"


class PropertyCase(Base):
    __tablename__ = "property_cases"

    id = Column(Integer, primary_key=True, index=True)
    status = Column(Enum(CaseStatus), default=CaseStatus.PENDING, nullable=False)
    risk_level = Column(Enum(RiskLevel), default=RiskLevel.UNKNOWN, nullable=False)
    risk_score = Column(Integer, default=0)
    risk_explanation = Column(Text, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    languages = Column(String(100), default="eng")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    def to_dict(self):
        return {
            "id": self.id,
            "status": self.status.value if self.status else None,
            "risk_level": self.risk_level.value if self.risk_level else None,
            "risk_score": self.risk_score,
            "risk_explanation": self.risk_explanation,
            "processing_time_ms": self.processing_time_ms,
            "ocr_confidence": self.ocr_confidence,
            "languages": self.languages,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
