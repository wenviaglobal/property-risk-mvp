"""RiskFinding model - individual risk flag detected in a document."""

import enum

from sqlalchemy import Column, Integer, String, Text, Enum, DateTime, ForeignKey, JSON, func
from app.core.database import Base


class FindingType(str, enum.Enum):
    KEYWORD = "keyword"
    INCONSISTENCY = "inconsistency"
    CHAIN_GAP = "chain_gap"
    MISSING_FIELD = "missing_field"


class Severity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskFinding(Base):
    __tablename__ = "risk_findings"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("property_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True)
    finding_type = Column(Enum(FindingType), nullable=False)
    severity = Column(Enum(Severity), nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    page_number = Column(Integer, nullable=True)
    clause_text = Column(Text, nullable=True)
    extra_data = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    def to_dict(self):
        meta = self.extra_data or {}
        return {
            "id": self.id,
            "case_id": self.case_id,
            "document_id": self.document_id,
            "finding_type": self.finding_type.value if self.finding_type else None,
            "severity": self.severity.value if self.severity else None,
            "title": self.title,
            "description": self.description,
            "recommendation": meta.get("recommendation") if isinstance(meta, dict) else None,
            "page_number": self.page_number,
            "clause_text": self.clause_text,
            "metadata": meta,
        }
