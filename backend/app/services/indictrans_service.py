"""IndicTrans2 GPU translation service client.

Translates non-English (Indic) text fields to English AFTER Gemini has
extracted structured data.  Falls back gracefully — if the translation
server is unreachable, the original text is returned unchanged.
"""

import logging
import re
import threading
from typing import Any, Dict, List, Optional

import requests

from app.config import settings

logger = logging.getLogger(__name__)

# IndicTrans2 language codes for the languages this app supports
_LANG_CODE_MAP: Dict[str, str] = {
    "kan": "kan_Knda",
    "hin": "hin_Deva",
    "tam": "tam_Taml",
    "tel": "tel_Telu",
    "ben": "ben_Beng",
    "mar": "mar_Deva",
    "guj": "guj_Gujr",
    "mal": "mal_Mlym",
    "ori": "ori_Orya",
    "pan": "pan_Guru",
}

# Regex to detect non-ASCII / Indic script characters
_INDIC_RE = re.compile(
    r"[\u0900-\u097F"   # Devanagari
    r"\u0980-\u09FF"    # Bengali
    r"\u0A00-\u0A7F"    # Gurmukhi
    r"\u0A80-\u0AFF"    # Gujarati
    r"\u0B00-\u0B7F"    # Oriya
    r"\u0B80-\u0BFF"    # Tamil
    r"\u0C00-\u0C7F"    # Telugu
    r"\u0C80-\u0CFF"    # Kannada
    r"\u0D00-\u0D7F"    # Malayalam
    r"]"
)


def _contains_indic(text: str) -> bool:
    return bool(_INDIC_RE.search(text))


def _detect_indic_lang(text: str) -> Optional[str]:
    """Best-effort script detection → IndicTrans2 source_lang code."""
    for ch in text:
        cp = ord(ch)
        if 0x0C80 <= cp <= 0x0CFF:
            return "kan_Knda"
        if 0x0900 <= cp <= 0x097F:
            return "hin_Deva"
        if 0x0B80 <= cp <= 0x0BFF:
            return "tam_Taml"
        if 0x0C00 <= cp <= 0x0C7F:
            return "tel_Telu"
        if 0x0980 <= cp <= 0x09FF:
            return "ben_Beng"
        if 0x0A80 <= cp <= 0x0AFF:
            return "guj_Gujr"
        if 0x0D00 <= cp <= 0x0D7F:
            return "mal_Mlym"
        if 0x0B00 <= cp <= 0x0B7F:
            return "ori_Orya"
        if 0x0A00 <= cp <= 0x0A7F:
            return "pan_Guru"
    return None


class IndicTransService:
    """Client for the remote IndicTrans2 GPU server (port 8011)."""

    def __init__(self):
        self.base_url = settings.INDICTRANS_URL.rstrip("/")
        self.api_key = settings.INDICTRANS_API_KEY
        self.timeout = settings.INDICTRANS_TIMEOUT
        self._available: bool | None = None
        logger.info(f"IndicTransService initialised → {self.base_url}")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _check_health(self) -> bool:
        try:
            r = requests.get(f"{self.base_url}/health", timeout=5)
            ok = r.status_code == 200
            if ok:
                logger.info("IndicTrans2 GPU server is reachable")
            return ok
        except Exception as e:
            logger.warning(f"IndicTrans2 GPU server unreachable: {e}")
            return False

    @property
    def is_available(self) -> bool:
        if self._available is None:
            self._available = self._check_health()
        return self._available

    def reset_availability(self):
        self._available = None

    # ── core translate ─────────────────────────────────────────────────

    def translate(self, text: str, source_lang: str) -> str:
        """Translate a single text string from Indic → English.

        Returns original text on any failure.
        """
        if not text or not text.strip():
            return text

        try:
            r = requests.post(
                f"{self.base_url}/translate",
                headers=self._headers(),
                json={"text": text, "source_lang": source_lang},
                timeout=self.timeout,
            )
            r.raise_for_status()
            return r.json().get("translated_text", text)
        except Exception as e:
            logger.warning(f"IndicTrans2 translation failed: {e}")
            return text  # graceful fallback

    # ── translate extracted fields (post-Gemini) ───────────────────────

    def translate_fields(
        self,
        fields: Dict[str, Any],
        languages: List[str] | None = None,
    ) -> Dict[str, Any]:
        """Walk through Gemini-extracted fields dict and translate any
        non-English string values to English.

        Only translates values that contain Indic script characters.
        Keys, numbers, dates, and English text are left untouched.
        """
        if not self.is_available:
            logger.info("IndicTrans2 unavailable — skipping field translation")
            return fields

        translated = self._walk_and_translate(fields)
        return translated

    def _walk_and_translate(self, obj: Any) -> Any:
        """Recursively translate string values that contain Indic text."""
        if isinstance(obj, str):
            if _contains_indic(obj):
                lang = _detect_indic_lang(obj)
                if lang:
                    translated = self.translate(obj, lang)
                    if translated != obj:
                        # Keep original as reference
                        return f"{translated} [{obj}]"
                    return obj
            return obj
        elif isinstance(obj, dict):
            return {k: self._walk_and_translate(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._walk_and_translate(item) for item in obj]
        else:
            return obj


# ── singleton ──────────────────────────────────────────────────────────

_instance = None
_lock = threading.Lock()


def get_indictrans_service() -> IndicTransService:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = IndicTransService()
    return _instance


def reset_indictrans_service():
    """Recreate the singleton after config change."""
    global _instance
    with _lock:
        _instance = None
