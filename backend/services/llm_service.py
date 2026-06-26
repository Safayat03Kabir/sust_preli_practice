# ---------------------------------------------------------
# backend/services/llm_service.py
# ---------------------------------------------------------
# LLM-driven triage. Given translated symptoms + a vitals
# anomaly report, the model returns a STRICT JSON object
# that downstream code (DB writer, UI) can rely on without
# defensive parsing.
#
# Provider abstraction:
#   - Groq (default)      — fast Llama-3 inference, free tier.
#   - Google Gemini       — fallback / alternative.
#   - Rule-based offline  — used when no API key is set so
#                           dev environments still produce
#                           sensible output without network.
#
# Selecting the provider:
#   Set `LLM_PROVIDER=groq|gemini|offline` in `.env`.
#
# FUTURE HOOKS:
#   - Replace `generate_triage()` with a Retrieval-Augmented
#     call against a medical knowledge base.
#   - Wrap the JSON parser in a retry loop that asks the LLM
#     to fix malformed outputs (already scaffolded in
#     `_coerce_json`).
# ---------------------------------------------------------

from __future__ import annotations

import json
import logging
import os
import re
import textwrap
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)


# =========================================================
# Strict system prompt — the contract every provider must
# satisfy. Editing this prompt changes what the model
# returns, so it lives in one auditable place.
# =========================================================
SYSTEM_PROMPT = textwrap.dedent(
    """
    You are a conservative rural healthcare triage assistant.
    You do NOT diagnose. You recommend.

    Given:
      1. The patient's free-text symptoms (already translated to English).
      2. A vitals anomaly report describing objective measurements.

    Return a STRICT JSON object — no prose, no markdown fences — shaped EXACTLY like:

    {
      "triage_score": <integer 0-10, where 0 = healthy/routine and 10 = life-threatening>,
      "referral_urgency": <one of: "self_care" | "clinic_within_24h" | "clinic_within_4h" | "emergency" | "emergency_ambulance">,
      "reasoning": "<2-4 sentence clinical rationale>",
      "differential": ["<possible condition 1>", "<possible condition 2>", "..."],
      "first_aid": ["<immediate step 1>", "<immediate step 2>"]
    }

    Rules:
      - NEVER invent measurements you were not given.
      - When in doubt, escalate urgency.
      - Keep `differential` to at most 5 plausible items.
      - Keep `first_aid` concrete and doable by a layperson.
      - Output JSON only. No commentary. No markdown.
    """
).strip()


# =========================================================
# Provider adapters
# =========================================================
class _BaseProvider:
    name = "base"

    def complete(self, system: str, user: str) -> str:  # pragma: no cover
        raise NotImplementedError


class _GroqProvider(_BaseProvider):
    name = "groq"

    def __init__(self) -> None:
        self.api_key = os.getenv("GROQ_API_KEY", "")
        self.model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
        self.endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def complete(self, system: str, user: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        with httpx.Client(timeout=30.0) as client:
            r = client.post(self.endpoint, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        return data["choices"][0]["message"]["content"]


class _GeminiProvider(_BaseProvider):
    name = "gemini"

    def __init__(self) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY", "")
        self.model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
        self.endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )

    def complete(self, system: str, user: str) -> str:
        params = {"key": self.api_key}
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=30.0) as client:
            r = client.post(self.endpoint, params=params, json=payload)
            r.raise_for_status()
            data = r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


class _OfflineProvider(_BaseProvider):
    """
    Deterministic fallback used when no API key is configured.
    Produces a plausible triage response from the vitals
    anomaly report alone — never the primary path in prod.
    """

    name = "offline"

    def complete(self, system: str, user: str) -> str:
        # Crude extraction of the anomaly score modifier the
        # caller pre-computed. Keeps the offline path useful
        # for demos and CI.
        m = re.search(r'"score_modifier"\s*:\s*(\d+)', user)
        mod = int(m.group(1)) if m else 0
        score = min(10, mod + 1)
        urgency = (
            "emergency" if score >= 8 else
            "clinic_within_4h" if score >= 5 else
            "clinic_within_24h" if score >= 3 else
            "self_care"
        )
        return json.dumps({
            "triage_score": score,
            "referral_urgency": urgency,
            "reasoning": (
                "Offline triage rule engine. No LLM was contacted. "
                "Score derived from vitals anomaly severity only."
            ),
            "differential": ["Unable to assess without LLM"],
            "first_aid": ["Refer to a clinician for confirmation."],
        })


# =========================================================
# Provider selector
# =========================================================
def _select_provider() -> _BaseProvider:
    choice = os.getenv("LLM_PROVIDER", "groq").lower()
    if choice == "groq" and os.getenv("GROQ_API_KEY"):
        return _GroqProvider()
    if choice == "gemini" and os.getenv("GEMINI_API_KEY"):
        return _GeminiProvider()
    logger.warning(
        "LLM_PROVIDER=%s but no usable key found; using offline provider.",
        choice,
    )
    return _OfflineProvider()


_PROVIDER: Optional[_BaseProvider] = None


def _provider() -> _BaseProvider:
    global _PROVIDER
    if _PROVIDER is None:
        _PROVIDER = _select_provider()
    return _PROVIDER


# =========================================================
# JSON coercion
# =========================================================
_FENCE_RE = re.compile(r"^```(?:json)?|```$", re.MULTILINE)


def _coerce_json(text: str) -> dict[str, Any]:
    """
    Pull the first JSON object out of `text`.

    Strips common LLM artifacts (markdown fences, leading
    prose) before calling `json.loads`.
    """
    cleaned = _FENCE_RE.sub("", text).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Fallback: scan for the first balanced { ... } block.
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


# =========================================================
# Validation & normalization
# =========================================================
_VALID_URGENCY = {
    "self_care",
    "clinic_within_24h",
    "clinic_within_4h",
    "emergency",
    "emergency_ambulance",
}


def _normalize_triage(raw: dict[str, Any], anomaly_score: int) -> dict[str, Any]:
    """
    Coerce the raw LLM output into a stable, validated shape.
    Never raises — missing fields are filled with safe defaults.
    """
    score = raw.get("triage_score", anomaly_score)
    try:
        score = int(score)
    except (TypeError, ValueError):
        score = anomaly_score
    score = max(0, min(10, score))

    urgency = str(raw.get("referral_urgency", "clinic_within_24h")).lower()
    if urgency not in _VALID_URGENCY:
        urgency = "clinic_within_24h"

    return {
        "triage_score": score,
        "referral_urgency": urgency,
        "reasoning": str(raw.get("reasoning", "")).strip(),
        "differential": [str(x) for x in raw.get("differential", [])][:5],
        "first_aid": [str(x) for x in raw.get("first_aid", [])][:6],
    }


# =========================================================
# Public entrypoint
# =========================================================
def generate_triage(
    symptoms_en: str,
    anomaly_report: dict[str, Any],
    patient_context: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Run the configured LLM provider and return a validated
    triage payload.

    `patient_context` is optional — when present we prepend
    age/gender so the model can reason over risk factors.
    """
    ctx_lines: list[str] = []
    if patient_context:
        if patient_context.get("age") is not None:
            ctx_lines.append(f"Age: {patient_context['age']}")
        if patient_context.get("gender"):
            ctx_lines.append(f"Gender: {patient_context['gender']}")

    user_msg = (
        "PATIENT CONTEXT:\n"
        + ("\n".join(ctx_lines) or "(none)")
        + "\n\nSYMPTOMS (English):\n"
        + symptoms_en
        + "\n\nVITALS ANOMALY REPORT:\n"
        + json.dumps(anomaly_report, ensure_ascii=False, indent=2)
        + "\n\nReturn STRICT JSON only."
    )

    raw_text = _provider().complete(SYSTEM_PROMPT, user_msg)
    parsed = _coerce_json(raw_text)
    normalized = _normalize_triage(parsed, anomaly_report.get("score_modifier", 0))

    # Always preserve the raw provider output for audit.
    normalized["raw_response"] = {
        "provider": _provider().name,
        "raw_text": raw_text,
    }
    return normalized