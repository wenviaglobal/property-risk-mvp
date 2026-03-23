"""Risk scoring - calculate risk score and level from findings."""

import logging
from typing import List, Tuple

from app.models.property_case import RiskLevel

logger = logging.getLogger(__name__)


def calculate_score(findings: list) -> Tuple[int, RiskLevel, str]:
    """Calculate risk score (0-100), risk level, and structured explanation for banks.

    Scoring logic:
    - No findings -> Low Risk (score 10)
    - Only low-severity -> Low Risk (15-30)
    - Medium severity present -> Medium Risk (31-60)
    - High severity present -> High Risk (61-100)
    """
    if not findings:
        return (
            10,
            RiskLevel.LOW,
            "Risk Summary: No risk indicators detected. "
            "The document appears clean with no encumbrances, legal disputes, or ownership issues found. "
            "Standard verification recommended as part of due diligence.",
        )

    high_count = 0
    medium_count = 0
    low_count = 0
    high_titles = []
    medium_titles = []
    low_titles = []
    inconsistency_titles = []
    missing_titles = []

    for f in findings:
        sev = f.severity if hasattr(f, "severity") else f.get("severity", "low")
        severity = sev.value if hasattr(sev, "value") else sev
        ft = f.finding_type if hasattr(f, "finding_type") else f.get("finding_type", "")
        finding_type = ft.value if hasattr(ft, "value") else ft
        title = f.title if hasattr(f, "title") else f.get("title", "")

        if severity == "high":
            high_count += 1
            high_titles.append(title)
        elif severity == "medium":
            medium_count += 1
            medium_titles.append(title)
        else:
            low_count += 1
            low_titles.append(title)

        if finding_type == "inconsistency":
            inconsistency_titles.append(title)
        elif finding_type == "missing_field":
            missing_titles.append(title)

    # Calculate score — diminishing returns to avoid inflated scores
    # from multiple genuine findings in complex documents.
    # First high finding = 20, subsequent = 10 each (diminishing)
    # First medium = 8, subsequent = 5 each
    # Low findings = 2 each
    score = 10
    if high_count > 0:
        score += 20 + max(0, high_count - 1) * 10
    score += min(medium_count, 1) * 8 + max(0, medium_count - 1) * 5
    score += low_count * 2
    score = min(score, 100)

    # Determine level — require more evidence for HIGH
    if high_count >= 2 or score > 60:
        level = RiskLevel.HIGH
    elif high_count == 1 or medium_count >= 2 or score > 35:
        level = RiskLevel.MEDIUM
    elif medium_count > 0 or score > 20:
        level = RiskLevel.MEDIUM
    else:
        level = RiskLevel.LOW

    # Build structured explanation for banks
    total = high_count + medium_count + low_count
    parts = [f"Risk Summary: {total} indicator(s) found — {high_count} high, {medium_count} medium, {low_count} low severity."]

    if high_titles:
        items = "; ".join(high_titles[:4])
        parts.append(f"HIGH: {items}.")

    if medium_titles:
        items = "; ".join(medium_titles[:3])
        parts.append(f"MEDIUM: {items}.")

    if low_titles:
        items = "; ".join(low_titles[:2])
        parts.append(f"LOW: {items}.")

    # Add recommendation based on level
    if level == RiskLevel.HIGH:
        parts.append(
            "Recommendation: Detailed legal review required before proceeding with this property. "
            "Engage a qualified property lawyer to verify all findings and obtain necessary clearance certificates."
        )
    elif level == RiskLevel.MEDIUM:
        parts.append(
            "Recommendation: Additional verification required. Obtain supporting documents for flagged items "
            "and verify with the sub-registrar office before proceeding."
        )
    else:
        parts.append(
            "Recommendation: Standard due diligence sufficient. Minor items noted for reference."
        )

    explanation = "\n".join(parts)

    logger.info(
        f"Risk score: {score}/100, level={level.value}, "
        f"findings: {high_count}H/{medium_count}M/{low_count}L"
    )

    return score, level, explanation
