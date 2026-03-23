"""OCR-based field parser - extracts structured fields from OCR text using regex patterns.

No Gemini API calls needed. Works offline, no rate limits.
Falls back gracefully when patterns aren't matched.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def parse_sale_deed_fields(text: str) -> dict:
    """Extract structured fields from sale deed OCR text using regex."""
    fields = {
        "parties": {},
        "property": {},
        "registration": {},
        "previous_ownership": {},
        "clauses": [],
        "confidence": 0.0,
    }

    if not text:
        return fields

    # ── PARTIES ──────────────────────────────────────────────
    fields["parties"] = _extract_parties(text)

    # ── PROPERTY ─────────────────────────────────────────────
    fields["property"] = _extract_property(text)

    # ── REGISTRATION ─────────────────────────────────────────
    fields["registration"] = _extract_registration(text)

    # ── PREVIOUS OWNERSHIP ───────────────────────────────────
    fields["previous_ownership"] = _extract_previous_ownership(text)

    # ── CONFIDENCE ───────────────────────────────────────────
    filled = sum(1 for v in fields["parties"].values() if v)
    filled += sum(1 for v in fields["property"].values() if v)
    filled += sum(1 for v in fields["registration"].values() if v)
    total_fields = 12  # approximate expected fields
    fields["confidence"] = round(min(filled / total_fields, 1.0), 2)

    return fields


def _extract_parties(text: str) -> dict:
    """Extract seller/buyer names from sale deed text."""
    parties = {
        "seller_name": None,
        "seller_father_name": None,
        "seller_address": None,
        "buyer_name": None,
        "buyer_father_name": None,
        "buyer_address": None,
        "witnesses": [],
    }

    upper = text.upper()

    # ── SELLER / VENDOR ──
    seller_name = _extract_vendor(text, upper)
    if seller_name and _is_valid_name(seller_name):
        parties["seller_name"] = seller_name

    # ── SELLER'S FATHER ──
    seller_father = _extract_parent_name(text, upper, "vendor")
    if seller_father:
        parties["seller_father_name"] = seller_father

    # ── BUYER / PURCHASER ──
    buyer_name = _extract_purchaser(text, upper)
    if buyer_name and _is_valid_name(buyer_name):
        parties["buyer_name"] = buyer_name

    # ── BUYER'S FATHER ──
    buyer_father = _extract_parent_name(text, upper, "purchaser")
    if buyer_father:
        parties["buyer_father_name"] = buyer_father

    # ── AADHAAR / PAN ──
    # Extract and attach to parties if needed
    pans = re.findall(r'PAN\s*(?:NO)?[\s:]*([A-Z]{5}\d{4}[A-Z])', text, re.IGNORECASE)
    aadhaars = re.findall(r'(?:AADHAAR|AADHAR|UIDAI)\s*(?:NO)?[\s:]*(\d{4}\s*\d{4}\s*\d{4})', text, re.IGNORECASE)

    if pans:
        parties["seller_pan"] = pans[0] if len(pans) >= 1 else None
        parties["buyer_pan"] = pans[1] if len(pans) >= 2 else None
    if aadhaars:
        parties["seller_aadhaar"] = aadhaars[0] if len(aadhaars) >= 1 else None
        parties["buyer_aadhaar"] = aadhaars[1] if len(aadhaars) >= 2 else None

    return parties


def _extract_vendor(text: str, upper: str) -> Optional[str]:
    """Extract vendor/seller name."""

    # Pattern 1: "BY\n<name>" or "BY:\n<name>" (common in English sale deeds)
    # Look for the section between "BY" and "IN FAVOUR OF"
    by_match = re.search(
        r'\bBY\s*[:\-]?\s*\n([\s\S]*?)(?:IN\s*FAVOUR\s*OF|INFAVOUR\s*(?:OF|QOF))',
        text, re.IGNORECASE
    )
    if by_match:
        block = by_match.group(1)
        name = _extract_name_from_block(block)
        if name:
            return name

    # Pattern 2: "executed by <name>" or "made and executed ... by <name>"
    exec_match = re.search(
        r'(?:executed|made)\s+(?:and\s+executed\s+)?.*?by\s*[:\-]?\s*\n?\s*((?:Sri|Smt|Mr|Mrs|Ms|Shri|Dr)[\.\s]+[A-Z][A-Za-z\s\.\,]+)',
        text, re.IGNORECASE | re.DOTALL
    )
    if exec_match:
        name = _clean_name(exec_match.group(1))
        if name:
            return name

    # Pattern 3: Kannada BDA pattern - "ಬೆಂಗಳೂರು ಅಭಿವೃದ್ಧಿ ಪ್ರಾಧಿಕಾರ" (Bangalore Development Authority)
    if 'ಅಭಿವೃದ್ಧಿ ಪ್ರಾಧಿಕಾರ' in text:
        return "Bangalore Development Authority (BDA)"
    # Only match "BDA" if it appears in context as the seller (not just a random mention)
    if re.search(r'\bBDA\b.*?(?:VENDOR|seller|executed)', text[:2000], re.IGNORECASE):
        return "Bangalore Development Authority (BDA)"

    # Pattern 4: "VENDOR" followed by name
    vendor_match = re.search(
        r'(?:VENDOR|SELLER|EXECUTANT)\s*(?:herein)?\s*[:\-]?\s*((?:Sri|Smt|Mr|Mrs|Ms|Shri)[\.\s]+[A-Z][A-Za-z\s\.\,]+)',
        text, re.IGNORECASE
    )
    if vendor_match:
        return _clean_name(vendor_match.group(1))

    # Pattern 5: Company as vendor - "M/s. COMPANY NAME" in WHEREAS clause
    company_match = re.search(
        r'(M/s\.?\s+[A-Z][A-Z\s]+(?:LIMITED|LTD|PVT|PRIVATE|CORPORATION))',
        text, re.IGNORECASE
    )
    if company_match:
        return _clean_name(company_match.group(1))

    # Pattern 6: "referred to as the VENDOR" preceded by name
    ref_vendor = re.search(
        r'((?:Sri|Smt|Mr|Mrs|Ms|Shri)[\.\s]+[A-Z][A-Za-z\s\.\,]+?)[\s,]+(?:\(?\s*herein(?:after)?\s+(?:referred|called).*?(?:VENDOR|seller))',
        text, re.IGNORECASE
    )
    if ref_vendor:
        return _clean_name(ref_vendor.group(1))

    return None


def _extract_purchaser(text: str, upper: str) -> Optional[str]:
    """Extract purchaser/buyer name."""

    # Pattern 1: "IN FAVOUR OF\n<name>"
    favour_match = re.search(
        r'IN\s*FAVOUR\s*(?:OF|QOF)\s*\n([\s\S]*?)(?:(?:hereinafter|hercinafter)\s+referred|Both\s+are\s+[Rr]esiding|\(herein)',
        text, re.IGNORECASE
    )
    if favour_match:
        block = favour_match.group(1)
        name = _extract_name_from_block(block)
        if name:
            return name

    # Pattern 2: "PURCHASER" section
    purch_match = re.search(
        r'(?:PURCHASER|BUYER|VENDEE)\s*(?:herein)?\s*[:\-]?\s*((?:Sri|Smt|Mr|Mrs|Ms|Shri)[\.\s]+[A-Z][A-Za-z\s\.\,]+)',
        text, re.IGNORECASE
    )
    if purch_match:
        return _clean_name(purch_match.group(1))

    # Pattern 3: Kannada buyer - look for English name after Kannada buyer indicator
    # ಖರೀದಿದಾರ = buyer in Kannada
    if 'ಖರೀದಿದಾರ' in text:
        # Look for English names near the Kannada buyer reference
        kan_buyer_match = re.search(
            r'ಖರೀದಿದಾರ.*?([A-Z][A-Z\s\.]+(?:[A-Z][a-z]+)?)\s*[\(\)]',
            text, re.DOTALL
        )
        if kan_buyer_match:
            return _clean_name(kan_buyer_match.group(1))

    # Pattern 4: "hereinafter called the Purchaser" preceded by name (multiline)
    ref_purch = re.search(
        r'((?:Sri|Smt|Mr|Mrs|Ms|Shri)[\.\s]+[A-Z][A-Za-z\s\.\,]+?)[\s,]+(?:Aged|aged).*?herein(?:after)?\s+(?:referred|called).*?(?:PURCHASER|Purchaser|buyer|vendee)',
        text, re.IGNORECASE | re.DOTALL
    )
    if ref_purch:
        return _clean_name(ref_purch.group(1))

    # Pattern 5: Look for English names in brackets after Kannada text (common in BDA docs)
    eng_name_match = re.findall(
        r'\[([A-Z][A-Z\s]+)\]|\(([A-Z][A-Z\s]+)\)',
        text
    )
    if eng_name_match:
        for match in eng_name_match:
            name = (match[0] or match[1]).strip()
            if len(name) > 3 and name not in ('PAN', 'NO', 'SRI', 'SMT'):
                return _clean_name(name)

    return None


def _extract_parent_name(text: str, upper: str, party: str) -> Optional[str]:
    """Extract father's/husband's name for a party."""
    # Determine the text block to search in
    if party == "vendor":
        block_match = re.search(
            r'\bBY\s*[:\-]?\s*\n([\s\S]*?)(?:IN\s*FAVOUR|INFAVOUR)',
            text, re.IGNORECASE
        )
    else:
        block_match = re.search(
            r'IN\s*FAVOUR\s*(?:OF|QOF)\s*\n([\s\S]*?)(?:hereinafter|hercinafter|WITNESS)',
            text, re.IGNORECASE
        )

    if not block_match:
        return None

    block = block_match.group(1)

    # Pattern: "S/o", "D/o", "W/o", "Son of", "Daughter of", "Wife of"
    parent_match = re.search(
        r'(?:S/o|D/o|W/o|Son\s+of|Daughter\s+of|Wife\s+of|Dio)\s*(?:Mr|Mrs|Sri|Smt|Late)?[\.\s]*([\w\s\.]+?)(?:\n|,|PAN|Aadh|Residing|aged)',
        block, re.IGNORECASE
    )
    if parent_match:
        return _clean_name(parent_match.group(1))

    return None


def _extract_name_from_block(block: str) -> Optional[str]:
    """Extract the first person name from a text block."""
    # Look for names with title prefixes
    name_match = re.search(
        r'(?:\d+\.\s*)?(?:Sri|Smt|Mr|Mrs|Ms|Shri|Dr)[\.\s]+([A-Z][A-Za-z\s\.\,\-]+?)(?:\s*[\,\n]|\s+aged|\s+Aged)',
        block, re.IGNORECASE
    )
    if name_match:
        return _clean_name(name_match.group(0))

    # Try without title - just capitalized name
    cap_match = re.search(
        r'([A-Z][A-Z\.\s]{3,}[A-Z])\s*[\,\n]',
        block
    )
    if cap_match:
        return _clean_name(cap_match.group(1))

    return None


def _extract_property(text: str) -> dict:
    """Extract property details from sale deed text."""
    prop = {
        "survey_number": None,
        "plot_number": None,
        "village": None,
        "taluk": None,
        "district": None,
        "extent": None,
        "property_type": None,
    }

    # Survey number
    survey = re.search(r'(?:Survey|Sy|S\.?Y)\s*\.?\s*(?:No|Number)?[\.\s:]*(\d+[\w/\-]*)', text, re.IGNORECASE)
    if survey:
        prop["survey_number"] = survey.group(1)

    # Site/Plot number
    site = re.search(r'(?:Site|Plot|Flat|House)\s*(?:No|Number)?[\.\s:]*(\d+[\w/\-]*)', text, re.IGNORECASE)
    if site:
        prop["plot_number"] = site.group(1)

    # Khata number
    khata = re.search(r'(?:Khata|Khatha)\s*(?:No)?[\.\s:]*(\d+[\w/\-]*)', text, re.IGNORECASE)
    if khata and not prop["survey_number"]:
        prop["survey_number"] = f"Khata {khata.group(1)}"

    # Village
    village = re.search(r'(?:Village|situated\s+at)\s*[:\-]?\s*([A-Z][A-Za-z\s]+?)(?:\s*,|\s+(?:Hobli|Taluk|Village))', text, re.IGNORECASE)
    if village:
        prop["village"] = village.group(1).strip()

    # Taluk
    taluk = re.search(r'(?:Taluk|Tehsil|Taluka)\s*[:\-]?\s*([A-Za-z\s]+?)(?:\s*,|\s+(?:District|Bangalore|Bengaluru))', text, re.IGNORECASE)
    if taluk:
        prop["taluk"] = taluk.group(1).strip()

    # District
    district = re.search(r'(?:District)\s*[:\-]?\s*([A-Za-z\s]+?)(?:\s*[\.\,\n]|\s+(?:State|Karnataka))', text, re.IGNORECASE)
    if district:
        prop["district"] = district.group(1).strip()
    elif 'BANGALORE' in text.upper() or 'BENGALURU' in text.upper():
        prop["district"] = "Bangalore"

    # Extent / area
    extent = re.search(
        r'(?:measuring|Measuring|extent|area)\s*(?:about)?\s*[:\-]?\s*([\d,\.]+\s*(?:sq\.?\s*(?:ft|feet|mtr|meters)|acres?|guntas?|cents?))',
        text, re.IGNORECASE
    )
    if extent:
        prop["extent"] = extent.group(1).strip()

    # Property type
    upper = text.upper()
    if 'FLAT' in upper or 'APARTMENT' in upper:
        prop["property_type"] = "Apartment/Flat"
    elif 'PLOT' in upper or 'SITE' in upper:
        prop["property_type"] = "Plot/Site"
    elif 'AGRICULTURAL' in upper:
        prop["property_type"] = "Agricultural"
    elif 'HOUSE' in upper or 'RESIDENTIAL' in upper:
        prop["property_type"] = "Residential"
    elif 'COMMERCIAL' in upper:
        prop["property_type"] = "Commercial"

    return prop


def _extract_registration(text: str) -> dict:
    """Extract registration details from sale deed text."""
    reg = {
        "registration_number": None,
        "date": None,
        "sub_registrar_office": None,
        "consideration_amount": None,
        "stamp_duty": None,
        "registration_fee": None,
    }

    # Registration / Document number
    reg_num = re.search(
        r'(?:Document|Doc|Regd?\.?)\s*(?:No|Number)?[\.\s:]+(\d+[\w/\-]+(?:\d{4}[\-/]\d{2,4})?)',
        text, re.IGNORECASE
    )
    if reg_num:
        reg["registration_number"] = reg_num.group(1)

    # Date - various formats
    # DD/MM/YYYY
    date_match = re.search(r'(\d{1,2})[/\-](\d{1,2})[/\-](20\d{2})', text)
    if date_match:
        d, m, y = date_match.group(1), date_match.group(2), date_match.group(3)
        reg["date"] = f"{y}-{m.zfill(2)}-{d.zfill(2)}"

    # Written out date: "24th day of March, Two Thousand Twenty One"
    written_date = re.search(
        r'(\d{1,2})\s*(?:st|nd|rd|th)?\s*(?:day\s+of\s+)?(\w+)\s*,?\s*(?:Two\s+Thousand\s+)?(\w+(?:\s+\w+)?)\s*\((\d{2}/\d{2}/\d{4})\)',
        text, re.IGNORECASE
    )
    if written_date and written_date.group(4):
        parts = written_date.group(4).split('/')
        if len(parts) == 3:
            reg["date"] = f"{parts[2]}-{parts[1]}-{parts[0]}"

    # Consideration amount
    consid = re.search(
        r'(?:consideration|sale\s+price)\s+(?:of\s+)?Rs\.?\s*([\d,]+(?:\.\d{2})?)[/\-]?',
        text, re.IGNORECASE
    )
    if consid and consid.group(1).replace(',', '').split('.')[0].strip():
        try:
            reg["consideration_amount"] = int(consid.group(1).replace(',', '').split('.')[0])
        except ValueError:
            pass

    # Stamp duty
    stamp = re.search(
        r'(?:stamp\s+duty|ಮುದ್ರಾಂಕ)\s*(?:paid|of)?\s*(?:Rs\.?|₹)\s*([\d,]+)',
        text, re.IGNORECASE
    )
    if stamp and stamp.group(1).replace(',', '').strip():
        try:
            reg["stamp_duty"] = int(stamp.group(1).replace(',', ''))
        except ValueError:
            pass

    # Registration fee
    reg_fee = re.search(
        r'(?:registration\s+fee|ನೋಂದಣಿ\s+ಶುಲ್ಕ)\s*(?:of|paid)?\s*(?:Rs\.?|₹)\s*([\d,]+)',
        text, re.IGNORECASE
    )
    if reg_fee and reg_fee.group(1).replace(',', '').strip():
        try:
            reg["registration_fee"] = int(reg_fee.group(1).replace(',', ''))
        except ValueError:
            pass

    # Sub-registrar office
    sro = re.search(
        r'(?:Sub[\-\s]?[Rr]egist(?:rar|er))\s*(?:Office)?\s*(?:of|at)?\s*[,:\-]?\s*([A-Za-z\s]+?)(?:\s*[\.\,\n]|\s+Bangalore)',
        text, re.IGNORECASE
    )
    if sro:
        reg["sub_registrar_office"] = sro.group(1).strip()

    return reg


def _extract_previous_ownership(text: str) -> dict:
    """Extract previous ownership details."""
    prev = {
        "previous_deed_number": None,
        "previous_owner": None,
        "how_acquired": None,
    }

    # Previous deed reference
    prev_deed = re.search(
        r'(?:registered|regd\.?)\s+(?:as\s+)?(?:Document|Doc)\s*(?:No)?[\.\s:]*([\w\d/\-]+\d{4}[\-/]\d{2,4})',
        text, re.IGNORECASE
    )
    if prev_deed:
        prev["previous_deed_number"] = prev_deed.group(1)

    # How acquired
    upper = text.upper()
    if 'GIFT' in upper and 'DEED OF GIFT' in upper:
        prev["how_acquired"] = "Gift"
    elif 'INHERITED' in upper or 'INHERITANCE' in upper or 'SUCCESSION' in upper:
        prev["how_acquired"] = "Inheritance"
    elif 'PARTITION' in upper:
        prev["how_acquired"] = "Partition"
    elif 'PURCHASE' in upper or 'SALE DEED' in upper:
        prev["how_acquired"] = "Purchase"

    return prev


def _is_valid_name(name: str) -> bool:
    """Check if extracted string looks like a real person/org name."""
    if not name or len(name) < 3:
        return False
    # Reject strings with too many lowercase words (likely sentence fragments)
    words = name.split()
    if words:
        lowercase_words = sum(1 for w in words if w and w[0].islower() and w not in ('of', 'and'))
        if lowercase_words > len(words) // 2:
            return False
    # Reject known non-name / non-person patterns
    reject_patterns = [
        'conditions of', 'terms and', 'use of the', 'BBMP', 'BESCOM', 'hereby',
        'herein', 'property', 'document', 'whereas', 'schedule', 'GSTEX',
    ]
    name_lower = name.lower()
    if any(p.lower() in name_lower for p in reject_patterns):
        return False
    # Reject if mostly consonants (OCR garbage like UEERGEIRST, LEEIE, RERRE)
    alpha_chars = [c for c in name if c.isalpha()]
    if alpha_chars:
        vowels = sum(1 for c in alpha_chars if c.lower() in 'aeiou')
        consonant_ratio = 1 - (vowels / len(alpha_chars))
        # Real names have ~40-60% consonants; garbage has very high or very low
        if len(alpha_chars) < 4 and len(words) == 1:
            return False  # Too short for a single-word name
        # Check for gibberish: no vowels or all same characters
        if vowels == 0 and len(alpha_chars) > 2:
            return False
    return True


def _clean_name(name: str) -> str:
    """Clean extracted name string."""
    if not name:
        return ""
    # Remove leading numbers, dots, commas
    name = re.sub(r'^[\d\.\,\s\(\)]+', '', name)
    # Remove trailing commas, dots, spaces
    name = re.sub(r'[\.\,\s]+$', '', name)
    # Collapse multiple spaces
    name = re.sub(r'\s+', ' ', name)
    # Remove "aged about" suffix
    name = re.split(r'\s+aged\b', name, flags=re.IGNORECASE)[0]
    return name.strip()


def parse_ec_fields(text: str) -> dict:
    """Extract structured fields from Encumbrance Certificate OCR text."""
    fields = {
        "property": {},
        "period": {},
        "transactions": [],
        "encumbrances": [],
        "confidence": 0.0,
    }

    if not text:
        return fields

    # Property details (similar to sale deed)
    fields["property"] = _extract_property(text)

    # Period
    from_date = re.search(r'(?:from|period)\s*[:\-]?\s*(\d{2}/\d{2}/\d{4})', text, re.IGNORECASE)
    to_date = re.search(r'(?:to|upto|till)\s*[:\-]?\s*(\d{2}/\d{2}/\d{4})', text, re.IGNORECASE)
    if from_date:
        parts = from_date.group(1).split('/')
        fields["period"]["from_date"] = f"{parts[2]}-{parts[1]}-{parts[0]}"
    if to_date:
        parts = to_date.group(1).split('/')
        fields["period"]["to_date"] = f"{parts[2]}-{parts[1]}-{parts[0]}"

    return fields
