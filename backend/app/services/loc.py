from __future__ import annotations

import asyncio
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import httpx


LOC_COLLECTION_URL = "https://www.loc.gov/collections/chronicling-america/"
MAX_SEARCH_PAGES = 8
STOPWORDS = frozenset({"the", "and", "for", "with", "from", "that", "this", "have", "were", "was", "are"})


class LocClient:
    def __init__(self, delay_seconds: float = 3.1) -> None:
        self.delay_seconds = delay_seconds
        self._last_request_at: float | None = None

    async def _throttle(self) -> None:
        now = time.monotonic()
        if self._last_request_at is not None:
            elapsed = now - self._last_request_at
            if elapsed < self.delay_seconds:
                await asyncio.sleep(self.delay_seconds - elapsed)
                now = time.monotonic()
        self._last_request_at = now

    async def search_chronicling_america(
        self,
        plan: dict[str, Any],
        *,
        max_results: int,
        raw_dir: Path,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
        raw_dir.mkdir(parents=True, exist_ok=True)
        articles: list[dict[str, Any]] = []
        request_logs: list[dict[str, Any]] = []
        stats: dict[str, Any] = {
            "search_errors": 0,
            "item_errors": 0,
            "items_enriched": 0,
            "pages_searched": 0,
            "candidates_skipped": 0,
        }
        fetch_item_details = bool(plan.get("download", {}).get("ocr", True))
        query = build_loc_query(plan)
        per_page = min(max(max_results, 10), 50)
        page = 1
        item_index = 0
        max_pages = max(3, min(MAX_SEARCH_PAGES, (max_results // max(per_page // 2, 1)) + 3))

        async with httpx.AsyncClient(timeout=45, follow_redirects=True) as client:
            while len(articles) < max_results and page <= max_pages:
                params = {
                    "fo": "json",
                    "at": "results,pagination",
                    "q": query,
                    "dates": f"{plan.get('date_start')}/{plan.get('date_end')}",
                    "c": per_page,
                    "sp": page,
                }
                url = f"{LOC_COLLECTION_URL}?{urlencode(params)}"
                response_path = raw_dir / f"loc-search-page-{page}.json"

                await self._throttle()
                try:
                    response = await client.get(LOC_COLLECTION_URL, params=params)
                    response_path.write_text(response.text, encoding="utf-8")
                    request_logs.append(
                        _request_log(
                            kind="search",
                            url=str(response.url),
                            status_code=response.status_code,
                            request=params,
                            response_path=str(response_path),
                        )
                    )
                    response.raise_for_status()
                    payload = response.json()
                except Exception as exc:  # noqa: BLE001
                    stats["search_errors"] += 1
                    request_logs.append(
                        _request_log(
                            kind="search",
                            url=url,
                            status_code=None,
                            request=params,
                            response_path=str(response_path),
                            error=str(exc),
                        )
                    )
                    break

                stats["pages_searched"] = page

                for result in payload.get("results", []):
                    article = result_to_article(result, plan)
                    if not article:
                        continue

                    if fetch_item_details:
                        item_index += 1
                        article, item_log, enriched = await self._fetch_and_merge_item(
                            client,
                            result,
                            article,
                            raw_dir,
                            item_index,
                            fetch_fulltext=True,
                        )
                        request_logs.append(item_log)
                        if item_log.get("error"):
                            stats["item_errors"] += 1
                        elif enriched:
                            stats["items_enriched"] += 1

                    if not article_matches_research(article, plan):
                        stats["candidates_skipped"] += 1
                        continue

                    article["relevance_score"] = score_article_relevance(article, plan)
                    articles.append(article)
                    if len(articles) >= max_results:
                        break

                pagination = payload.get("pagination") or {}
                if not pagination.get("next") or not payload.get("results"):
                    break

                page += 1

        articles.sort(key=lambda item: item.get("relevance_score", 0), reverse=True)
        return articles, request_logs, stats

    async def _fetch_and_merge_item(
        self,
        client: httpx.AsyncClient,
        search_result: dict[str, Any],
        article: dict[str, Any],
        raw_dir: Path,
        item_index: int,
        *,
        fetch_fulltext: bool = True,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        item_url = item_json_url(
            first_string(search_result.get("url"))
            or first_string(search_result.get("id"))
            or article.get("source_url", "")
        )
        if not item_url:
            return article, _request_log(kind="item", url="", error="No item URL on search result"), False

        response_path = raw_dir / f"loc-item-{item_index:03d}.json"
        await self._throttle()

        try:
            response = await client.get(item_url)
            response_path.write_text(response.text, encoding="utf-8")
            response.raise_for_status()
            payload = response.json()
            enriched = merge_item_into_article(article, payload)

            fulltext_url = fulltext_service_url(payload)
            if fetch_fulltext and fulltext_url:
                fulltext, fulltext_log = await self._fetch_page_fulltext(
                    client,
                    fulltext_url,
                    raw_dir / f"loc-fulltext-{item_index:03d}.json",
                )
                if fulltext_log:
                    # Caller appends item_log only; stash fulltext fetch on metadata for debugging.
                    metadata = article.get("metadata", {})
                    if isinstance(metadata, dict):
                        metadata["loc_fulltext_fetch"] = fulltext_log
                        article["metadata"] = metadata
                if fulltext and len(fulltext) > len(article.get("ocr_text", "")):
                    article["ocr_text"] = fulltext
                    article["snippet"] = fulltext[:500] if len(fulltext) > 500 else fulltext
                    article["quotes"] = extract_quote_candidates(fulltext)
                    enriched = True

            return (
                article,
                _request_log(
                    kind="item",
                    url=str(response.url),
                    status_code=response.status_code,
                    request={"fo": "json"},
                    response_path=str(response_path),
                ),
                enriched,
            )
        except Exception as exc:  # noqa: BLE001
            return (
                article,
                _request_log(
                    kind="item",
                    url=item_url,
                    status_code=None,
                    request={"fo": "json"},
                    response_path=str(response_path),
                    error=str(exc),
                ),
                False,
            )

    async def _fetch_page_fulltext(
        self,
        client: httpx.AsyncClient,
        url: str,
        response_path: Path,
    ) -> tuple[str | None, dict[str, Any] | None]:
        await self._throttle()
        try:
            response = await client.get(url)
            response_path.write_text(response.text, encoding="utf-8")
            response.raise_for_status()
            fulltext = parse_fulltext_service_response(response.text)
            return (
                fulltext,
                _request_log(
                    kind="fulltext",
                    url=str(response.url),
                    status_code=response.status_code,
                    response_path=str(response_path),
                ),
            )
        except Exception as exc:  # noqa: BLE001
            return (
                None,
                _request_log(
                    kind="fulltext",
                    url=url,
                    status_code=None,
                    response_path=str(response_path),
                    error=str(exc),
                ),
            )


def _request_log(
    *,
    kind: str,
    url: str,
    status_code: int | None = None,
    request: dict[str, Any] | None = None,
    response_path: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "url": url,
        "status_code": status_code,
        "request": request or {},
        "response_path": response_path,
        "error": error,
    }


def item_json_url(source_url: str) -> str | None:
    if not source_url:
        return None
    if source_url.startswith("http"):
        parsed = urlparse(source_url)
        query = parse_qs(parsed.query)
        query["fo"] = ["json"]
        return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))
    if source_url.startswith("/"):
        return f"https://www.loc.gov{source_url}" + ("&" if "?" in source_url else "?") + "fo=json"
    return f"https://www.loc.gov/{source_url.lstrip('/')}" + "?fo=json"


def fulltext_service_url(item_payload: dict[str, Any]) -> str | None:
    for container in (item_payload, item_payload.get("item"), item_payload.get("resource")):
        if not isinstance(container, dict):
            continue
        url = first_string(container.get("fulltext_service"))
        if url and url.startswith("http"):
            return url
    return None


def parse_fulltext_service_response(raw: str) -> str | None:
    import json

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None

    if not isinstance(payload, dict):
        return None

    chunks: list[str] = []
    for value in payload.values():
        if not isinstance(value, dict):
            continue
        text = value.get("full_text")
        if isinstance(text, str) and text.strip():
            chunks.append(normalize_loc_fulltext(text))

    if not chunks:
        return None
    return "\n\n".join(chunks)


def normalize_loc_fulltext(text: str) -> str:
    return re.sub(r"\[\[/?tag\]\]", "", text).strip()


def merge_item_into_article(article: dict[str, Any], item_payload: dict[str, Any]) -> bool:
    item = item_payload.get("item") or item_payload.get("content", {}).get("item") or item_payload
    if not isinstance(item, dict):
        item = item_payload

    enriched = False
    title = first_string(item.get("title"))
    if title:
        article["title"] = title
        enriched = True

    newspaper = (
        first_string(item.get("partof"))
        or first_string(item.get("contributor"))
        or first_string(item.get("repository"))
    )
    if newspaper:
        article["newspaper"] = newspaper
        enriched = True

    date_value = first_string(item.get("date")) or first_string(item.get("dates"))
    if date_value:
        article["published_date"] = normalize_date(date_value)
        enriched = True

    page_label = first_string(item.get("number")) or first_string(item.get("edition"))
    if page_label:
        article["page_label"] = page_label
        enriched = True

    image_url = extract_image_url(item)
    if image_url:
        article["image_url"] = image_url
        enriched = True

    ocr_text = extract_item_text(item)
    if ocr_text and len(ocr_text) > len(article.get("ocr_text", "")):
        article["ocr_text"] = ocr_text
        article["snippet"] = ocr_text[:500] if len(ocr_text) > 500 else ocr_text
        article["quotes"] = extract_quote_candidates(ocr_text)
        enriched = True

    source_url = first_string(item.get("url")) or first_string(item.get("id"))
    if source_url:
        article["source_url"] = source_url if source_url.startswith("http") else f"https://www.loc.gov{source_url}"

    metadata = article.get("metadata", {})
    if isinstance(metadata, dict):
        metadata["loc_item"] = item
        article["metadata"] = metadata
    enriched = enriched or bool(ocr_text)
    return enriched


def extract_item_text(item: dict[str, Any]) -> str:
    chunks: list[str] = []
    for key in ("description", "summary", "notes", "text", "fulltext", "content"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            chunks.append(value.strip())
        elif isinstance(value, list):
            for entry in value:
                if isinstance(entry, str) and entry.strip():
                    chunks.append(entry.strip())

    resources = item.get("resources")
    if isinstance(resources, list):
        for resource in resources:
            if not isinstance(resource, dict):
                continue
            for key in ("fulltext", "text", "ocr", "transcript", "caption"):
                value = resource.get(key)
                if isinstance(value, str) and value.strip():
                    chunks.append(value.strip())
            files = resource.get("files")
            if isinstance(files, list):
                for file_entry in files:
                    if isinstance(file_entry, dict):
                        for key in ("fulltext", "text", "ocr"):
                            value = file_entry.get(key)
                            if isinstance(value, str) and value.strip():
                                chunks.append(value.strip())

    seen: set[str] = set()
    unique: list[str] = []
    for chunk in chunks:
        if chunk not in seen:
            seen.add(chunk)
            unique.append(chunk)
    return "\n\n".join(unique)


def extract_image_url(item: dict[str, Any]) -> str | None:
    for key in ("image_url", "image", "thumbnail"):
        found = first_string(item.get(key))
        if found and found.startswith("http"):
            return found

    resources = item.get("resources")
    if isinstance(resources, list):
        for resource in resources:
            if not isinstance(resource, dict):
                continue
            for key in ("image", "image_url", "url"):
                candidate = first_string(resource.get(key))
                if candidate and candidate.startswith("http"):
                    return candidate
            files = resource.get("files")
            if isinstance(files, list):
                for file_entry in files:
                    if isinstance(file_entry, dict):
                        candidate = first_string(file_entry.get("url"))
                        if candidate and candidate.startswith("http"):
                            return candidate
    return None


def build_loc_query(plan: dict[str, Any], *, max_terms: int = 2) -> str:
    raw_terms = [str(term).strip() for term in (plan.get("query_terms") or []) if str(term).strip()]
    selected = _select_loc_query_terms(raw_terms, max_terms=max_terms)
    parts: list[str] = []
    for term in selected:
        if len(term.split()) >= 2 or "." in term:
            parts.append(f'"{term}"')
        else:
            parts.append(term)
    return " ".join(parts) if parts else "newspaper"


def _select_loc_query_terms(terms: list[str], *, max_terms: int) -> list[str]:
    if not terms:
        return []
    if len(terms) <= max_terms:
        return terms

    selected: list[str] = []
    for term in terms:
        if re.search(r"[A-Z]\.", term):
            selected.append(term)
            break

    office_terms = [term for term in terms if term not in selected and _office_term_score(term) > 0]
    if office_terms:
        selected.append(max(office_terms, key=_office_term_score))

    for term in terms:
        if term not in selected:
            selected.append(term)
        if len(selected) >= max_terms:
            break

    return selected[:max_terms]


def _office_term_score(term: str) -> int:
    lower = term.casefold()
    if "collector" in lower:
        return 4
    if "murphy" in lower:
        return 3
    if "port" in lower and "new york" in lower:
        return 2
    if "appointment" in lower:
        return 1
    if "custom" in lower or "house" in lower:
        return 0
    return -1


def build_loc_preview_url(plan: dict[str, Any]) -> str:
    params = {
        "q": build_loc_query(plan),
        "dates": f"{plan.get('date_start')}/{plan.get('date_end')}",
    }
    return f"{LOC_COLLECTION_URL}?{urlencode(params)}"


def research_match_groups(plan: dict[str, Any]) -> list[list[str]]:
    groups: list[list[str]] = []
    for raw_term in plan.get("query_terms") or []:
        tokens = _match_tokens(str(raw_term))
        if tokens:
            groups.append(tokens)
    return groups


def _match_tokens(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    tokens = [token for token in cleaned.split() if token and token not in STOPWORDS]
    return [token for token in tokens if len(token) >= 3]


def article_text_blob(article: dict[str, Any]) -> str:
    parts = [
        article.get("title") or "",
        article.get("snippet") or "",
        article.get("ocr_text") or "",
    ]
    metadata = article.get("metadata")
    if isinstance(metadata, dict):
        search = metadata.get("loc_search")
        if isinstance(search, dict):
            parts.append(first_string(search.get("description")) or "")
            parts.append(first_string(search.get("title")) or "")
    return " ".join(part for part in parts if part).lower()


def article_matches_research(article: dict[str, Any], plan: dict[str, Any]) -> bool:
    blob = article_text_blob(article)
    if not blob.strip():
        return False

    groups = research_match_groups(plan)
    if not groups:
        return True

    for group in sorted(groups, key=len):
        if not group:
            continue
        required = min(len(group), max(1, (len(group) + 1) // 2))
        hits = sum(1 for token in group if token in blob)
        if hits >= required:
            return True

    return False


def score_article_relevance(article: dict[str, Any], plan: dict[str, Any]) -> float:
    blob = article_text_blob(article)
    groups = research_match_groups(plan)
    if not blob or not groups:
        return float(article.get("relevance_score", 0.5))

    score = 0.0
    for index, group in enumerate(groups):
        hits = sum(1 for token in group if token in blob)
        if not group:
            continue
        group_ratio = hits / len(group)
        weight = 1.0 if index == 0 else 0.65
        score += group_ratio * weight
        if hits == len(group):
            score += 0.35 * weight

    title_blob = (article.get("title") or "").lower()
    if groups[0] and all(token in title_blob for token in groups[0][:2]):
        score += 0.25

    return round(min(score, 1.0), 3)


def normalize_date(value: str) -> str:
    match = re.search(r"(\d{4}-\d{2}-\d{2})", value)
    if match:
        return match.group(1)
    match = re.search(r"(\d{4})", value)
    if match:
        return f"{match.group(1)}-01-01"
    return value


def result_to_article(result: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any] | None:
    title = first_string(result.get("title")) or "Untitled LOC result"
    source_url = first_string(result.get("url")) or first_string(result.get("id")) or ""
    if not source_url:
        return None
    if source_url.startswith("/"):
        source_url = f"https://www.loc.gov{source_url}"

    date_value = first_string(result.get("date")) or first_string(result.get("dates")) or plan.get("date_start", "")
    newspaper = (
        first_string(result.get("partof"))
        or first_string(result.get("contributor"))
        or first_string(result.get("location"))
        or "Library of Congress"
    )
    description = first_string(result.get("description")) or first_string(result.get("summary")) or ""
    image_url = extract_image_url(result) or first_string(result.get("image_url")) or first_string(result.get("image"))
    snippet = description or f"LOC result for {' '.join(plan.get('query_terms', []))}"

    return {
        "title": title,
        "newspaper": newspaper,
        "published_date": normalize_date(date_value) if date_value else "",
        "page_label": first_string(result.get("number")) or "Page",
        "source_url": source_url,
        "image_url": image_url,
        "ocr_text": snippet,
        "snippet": snippet[:500] if len(snippet) > 500 else snippet,
        "relevance_score": 0.7,
        "metadata": {"loc_search": result},
        "quotes": extract_quote_candidates(snippet),
    }


def sample_articles(plan: dict[str, Any]) -> list[dict[str, Any]]:
    subject = plan.get("query_terms", ["Chester A. Arthur"])[0]
    return [
        {
            "title": "Custom House Affairs in New York",
            "newspaper": "New York Herald",
            "published_date": "1871-11-18",
            "page_label": "Page 4",
            "source_url": "https://www.loc.gov/collections/chronicling-america/",
            "image_url": None,
            "ocr_text": (
                "Reports from the custom house again name Chester A. Arthur, Collector of the Port of "
                "New York, in connection with disputed appointments. One official remarked, "
                "\"Mr. Arthur is a gentleman of integrity and decision.\" The article frames the "
                "collector as a central figure in the continuing debate over federal patronage."
            ),
            "snippet": (
                "Reports from the custom house again name Chester A. Arthur, Collector of the Port of "
                "New York, in connection with disputed appointments."
            ),
            "relevance_score": 0.95,
            "metadata": {"sample": True, "subject": subject},
            "quotes": [
                {
                    "quote": "Mr. Arthur is a gentleman of integrity and decision.",
                    "speaker": "Unnamed official",
                    "confidence": 0.72,
                    "context": "The quote appears near discussion of custom house appointments.",
                }
            ],
        },
        {
            "title": "The Collector and the Press",
            "newspaper": "New York Times",
            "published_date": "1871-11-22",
            "page_label": "Page 2",
            "source_url": "https://www.loc.gov/collections/chronicling-america/",
            "image_url": None,
            "ocr_text": (
                "The Collector of the Port was approached by reporters after a long conference. "
                "The exchange was brief, but one witness recalled the remark, "
                "\"If it were not for reporters, I would tell you the truth.\" The line was repeated "
                "as evidence of the guarded atmosphere around the custom house."
            ),
            "snippet": "The Collector of the Port was approached by reporters after a long conference.",
            "relevance_score": 0.91,
            "metadata": {"sample": True, "subject": subject},
            "quotes": [
                {
                    "quote": "If it were not for reporters, I would tell you the truth.",
                    "speaker": "Attributed to Chester A. Arthur",
                    "confidence": 0.61,
                    "context": "The quote is presented as a recalled remark, so attribution needs verification.",
                }
            ],
        },
        {
            "title": "Patronage and Reform at the Custom House",
            "newspaper": "Evening Post",
            "published_date": "1871-11-30",
            "page_label": "Page 1",
            "source_url": "https://www.loc.gov/collections/chronicling-america/",
            "image_url": None,
            "ocr_text": (
                "Editorial comment returned to the New York Custom House and its collector. "
                "\"The Collector of the Port is deserving of the confidence reposed in him,\" "
                "the paper argued, while also warning that reformers would scrutinize every appointment."
            ),
            "snippet": "Editorial comment returned to the New York Custom House and its collector.",
            "relevance_score": 0.88,
            "metadata": {"sample": True, "subject": subject},
            "quotes": [
                {
                    "quote": "The Collector of the Port is deserving of the confidence reposed in him.",
                    "speaker": "Evening Post",
                    "confidence": 0.81,
                    "context": "Editorial statement about the Collector of the Port.",
                }
            ],
        },
    ]


def extract_quote_candidates(text: str) -> list[dict[str, Any]]:
    quotes = []
    for match in re.finditer(r'"([^"]{12,240})"', text):
        quote = match.group(1).strip()
        left = text[max(0, match.start() - 120) : match.start()].strip()
        right = text[match.end() : match.end() + 120].strip()
        quotes.append(
            {
                "quote": quote,
                "speaker": infer_speaker(left, right),
                "confidence": 0.55,
                "context": f"{left} {quote} {right}".strip(),
            }
        )
    return quotes


def infer_speaker(left: str, right: str) -> str:
    combined = f"{left} {right}"
    attribution = re.search(r"(?:said|remarked|argued|declared|recalled)\s+([A-Z][A-Za-z. ]{2,60})", combined)
    if attribution:
        return attribution.group(1).strip()
    if "paper" in combined.lower() or "editorial" in combined.lower():
        return "Newspaper editorial voice"
    return "Unknown speaker"


def first_string(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        for item in value:
            found = first_string(item)
            if found:
                return found
    if isinstance(value, dict):
        for key in ("title", "name", "url", "id", "date", "text"):
            found = first_string(value.get(key))
            if found:
                return found
    return None


def library_title_from_plan(plan: dict[str, Any]) -> str:
    dates = f"{plan.get('date_start')} to {plan.get('date_end')}"
    terms = ", ".join(plan.get("query_terms", [])[:2])
    return f"{terms} ({dates})"


def new_id() -> str:
    return uuid.uuid4().hex
