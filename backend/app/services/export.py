from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..db import json_dumps, json_loads
from .citations import article_from_quote, build_citation_bundle, format_chicago_bibliography
from .insights import infer_newspapers, infer_people, infer_topics


VERIFIED_STATUSES = {"verified", "edited"}


def _is_verified(quote: dict[str, Any]) -> bool:
    return (quote.get("verification_status") or "suggested") in VERIFIED_STATUSES


def select_export_quotes(
    quotes: list[dict[str, Any]],
    *,
    verified_only: bool,
    pins_only: bool,
) -> list[dict[str, Any]]:
    selected = quotes
    if pins_only:
        selected = [quote for quote in selected if quote.get("pinned")]
    if verified_only:
        selected = [quote for quote in selected if _is_verified(quote)]
    return selected


def build_quote_export_row(quote: dict[str, Any]) -> dict[str, Any]:
    article = article_from_quote(quote)
    citations = build_citation_bundle(article, quote)
    return {
        "id": quote["id"],
        "quote": quote.get("quote"),
        "original_quote": quote.get("original_quote"),
        "speaker": quote.get("speaker"),
        "confidence": quote.get("confidence"),
        "verification_status": quote.get("verification_status") or "suggested",
        "extraction_method": quote.get("extraction_method"),
        "article_id": quote.get("article_id"),
        "article_title": article["title"],
        "newspaper": article["newspaper"],
        "published_date": article["published_date"],
        "page_label": article["page_label"],
        "source_url": article["source_url"],
        "citations": citations,
        "pin": {
            "id": quote.get("pin_id"),
            "note": quote.get("pin_note") or "",
            "tags": quote.get("pin_tags") or [],
        }
        if quote.get("pinned")
        else None,
    }


def build_bibliography_entries(quote_rows: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    entries: list[str] = []
    for row in quote_rows:
        key = row.get("source_url") or f"{row.get('newspaper')}|{row.get('article_title')}"
        if key in seen:
            continue
        seen.add(key)
        article = {
            "title": row.get("article_title"),
            "newspaper": row.get("newspaper"),
            "published_date": row.get("published_date"),
            "page_label": row.get("page_label"),
            "source_url": row.get("source_url"),
        }
        entries.append(format_chicago_bibliography(article))
    return entries


def build_export_payload(
    *,
    project: dict[str, Any],
    library: dict[str, Any],
    articles: list[dict[str, Any]],
    quotes: list[dict[str, Any]],
    saved_answers: list[dict[str, Any]],
    stats: dict[str, Any],
    plan: dict[str, Any],
    verified_only: bool,
    pins_only: bool,
) -> dict[str, Any]:
    selected = select_export_quotes(quotes, verified_only=verified_only, pins_only=pins_only)
    quote_rows = [build_quote_export_row(quote) for quote in selected]
    exported_at = datetime.now(timezone.utc).isoformat()

    return {
        "exported_at": exported_at,
        "export_options": {
            "verified_only": verified_only,
            "pins_only": pins_only,
        },
        "project": {
            "id": project["id"],
            "title": project["title"],
            "folder": project["folder"],
        },
        "library": {
            "id": library["id"],
            "title": library["title"],
            "prompt": library.get("prompt"),
            "mode": library.get("mode"),
            "summary": library.get("summary"),
            "search_plan": plan,
        },
        "stats": stats,
        "facets": {
            "people": stats.get("people", []),
            "dates": stats.get("dates", []),
            "topics": stats.get("topics", []),
            "newspapers": stats.get("newspapers", []),
        },
        "quote_count": len(quote_rows),
        "saved_answer_count": len(saved_answers),
        "quotes": quote_rows,
        "saved_answers": saved_answers,
        "bibliography": build_bibliography_entries(quote_rows),
        "articles": [
            {
                "id": article["id"],
                "title": article.get("title"),
                "newspaper": article.get("newspaper"),
                "published_date": article.get("published_date"),
                "page_label": article.get("page_label"),
                "source_url": article.get("source_url"),
            }
            for article in articles
        ],
    }


def render_export_markdown(payload: dict[str, Any]) -> str:
    library = payload["library"]
    project = payload["project"]
    lines = [
        f"# Research export — {library['title']}",
        "",
        f"**Project:** {project['title']}",
        f"**Exported:** {payload['exported_at']}",
        f"**Quotes included:** {payload['quote_count']}",
        f"**Saved Ask answers:** {payload.get('saved_answer_count', 0)}",
        "",
        "## Summary",
        "",
        library.get("summary") or "_No library summary._",
        "",
    ]

    facets = payload.get("facets") or {}
    if any(facets.values()):
        lines.extend(["## Facets", ""])
        if facets.get("people"):
            lines.append(f"- **People:** {', '.join(facets['people'])}")
        if facets.get("dates"):
            lines.append(f"- **Dates:** {', '.join(facets['dates'])}")
        if facets.get("topics"):
            lines.append(f"- **Topics:** {', '.join(facets['topics'])}")
        if facets.get("newspapers"):
            lines.append(f"- **Newspapers:** {', '.join(facets['newspapers'])}")
        lines.append("")

    lines.extend(["## Quotable passages", ""])
    if not payload["quotes"]:
        lines.append("_No quotes matched the export filters._")
    else:
        for index, row in enumerate(payload["quotes"], start=1):
            lines.extend(
                [
                    f"### {index}. {row.get('article_title') or 'Untitled'}",
                    "",
                    f"> {row.get('quote')}",
                    "",
                    f"- **Speaker:** {row.get('speaker')}",
                    f"- **Source:** {row.get('newspaper')} · {row.get('published_date')}",
                    f"- **Status:** {row.get('verification_status')}",
                ]
            )
            if row.get("pin"):
                pin = row["pin"]
                if pin.get("tags"):
                    lines.append(f"- **Tags:** {', '.join(pin['tags'])}")
                if pin.get("note"):
                    lines.append(f"- **Note:** {pin['note']}")
            lines.extend(
                [
                    "",
                    "**Chicago footnote**",
                    "",
                    row["citations"]["chicago_footnote"],
                    "",
                ]
            )

    saved_answers = payload.get("saved_answers") or []
    lines.extend(["## Ask AI synthesis", ""])
    if not saved_answers:
        lines.append("_No saved Ask answers for this library._")
    else:
        for index, item in enumerate(saved_answers, start=1):
            lines.extend(
                [
                    f"### {index}. {item.get('question')}",
                    "",
                    item.get("answer_text") or "",
                    "",
                ]
            )
            if item.get("note"):
                lines.append(f"**Note:** {item['note']}")
                lines.append("")
            if item.get("tags"):
                lines.append(f"**Tags:** {', '.join(item['tags'])}")
                lines.append("")
            if item.get("copy_text"):
                lines.extend(["**Copy-ready text**", "", item["copy_text"], ""])

    bibliography = payload.get("bibliography") or []
    if bibliography:
        lines.extend(["## Bibliography", ""])
        for entry in bibliography:
            lines.extend([entry, ""])

    return "\n".join(lines).strip() + "\n"


def write_library_export(
    project_folder: Path,
    library_id: str,
    payload: dict[str, Any],
) -> dict[str, str]:
    exports_dir = project_folder / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    json_path = exports_dir / f"{library_id}-citations.json"
    markdown_path = exports_dir / f"{library_id}-citations.md"
    json_path.write_text(json_dumps(payload), encoding="utf-8")
    markdown_path.write_text(render_export_markdown(payload), encoding="utf-8")
    return {
        "json_path": str(json_path),
        "markdown_path": str(markdown_path),
    }


def build_library_stats(articles: list[dict[str, Any]], plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "article_count": len(articles),
        "people": infer_people(articles, plan),
        "dates": sorted({article["published_date"] for article in articles if article.get("published_date")}),
        "topics": infer_topics(articles, plan),
        "newspapers": infer_newspapers(articles),
    }
