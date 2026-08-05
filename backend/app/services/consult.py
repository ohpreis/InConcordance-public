from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .llm import chat_json, is_grok_connection


CONSULT_SYSTEM_PROMPT = """You are a historical research assistant for scholars, journalists, and
nonfiction writers. The user has NOT loaded primary sources into their workspace yet.

Answer in clear, concise prose. Use 2–4 short paragraphs (each 2–4 sentences). Flag uncertainty;
do not invent specific newspaper quotes or page numbers.

For each paragraph, attach references the reader can follow up on. Use BOTH kinds when helpful:
- kind "link": a real https URL (archives, museums, encyclopedias, finding aids, reputable sites)
- kind "book": a scholarly book or chapter — give a full citation string; include url only if you
  know a stable link (DOI, publisher, WorldCat, JSTOR abstract, etc.)

Return JSON only:
{
  "paragraphs": [
    {
      "text": "Short paragraph prose.",
      "references": [
        {
          "kind": "link",
          "label": "Short link title",
          "url": "https://..."
        },
        {
          "kind": "book",
          "label": "Short source name",
          "citation": "Author, Title (Place: Publisher, Year), ch. 3, pp. 45–52.",
          "url": "https://optional-stable-link.example"
        }
      ]
    }
  ]
}

Rules:
- Every paragraph must have at least one reference when possible.
- Prefer 1–3 references per paragraph; omit empty reference arrays only if truly none apply.
- book.citation is required for kind "book"; url is optional.
- link.url is required for kind "link" and must start with http:// or https://
- Do not fabricate URLs — if unsure, use kind "book" with citation text only."""


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize_url(value: Any) -> str | None:
    url = _clean_text(value)
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def normalize_reference(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None

    kind = _clean_text(raw.get("kind")).casefold()
    label = _clean_text(raw.get("label"))
    if not label:
        return None

    if kind == "link":
        url = _normalize_url(raw.get("url"))
        if not url:
            return None
        return {"kind": "link", "label": label, "url": url}

    if kind == "book":
        citation = _clean_text(raw.get("citation")) or label
        url = _normalize_url(raw.get("url"))
        ref: dict[str, Any] = {"kind": "book", "label": label, "citation": citation}
        if url:
            ref["url"] = url
        return ref

    return None


def normalize_consult_response(raw: dict[str, Any] | None) -> dict[str, Any]:
    paragraphs: list[dict[str, Any]] = []
    for item in (raw or {}).get("paragraphs") or []:
        if not isinstance(item, dict):
            continue
        text = _clean_text(item.get("text"))
        if not text:
            continue
        references: list[dict[str, Any]] = []
        for ref in item.get("references") or []:
            normalized = normalize_reference(ref)
            if normalized and normalized not in references:
                references.append(normalized)
        paragraphs.append({"text": text, "references": references})

    return {"paragraphs": paragraphs}


def _fallback_from_plain_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if not cleaned:
        return {"paragraphs": []}
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n", cleaned) if chunk.strip()]
    if not chunks:
        chunks = [cleaned]
    return {
        "paragraphs": [{"text": chunk, "references": []} for chunk in chunks[:4]],
    }


def _citation_notice(connection: dict[str, Any] | None) -> str:
    if is_grok_connection(connection or {}):
        return (
            "Consult answers may use Grok web search for reference links when available. "
            "Verify every claim and reference before citing in published work."
        )
    return (
        "Consult answers draw on model knowledge, not your downloaded archive. "
        "Verify links, book citations, and factual claims against primary or scholarly sources."
    )


async def answer_consult_question(question: str, connection: dict[str, Any] | None) -> dict[str, Any]:
    cleaned = question.strip()
    if not cleaned:
        return {
            "paragraphs": [],
            "mode": "empty",
            "citation_notice": None,
        }

    if not connection:
        return {
            "paragraphs": [
                {
                    "text": "Configure and activate a primary LLM in Settings before using Consult.",
                    "references": [],
                }
            ],
            "mode": "unavailable",
            "citation_notice": "No active LLM connection.",
        }

    try:
        parsed = await chat_json(
            connection,
            system_prompt=CONSULT_SYSTEM_PROMPT,
            user_prompt=cleaned,
            timeout=120,
            web_search=is_grok_connection(connection),
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "paragraphs": [
                {
                    "text": f"Could not reach the configured LLM: {exc}",
                    "references": [],
                }
            ],
            "mode": "error",
            "citation_notice": "Check your LLM connection settings and try again.",
        }

    normalized = normalize_consult_response(parsed if isinstance(parsed, dict) else None)
    if not normalized["paragraphs"] and isinstance(parsed, dict) and parsed.get("answer"):
        normalized = normalize_consult_response(_fallback_from_plain_text(str(parsed["answer"])))

    if not normalized["paragraphs"]:
        return {
            "paragraphs": [
                {
                    "text": "The model returned an empty response. Try rephrasing your question.",
                    "references": [],
                }
            ],
            "mode": "error",
            "citation_notice": None,
        }

    return {
        **normalized,
        "mode": "llm",
        "citation_notice": _citation_notice(connection),
    }
