# ---------------------------------------------------------
# backend/services/translation_service.py
# ---------------------------------------------------------
# Bengali -> English translation for symptom text.
#
# The translation step is isolated behind `translate_to_english()`
# so we can later swap providers (Google, LibreTranslate,
# local NLLB, or an LLM-based translation) without touching
# routers, models, or the LLM triage service.
#
# Phase 1 implementation: `deep-translator` (Google Translate
# backend by default). The provider is selected at runtime
# via the `TRANSLATION_PROVIDER` env var.
#
# DESIGN NOTES:
#   - Heuristic language detection avoids burning API quota
#     on already-English inputs.
#   - Failures degrade gracefully — we return the original
#     text rather than raising, so the LLM still has *some*
#     signal to work with.
# ---------------------------------------------------------

from __future__ import annotations

import logging
import os
import re
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# Cheap Bengali detector
# ---------------------------------------------------------
# Bengali Unicode block: U+0980 - U+09FF.
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")


def looks_bengali(text: str) -> bool:
    """Return True if the text contains Bengali characters."""
    return bool(_BENGALI_RE.search(text))


# ---------------------------------------------------------
# Provider abstraction
# ---------------------------------------------------------
class _BaseTranslator:
    def translate(self, text: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class _GoogleTranslatorAdapter(_BaseTranslator):
    """Wraps `deep-translator`'s Google backend."""

    def __init__(self) -> None:
        # Imported lazily so unit tests can monkeypatch without
        # installing the optional dep.
        from deep_translator import GoogleTranslator  # type: ignore

        self._cls = GoogleTranslator

    def translate(self, text: str) -> str:
        # GoogleTranslator has a per-call char limit; chunk
        # conservatively. 4000 chars is well under Google's
        # 5000-char cap while staying well above typical
        # symptom descriptions.
        chunks: list[str] = []
        step = 4000
        for i in range(0, len(text), step):
            piece = text[i : i + step]
            translated = self._cls(source="bn", target="en").translate(piece)
            chunks.append(translated)
        return " ".join(chunks).strip()


class _NoopTranslator(_BaseTranslator):
    """Pass-through used when TRANSLATION_PROVIDER=none."""

    def translate(self, text: str) -> str:
        return text


def _get_translator() -> _BaseTranslator:
    provider = os.getenv("TRANSLATION_PROVIDER", "google").lower()
    if provider in {"none", "off", "noop"}:
        return _NoopTranslator()
    if provider in {"google", "libre", "default"}:
        try:
            return _GoogleTranslatorAdapter()
        except Exception as exc:  # pragma: no cover - env dependent
            logger.warning("Translator init failed (%s); falling back to noop.", exc)
            return _NoopTranslator()
    logger.warning("Unknown TRANSLATION_PROVIDER=%s; using noop.", provider)
    return _NoopTranslator()


# ---------------------------------------------------------
# Public API
# ---------------------------------------------------------
_TRANSLATOR: Optional[_BaseTranslator] = None


def _translator() -> _BaseTranslator:
    # Lazy singleton — first call resolves the provider,
    # subsequent calls reuse the adapter.
    global _TRANSLATOR
    if _TRANSLATOR is None:
        _TRANSLATOR = _get_translator()
    return _TRANSLATOR


def translate_to_english(text: str) -> str:
    """
    Translate `text` to English if it appears to be Bengali.

    Returns the original text untouched when:
      - The text is already English.
      - The configured provider is `none`.
      - The provider raises an error (we log and continue).
    """
    if not text or not looks_bengali(text):
        return text

    try:
        return _translator().translate(text)
    except Exception as exc:
        logger.exception("Translation failed: %s", exc)
        return text