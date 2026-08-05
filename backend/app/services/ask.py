from __future__ import annotations

import json
import re
from typing import Any

from .citations import article_from_quote, build_citation_bundle
from .insights import infer_newspapers, infer_people, infer_topics
from .llm import chat_json, use_compact_ask_context
from .quotes import parse_quote_context


MAX_ARTICLES_IN_CONTEXT = 10
MAX_OCR_CHARS = 1200
MAX_QUOTES_IN_CONTEXT = 12

# Local Ollama models often use a ~4k token context window; keep prompts smaller.
OLLAMA_MAX_ARTICLES_IN_CONTEXT = 5
OLLAMA_MAX_OCR_CHARS = 500
OLLAMA_MAX_QUOTES_IN_CONTEXT = 6

ASK_SYSTEM_PROMPT = (
    "You are a historical research assistant. Answer questions using ONLY the library context "
    "provided (newspaper articles, OCR text, and quote suggestions). "
    "Cite evidence with inline [1], [2] markers matching your sources list. "
    "Return valid JSON only."
)


def _build_ask_user_prompt(
    *,
    context_json: str,
    question: str,
    compact: bool,
) -> str:
    rules = ASK_OLLAMA_RULES if compact else ASK_FULL_RULES
    return f"""Library context (JSON):
{context_json}

Researcher question:
{question}

Return JSON:
{{
  "answer": "Clear answer with inline [1], [2] markers tied to your sources list.",
  "sources": [
    {{
      "ref": 1,
      "article_id": "article id from articles array",
      "quote_id": "optional quote id from quote_suggestions when a specific passage supports the claim"
    }}
  ]
}}

{rules}"""


ASK_OLLAMA_RULES = (
    "Rules: answer only from the library context; cite evidence with inline [n] markers; "
    "return JSON with answer and sources (article_id, optional quote_id)."
)

ASK_FULL_RULES = """Rules:
- Answer ONLY from the library context above.
- Use inline [n] markers in the answer whenever you rely on a specific article or quote.
- When asked to list people, themes, dates, or newspapers, use a bullet list (one item per line starting with "- ").
- Do NOT paste large blocks of raw OCR; synthesize briefly and cite with [n].
- Prefer quote_id when paraphrasing or quoting a suggested passage.
- If OCR is noisy, say so in the answer and still cite the supporting article.
- sources must reference valid article_id values (up to 8). ref numbers must match inline markers."""


def _truncate(text: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _quote_extraction_method(quote: dict[str, Any]) -> str:
    if quote.get("extraction_method"):
        return str(quote["extraction_method"])
    meta = parse_quote_context(quote.get("context", ""))
    return meta.get("method", "verbatim")


def _verification_warning(quote: dict[str, Any] | None) -> str | None:
    if not quote:
        return None
    method = _quote_extraction_method(quote)
    status = quote.get("verification_status") or "suggested"
    if status == "verified":
        return None
    if method == "reconstructed":
        return "This passage was reconstructed from OCR and is not yet verified. Check the original scan before citing."
    if status in {"suggested", "edited"}:
        return "Verify this passage against the original newspaper scan before citing."
    return None


def build_library_context(
    *,
    library: dict[str, Any],
    articles: list[dict[str, Any]],
    quotes: list[dict[str, Any]],
    plan: dict[str, Any],
    max_articles: int | None = None,
    max_ocr_chars: int | None = None,
    max_quotes: int | None = None,
) -> dict[str, Any]:
    article_limit = max_articles if max_articles is not None else MAX_ARTICLES_IN_CONTEXT
    ocr_limit = max_ocr_chars if max_ocr_chars is not None else MAX_OCR_CHARS
    quote_limit = max_quotes if max_quotes is not None else MAX_QUOTES_IN_CONTEXT
    people = infer_people(articles, plan)
    topics = infer_topics(articles, plan)
    newspapers = infer_newspapers(articles)

    article_rows = []
    for article in articles[:article_limit]:
        article_rows.append(
            {
                "id": article["id"],
                "title": article.get("title"),
                "newspaper": article.get("newspaper"),
                "published_date": article.get("published_date"),
                "snippet": _truncate(article.get("snippet", ""), 400),
                "ocr_excerpt": _truncate(article.get("ocr_text", ""), ocr_limit),
            }
        )

    quote_rows = []
    for quote in quotes[:quote_limit]:
        quote_rows.append(
            {
                "id": quote.get("id"),
                "quote": quote.get("quote"),
                "speaker": quote.get("speaker"),
                "newspaper": quote.get("newspaper"),
                "published_date": quote.get("published_date"),
                "article_id": quote.get("article_id"),
                "verification_status": quote.get("verification_status") or "suggested",
                "extraction_method": _quote_extraction_method(quote),
            }
        )

    return {
        "library_title": library.get("title"),
        "research_prompt": library.get("prompt"),
        "article_count": len(articles),
        "query_terms": plan.get("query_terms", []),
        "facet_people": people,
        "facet_topics": topics,
        "facet_newspapers": newspapers,
        "articles": article_rows,
        "quote_suggestions": quote_rows,
    }


def _people_question(question: str) -> bool:
    return bool(
        re.search(
            r"\b(people|persons?|names?|who\b|individuals?|figures?)\b",
            question,
            flags=re.IGNORECASE,
        )
    )


def _topics_question(question: str) -> bool:
    return bool(re.search(r"\b(themes?|topics?|subjects?|about what)\b", question, flags=re.IGNORECASE))


def _article_source_article(article: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": article.get("title"),
        "newspaper": article.get("newspaper"),
        "published_date": article.get("published_date"),
        "page_label": article.get("page_label"),
        "source_url": article.get("source_url"),
    }


def _enrich_source(
    ref: int,
    article: dict[str, Any],
    *,
    quote: dict[str, Any] | None = None,
) -> dict[str, Any]:
    article_ctx = _article_source_article(article)
    if quote:
        article_ctx = article_from_quote({**quote, **article_ctx})
    citations = build_citation_bundle(article_ctx, quote)
    warning = _verification_warning(quote)
    return {
        "ref": ref,
        "article_id": article["id"],
        "quote_id": quote.get("id") if quote else None,
        "title": article.get("title"),
        "newspaper": article.get("newspaper"),
        "published_date": article.get("published_date"),
        "page_label": article.get("page_label"),
        "source_url": article.get("source_url"),
        "quote_excerpt": (quote.get("quote") if quote else None),
        "chicago_footnote": citations["chicago_footnote"],
        "citations": citations,
        "verification_warning": warning,
    }


def _format_copy_text(answer: str, sources: list[dict[str, Any]]) -> str:
    lines = [answer.strip(), ""]
    if not sources:
        return answer.strip()

    lines.append("Sources")
    for source in sources:
        lines.append(f"[{source['ref']}] {source['chicago_footnote']}")
        if source.get("verification_warning"):
            lines.append(f"    Note: {source['verification_warning']}")
    return "\n".join(lines).strip()


def _numbered_fallback_sources(
    articles: list[dict[str, Any]],
    *,
    start_ref: int = 1,
) -> list[dict[str, Any]]:
    return [
        _enrich_source(start_ref + index, article)
        for index, article in enumerate(articles)
    ]


def fallback_answer(
    question: str,
    articles: list[dict[str, Any]],
    plan: dict[str, Any],
) -> tuple[str, list[dict[str, Any]]]:
    if _people_question(question):
        people = infer_people(articles, plan)
        if not people:
            return (
                "No clear person names were detected in this library's OCR text. "
                "Try opening individual articles or configuring an LLM for deeper analysis.",
                [],
            )
        lines = "\n".join(f"- {name}" for name in people)
        ranked = articles[:3]
        sources = _numbered_fallback_sources(ranked)
        source_refs = ", ".join(f"[{source['ref']}]" for source in sources)
        answer = (
            "People mentioned across this library (from OCR pattern matching — verify in articles):\n"
            f"{lines}\n\n"
            f"See sources {source_refs}."
        )
        return answer, sources

    if _topics_question(question):
        topics = infer_topics(articles, plan)
        if not topics:
            return "No strong recurring topics were detected.", []
        lines = "\n".join(f"- {topic}" for topic in topics)
        ranked = articles[:3]
        sources = _numbered_fallback_sources(ranked)
        source_refs = ", ".join(f"[{source['ref']}]" for source in sources)
        return f"Recurring topics in this library:\n{lines}\n\nSee sources {source_refs}.", sources

    terms = {term.lower() for term in re.findall(r"[A-Za-z][A-Za-z.]{2,}", question)}

    def score(article: dict[str, Any]) -> float:
        haystack = f"{article['title']} {article['newspaper']} {article['snippet']} {article['ocr_text']}".lower()
        return sum(1 for term in terms if term in haystack) + float(article.get("relevance_score", 0))

    ranked = sorted(articles, key=score, reverse=True)[:3]
    if not ranked:
        return "No matching articles found.", []

    sources = _numbered_fallback_sources(ranked)
    answer = (
        "Keyword search only (LLM not used). The closest articles are:\n"
        + "\n".join(
            f"- [{source['ref']}] {article['newspaper']} ({article['published_date']}): "
            f"{_truncate(article.get('snippet', ''), 220)}"
            for source, article in zip(sources, ranked, strict=True)
        )
        + "\n\nConfigure an LLM connection for synthesized answers grounded in the full library."
    )
    return answer, sources


def _resolve_llm_sources(
    payload_sources: Any,
    *,
    article_map: dict[str, dict[str, Any]],
    quote_map: dict[str, dict[str, Any]],
    articles: list[dict[str, Any]],
    question: str,
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    if not isinstance(payload_sources, list) or not payload_sources:
        _, ranked = fallback_answer(question, articles, plan)
        return ranked

    enriched: list[dict[str, Any]] = []
    seen_refs: set[int] = set()

    for entry in payload_sources[:8]:
        if not isinstance(entry, dict):
            continue
        try:
            ref = int(entry.get("ref"))
        except (TypeError, ValueError):
            continue
        if ref in seen_refs:
            continue
        article_id = entry.get("article_id")
        if not isinstance(article_id, str) or article_id not in article_map:
            continue

        quote_id = entry.get("quote_id")
        quote = None
        if isinstance(quote_id, str) and quote_id in quote_map:
            quote = quote_map[quote_id]
            if quote.get("article_id") != article_id:
                quote = None

        enriched.append(_enrich_source(ref, article_map[article_id], quote=quote))
        seen_refs.add(ref)

    if enriched:
        return sorted(enriched, key=lambda item: item["ref"])

    _, ranked = fallback_answer(question, articles, plan)
    return ranked


def _ensure_inline_markers(answer_text: str, sources: list[dict[str, Any]]) -> str:
    if not sources:
        return answer_text
    if any(f"[{source['ref']}]" in answer_text for source in sources):
        return answer_text
    refs = ", ".join(f"[{source['ref']}]" for source in sources)
    return f"{answer_text.rstrip()}\n\nSources cited: {refs}."


def _has_reconstructed_source(sources: list[dict[str, Any]]) -> bool:
    return any(source.get("verification_warning") for source in sources)


async def answer_library_question(
    question: str,
    *,
    library: dict[str, Any],
    articles: list[dict[str, Any]],
    quotes: list[dict[str, Any]],
    plan: dict[str, Any],
    connection: dict[str, Any] | None,
) -> dict[str, Any]:
    cleaned_question = question.strip()
    if not cleaned_question:
        return {
            "answer": "Enter a question about this library.",
            "sources": [],
            "mode": "empty",
            "copy_text": "Enter a question about this library.",
        }

    if not connection:
        answer, sources = fallback_answer(cleaned_question, articles, plan)
        return {
            "answer": answer,
            "sources": sources,
            "mode": "fallback",
            "copy_text": _format_copy_text(answer, sources),
            "citation_notice": (
                "Fallback mode: numbered sources include Chicago footnotes. "
                "Verify OCR in the article viewer before citing."
            ),
        }

    compact_context = use_compact_ask_context(connection)
    context = build_library_context(
        library=library,
        articles=articles,
        quotes=quotes,
        plan=plan,
        max_articles=OLLAMA_MAX_ARTICLES_IN_CONTEXT if compact_context else None,
        max_ocr_chars=OLLAMA_MAX_OCR_CHARS if compact_context else None,
        max_quotes=OLLAMA_MAX_QUOTES_IN_CONTEXT if compact_context else None,
    )
    if compact_context:
        context_json = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    else:
        context_json = json.dumps(context, ensure_ascii=False, indent=2)
    user_prompt = _build_ask_user_prompt(
        context_json=context_json,
        question=cleaned_question,
        compact=compact_context,
    )

    try:
        payload = await chat_json(
            connection,
            system_prompt=ASK_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            timeout=120,
        )
    except Exception:  # noqa: BLE001
        answer, sources = fallback_answer(cleaned_question, articles, plan)
        return {
            "answer": answer,
            "sources": sources,
            "mode": "fallback",
            "copy_text": _format_copy_text(answer, sources),
            "citation_notice": (
                "LLM unavailable — showing keyword / pattern fallback with numbered sources."
            ),
        }

    if not payload or not isinstance(payload, dict):
        answer, sources = fallback_answer(cleaned_question, articles, plan)
        return {
            "answer": answer,
            "sources": sources,
            "mode": "fallback",
            "copy_text": _format_copy_text(answer, sources),
            "citation_notice": "Could not parse LLM response — showing fallback sources.",
        }

    answer_text = (payload.get("answer") or "").strip()
    if not answer_text:
        answer, sources = fallback_answer(cleaned_question, articles, plan)
        return {
            "answer": answer,
            "sources": sources,
            "mode": "fallback",
            "copy_text": _format_copy_text(answer, sources),
            "citation_notice": "Empty LLM answer — showing fallback sources.",
        }

    article_map = {article["id"]: article for article in articles}
    quote_map = {quote["id"]: quote for quote in quotes if quote.get("id")}
    sources = _resolve_llm_sources(
        payload.get("sources"),
        article_map=article_map,
        quote_map=quote_map,
        articles=articles,
        question=cleaned_question,
        plan=plan,
    )
    answer_text = _ensure_inline_markers(answer_text, sources)

    citation_notice = None
    if _has_reconstructed_source(sources):
        citation_notice = (
            "Some cited passages are reconstructed from OCR or not yet verified. "
            "Open the source articles and confirm against the original scan before citing."
        )

    return {
        "answer": answer_text,
        "sources": sources,
        "mode": "llm",
        "copy_text": _format_copy_text(answer_text, sources),
        "citation_notice": citation_notice,
    }
