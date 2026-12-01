"""Centralized OpenAI AI Service Layer with explicit error handling and structured JSON outputs."""
import json
from typing import Any, Dict, List

from app.core.config import get_settings


def is_openai_configured() -> bool:
    settings = get_settings()
    api_key = (settings.OPENAI_API_KEY or "").strip()
    return bool(api_key and not api_key.startswith("sk-your-"))


def _classify_openai_error(exc: Exception) -> Dict[str, str]:
    name = type(exc).__name__
    msg = str(exc)
    if "AuthenticationError" in name or "401" in msg:
        return {"error_code": "invalid_api_key", "error_detail": "OpenAI API key is invalid or unauthorized."}
    if "RateLimitError" in name or "429" in msg:
        if "credit" in msg.lower() or "quota" in msg.lower() or "billing" in msg.lower():
            return {"error_code": "quota_exceeded", "error_detail": "OpenAI API quota/credits exhausted (HTTP 429)."}
        return {"error_code": "rate_limited", "error_detail": "OpenAI API rate limit reached (HTTP 429)."}
    if "Timeout" in name:
        return {"error_code": "timeout", "error_detail": "OpenAI API request timed out."}
    return {"error_code": "api_error", "error_detail": f"OpenAI API error ({name}): {msg[:180]}"}


def ask_engineering_assistant(
    question: str,
    evidence: List[str],
    validation_notes: List[str],
) -> Dict[str, Any]:
    """Query OpenAI for grounded engineering interpretation using ONLY retrieved project facts."""
    settings = get_settings()
    if not is_openai_configured():
        return {
            "status": "unavailable",
            "model": settings.OPENAI_MODEL,
            "answer": None,
            "error_code": "not_configured",
            "error_detail": "OPENAI_API_KEY is not configured.",
        }

    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY.strip(), timeout=20.0)
        resp = client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are EngiAI. Answer concisely using ONLY the provided engineering evidence and "
                        "validation facts. Never invent specifications or alter numeric values."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\n"
                        f"Retrieved Evidence ({len(evidence)} items):\n" + "\n".join(f"- {e}" for e in evidence) + "\n\n"
                        f"Validation & Vendor Findings ({len(validation_notes)} items):\n" + "\n".join(f"- {v}" for v in validation_notes)
                    ),
                },
            ],
            temperature=0.1,
        )
        return {
            "status": "ok",
            "model": settings.OPENAI_MODEL,
            "answer": resp.choices[0].message.content or "",
            "error_code": None,
            "error_detail": None,
        }
    except Exception as exc:
        err = _classify_openai_error(exc)
        return {
            "status": "error",
            "model": settings.OPENAI_MODEL,
            "answer": None,
            **err,
        }


def extract_parameters_with_openai(raw_text: str, document_category: str) -> Dict[str, Any]:
    """Optional structured JSON extraction via OpenAI when configured and funded."""
    settings = get_settings()
    if not is_openai_configured():
        return {"status": "unavailable", "parameters": [], "error_code": "not_configured", "error_detail": "OPENAI_API_KEY not configured."}

    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY.strip(), timeout=30.0)
        resp = client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract engineering parameters from the document text as JSON: "
                        '{"parameters": [{"parameter_name": str, "value": str, "unit": str|null, "notes": str|null, "source_snippet": str}]}. '
                        "Do not invent values."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Document Category: {document_category}\n\nText:\n{raw_text[:12000]}",
                },
            ],
            temperature=0.0,
        )
        parsed = json.loads(resp.choices[0].message.content or "{}")
        return {
            "status": "ok",
            "model": settings.OPENAI_MODEL,
            "parameters": parsed.get("parameters", []),
            "error_code": None,
            "error_detail": None,
        }
    except Exception as exc:
        err = _classify_openai_error(exc)
        return {"status": "error", "model": settings.OPENAI_MODEL, "parameters": [], **err}
