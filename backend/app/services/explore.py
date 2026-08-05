from __future__ import annotations

import re
from typing import Any

from .llm import build_search_preview, chat_json, chat_text

EXPLORE_SYSTEM_PROMPT = """You are a historical research assistant helping a scholar prepare
newspaper archive work — especially Library of Congress Chronicling America and similar
digitized nineteenth- and early twentieth-century papers.

The user has NOT yet loaded primary sources into their workspace. Answer from general
historical knowledge and research reasoning, but follow these rules strictly:

- Correct plausible wrong dates, titles, or assumptions when you know them (e.g. assumed
  appointment dates vs actual swearing-in or assumption of office).
- Flag uncertainty clearly. Do not present guesses as established fact.
- Do NOT invent specific newspaper quotes, page numbers, or URLs you cannot support.
- Name relevant newspapers, people, offices, and date ranges that would be worth searching.
- End with a section titled "Recommended search terms:" listing 3–5 short Chronicling America
  phrases (full names, events, offices — each under 6 words, no sentences).
- Then end with "Verify in archive:" followed by 2–4 bullet points the user should confirm
  against primary sources once they have articles.

Write in clear prose. Use short headings or bullet lists when helpful. Do NOT include a
library search prompt section — a separate step will generate that."""


LIBRARY_PROMPT_SYSTEM = """You convert exploratory historical notes into structured Chronicling America
search parameters. The archive works best with SHORT search phrases, not prose paragraphs.

Respond with JSON only:
{
  "suggested_title": "string",
  "query_terms": ["string", "string"],
  "date_start": "YYYY-MM-DD",
  "date_end": "YYYY-MM-DD"
}

Rules for suggested_title:
- Short label for the library run (under 60 characters), e.g. "Arthur President Sep 1881"

Rules for query_terms:
- Exactly 2–4 short searchable phrases — what actually worked in newspaper OCR search
- Prefer full names ("Chester A. Arthur", "James A. Garfield"), offices, and named events
- Each term under 6 words — NEVER full sentences or narrative descriptions
- Do NOT include trial coverage, medical details, or multiple events in one term unless essential
- Good: ["Chester A. Arthur", "Charles Guiteau", "James A. Garfield"]
- Bad: ["shooting of President James A. Garfield and his medical treatment"]

Rules for date_start and date_end:
- ISO dates for the narrowest window that still captures the event
- Prefer focused windows (days or weeks) over multi-month spans when the notes suggest phases
- If notes describe distinct phases (shot vs death vs swearing-in), pick the most quotable window
  or the combined span only when a single run is requested
"""


def format_distilled_library_prompt(
    query_terms: list[str],
    date_start: str,
    date_end: str,
) -> str:
    terms = ", ".join(str(term).strip() for term in query_terms if str(term).strip())
    return f"{terms} · {date_start} – {date_end}"


def _extract_recommended_terms_fallback(text: str) -> list[str]:
    if not text:
        return []
    match = re.search(
        r"Recommended search terms:\s*\n+([\s\S]*?)(?:\n\s*Verify in archive:|$)",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return []
    terms: list[str] = []
    for line in match.group(1).splitlines():
        cleaned = re.sub(r"^[\s\-*•]+", "", line).strip()
        cleaned = re.sub(r"\*\*", "", cleaned)
        if re.match(r"^[A-Za-z].*:\s*", cleaned):
            cleaned = re.sub(r":\s*.*$", "", cleaned)
        if cleaned and len(cleaned.split()) <= 8 and cleaned not in terms:
            terms.append(cleaned)
    return terms[:4]


def _explore_payload_from_synthesis(
    prompt: str,
    synthesized: dict[str, Any] | None,
    *,
    generated_by: str = "explore",
) -> dict[str, Any] | None:
    if not synthesized:
        return None

    query_terms = synthesized.get("query_terms")
    if isinstance(query_terms, str):
        query_terms = [query_terms]
    if not isinstance(query_terms, list):
        query_terms = []

    date_start = str(synthesized.get("date_start") or "").strip()
    date_end = str(synthesized.get("date_end") or "").strip()
    if not query_terms or not date_start or not date_end:
        preview = build_search_preview(prompt, synthesized if query_terms else None)
        query_terms = preview["query_terms"]
        date_start = preview["date_start"]
        date_end = preview["date_end"]

    library_prompt = format_distilled_library_prompt(query_terms, date_start, date_end)
    structured = {
        "query_terms": query_terms,
        "date_start": date_start,
        "date_end": date_end,
    }
    return {
        "library_prompt": library_prompt,
        "suggested_title": str(synthesized.get("suggested_title") or "").strip(),
        "search_preview": build_search_preview(library_prompt, structured),
        "search_plan": {
            **structured,
            "generated_by": generated_by,
        },
    }


def _fallback_explore_payload(question: str, exploration: str) -> dict[str, Any] | None:
    terms = _extract_recommended_terms_fallback(exploration)
    if not terms:
        return None
    combined = f"{question.strip()}\n{exploration.strip()}"
    preview = build_search_preview(
        combined,
        {"query_terms": terms},
    )
    library_prompt = format_distilled_library_prompt(
        preview["query_terms"],
        preview["date_start"],
        preview["date_end"],
    )
    return {
        "library_prompt": library_prompt,
        "suggested_title": None,
        "search_preview": preview,
        "search_plan": {
            "query_terms": preview["query_terms"],
            "date_start": preview["date_start"],
            "date_end": preview["date_end"],
            "generated_by": "explore_fallback",
        },
    }


async def synthesize_library_prompt(
    question: str,
    exploration: str,
    connection: dict[str, Any],
) -> dict[str, Any] | None:
    user_prompt = (
        f"Original question:\n{question.strip()}\n\n"
        f"Exploratory research notes:\n{exploration.strip()}\n\n"
        "Write the suggested_title, query_terms, date_start, and date_end JSON."
    )
    try:
        result = await chat_json(
            connection,
            system_prompt=LIBRARY_PROMPT_SYSTEM,
            user_prompt=user_prompt,
            timeout=60,
        )
    except Exception:  # noqa: BLE001
        return None

    if not isinstance(result, dict):
        return None

    query_terms = result.get("query_terms")
    if not query_terms:
        return None

    return {
        "suggested_title": str(result.get("suggested_title") or "").strip(),
        "query_terms": query_terms,
        "date_start": result.get("date_start"),
        "date_end": result.get("date_end"),
    }


def _attach_library_fields(
    response: dict[str, Any],
    question: str,
    exploration: str,
    synthesized: dict[str, Any] | None,
) -> dict[str, Any]:
    payload = _explore_payload_from_synthesis(question, synthesized)
    if not payload:
        payload = _fallback_explore_payload(question, exploration)

    if not payload:
        return {
            **response,
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
        }

    return {
        **response,
        **payload,
    }


async def answer_explore_question(question: str, connection: dict[str, Any] | None) -> dict[str, Any]:
    cleaned = question.strip()
    if not cleaned:
        return {
            "answer": "Enter a research question to explore.",
            "mode": "empty",
            "citation_notice": None,
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
        }

    if not connection:
        return {
            "answer": (
                "Configure and activate a primary LLM in Settings before running exploratory research."
            ),
            "mode": "unavailable",
            "citation_notice": "No active LLM connection.",
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
        }

    try:
        answer = await chat_text(
            connection,
            system_prompt=EXPLORE_SYSTEM_PROMPT,
            user_prompt=cleaned,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "answer": f"Could not reach the configured LLM: {exc}",
            "mode": "error",
            "citation_notice": "Check your LLM connection settings and try again.",
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
        }

    if not answer:
        return {
            "answer": "The model returned an empty response. Try rephrasing your question.",
            "mode": "error",
            "citation_notice": None,
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
        }

    synthesized = await synthesize_library_prompt(cleaned, answer, connection)
    return _attach_library_fields(
        {
            "answer": answer,
            "mode": "llm",
            "citation_notice": (
                "Exploratory answer — not grounded in your archive. Verify dates, quotes, and "
                "claims against Chronicling America or other primary sources before citing."
            ),
        },
        cleaned,
        answer,
        synthesized,
    )


async def regenerate_library_prompt(
    question: str,
    exploration: str,
    connection: dict[str, Any] | None,
) -> dict[str, Any]:
    if not connection:
        return {
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
            "mode": "unavailable",
        }

    cleaned_question = question.strip()
    cleaned_exploration = exploration.strip()
    if not cleaned_question or not cleaned_exploration:
        return {
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
            "mode": "empty",
        }

    synthesized = await synthesize_library_prompt(cleaned_question, cleaned_exploration, connection)
    payload = _explore_payload_from_synthesis(cleaned_question, synthesized)
    if not payload:
        payload = _fallback_explore_payload(cleaned_question, cleaned_exploration)
    if not payload:
        return {
            "library_prompt": None,
            "suggested_title": None,
            "search_preview": None,
            "search_plan": None,
            "mode": "fallback",
        }

    return {
        **payload,
        "mode": "llm",
    }
