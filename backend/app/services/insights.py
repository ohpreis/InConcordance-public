from __future__ import annotations

import re
from collections import Counter
from typing import Any


NAME_STOP_PHRASES = {
    "new york",
    "united states",
    "north america",
    "south carolina",
    "library congress",
    "chronicling america",
    "the times",
    "the herald",
    "the post",
    "the tribune",
    "evening post",
    "new york times",
    "new york herald",
    "white house",
    "custom house",
}

TOPIC_STOPWORDS = {
    "about",
    "after",
    "also",
    "articles",
    "dated",
    "found",
    "from",
    "have",
    "news",
    "that",
    "their",
    "there",
    "these",
    "through",
    "were",
    "which",
    "with",
    "would",
    "your",
    "page",
    "paper",
    "press",
    "published",
    "states",
    "united",
    "american",
    "national",
    "public",
    "report",
    "reports",
    "said",
    "says",
    "year",
    "years",
}


def infer_people(articles: list[dict[str, Any]], plan: dict[str, Any] | None = None) -> list[str]:
    candidates: list[str] = []

    for term in (plan or {}).get("query_terms", []):
        cleaned = term.strip()
        if _looks_like_person_term(cleaned):
            candidates.append(cleaned)

    text = " ".join(
        f"{article.get('title', '')} {article.get('ocr_text', '')} {article.get('snippet', '')}"
        for article in articles
    )
    for match in re.finditer(
        r"\b(?:Mr\.|Mrs\.|Ms\.|Dr\.|President|Gen\.|Gov\.)?\s*"
        r"([A-Z][a-z]+(?:\s+(?:[A-Z]\.?\s+)?[A-Z][a-z]+){1,2})\b",
        text,
    ):
        name = re.sub(r"\s+", " ", match.group(1)).strip()
        if _looks_like_person_term(name):
            candidates.append(name)

    for match in re.finditer(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b", text):
        name = match.group(1).strip()
        if _looks_like_person_term(name):
            candidates.append(name)

    return _unique_preserve_order(candidates)[:12]


def infer_topics(articles: list[dict[str, Any]], plan: dict[str, Any] | None = None) -> list[str]:
    topics: list[str] = []

    for term in (plan or {}).get("query_terms", []):
        cleaned = term.strip()
        if cleaned and not _looks_like_person_term(cleaned):
            topics.append(cleaned)
        elif cleaned and cleaned.lower() not in {t.lower() for t in topics}:
            topics.append(cleaned)

    text = " ".join(
        f"{article.get('title', '')} {article.get('ocr_text', '')} {article.get('snippet', '')}"
        for article in articles
    ).lower()
    tokens = re.findall(r"[a-z][a-z'-]{4,}", text)
    counts = Counter(token for token in tokens if token not in TOPIC_STOPWORDS)

    for token, count in counts.most_common(12):
        if count < 2:
            continue
        label = token.title()
        if label.lower() not in {topic.lower() for topic in topics}:
            topics.append(label)

    return _unique_preserve_order(topics)[:12]


def infer_newspapers(articles: list[dict[str, Any]]) -> list[str]:
    newspapers = [article.get("newspaper", "").strip() for article in articles if article.get("newspaper")]
    return _unique_preserve_order(newspapers)[:12]


def _looks_like_person_term(value: str) -> bool:
    if not value or len(value) < 3:
        return False
    if not re.search(r"[A-Z]", value):
        return False
    lower = value.lower()
    if lower in TOPIC_STOPWORDS:
        return False
    for phrase in NAME_STOP_PHRASES:
        if phrase in lower:
            return False
    if re.fullmatch(r"[A-Z]{2,}", value):
        return False
    if lower.startswith("the ") or lower.endswith(" the"):
        return False
    words = value.split()
    if len(words) == 1 and words[0].lower() in {"assassination", "president", "congress", "senate"}:
        return False
    return True


def _unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique
