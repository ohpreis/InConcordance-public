from __future__ import annotations

import re
from typing import Any

from ..db import get_conn


PLAN_SOURCE_LABELS = {
    "deterministic_fallback": "Deterministic fallback",
    "llm": "LLM",
    "explore": "Explore (distilled terms)",
    "explore_fallback": "Explore fallback (recommended terms)",
}


def _humanize_plan_source(generated_by: str) -> str:
    return PLAN_SOURCE_LABELS.get(generated_by, generated_by.replace("_", " "))


def _format_date_range(plan: dict[str, Any]) -> str | None:
    start = (plan.get("date_start") or "").strip()
    end = (plan.get("date_end") or "").strip()
    if start and end and start == end:
        return start
    if start and end:
        return f"{start} – {end}"
    return start or end or None


def _extract_warning(summary: str) -> str | None:
    if "Warning:" not in summary:
        return None
    return summary[summary.index("Warning:") :].strip()


def _extract_enrichment_note(summary: str) -> str | None:
    match = re.search(r"(\d+) article\(s\) were enriched with per-item loc\.gov JSON", summary)
    if not match:
        return None
    count = int(match.group(1))
    label = "article" if count == 1 else "articles"
    return f"{count} {label} enriched with loc.gov item JSON."


def build_summary_display(library: dict[str, Any]) -> dict[str, Any]:
    status = library.get("status", "")
    summary = (library.get("summary") or "").strip()
    plan = library.get("search_plan") or {}
    mode = library.get("mode", "live")
    prompt = (library.get("prompt") or "").strip()
    title = (library.get("title") or "").strip()
    article_count = int(library.get("article_count") or 0)
    quote_count = int(library.get("quote_count") or 0)

    empty_display = {
        "variant": "fallback",
        "facts": [],
        "meta": None,
        "prompt": None,
        "notes": [],
        "warning": None,
        "fallback_text": summary or "No summary available.",
    }

    if status == "running":
        return {
            **empty_display,
            "variant": "running",
            "fallback_text": prompt or "Research in progress…",
        }

    if status == "failed" or summary.startswith("Interrupted"):
        return {
            **empty_display,
            "variant": "error",
            "fallback_text": summary or "This library run did not complete.",
        }

    if status != "complete" and summary:
        return empty_display

    if not article_count and summary and "No articles were found" in summary:
        return {
            **empty_display,
            "variant": "structured",
            "meta": f"Search plan: {_humanize_plan_source(plan.get('generated_by', 'unknown'))}",
            "fallback_text": summary,
        }

    facts: list[str] = []
    if article_count:
        facts.append(f"{article_count} article{'s' if article_count != 1 else ''}")
    date_range = _format_date_range(plan)
    if date_range:
        facts.append(date_range)
    if quote_count:
        facts.append(f"{quote_count} suggested quote{'s' if quote_count != 1 else ''}")

    mode_label = "Live LOC" if mode == "live" else "Sample data"
    meta = f"Search plan: {_humanize_plan_source(plan.get('generated_by', 'unknown'))} · {mode_label}"

    notes = ["OCR-derived from Library of Congress records — verify before citing."]
    enrichment = _extract_enrichment_note(summary)
    if enrichment:
        notes.append(enrichment)

    prompt_line = None
    if prompt and prompt.lower() != title.lower():
        prompt_line = prompt if len(prompt) <= 160 else f"{prompt[:157].rstrip()}…"

    if not facts and summary:
        return empty_display

    return {
        "variant": "structured",
        "facts": facts,
        "meta": meta,
        "prompt": prompt_line,
        "notes": notes,
        "warning": _extract_warning(summary),
        "fallback_text": None,
    }


def attach_library_counts(libraries: list[dict[str, Any]]) -> None:
    if not libraries:
        return

    library_ids = [library["id"] for library in libraries]
    placeholders = ",".join("?" * len(library_ids))

    with get_conn() as conn:
        article_rows = conn.execute(
            f"""
            SELECT library_id, COUNT(*) AS count
            FROM articles
            WHERE library_id IN ({placeholders})
            GROUP BY library_id
            """,
            library_ids,
        ).fetchall()
        quote_rows = conn.execute(
            f"""
            SELECT library_id, COUNT(*) AS count
            FROM quote_candidates
            WHERE library_id IN ({placeholders})
            GROUP BY library_id
            """,
            library_ids,
        ).fetchall()

    article_counts = {row["library_id"]: row["count"] for row in article_rows}
    quote_counts = {row["library_id"]: row["count"] for row in quote_rows}

    for library in libraries:
        library["article_count"] = article_counts.get(library["id"], 0)
        library["quote_count"] = quote_counts.get(library["id"], 0)
        plan = library.get("search_plan") or {}
        library["max_results"] = int((plan.get("download") or {}).get("max_results") or 25)
        library["summary_display"] = build_summary_display(library)
