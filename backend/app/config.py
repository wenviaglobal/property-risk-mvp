"""Application configuration."""

import logging
import shutil

from pydantic_settings import BaseSettings
from pydantic import model_validator
from typing import Optional

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    APP_NAME: str = "PropertyRiskIntel"
    ENVIRONMENT: str = "development"

    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/property_risk"

    # Gemini AI
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    LLM_TEMPERATURE: float = 0.1
    MAX_VISION_IMAGES: int = 10

    # OCR — auto-detected if not set; works on both Windows and Linux
    TESSERACT_CMD: str = ""
    DEFAULT_OCR_LANGUAGES: list[str] = ["eng"]
    SUPPORTED_OCR_LANGUAGES: dict[str, str] = {
        "eng": "English",
        "kan": "Kannada",
        "hin": "Hindi",
        "tam": "Tamil",
        "tel": "Telugu",
    }
    OCR_DPI: int = 300
    MAX_OCR_PAGES: int = 50

    # ── Processing mode ────────────────────────────────────────────────
    # "ocr+ai+translate" : Surya OCR → Gemini AI → IndicTrans2 (translate non-English fields)
    # "ocr+ai"           : Surya OCR → Gemini AI  (no translation step)
    # "ai"               : PyMuPDF text → Gemini AI only (for digital/text PDFs)
    PROCESSING_MODE: str = "ocr+ai+translate"

    # ── Surya OCR GPU Service ──────────────────────────────────────────
    SURYA_OCR_URL: str = "http://139.84.144.69:8010"
    SURYA_OCR_API_KEY: str = "sk-surya-ocr-12345678"
    SURYA_OCR_TIMEOUT: int = 120  # seconds per request

    # ── IndicTrans2 Translation Service ────────────────────────────────
    INDICTRANS_URL: str = "http://139.84.144.69:8011"
    INDICTRANS_API_KEY: str = "sk-surya-ocr-12345678"
    INDICTRANS_TIMEOUT: int = 60  # seconds per request

    # Processing mode: "sync" processes inline (no Celery needed), "async" requires Celery worker
    SYNC_PROCESSING: bool = True

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_MAX_RETRIES: int = 3
    CELERY_RETRY_BACKOFF: int = 60
    CELERY_RETRY_BACKOFF_MAX: int = 600

    # Redis
    REDIS_URL: str = "redis://localhost:6379/1"

    # File Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE: int = 52428800  # 50 MB
    ALLOWED_EXTENSIONS: list[str] = ["pdf"]

    # Risk Detection Keywords - Categorized by severity
    RISK_KEYWORDS_HIGH: list[str] = [
        # Mortgage & Charge
        "mortgage", "hypothecation", "charge created", "equitable mortgage",
        "registered mortgage", "deposit of title deeds",
        # Court & Legal
        "court order", "court case", "litigation", "injunction", "interim order",
        "stay order", "attachment", "lis pendens", "caveat", "decree",
        "appeal pending", "writ petition",
        # Ownership Issues
        "benami", "adverse possession", "disputed property", "title dispute",
        "forged", "fraudulent", "fabricated", "impersonation",
        # Government
        "government acquisition", "land acquisition", "requisition",
        "acquisition notice", "section 4 notification", "section 6 notification",
        # Restriction
        "restraint order", "prohibition order", "cease and desist",
        "non-alienation clause", "restriction on transfer",
    ]

    RISK_KEYWORDS_MEDIUM: list[str] = [
        # Encumbrance
        "encumbrance", "lien", "pledge",
        # Legal Concerns — removed "will" (too common as English word),
        # "charge" (appears in stamp duty/registration contexts),
        # "violation" (too generic), "lis pendens" (already in high list),
        # "partition" (standalone too generic, kept specific forms)
        "power of attorney", "GPA sale", "general power of attorney",
        "partition suit", "partition deed", "family settlement",
        "succession certificate", "probate", "death certificate",
        # Ownership Complexity
        "joint ownership", "co-ownership", "undivided share",
        "release deed", "gift deed", "relinquishment deed", "settlement deed",
        # Revenue Records
        "mutation pending", "khata transfer pending",
        "patta not updated", "revenue dispute",
        # Construction
        "unauthorized construction", "encroachment",
        "building plan deviation", "demolition notice",
        # Other
        "dispute",
    ]

    RISK_KEYWORDS_LOW: list[str] = [
        # Removed "minor" (common English word), "stay" (common English word)
        "easement", "right of way", "maintenance charges",
        "society dues pending", "tax arrears", "water tax pending",
        "property tax pending", "betterment charges",
        "occupancy certificate pending", "completion certificate pending",
    ]

    # Regional language risk keywords: { "regional_term": "english_meaning" }
    RISK_KEYWORDS_KANNADA: dict[str, str] = {
        "ಅಡಮಾನ": "mortgage",
        "ನ್ಯಾಯಾಲಯ": "court",
        "ವ್ಯಾಜ್ಯ": "litigation/dispute",
        "ಜಪ್ತಿ": "attachment/seizure",
        "ತಡೆ ಆದೇಶ": "stay order",
        "ಹಕ್ಕು ಬಿಡುಗಡೆ": "release deed",
        "ಉಡುಗೊರೆ ಪತ್ರ": "gift deed",
        "ಒತ್ತೆ": "pledge/mortgage",
        "ಭೂ ಸ್ವಾಧೀನ": "land acquisition",
        "ಅತಿಕ್ರಮಣ": "encroachment",
        "ವಿವಾದ": "dispute",
        "ಭಾರ ಪ್ರಮಾಣ ಪತ್ರ": "encumbrance certificate",
        "ಮುದ್ರಾಂಕ ಶುಲ್ಕ": "stamp duty",
        "ನೋಂದಣಿ ಶುಲ್ಕ": "registration fee",
        "ಬೇನಾಮಿ": "benami",
        "ಮುಖ್ಯ ಅಧಿಕಾರ ಪತ್ರ": "power of attorney",
        "ವಿಭಜನೆ": "partition",
        "ಉತ್ತರಾಧಿಕಾರ": "succession",
    }

    RISK_KEYWORDS_HINDI: dict[str, str] = {
        "बंधक": "mortgage",
        "न्यायालय": "court",
        "मुकदमा": "litigation/lawsuit",
        "कुर्की": "attachment/seizure",
        "स्थगन आदेश": "stay order",
        "विक्रय विलेख": "sale deed",
        "दान पत्र": "gift deed",
        "वसीयत": "will/testament",
        "भूमि अधिग्रहण": "land acquisition",
        "अतिक्रमण": "encroachment",
        "विवाद": "dispute",
        "बेनामी": "benami",
        "मुख्तारनामा": "power of attorney",
        "विभाजन": "partition",
        "उत्तराधिकार": "succession/inheritance",
        "स्टाम्प शुल्क": "stamp duty",
        "पंजीकरण शुल्क": "registration fee",
        "प्रतिबंध": "restriction",
        "निषेधाज्ञा": "injunction",
    }

    RISK_KEYWORDS_TAMIL: dict[str, str] = {
        "அடமானம்": "mortgage",
        "நீதிமன்றம்": "court",
        "வழக்கு": "litigation/case",
        "ஜப்தி": "attachment/seizure",
        "தடை உத்தரவு": "stay order",
        "விற்பனை ஆவணம்": "sale deed",
        "பத்திரம்": "deed/document",
        "நில ஆர்ஜிதம்": "land acquisition",
        "ஆக்கிரமிப்பு": "encroachment",
        "தகராறு": "dispute",
        "பொது அதிகாரப் பத்திரம்": "power of attorney",
        "வில்லங்கச் சான்றிதழ்": "encumbrance certificate",
        "பிரிவினை": "partition",
        "உயிலை": "will/testament",
        "முத்திரைத் தீர்வை": "stamp duty",
    }

    RISK_KEYWORDS_TELUGU: dict[str, str] = {
        "తనఖా": "mortgage",
        "న్యాయస్థానం": "court",
        "వ్యాజ్యం": "litigation",
        "జప్తు": "attachment/seizure",
        "స్టే ఆర్డర్": "stay order",
        "విక్రయ పత్రం": "sale deed",
        "భూసేకరణ": "land acquisition",
        "ఆక్రమణ": "encroachment",
        "వివాదం": "dispute",
        "పవర్ ఆఫ్ అటార్నీ": "power of attorney",
        "భారము ధృవీకరణ పత్రం": "encumbrance certificate",
        "విభజన": "partition",
        "వీలునామా": "will/testament",
        "స్టాంప్ డ్యూటీ": "stamp duty",
    }

    model_config = {"env_file": ".env", "extra": "ignore"}

    @model_validator(mode="after")
    def _validate_settings(self):
        warnings = []

        # Gemini API key is required for document processing
        if not self.GEMINI_API_KEY:
            warnings.append("GEMINI_API_KEY is not set — document analysis will fail")

        # Auto-detect Tesseract if not explicitly configured
        if not self.TESSERACT_CMD:
            found = shutil.which("tesseract")
            if found:
                self.TESSERACT_CMD = found
            else:
                warnings.append(
                    "Tesseract not found in PATH and TESSERACT_CMD not set — OCR will fail"
                )

        for w in warnings:
            logger.warning(f"[CONFIG] {w}")

        return self


settings = Settings()


def get_settings() -> Settings:
    return settings
