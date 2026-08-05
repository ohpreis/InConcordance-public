from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

LOC_COLLECTION = "Chronicling America: Historic American Newspapers, Library of Congress"

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

MONTHS_MLA = [
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "May",
    "June",
    "July",
    "Aug.",
    "Sept.",
    "Oct.",
    "Nov.",
    "Dec.",
]


def _parse_iso_date(iso: str | None) -> tuple[int, int, int] | None:
    if not iso:
        return None
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(iso))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def format_date_chicago(iso: str | None) -> str:
    parts = _parse_iso_date(iso)
    if not parts:
        return iso or "n.d."
    year, month, day = parts
    return f"{MONTHS[month - 1]} {day}, {year}"


def format_date_mla(iso: str | None) -> str:
    parts = _parse_iso_date(iso)
    if not parts:
        return iso or "n.d."
    year, month, day = parts
    return f"{day} {MONTHS_MLA[month - 1]} {year}"


def format_date_apa(iso: str | None) -> str:
    return format_date_chicago(iso)


def format_access_date_chicago(when: datetime | None = None) -> str:
    when = when or datetime.now(timezone.utc)
    return format_date_chicago(when.strftime("%Y-%m-%d"))


def format_access_date_mla(when: datetime | None = None) -> str:
    when = when or datetime.now(timezone.utc)
    return format_date_mla(when.strftime("%Y-%m-%d"))


def normalize_page(page_label: str | None) -> str:
    if not page_label:
        return ""
    return re.sub(r"^Page\s+", "", str(page_label), flags=re.I).strip()


def _is_unknown_speaker(speaker: str | None) -> bool:
    value = (speaker or "").strip()
    return not value or value.lower() == "unknown speaker"


def normalize_quote_text(text: str) -> str:
    return re.sub(r"[.,;:!?]+$", "", str(text).strip())


def article_from_quote(quote: dict[str, Any]) -> dict[str, str]:
    return {
        "title": (quote.get("article_title") or quote.get("title") or "Untitled").strip(),
        "newspaper": (quote.get("newspaper") or "Unknown newspaper").strip(),
        "published_date": quote.get("published_date") or "",
        "page_label": quote.get("page_label") or "",
        "source_url": (quote.get("source_url") or "").strip(),
    }


def format_chicago_footnote(article: dict[str, Any], quote: dict[str, Any] | None = None) -> str:
    title = (article.get("title") or article.get("article_title") or "Untitled").strip()
    newspaper = (article.get("newspaper") or "Unknown newspaper").strip()
    date = format_date_chicago(article.get("published_date"))
    page = normalize_page(article.get("page_label"))
    page_part = f", {page}" if page else ""
    url = (article.get("source_url") or "").strip()
    accessed = format_access_date_chicago()
    url_part = f". {LOC_COLLECTION}, {url} (accessed {accessed})." if url else f". {LOC_COLLECTION}."

    if quote and quote.get("quote"):
        quote_text = normalize_quote_text(quote["quote"])
        speaker_part = "" if _is_unknown_speaker(quote.get("speaker")) else f'{quote["speaker"]}, '
        return f'"{quote_text}," {speaker_part}"{title}," {newspaper}, {date}{page_part}{url_part}'

    return f'"{title}," {newspaper}, {date}{page_part}{url_part}'


def format_chicago_bibliography(article: dict[str, Any]) -> str:
    title = (article.get("title") or article.get("article_title") or "Untitled").strip()
    newspaper = (article.get("newspaper") or "Unknown newspaper").strip()
    date = format_date_chicago(article.get("published_date"))
    url = (article.get("source_url") or "").strip()
    accessed = format_access_date_chicago()
    url_part = f" {LOC_COLLECTION}. {url} (accessed {accessed})." if url else f" {LOC_COLLECTION}."
    return f'{newspaper}. "{title}." {date}.{url_part}'


def format_mla_citation(article: dict[str, Any], quote: dict[str, Any] | None = None) -> str:
    title = (article.get("title") or article.get("article_title") or "Untitled").strip()
    newspaper = (article.get("newspaper") or "Unknown newspaper").strip()
    date = format_date_mla(article.get("published_date"))
    page = normalize_page(article.get("page_label"))
    page_part = f", p. {page}" if page else ""
    url = (article.get("source_url") or "").strip()
    accessed = format_access_date_mla()
    url_part = f" {url}. Accessed {accessed}." if url else ""

    if quote and quote.get("quote"):
        quote_text = normalize_quote_text(quote["quote"])
        speaker_part = "" if _is_unknown_speaker(quote.get("speaker")) else f'{quote["speaker"]}. '
        return f'"{quote_text}" {speaker_part}"{title}." {newspaper}, {date}{page_part}.{url_part}'.strip()

    return f'"{title}." {newspaper}, {date}{page_part}.{url_part}'.strip()


def format_apa_citation(article: dict[str, Any], quote: dict[str, Any] | None = None) -> str:
    title = (article.get("title") or article.get("article_title") or "Untitled").strip()
    newspaper = (article.get("newspaper") or "Unknown newspaper").strip()
    date = format_date_apa(article.get("published_date"))
    url = (article.get("source_url") or "").strip()

    if quote and quote.get("quote"):
        speaker_part = "" if _is_unknown_speaker(quote.get("speaker")) else f' ({quote["speaker"]})'
        return f'"{quote["quote"]}"{speaker_part} {newspaper}. ({date}). {title}. {url}'.strip()

    return f"{newspaper}. ({date}). {title}. {url}".strip()


def build_citation_bundle(article: dict[str, Any], quote: dict[str, Any] | None = None) -> dict[str, str]:
    return {
        "chicago_footnote": format_chicago_footnote(article, quote),
        "chicago_bibliography": format_chicago_bibliography(article),
        "mla": format_mla_citation(article, quote),
        "apa": format_apa_citation(article, quote),
    }
