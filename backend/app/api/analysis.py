"""Analysis API - retrieve case results and risk reports."""

import logging
from typing import Optional, List
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func as sqla_func

from app.core.database import get_db
from app.models.property_case import PropertyCase, RiskLevel, CaseStatus
from app.models.document import Document, DocType
from app.models.risk_finding import RiskFinding

logger = logging.getLogger(__name__)
router = APIRouter()


# --- Document completeness constants ---

REQUIRED_DOCUMENTS = {
    "sale_deed": {
        "label": "Sale Deed",
        "description": "Primary document proving ownership transfer",
    },
    "encumbrance_certificate": {
        "label": "Encumbrance Certificate (EC)",
        "description": "Certificate showing all registered transactions and encumbrances on the property",
    },
}

RECOMMENDED_DOCUMENTS = {
    "tax_receipts": {
        "label": "Property Tax Receipts",
        "description": "Proof of tax payment; confirms property is registered with the local body",
    },
    "khata_certificate": {
        "label": "Khata Certificate / Patta",
        "description": "Revenue record confirming the owner's name in municipal records",
    },
    "mutation_extract": {
        "label": "Mutation Extract / RTC",
        "description": "Revenue department record showing ownership transfer in land records",
    },
    "previous_sale_deeds": {
        "label": "Previous Sale Deeds (Chain Documents)",
        "description": "Prior ownership chain for at least 13-30 years of title history",
    },
    "noc": {
        "label": "NOC from Society / Layout Authority",
        "description": "No Objection Certificate confirming no dues or disputes with the housing society or layout authority",
    },
}


def compute_verdict(risk_score: int, findings_dicts: list) -> dict:
    """Compute PROCEED / HOLD / REJECT verdict from score and findings."""
    high_count = sum(1 for f in findings_dicts if f.get("severity") == "high")
    medium_count = sum(1 for f in findings_dicts if f.get("severity") == "medium")
    low_count = sum(1 for f in findings_dicts if f.get("severity") == "low")

    if risk_score > 60 or high_count > 0:
        verdict = "reject"
        label = "REJECT"
        reasoning = (
            f"Significant risks detected ({high_count} high, {medium_count} medium severity). "
            "Detailed legal review by the bank's panel advocate is mandatory before proceeding with this property."
        )
    elif risk_score > 30 or medium_count > 0:
        verdict = "hold"
        label = "HOLD"
        reasoning = (
            f"Moderate risk indicators found ({medium_count} medium, {low_count} low severity). "
            "Additional verification and supporting documents required before proceeding."
        )
    else:
        verdict = "proceed"
        label = "PROCEED"
        reasoning = (
            "Property appears clean with no significant risk indicators. "
            "Standard due diligence sufficient for loan processing."
        )

    return {
        "verdict": verdict,
        "label": label,
        "reasoning": reasoning,
        "high_count": high_count,
        "medium_count": medium_count,
        "low_count": low_count,
    }


def compute_completeness(documents: list) -> dict:
    """Compute document completeness checklist from uploaded documents."""
    uploaded_types = set()
    for d in documents:
        if hasattr(d, "doc_type"):
            dt = d.doc_type.value if hasattr(d.doc_type, "value") else str(d.doc_type)
        else:
            dt = d.get("doc_type", "")
        uploaded_types.add(dt)

    checklist = {"uploaded": [], "missing_mandatory": [], "missing_recommended": []}

    for key, info in REQUIRED_DOCUMENTS.items():
        entry = {"key": key, "label": info["label"], "description": info["description"]}
        if key in uploaded_types:
            checklist["uploaded"].append(entry)
        else:
            checklist["missing_mandatory"].append(entry)

    for key, info in RECOMMENDED_DOCUMENTS.items():
        checklist["missing_recommended"].append(
            {"key": key, "label": info["label"], "description": info["description"]}
        )

    return checklist


@router.get("/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db)):
    """Portfolio-wide stats for the dashboard. Counts across ALL cases, not just a page."""
    total = db.query(sqla_func.count(PropertyCase.id)).scalar() or 0

    # Risk distribution across completed cases
    risk_counts = (
        db.query(PropertyCase.risk_level, sqla_func.count(PropertyCase.id))
        .filter(PropertyCase.status == CaseStatus.COMPLETED)
        .group_by(PropertyCase.risk_level)
        .all()
    )
    risk_dist = {r.value: 0 for r in RiskLevel}
    for level, count in risk_counts:
        risk_dist[level.value] = count

    completed = sum(risk_dist.values())

    # Status distribution
    status_counts = (
        db.query(PropertyCase.status, sqla_func.count(PropertyCase.id))
        .group_by(PropertyCase.status)
        .all()
    )
    status_dist = {}
    for s, count in status_counts:
        status_dist[s.value] = count

    # Average score and confidence for completed cases
    avg_row = (
        db.query(
            sqla_func.avg(PropertyCase.risk_score),
            sqla_func.avg(PropertyCase.ocr_confidence),
        )
        .filter(PropertyCase.status == CaseStatus.COMPLETED)
        .first()
    )
    avg_score = round(float(avg_row[0]), 1) if avg_row and avg_row[0] else 0
    avg_confidence = round(float(avg_row[1]) * 100, 1) if avg_row and avg_row[1] else 0

    # Monthly trend (last 6 months)
    cases_all = (
        db.query(PropertyCase)
        .filter(PropertyCase.status == CaseStatus.COMPLETED)
        .order_by(PropertyCase.created_at.desc())
        .all()
    )
    monthly = defaultdict(lambda: {"high": 0, "medium": 0, "low": 0, "total": 0})
    for c in cases_all:
        if c.created_at:
            key = c.created_at.strftime("%Y-%m")
            monthly[key]["total"] += 1
            level = c.risk_level.value if c.risk_level else "unknown"
            if level in ("high", "medium", "low"):
                monthly[key][level] += 1
    # Take last 6 months sorted
    sorted_months = sorted(monthly.keys())[-6:]
    trend = [{"month": m, **monthly[m]} for m in sorted_months]

    return {
        "total_cases": total,
        "completed": completed,
        "risk_distribution": {
            "high": risk_dist.get("high", 0),
            "medium": risk_dist.get("medium", 0),
            "low": risk_dist.get("low", 0),
        },
        "status_distribution": status_dist,
        "avg_score": avg_score,
        "avg_confidence": avg_confidence,
        "monthly_trend": trend,
    }


@router.get("/cases")
def list_cases(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    risk_level: Optional[str] = Query(None, description="Filter by risk level"),
    status: Optional[str] = Query(None, description="Filter by case status"),
    search: Optional[str] = Query(None, description="Search party names, survey numbers, locations"),
    db: Session = Depends(get_db),
):
    """List all property cases with pagination, filters, and text search."""
    query = db.query(PropertyCase)

    if risk_level:
        try:
            query = query.filter(PropertyCase.risk_level == RiskLevel(risk_level))
        except ValueError:
            pass

    if status:
        try:
            query = query.filter(PropertyCase.status == CaseStatus(status))
        except ValueError:
            pass

    if search and search.strip():
        term = f"%{search.strip()}%"
        # Search through document extracted text for party names, survey numbers, etc.
        matching_case_ids = (
            db.query(Document.case_id)
            .filter(Document.extracted_text.ilike(term))
            .distinct()
            .subquery()
        )
        query = query.filter(PropertyCase.id.in_(matching_case_ids))

    total = query.count()
    cases = query.order_by(PropertyCase.created_at.desc()).offset(skip).limit(limit).all()

    return {
        "total": total,
        "cases": [c.to_dict() for c in cases],
    }


@router.get("/cases/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db)):
    """Get full case report with documents and risk findings."""
    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = db.query(Document).filter(Document.case_id == case_id).all()
    findings = db.query(RiskFinding).filter(RiskFinding.case_id == case_id).all()

    findings_dicts = [f.to_dict() for f in findings]
    verdict = compute_verdict(case.risk_score or 0, findings_dicts)
    completeness = compute_completeness(documents)

    return {
        **case.to_dict(),
        "documents": [d.to_dict() for d in documents],
        "findings": findings_dicts,
        "verdict": verdict,
        "completeness": completeness,
    }


@router.get("/cases/{case_id}/chain")
def get_ownership_chain(case_id: int, db: Session = Depends(get_db)):
    """Get ownership chain data for a case."""
    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.doc_type == DocType.SALE_DEED)
        .all()
    )

    chain = []
    gaps = []

    for doc in documents:
        fields = doc.extracted_fields or {}
        parties = fields.get("parties", {})

        chain.append({
            "document_id": doc.id,
            "filename": doc.filename,
            "seller": parties.get("seller_name", "Unknown"),
            "buyer": parties.get("buyer_name", "Unknown"),
            "date": fields.get("registration", {}).get("date"),
            "registration_number": fields.get("registration", {}).get("registration_number"),
        })

    # Detect gaps in ownership chain
    for i in range(1, len(chain)):
        prev_buyer = chain[i - 1].get("buyer", "").lower().strip()
        curr_seller = chain[i].get("seller", "").lower().strip()

        if prev_buyer and curr_seller and prev_buyer != curr_seller:
            gaps.append({
                "between": [chain[i - 1]["filename"], chain[i]["filename"]],
                "expected_seller": chain[i - 1]["buyer"],
                "actual_seller": chain[i]["seller"],
            })

    return {
        "case_id": case_id,
        "chain": chain,
        "gaps": gaps,
        "has_gaps": len(gaps) > 0,
    }


@router.get("/cases/{case_id}/ec-timeline")
def get_ec_timeline(case_id: int, db: Session = Depends(get_db)):
    """Get EC transaction timeline for a case."""
    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    ec_docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.doc_type == DocType.ENCUMBRANCE_CERTIFICATE)
        .all()
    )

    timeline = []
    active_encumbrances = []

    for doc in ec_docs:
        fields = doc.extracted_fields or {}

        transactions = fields.get("transactions", [])
        if isinstance(transactions, list):
            for txn in transactions:
                if not isinstance(txn, dict):
                    continue
                timeline.append({
                    "date": txn.get("date"),
                    "nature": txn.get("nature", "unknown"),
                    "executed_by": txn.get("executed_by"),
                    "in_favor_of": txn.get("in_favor_of"),
                    "document_number": txn.get("document_number"),
                    "consideration_amount": txn.get("consideration_amount"),
                    "remarks": txn.get("remarks"),
                })

        encumbrances = fields.get("encumbrances", [])
        if isinstance(encumbrances, list):
            for enc in encumbrances:
                if isinstance(enc, dict) and enc.get("status", "").lower() == "active":
                    active_encumbrances.append({
                        "type": enc.get("type"),
                        "details": enc.get("details"),
                        "date": enc.get("date"),
                        "in_favor_of": enc.get("in_favor_of"),
                    })

    # Sort timeline by date
    timeline.sort(key=lambda e: e.get("date") or "")

    return {
        "case_id": case_id,
        "timeline": timeline,
        "active_encumbrances": active_encumbrances,
        "total_transactions": len(timeline),
    }
