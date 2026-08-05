from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from .llm import chat_json
from .loc import extract_quote_candidates, research_match_groups


MAX_OCR_CHARS = 6000
MIN_OCR_CHARS = 120
MAX_PASSAGES_PER_ARTICLE = 3
LLM_CONCURRENCY = 2

QUOTE_SYSTEM_PROMPT = (
    "You help historians find quotable passages in noisy 19th- and early 20th-century newspaper OCR. "
    "Return only valid JSON."
)

QUOTE_USER_TEMPLATE = """Analyze this newspaper OCR and suggest up to {max_passages} quotable passage(s).

Research focus (only include passages relevant to this):
{research_focus}

Article: {title}
Newspaper: {newspaper}
Date: {date}

OCR text (may contain spelling errors and line-break artifacts):
---
{ocr}
---

Return JSON with this shape:
{{
  "passages": [
    {{
      "quote": "Cleaned, readable sentence(s) as they would be quoted in scholarship (lightly corrected from OCR).",
      "speaker": "Probable speaker or 'Unknown speaker' or 'Newspaper editorial voice'",
      "confidence": 0.0,
      "note": "Brief note: why this is quotable and that it should be verified against the original scan."
    }}
  ]
}}

Rules:
- Only suggest passages that clearly relate to the research focus above.
- Skip unrelated local news, ads, commerce, or filler even if quotable.
- Prefer complete rhetorical sentences that stand alone as citations.
- Reconstruct garbled OCR when the meaning is clear; do not invent facts not supported by the text.
- Include indirect discourse if it is the clearest quotable formulation (e.g. "He said that ...").
- If the OCR is too garbled to support any defensible passage about the research focus, return {{"passages": []}}.
- confidence is your certainty that this is a fair representation of the source (0-1).
"""


def format_quote_context(quote: dict[str, Any]) -> str:
    method = quote.get("extraction_method", "verbatim")
    note = (quote.get("note") or "").strip()
    legacy = (quote.get("context") or "").strip()
    parts = [f"method:{method}"]
    if note:
        parts.append(note)
    if legacy and not legacy.startswith("method:"):
        parts.append(legacy)
    return " | ".join(parts)


def parse_quote_context(context: str) -> dict[str, str]:
    if not context:
        return {"method": "verbatim", "note": ""}
    if context.startswith("method:"):
        segments = [segment.strip() for segment in context.split(" | ")]
        method = segments[0].removeprefix("method:") or "verbatim"
        note = " | ".join(segments[1:])
        return {"method": method, "note": note}
    return {"method": "verbatim", "note": context}


def _normalize_quote_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.lower()).strip(" \"'“”‘’")


def _quotes_overlap(left: str, right: str) -> bool:
    a = _normalize_quote_text(left)
    b = _normalize_quote_text(right)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 40 and longer.find(shorter[: min(len(shorter), 80)]) >= 0:
        return True
    return False


def merge_quote_candidates(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for group in groups:
        for candidate in group:
            quote_text = (candidate.get("quote") or "").strip()
            if len(quote_text) < 20:
                continue
            if any(_quotes_overlap(quote_text, existing["quote"]) for existing in merged):
                continue
            merged.append(candidate)
    merged.sort(key=lambda item: float(item.get("confidence", 0)), reverse=True)
    return merged[:MAX_PASSAGES_PER_ARTICLE]


def verbatim_quotes_from_text(text: str) -> list[dict[str, Any]]:
    quotes = extract_quote_candidates(text)
    for quote in quotes:
        quote["extraction_method"] = "verbatim"
        quote["note"] = "Verbatim span with quotation marks in OCR (verify against scan)."
        quote["context"] = format_quote_context(quote)
    return quotes


def _preloaded_quotes(article: dict[str, Any]) -> list[dict[str, Any]]:
    preloaded: list[dict[str, Any]] = []
    for entry in article.get("quotes") or []:
        if not isinstance(entry, dict):
            continue
        quote_text = (entry.get("quote") or "").strip()
        if len(quote_text) < 20:
            continue
        candidate = {
            "quote": quote_text,
            "speaker": entry.get("speaker", "Unknown speaker"),
            "confidence": float(entry.get("confidence", 0.7)),
            "extraction_method": entry.get("extraction_method", "curated"),
            "note": entry.get("note")
            or "Curated sample passage; verify against source when citing.",
        }
        candidate["context"] = format_quote_context(candidate)
        preloaded.append(candidate)
    return preloaded


def research_focus_label(plan: dict[str, Any] | None) -> str:
    if not plan:
        return "the research topic"
    terms = [str(term).strip() for term in plan.get("query_terms") or [] if str(term).strip()]
    return "; ".join(terms) if terms else "the research topic"


def quote_matches_research(quote: dict[str, Any], plan: dict[str, Any] | None) -> bool:
    if not plan:
        return True
    blob = " ".join(
        [
            quote.get("quote") or "",
            quote.get("note") or "",
            quote.get("speaker") or "",
        ]
    ).lower()
    groups = research_match_groups(plan)
    if not groups:
        return True
    primary = groups[0]
    if not primary:
        return True
    if all(token in blob for token in primary):
        return True
    if len(primary) >= 2:
        hits = sum(1 for token in primary if token in blob)
        return hits >= len(primary) - 1
    return primary[0] in blob


def _finalize_quotes(quotes: list[dict[str, Any]], plan: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not plan:
        return quotes
    return [quote for quote in quotes if quote_matches_research(quote, plan)]


async def suggest_quotable_passages(
    article: dict[str, Any],
    connection: dict[str, Any] | None,
    plan: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ocr = (article.get("ocr_text") or article.get("snippet") or "").strip()
    preloaded = _preloaded_quotes(article)
    if len(ocr) < MIN_OCR_CHARS:
        return _finalize_quotes(merge_quote_candidates(preloaded, verbatim_quotes_from_text(ocr)), plan)

    verbatim = verbatim_quotes_from_text(ocr)
    if not connection:
        return _finalize_quotes(merge_quote_candidates(preloaded, verbatim), plan)

    ocr_excerpt = ocr[:MAX_OCR_CHARS]
    user_prompt = QUOTE_USER_TEMPLATE.format(
        max_passages=MAX_PASSAGES_PER_ARTICLE,
        research_focus=research_focus_label(plan),
        title=article.get("title") or "Untitled article",
        newspaper=article.get("newspaper") or "Unknown newspaper",
        date=article.get("published_date") or "Unknown date",
        ocr=ocr_excerpt,
    )

    try:
        payload = await chat_json(
            connection,
            system_prompt=QUOTE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            timeout=90,
        )
    except Exception:  # noqa: BLE001
        return _finalize_quotes(merge_quote_candidates(preloaded, verbatim), plan)

    if not payload:
        return _finalize_quotes(merge_quote_candidates(preloaded, verbatim), plan)

    passages = payload.get("passages") if isinstance(payload, dict) else None
    if not isinstance(passages, list):
        return _finalize_quotes(merge_quote_candidates(preloaded, verbatim), plan)

    suggested: list[dict[str, Any]] = []
    for entry in passages:
        if not isinstance(entry, dict):
            continue
        quote_text = (entry.get("quote") or "").strip()
        if len(quote_text) < 20:
            continue
        confidence = entry.get("confidence", 0.65)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.65
        confidence = max(0.0, min(1.0, confidence))
        note = (entry.get("note") or "").strip()
        if "verify" not in note.lower():
            note = (
                f"{note} Verify against the original newspaper scan before citing.".strip()
                if note
                else "Reconstructed from OCR; verify against the original newspaper scan before citing."
            )
        candidate = {
            "quote": quote_text,
            "speaker": (entry.get("speaker") or "Unknown speaker").strip() or "Unknown speaker",
            "confidence": confidence,
            "extraction_method": "reconstructed",
            "note": note,
        }
        candidate["context"] = format_quote_context(candidate)
        suggested.append(candidate)

    merged = merge_quote_candidates(suggested, preloaded, verbatim)
    return _finalize_quotes(merged, plan)


async def enrich_articles_with_quotable_passages(
    articles: list[dict[str, Any]],
    connection: dict[str, Any] | None,
    plan: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if not articles:
        return articles

    semaphore = asyncio.Semaphore(LLM_CONCURRENCY)

    async def enrich_one(article: dict[str, Any]) -> dict[str, Any]:
        async with semaphore:
            article = dict(article)
            article["quotes"] = await suggest_quotable_passages(article, connection, plan)
            return article

    return await asyncio.gather(*[enrich_one(article) for article in articles])
