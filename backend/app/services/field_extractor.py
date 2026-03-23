"""Field extractor - Gemini prompts for extracting structured data from property documents."""

# Common language handling block added to all prompts
LANGUAGE_HANDLING = """
**LANGUAGE HANDLING:**
- Documents may contain English mixed with Kannada (ಕನ್ನಡ), Hindi (हिन्दी), Tamil (தமிழ்), or Telugu (తెలుగు)
- For NAMES: Transliterate to English (e.g., "ராஜ்குமார்" → "Rajkumar", "राज कुमार" → "Raj Kumar", "ರಮೇಶ್" → "Ramesh")
- For OTHER FIELDS: Translate to English
- For AMOUNTS: Extract the numeral (e.g., "₹75,00,000" → 7500000, remove Rs., commas)
- Registration fee may appear as: "ನೋಂದಣಿ ಶುಲ್ಕ" (Kannada), "पंजीकरण शुल्क" (Hindi)
- Stamp duty may appear as: "ಮುದ್ರಾಂಕ ಶುಲ್ಕ" (Kannada), "स्टाम्प शुल्क" (Hindi), "முத்திரைத் தீர்வை" (Tamil)
- PAN and Aadhaar numbers: Extract EXACTLY as they appear (no translation)
- All dates should be in YYYY-MM-DD format

**OCR DENOISING:**
- The source text may contain OCR artifacts (typos, spacing errors, garbled characters)
- Apply context-aware correction to names and standard legal terms
- Prioritize accuracy over verbatim transcription of OCR errors
"""

RISK_FLAGGING = """
**RISK FLAGGING:**
Also analyze the document for legal risk indicators. Look for ANY mention of:
mortgage (बंधक/ಅಡಮಾನ/அடமானம்), charge, court order (न्यायालय/ನ್ಯಾಯಾಲಯ/நீதிமன்றம்),
attachment (कुर्की/ಜಪ್ತಿ/ஜப்தி), stay order, litigation (मुकदमा/ವ್ಯಾಜ್ಯ/வழக்கு),
dispute (विवाद/ವಿವಾದ/தகராறு), encumbrance, lien, benami (बेनामी/ಬೇನಾಮಿ),
power of attorney (मुख्तारनामा/ಮುಖ್ಯ ಅಧಿಕಾರ ಪತ್ರ), partition, injunction,
land acquisition (भूमि अधिग्रहण/ಭೂ ಸ್ವಾಧೀನ), adverse possession, gift deed,
release deed, succession, probate, will/testament.

Include in your response:
"risk_flags": [
    {
        "keyword": "exact term found in document",
        "english_meaning": "English translation if term is in regional language",
        "context": "the surrounding sentence or clause where found",
        "page_estimate": 1,
        "assessment": "brief assessment - is this a positive/negative/neutral mention?"
    }
]

IMPORTANT: Flag terms even if they appear in NEGATIVE context (e.g., "free from all encumbrances"
should still be flagged with assessment "Negative mention - declares property is free from encumbrances").
"""


SALE_DEED_EXTRACTION_PROMPT = f"""You are an expert legal document analyst specializing in Indian property documents (Sale Deeds).

{LANGUAGE_HANDLING}

Extract the following structured data from this SALE DEED document.

SECTIONS TO EXTRACT:

1. PARTIES:
   - seller_name: Full name of seller/vendor/executant (transliterate to English)
   - seller_father_name: Father's/husband's name of seller
   - seller_address: Address of seller
   - buyer_name: Full name of buyer/purchaser/vendee (transliterate to English)
   - buyer_father_name: Father's/husband's name of buyer
   - buyer_address: Address of buyer
   - witnesses: Names of witnesses (if any)

2. PROPERTY:
   - survey_number: Survey number / Sy. No. / khata number
   - plot_number: Plot number / site number
   - village: Village / ward name
   - taluk: Taluk / tehsil
   - district: District name
   - state: State name
   - extent: Total area/extent (with unit - sq.ft, acres, guntas, etc.)
   - boundaries_north: North boundary
   - boundaries_south: South boundary
   - boundaries_east: East boundary
   - boundaries_west: West boundary
   - property_type: Residential / Commercial / Agricultural / Plot / Apartment

3. REGISTRATION:
   - registration_number: Document registration number
   - date: Date of registration (YYYY-MM-DD)
   - sub_registrar_office: Sub-registrar office name
   - consideration_amount: Sale consideration amount (number only, no currency symbol)
   - consideration_amount_words: Amount in words (as written in the document)
   - stamp_duty: Stamp duty paid (number only)
   - registration_fee: Registration fee paid (number only)

4. CLAUSES:
   - List of all important clauses, conditions, mentions of mortgage, lien, encumbrance, etc.
   - Each clause as: {{"text": "clause text", "type": "condition|mortgage|encumbrance|restriction|general"}}

5. PREVIOUS OWNERSHIP:
   - previous_deed_number: Previous sale deed / parent document number
   - previous_owner: Previous owner name (before the current seller)
   - how_acquired: How the seller acquired this property (purchase/inheritance/gift/partition)

{RISK_FLAGGING}

Return JSON in this exact format:
{{
    "parties": {{
        "seller_name": "...",
        "seller_father_name": "...",
        "seller_address": "...",
        "buyer_name": "...",
        "buyer_father_name": "...",
        "buyer_address": "...",
        "witnesses": ["...", "..."]
    }},
    "property": {{
        "survey_number": "...",
        "plot_number": "...",
        "village": "...",
        "taluk": "...",
        "district": "...",
        "state": "...",
        "extent": "...",
        "property_type": "...",
        "boundaries": {{
            "north": "...",
            "south": "...",
            "east": "...",
            "west": "..."
        }}
    }},
    "registration": {{
        "registration_number": "...",
        "date": "...",
        "sub_registrar_office": "...",
        "consideration_amount": 0,
        "consideration_amount_words": "...",
        "stamp_duty": 0,
        "registration_fee": 0
    }},
    "previous_ownership": {{
        "previous_deed_number": "...",
        "previous_owner": "...",
        "how_acquired": "..."
    }},
    "clauses": [
        {{"text": "...", "type": "..."}}
    ],
    "risk_flags": [
        {{"keyword": "...", "english_meaning": "...", "context": "...", "page_estimate": 1, "assessment": "..."}}
    ],
    "confidence": 0.9
}}

If a field is not found, use null. Return ONLY the JSON object."""


EC_EXTRACTION_PROMPT = f"""You are an expert legal document analyst specializing in Indian property documents (Encumbrance Certificates).

{LANGUAGE_HANDLING}

Extract the following structured data from this ENCUMBRANCE CERTIFICATE (EC).

SECTIONS TO EXTRACT:

1. PROPERTY:
   - survey_number: Survey number
   - village: Village name
   - taluk: Taluk name
   - district: District name
   - extent: Property area/extent

2. PERIOD:
   - from_date: EC period start date (YYYY-MM-DD)
   - to_date: EC period end date (YYYY-MM-DD)
   - issuing_authority: Name of the issuing sub-registrar office

3. TRANSACTIONS: List of all transactions/encumbrances recorded
   For each transaction:
   - document_number: Registration document number
   - date: Date of transaction (YYYY-MM-DD)
   - nature: Type (sale/mortgage/gift/partition/lease/release/settlement/etc.)
   - executed_by: Name of person who executed the document
   - in_favor_of: Name of person in whose favor it was executed
   - consideration_amount: Amount if applicable
   - remarks: Any remarks or conditions

4. ENCUMBRANCES: Any active encumbrances found
   - type: mortgage/charge/lien/court_order/attachment/hypothecation/etc.
   - details: Description of the encumbrance
   - status: active/discharged/pending
   - date: Date of encumbrance creation
   - in_favor_of: Name of the encumbrance holder (bank, person, etc.)

{RISK_FLAGGING}

Return JSON in this exact format:
{{
    "property": {{
        "survey_number": "...",
        "village": "...",
        "taluk": "...",
        "district": "...",
        "extent": "..."
    }},
    "period": {{
        "from_date": "...",
        "to_date": "...",
        "issuing_authority": "..."
    }},
    "transactions": [
        {{
            "document_number": "...",
            "date": "...",
            "nature": "...",
            "executed_by": "...",
            "in_favor_of": "...",
            "consideration_amount": 0,
            "remarks": "..."
        }}
    ],
    "encumbrances": [
        {{
            "type": "...",
            "details": "...",
            "status": "...",
            "date": "...",
            "in_favor_of": "..."
        }}
    ],
    "risk_flags": [
        {{"keyword": "...", "english_meaning": "...", "context": "...", "page_estimate": 1, "assessment": "..."}}
    ],
    "confidence": 0.9
}}

If a field is not found, use null. If "NIL encumbrance" is stated, return empty encumbrances array.
Return ONLY the JSON object."""


def get_extraction_prompt(doc_type: str) -> str:
    """Get the appropriate extraction prompt based on document type."""
    if doc_type == "encumbrance_certificate":
        return EC_EXTRACTION_PROMPT
    return SALE_DEED_EXTRACTION_PROMPT
