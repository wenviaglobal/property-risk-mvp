"""Gemini API service for document field extraction and risk analysis."""

import logging
import json
import time
import threading
from typing import Dict, Any, List, Optional
from PIL import Image

import google.generativeai as genai

from app.config import settings

logger = logging.getLogger(__name__)


class CircuitBreaker:
    """Simple circuit breaker for API calls."""

    RATE_LIMIT_MARKERS = ("429", "Resource exhausted", "rate limit")

    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = "closed"  # closed = normal, open = blocking

    def _is_rate_limit(self, error: Exception) -> bool:
        error_str = str(error).lower()
        return any(m.lower() in error_str for m in self.RATE_LIMIT_MARKERS)

    def reset(self):
        """Reset circuit breaker to closed state."""
        self.state = "closed"
        self.failure_count = 0

    def call(self, func, *args, **kwargs):
        if self.state == "open":
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = "half-open"
                logger.info("Circuit breaker half-open, testing...")
            else:
                raise RuntimeError("Circuit breaker is open - Gemini API temporarily unavailable")

        try:
            result = func(*args, **kwargs)
            if self.state == "half-open":
                self.state = "closed"
                self.failure_count = 0
            return result
        except Exception as e:
            # Don't count rate-limit errors toward circuit breaker failures
            if self._is_rate_limit(e):
                raise
            self.failure_count += 1
            self.last_failure_time = time.time()
            if self.failure_count >= self.failure_threshold:
                self.state = "open"
                logger.error(f"Circuit breaker opened after {self.failure_count} failures")
            raise


class GeminiService:
    """Service for extracting fields and analyzing risk using Google Gemini API."""

    def __init__(self):
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY not configured")

        genai.configure(api_key=settings.GEMINI_API_KEY)
        self.model = genai.GenerativeModel(settings.GEMINI_MODEL)
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
        logger.info(f"GeminiService initialized with model: {settings.GEMINI_MODEL}")

    def _validate_response(self, response, method: str = "gemini") -> str:
        if not response:
            raise ValueError(f"[{method}] Gemini returned None")

        if hasattr(response, 'candidates') and len(response.candidates) > 0:
            candidate = response.candidates[0]
            if hasattr(candidate, 'finish_reason'):
                finish_reason = str(candidate.finish_reason)
                if 'SAFETY' in finish_reason.upper() or 'BLOCK' in finish_reason.upper():
                    raise ValueError(f"Content blocked: {finish_reason}")

        if not hasattr(response, 'text') or not response.text:
            raise ValueError(f"[{method}] Empty response")

        return response.text.strip()

    def _clean_json_response(self, text: str) -> str:
        if text.startswith('```json'):
            text = text[7:]
        if text.startswith('```'):
            text = text[3:]
        if text.endswith('```'):
            text = text[:-3]
        return text.strip()

    def extract_fields_from_text(self, text: str, prompt: str) -> Dict[str, Any]:
        """Extract structured fields from text using a custom prompt."""
        logger.info(f"Extracting fields from text ({len(text)} chars)")

        max_retries = 4
        response_text = ""
        for attempt in range(max_retries):
            try:
                full_prompt = f"{prompt}\n\n--- DOCUMENT TEXT ---\n{text}"
                response = self.circuit_breaker.call(
                    self.model.generate_content, full_prompt
                )
                response_text = self._validate_response(response, "extract_fields_from_text")
                response_text = self._clean_json_response(response_text)
                return json.loads(response_text)

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse Gemini JSON: {e}")
                return {"success": False, "error": "JSON parse error", "raw": response_text[:500]}
            except Exception as e:
                error_str = str(e)
                if "429" in error_str or "Resource exhausted" in error_str:
                    wait = 2 ** attempt * 5  # 5s, 10s, 20s, 40s
                    logger.warning(f"Gemini rate limited (attempt {attempt + 1}/{max_retries}), waiting {wait}s...")
                    time.sleep(wait)
                    continue
                logger.error(f"Gemini API error: {e}")
                return {"success": False, "error": error_str}

        logger.error("Gemini extraction failed after all retries (rate limited)")
        return {"success": False, "error": "Rate limited after retries"}

    def extract_fields_from_images(
        self,
        images: List[Image.Image],
        prompt: str,
        text_context: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Extract structured fields from images using Gemini Vision."""
        max_images = settings.MAX_VISION_IMAGES
        if len(images) > max_images:
            logger.warning(f"Limiting to {max_images} images (got {len(images)})")
            images = images[:max_images]

        logger.info(f"Extracting fields from {len(images)} images via Gemini Vision")

        max_retries = 4
        response_text = ""
        for attempt in range(max_retries):
            try:
                content_parts = [prompt]
                if text_context:
                    content_parts[0] += f"\n\n--- ADDITIONAL TEXT CONTEXT ---\n{text_context}"

                for img in images:
                    content_parts.append(img)

                response = self.circuit_breaker.call(
                    self.model.generate_content, content_parts
                )
                response_text = self._validate_response(response, "extract_fields_from_images")
                response_text = self._clean_json_response(response_text)
                return json.loads(response_text)

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse Gemini Vision JSON: {e}")
                return {"success": False, "error": "JSON parse error", "raw": response_text[:500]}
            except Exception as e:
                error_str = str(e)
                if "429" in error_str or "Resource exhausted" in error_str:
                    wait = 2 ** attempt * 5
                    logger.warning(f"Gemini Vision rate limited (attempt {attempt + 1}/{max_retries}), waiting {wait}s...")
                    time.sleep(wait)
                    continue
                logger.error(f"Gemini Vision API error: {e}")
                return {"success": False, "error": error_str}

        logger.error("Gemini Vision extraction failed after all retries (rate limited)")
        return {"success": False, "error": "Rate limited after retries"}

    def analyze_risk(self, text: str, prompt: str) -> Dict[str, Any]:
        """Analyze document text for risk indicators using a custom prompt."""
        logger.info(f"Analyzing risk from text ({len(text)} chars)")

        try:
            full_prompt = f"{prompt}\n\n--- DOCUMENT TEXT ---\n{text}"
            response = self.circuit_breaker.call(
                self.model.generate_content, full_prompt
            )
            response_text = self._validate_response(response, "analyze_risk")
            response_text = self._clean_json_response(response_text)
            return json.loads(response_text)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse risk analysis JSON: {e}")
            return {"success": False, "error": "JSON parse error"}
        except Exception as e:
            logger.error(f"Risk analysis error: {e}")
            return {"success": False, "error": str(e)}


_gemini_service_instance = None
_gemini_service_lock = threading.Lock()


def get_gemini_service() -> GeminiService:
    global _gemini_service_instance
    if _gemini_service_instance is None:
        with _gemini_service_lock:
            if _gemini_service_instance is None:
                _gemini_service_instance = GeminiService()
    return _gemini_service_instance
