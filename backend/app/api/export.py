"""Export API - Excel, JSON, and PDF export of case reports."""

import io
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.property_case import PropertyCase
from app.models.document import Document
from app.models.risk_finding import RiskFinding
from app.api.analysis import compute_verdict, compute_completeness

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/cases/{case_id}/export/json")
def export_json(case_id: int, db: Session = Depends(get_db)):
    """Export case report as JSON."""
    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = db.query(Document).filter(Document.case_id == case_id).all()
    findings = db.query(RiskFinding).filter(RiskFinding.case_id == case_id).all()

    findings_dicts = [f.to_dict() for f in findings]
    verdict = compute_verdict(case.risk_score or 0, findings_dicts)
    completeness = compute_completeness(documents)

    report = {
        "report_generated_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": (
            "This system provides AI-assisted document screening. "
            "Final legal opinion remains with authorized legal personnel."
        ),
        "case": case.to_dict(),
        "verdict": verdict,
        "completeness": completeness,
        "documents": [d.to_dict() for d in documents],
        "findings": findings_dicts,
    }

    content = json.dumps(report, indent=2, default=str)
    return StreamingResponse(
        io.BytesIO(content.encode()),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=case_{case_id}_report.json"},
    )


@router.get("/cases/{case_id}/export/excel")
def export_excel(case_id: int, db: Session = Depends(get_db)):
    """Export case report as Excel workbook."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise HTTPException(status_code=500, detail="openpyxl not installed")

    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = db.query(Document).filter(Document.case_id == case_id).all()
    findings = db.query(RiskFinding).filter(RiskFinding.case_id == case_id).all()

    findings_dicts = [f.to_dict() for f in findings]
    verdict = compute_verdict(case.risk_score or 0, findings_dicts)
    completeness = compute_completeness(documents)

    wb = Workbook()

    # --- Summary Sheet ---
    ws = wb.active
    ws.title = "Risk Summary"

    header_font = Font(bold=True, size=14)
    label_font = Font(bold=True, size=11)
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin'),
    )

    risk_colors = {"high": "FF0000", "medium": "FFA500", "low": "00AA00", "unknown": "808080"}
    risk_color = risk_colors.get(case.risk_level.value if case.risk_level else "unknown", "808080")

    ws['A1'] = "Property Risk Intelligence Report"
    ws['A1'].font = Font(bold=True, size=16)

    ws['A3'] = "Case ID"
    ws['B3'] = case.id
    ws['A4'] = "Risk Level"
    ws['B4'] = case.risk_level.value.upper() if case.risk_level else "UNKNOWN"
    ws['B4'].font = Font(bold=True, color=risk_color)
    ws['A5'] = "Risk Score"
    ws['B5'] = case.risk_score or 0
    ws['A6'] = "Status"
    ws['B6'] = case.status.value if case.status else "unknown"
    ws['A7'] = "OCR Confidence"
    ws['B7'] = f"{(case.ocr_confidence or 0) * 100:.1f}%"
    ws['A8'] = "Created"
    ws['B8'] = case.created_at.isoformat() if case.created_at else ""

    for row in range(3, 9):
        ws[f'A{row}'].font = label_font

    # Verdict
    verdict_colors = {"proceed": "00AA00", "hold": "FFA500", "reject": "FF0000"}
    ws['A10'] = "Verdict"
    ws['A10'].font = label_font
    ws['B10'] = verdict["label"]
    ws['B10'].font = Font(bold=True, color=verdict_colors.get(verdict["verdict"], "808080"))
    ws['A11'] = "Verdict Reasoning"
    ws['A11'].font = label_font
    ws['B11'] = verdict["reasoning"]
    ws['A12'] = "Findings Count"
    ws['A12'].font = label_font
    ws['B12'] = f"{verdict['high_count']} High, {verdict['medium_count']} Medium, {verdict['low_count']} Low"

    # Risk Explanation
    ws['A14'] = "Risk Explanation"
    ws['A14'].font = label_font
    ws['B14'] = case.risk_explanation or "N/A"

    # Document Completeness
    ws['A16'] = "Document Completeness"
    ws['A16'].font = header_font
    row_idx = 17
    for item in completeness.get("uploaded", []):
        ws.cell(row=row_idx, column=1, value="UPLOADED")
        ws.cell(row=row_idx, column=1).font = Font(color="00AA00", bold=True)
        ws.cell(row=row_idx, column=2, value=item["label"])
        row_idx += 1
    for item in completeness.get("missing_mandatory", []):
        ws.cell(row=row_idx, column=1, value="MISSING (Required)")
        ws.cell(row=row_idx, column=1).font = Font(color="FF0000", bold=True)
        ws.cell(row=row_idx, column=2, value=item["label"])
        row_idx += 1
    for item in completeness.get("missing_recommended", []):
        ws.cell(row=row_idx, column=1, value="Not uploaded")
        ws.cell(row=row_idx, column=1).font = Font(color="808080")
        ws.cell(row=row_idx, column=2, value=f"{item['label']} (Recommended)")
        row_idx += 1

    row_idx += 1
    ws.cell(row=row_idx, column=1, value="Disclaimer")
    ws.cell(row=row_idx, column=1).font = Font(bold=True, italic=True, size=10)
    ws.cell(row=row_idx + 1, column=1, value=(
        "This system provides AI-assisted document screening. "
        "Final legal opinion remains with authorized legal personnel."
    ))

    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 60

    # --- Documents Sheet ---
    ws2 = wb.create_sheet("Documents")
    headers = ["ID", "Type", "Filename", "Pages", "OCR Confidence", "Created"]
    for col, h in enumerate(headers, 1):
        cell = ws2.cell(row=1, column=col, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", fill_type="solid")

    for i, doc in enumerate(documents, 2):
        ws2.cell(row=i, column=1, value=doc.id)
        ws2.cell(row=i, column=2, value=doc.doc_type.value if doc.doc_type else "")
        ws2.cell(row=i, column=3, value=doc.filename)
        ws2.cell(row=i, column=4, value=doc.page_count or 0)
        ws2.cell(row=i, column=5, value=f"{(doc.ocr_confidence or 0) * 100:.1f}%")
        ws2.cell(row=i, column=6, value=doc.created_at.isoformat() if doc.created_at else "")

    # --- Findings Sheet ---
    ws3 = wb.create_sheet("Risk Findings")
    headers = ["ID", "Type", "Severity", "Title", "Description", "Recommendation", "Page", "Clause Text"]
    for col, h in enumerate(headers, 1):
        cell = ws3.cell(row=1, column=col, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="C00000", fill_type="solid")

    severity_colors = {"high": "FFC7CE", "medium": "FFEB9C", "low": "C6EFCE"}

    for i, finding in enumerate(findings, 2):
        ws3.cell(row=i, column=1, value=finding.id)
        ws3.cell(row=i, column=2, value=finding.finding_type.value if finding.finding_type else "")
        sev = finding.severity.value if finding.severity else ""
        ws3.cell(row=i, column=3, value=sev.upper())
        if sev in severity_colors:
            ws3.cell(row=i, column=3).fill = PatternFill(
                start_color=severity_colors[sev], fill_type="solid"
            )
        ws3.cell(row=i, column=4, value=finding.title)
        ws3.cell(row=i, column=5, value=finding.description or "")
        meta = finding.extra_data if isinstance(finding.extra_data, dict) else {}
        ws3.cell(row=i, column=6, value=meta.get("recommendation", ""))
        ws3.cell(row=i, column=7, value=finding.page_number)
        ws3.cell(row=i, column=8, value=finding.clause_text or "")

    for ws_item in [ws2, ws3]:
        for col in ws_item.columns:
            max_length = 0
            for cell in col:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            ws_item.column_dimensions[col[0].column_letter].width = min(max_length + 2, 50)

    # --- Extracted Fields Sheet ---
    ws4 = wb.create_sheet("Extracted Fields")
    row = 1

    for doc in documents:
        ws4.cell(row=row, column=1, value=f"Document: {doc.filename}")
        ws4.cell(row=row, column=1).font = Font(bold=True, size=12)
        row += 1

        fields = doc.extracted_fields or {}
        for section_name, section_data in fields.items():
            ws4.cell(row=row, column=1, value=section_name.replace("_", " ").title())
            ws4.cell(row=row, column=1).font = Font(bold=True)
            row += 1

            if isinstance(section_data, dict):
                for key, value in section_data.items():
                    ws4.cell(row=row, column=2, value=key.replace("_", " ").title())
                    ws4.cell(row=row, column=3, value=str(value) if value else "")
                    row += 1
            elif isinstance(section_data, list):
                for item in section_data:
                    ws4.cell(row=row, column=2, value=str(item))
                    row += 1

        row += 1

    ws4.column_dimensions['A'].width = 20
    ws4.column_dimensions['B'].width = 30
    ws4.column_dimensions['C'].width = 50

    # Save to bytes
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=case_{case_id}_report.xlsx"},
    )


# ---------- PDF Export ----------

import os
from fontTools import subset as _ftsubset

# Monkeypatch fontTools Subsetter to retain GSUB/GPOS/GDEF tables.
# fpdf2 drops these by default, but they're essential for complex Indic script
# rendering (Kannada conjuncts, etc.) in PDF viewers.
_orig_ft_subset = _ftsubset.Subsetter.subset


def _patched_ft_subset(self, font, *args, **kwargs):
    for table in ("GSUB", "GPOS", "GDEF"):
        if table in self.options.drop_tables:
            self.options.drop_tables.remove(table)
    return _orig_ft_subset(self, font, *args, **kwargs)


_ftsubset.Subsetter.subset = _patched_ft_subset

# Unicode font supporting Indian scripts (Kannada, Hindi, Telugu, Tamil, etc.)
_NIRMALA_REGULAR = "C:/Windows/Fonts/Nirmala.ttf"
_NIRMALA_BOLD = "C:/Windows/Fonts/NirmalaB.ttf"
_HAS_UNICODE_FONT = os.path.exists(_NIRMALA_REGULAR)
_PDF_FONT = "NirmalaUI" if _HAS_UNICODE_FONT else "Helvetica"

_STRIP_CHARS = {
    "\u200b",  # Zero Width Space
    "\u200c",  # Zero Width Non-Joiner (ZWNJ)
    "\u200d",  # Zero Width Joiner (ZWJ)
    "\u200e",  # Left-to-Right Mark
    "\u200f",  # Right-to-Left Mark
    "\u00ad",  # Soft Hyphen
    "\ufeff",  # BOM / Zero Width No-Break Space
    "\u2028",  # Line Separator
    "\u2029",  # Paragraph Separator
}

# Reverse cp1252 / Latin-1 mapping: Unicode char -> original byte value.
# Used to repair mojibake (UTF-8 bytes misinterpreted as cp1252/Latin-1).
_CHAR_TO_BYTE: dict[str, int] = {}
for _b in range(0x80, 0x100):
    try:
        _CHAR_TO_BYTE[bytes([_b]).decode("cp1252")] = _b
    except Exception:
        pass
for _b in range(0x80, 0xA0):
    _ch = chr(_b)
    if _ch not in _CHAR_TO_BYTE:
        _CHAR_TO_BYTE[_ch] = _b
for _b in range(0x80, 0x100):
    _CHAR_TO_BYTE[chr(0xDC00 + _b)] = _b  # surrogateescape values


def _fix_mojibake(text: str) -> str:
    """Repair text where UTF-8 bytes were misinterpreted as cp1252/Latin-1."""
    result: list[str] = []
    byte_buf = bytearray()

    def _flush():
        nonlocal byte_buf
        if byte_buf:
            try:
                result.append(byte_buf.decode("utf-8"))
            except UnicodeDecodeError:
                result.append(byte_buf.decode("utf-8", "replace"))
            byte_buf = bytearray()

    for ch in text:
        if ch in _CHAR_TO_BYTE:
            byte_buf.append(_CHAR_TO_BYTE[ch])
        else:
            _flush()
            result.append(ch)

    _flush()
    return "".join(result)


def _sanitize_text(text: str) -> str:
    """Clean text for PDF: fix mojibake, strip control/zero-width chars."""
    if not text:
        return ""
    text = str(text)
    text = _fix_mojibake(text)
    return "".join(
        ch for ch in text
        if (ch >= " " or ch in "\n\r\t")
        and ch not in _STRIP_CHARS
        and not ("\ud800" <= ch <= "\udfff")
    )


def _setup_pdf_fonts(pdf):
    """Register Unicode fonts on the PDF instance."""
    if _HAS_UNICODE_FONT:
        pdf.add_font(_PDF_FONT, "", _NIRMALA_REGULAR)
        pdf.add_font(_PDF_FONT, "B", _NIRMALA_BOLD)
        pdf.add_font(_PDF_FONT, "I", _NIRMALA_REGULAR)


def _w(pdf):
    """Get effective page width."""
    return pdf.w - pdf.l_margin - pdf.r_margin


def _reset(pdf):
    """Reset cursor to left margin."""
    pdf.set_x(pdf.l_margin)


def _safe_multi_cell(pdf, h, text, **kwargs):
    """multi_cell with guaranteed safe cursor position and width."""
    _reset(pdf)
    pdf.multi_cell(w=_w(pdf), h=h, text=text, **kwargs)
    _reset(pdf)


def _pdf_section_header(pdf, title: str):
    """Render a styled section header."""
    _reset(pdf)
    pdf.set_font(_PDF_FONT, "B", 13)
    pdf.set_text_color(30, 58, 138)
    _safe_multi_cell(pdf, 10, _sanitize_text(title))
    x = pdf.l_margin
    pdf.set_draw_color(30, 58, 138)
    pdf.line(x, pdf.get_y(), x + 170, pdf.get_y())
    pdf.ln(3)
    pdf.set_text_color(0, 0, 0)
    _reset(pdf)


def _pdf_key_value(pdf, key: str, value: str):
    """Render a key-value pair."""
    _reset(pdf)
    pdf.set_font(_PDF_FONT, "", 10)
    _safe_multi_cell(pdf, 6, f"  {key}: {_sanitize_text(str(value))[:80]}")


@router.get("/cases/{case_id}/export/pdf")
def export_pdf(case_id: int, db: Session = Depends(get_db)):
    """Export case report as professional PDF."""
    try:
        from fpdf import FPDF
    except ImportError:
        raise HTTPException(status_code=500, detail="fpdf2 not installed")

    case = db.query(PropertyCase).filter(PropertyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = db.query(Document).filter(Document.case_id == case_id).all()
    findings = db.query(RiskFinding).filter(RiskFinding.case_id == case_id).all()

    findings_dicts = [f.to_dict() for f in findings]
    verdict = compute_verdict(case.risk_score or 0, findings_dicts)
    completeness = compute_completeness(documents)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    _setup_pdf_fonts(pdf)

    # Enable HarfBuzz text shaping for complex scripts (Kannada conjuncts, etc.)
    try:
        pdf.set_text_shaping(use_shaping_engine=True)
    except Exception:
        pass
    pdf.add_page()

    # --- Header ---
    pdf.set_font(_PDF_FONT, "B", 18)
    _reset(pdf)
    _safe_multi_cell(pdf, 12, "Property Risk Intelligence Report", align="C")
    pdf.set_font(_PDF_FONT, "", 10)
    _safe_multi_cell(
        pdf, 6,
        f"Case #{case.id}  |  Generated: {datetime.now().strftime('%d %b %Y, %H:%M')}",
        align="C",
    )
    pdf.ln(5)

    # --- Verdict Banner ---
    verdict_colors = {"proceed": (34, 197, 94), "hold": (245, 158, 11), "reject": (239, 68, 68)}
    vc = verdict_colors.get(verdict["verdict"], (156, 163, 175))
    pdf.set_fill_color(*vc)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(_PDF_FONT, "B", 14)
    _reset(pdf)
    _safe_multi_cell(pdf, 12, f"  VERDICT: {verdict['label']}", fill=True)
    pdf.set_text_color(60, 60, 60)
    pdf.set_font(_PDF_FONT, "", 9)
    _safe_multi_cell(pdf, 5, _sanitize_text(verdict["reasoning"]))
    pdf.ln(4)

    # --- Executive Summary ---
    _pdf_section_header(pdf, "Executive Summary")
    risk_level = case.risk_level.value.upper() if case.risk_level else "UNKNOWN"
    _pdf_key_value(pdf, "Risk Level", risk_level)
    _pdf_key_value(pdf, "Risk Score", f"{case.risk_score or 0} / 100")
    _pdf_key_value(pdf, "OCR Confidence", f"{(case.ocr_confidence or 0) * 100:.1f}%")
    _pdf_key_value(pdf, "Processing Time", f"{(case.processing_time_ms or 0) / 1000:.1f}s")
    if case.risk_explanation:
        pdf.ln(2)
        pdf.set_font(_PDF_FONT, "", 9)
        _safe_multi_cell(pdf, 4, _sanitize_text(case.risk_explanation))
    pdf.ln(4)

    # --- Document Completeness ---
    _pdf_section_header(pdf, "Document Completeness")
    for item in completeness.get("uploaded", []):
        pdf.set_font(_PDF_FONT, "", 10)
        pdf.set_text_color(22, 163, 74)
        _safe_multi_cell(pdf, 6, f"  [UPLOADED]  {item['label']}")
    for item in completeness.get("missing_mandatory", []):
        pdf.set_font(_PDF_FONT, "", 10)
        pdf.set_text_color(220, 38, 38)
        _safe_multi_cell(pdf, 6, f"  [MISSING]   {item['label']} (Required)")
    for item in completeness.get("missing_recommended", []):
        pdf.set_font(_PDF_FONT, "", 9)
        pdf.set_text_color(120, 120, 120)
        _safe_multi_cell(pdf, 5, f"  [--]  {item['label']} (Recommended)")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

    # --- Documents Analyzed ---
    _pdf_section_header(pdf, "Documents Analyzed")
    for doc in documents:
        doc_label = "Sale Deed" if doc.doc_type.value == "sale_deed" else "Encumbrance Certificate"
        conf = f"{(doc.ocr_confidence or 0) * 100:.1f}%"
        pdf.set_font(_PDF_FONT, "", 10)
        fname = _sanitize_text(doc.filename)[:60]
        _safe_multi_cell(pdf, 6, f"  {doc_label}: {fname} (Pages: {doc.page_count or 0}, Confidence: {conf})")
    pdf.ln(4)

    # --- Risk Findings ---
    _pdf_section_header(pdf, f"Risk Findings ({len(findings)})")
    severity_order = {"high": 0, "medium": 1, "low": 2}
    sorted_findings = sorted(findings, key=lambda f: severity_order.get(
        f.severity.value if hasattr(f.severity, "value") else str(f.severity), 3
    ))

    for f in sorted_findings:
        sev = f.severity.value if hasattr(f.severity, "value") else str(f.severity)
        ft = f.finding_type.value if hasattr(f.finding_type, "value") else str(f.finding_type)

        if sev == "high":
            pdf.set_text_color(220, 38, 38)
        elif sev == "medium":
            pdf.set_text_color(217, 119, 6)
        else:
            pdf.set_text_color(22, 163, 74)

        pdf.set_font(_PDF_FONT, "B", 10)
        title_text = _sanitize_text(f.title)[:100]
        _safe_multi_cell(pdf, 5, f"[{sev.upper()}] [{ft.replace('_', ' ').upper()}] {title_text}")
        pdf.set_text_color(0, 0, 0)

        if f.description:
            pdf.set_font(_PDF_FONT, "", 9)
            _safe_multi_cell(pdf, 4, _sanitize_text(f.description)[:500])

        meta = f.extra_data if isinstance(f.extra_data, dict) else {}
        rec = meta.get("recommendation", "")
        if rec:
            pdf.set_font(_PDF_FONT, "I", 9)
            _safe_multi_cell(pdf, 4, f"Recommendation: {_sanitize_text(rec)[:500]}")

        if f.clause_text:
            pdf.set_font(_PDF_FONT, "", 8)
            clause_preview = f.clause_text[:200] + ("..." if len(f.clause_text) > 200 else "")
            _safe_multi_cell(pdf, 4, f'Clause: "{_sanitize_text(clause_preview)}"')

        pdf.ln(3)

    # --- Extracted Fields Summary ---
    _pdf_section_header(pdf, "Extracted Fields Summary")
    for doc in documents:
        doc_label = "Sale Deed" if doc.doc_type.value == "sale_deed" else "EC"
        pdf.set_font(_PDF_FONT, "B", 10)
        _safe_multi_cell(pdf, 7, f"{doc_label}: {_sanitize_text(doc.filename)[:60]}")

        fields = doc.extracted_fields or {}
        for section_name, section_data in fields.items():
            if section_name in ("confidence", "risk_flags"):
                continue
            pdf.set_font(_PDF_FONT, "B", 9)
            _safe_multi_cell(pdf, 6, f"  {section_name.replace('_', ' ').title()}")

            if isinstance(section_data, dict):
                for k, v in section_data.items():
                    if v is not None:
                        pdf.set_font(_PDF_FONT, "", 9)
                        if isinstance(v, (dict, list)):
                            val_str = _sanitize_text(json.dumps(v, ensure_ascii=False))[:80]
                        else:
                            val_str = _sanitize_text(str(v))[:80]
                        _safe_multi_cell(pdf, 5, f"    {k.replace('_', ' ').title()}: {val_str}")
        pdf.ln(3)

    # --- Disclaimer ---
    pdf.ln(8)
    pdf.set_font(_PDF_FONT, "I", 8)
    pdf.set_text_color(128, 128, 128)
    _safe_multi_cell(pdf, 4, (
        "DISCLAIMER: This report is generated by an AI-assisted document screening system. "
        "It is intended for preliminary risk assessment only. Final legal opinion and due diligence "
        "must be conducted by authorized legal personnel. The system developers accept no liability "
        "for decisions made based on this report."
    ))

    output = io.BytesIO()
    output.write(pdf.output())
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=case_{case_id}_report.pdf"},
    )
