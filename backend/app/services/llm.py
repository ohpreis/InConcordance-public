from __future__ import annotations

import json
import re
import time
from datetime import date
from typing import Any

import httpx


MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def _openai_chat_url(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean
    if clean.endswith("/v1"):
        return f"{clean}/chat/completions"
    return f"{clean}/v1/chat/completions"


def _ollama_chat_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/api/chat"


def is_grok_connection(connection: dict[str, Any]) -> bool:
    if connection.get("provider") == "grok":
        return True
    return "api.x.ai" in connection.get("base_url", "")


def _grok_responses_url(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/responses"):
        return clean
    if clean.endswith("/v1"):
        return f"{clean}/responses"
    return f"{clean}/v1/responses"


def _grok_timeout(default: float = 120) -> float:
    return max(default, 360)


def _grok_auth_headers(api_key: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def _http_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                message = error.get("message") or error.get("code")
                if message:
                    return f"HTTP {response.status_code}: {message}"
            if isinstance(error, str) and error.strip():
                code = data.get("code")
                message = f"HTTP {response.status_code}: {error.strip()}"
                if code == "permission-denied" and "credit" in error.casefold():
                    message += (
                        " xAI credits are per team — switch to the team with balance in "
                        "console.x.ai, then create or use an API key for that team."
                    )
                return message
            detail = data.get("detail")
            if detail:
                return f"HTTP {response.status_code}: {detail}"
    except Exception:  # noqa: BLE001
        pass
    text = (response.text or "").strip()
    if text and len(text) <= 240:
        return f"HTTP {response.status_code}: {text}"
    return f"HTTP {response.status_code}."


def extract_grok_response_text(payload: dict[str, Any]) -> str:
    output = payload.get("output") or []
    chunks: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") in {"output_text", "text"} and part.get("text"):
                chunks.append(str(part["text"]))
    if chunks:
        return "\n".join(chunks).strip()

    choices = payload.get("choices") or []
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content:
            return str(content).strip()
    return ""


async def _grok_complete(
    client: httpx.AsyncClient,
    connection: dict[str, Any],
    *,
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = False,
    temperature: float = 0.3,
    web_search: bool = False,
) -> str:
    headers = _grok_auth_headers(connection.get("api_key"))
    body: dict[str, Any] = {
        "model": connection.get("model"),
        "input": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "store": False,
        "reasoning": {"effort": "none"},
        "temperature": temperature,
    }
    if json_mode:
        body["text"] = {"format": {"type": "json_object"}}
    if web_search:
        body["tools"] = [{"type": "web_search"}]
        body["max_turns"] = 5

    response = await client.post(
        _grok_responses_url(connection["base_url"]),
        headers=headers,
        json=body,
    )
    if response.status_code >= 400:
        raise httpx.HTTPStatusError(
            _http_error_message(response),
            request=response.request,
            response=response,
        )
    payload = response.json()
    if isinstance(payload, dict) and payload.get("status") == "failed":
        error = payload.get("error") or {}
        message = error.get("message") if isinstance(error, dict) else None
        raise RuntimeError(message or "Grok request failed.")
    content = extract_grok_response_text(payload if isinstance(payload, dict) else {})
    if not content:
        raise RuntimeError("Grok returned an empty response.")
    return content


DEFAULT_OLLAMA_CONTEXT_WINDOW = 4096
COMPACT_ASK_CONTEXT_THRESHOLD = 32768


def is_ollama_connection(connection: dict[str, Any]) -> bool:
    provider = connection.get("provider", "self_hosted")
    base_url = connection.get("base_url", "")
    return provider == "ollama" or provider == "self_hosted" or "11434" in base_url


def ollama_context_window(connection: dict[str, Any]) -> int:
    value = connection.get("context_window")
    if value is None:
        return DEFAULT_OLLAMA_CONTEXT_WINDOW
    try:
        return max(2048, min(int(value), 262144))
    except (TypeError, ValueError):
        return DEFAULT_OLLAMA_CONTEXT_WINDOW


def use_compact_ask_context(connection: dict[str, Any]) -> bool:
    if not is_ollama_connection(connection):
        return False
    return ollama_context_window(connection) < COMPACT_ASK_CONTEXT_THRESHOLD


def _ollama_request_options(connection: dict[str, Any]) -> dict[str, int]:
    return {
        "num_ctx": ollama_context_window(connection),
        "num_predict": 2048,
    }


def _ollama_message_text(message: dict[str, Any]) -> str:
    content = (message.get("content") or "").strip()
    if content and content != "```":
        return content
    thinking = (message.get("thinking") or "").strip()
    if thinking:
        return thinking
    return content


async def test_connection(connection: dict[str, Any]) -> dict[str, Any]:
    provider = connection.get("provider", "self_hosted")
    base_url = connection.get("base_url", "")
    model = connection.get("model", "")
    api_key = connection.get("api_key")
    started = time.perf_counter()

    try:
        timeout = _grok_timeout(60) if is_grok_connection(connection) else 15
        async with httpx.AsyncClient(timeout=timeout) as client:
            if is_ollama_connection(connection):
                response = await client.post(
                    _ollama_chat_url(base_url),
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "stream": False,
                        "options": _ollama_request_options(connection),
                    },
                )
            elif provider == "gemini":
                url = f"{base_url.rstrip('/')}/v1beta/models/{model}:generateContent"
                params = {"key": api_key} if api_key else None
                response = await client.post(
                    url,
                    params=params,
                    json={"contents": [{"parts": [{"text": "Reply with OK."}]}]},
                )
            elif is_grok_connection(connection):
                content = await _grok_complete(
                    client,
                    connection,
                    system_prompt="Reply with OK.",
                    user_prompt="Reply with OK.",
                    temperature=0,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                if content:
                    return {
                        "ok": True,
                        "message": "Connection test completed.",
                        "latency_ms": elapsed_ms,
                    }
                return {
                    "ok": False,
                    "message": "Grok returned an empty response.",
                    "latency_ms": elapsed_ms,
                }
            else:
                headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
                response = await client.post(
                    _openai_chat_url(base_url),
                    headers=headers,
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "temperature": 0,
                    },
                )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            return {
                "ok": False,
                "message": _http_error_message(response),
                "latency_ms": elapsed_ms,
            }

        return {
            "ok": True,
            "message": "Connection test completed.",
            "latency_ms": elapsed_ms,
        }
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {"ok": False, "message": str(exc), "latency_ms": elapsed_ms}


def _extract_json_content(content: str) -> dict[str, Any] | None:
    text = (content or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fenced:
        try:
            return json.loads(fenced.group(1).strip())
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


async def chat_json(
    connection: dict[str, Any],
    *,
    system_prompt: str,
    user_prompt: str,
    timeout: float = 90,
    web_search: bool = False,
) -> dict[str, Any] | None:
    provider = connection.get("provider", "self_hosted")
    base_url = connection.get("base_url", "")
    model = connection.get("model", "")
    api_key = connection.get("api_key")

    timeout = _grok_timeout(timeout) if is_grok_connection(connection) else timeout
    async with httpx.AsyncClient(timeout=timeout) as client:
        if is_ollama_connection(connection):
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            body: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "stream": False,
                "options": _ollama_request_options(connection),
            }
            response = await client.post(_ollama_chat_url(base_url), json=body)
            response.raise_for_status()
            message = response.json().get("message", {})
            content = _ollama_message_text(message)
            parsed = _extract_json_content(content)
            if isinstance(parsed, dict):
                return parsed

            # Some Ollama models behave better with explicit JSON mode on retry.
            response = await client.post(
                _ollama_chat_url(base_url),
                json={**body, "format": "json"},
            )
            response.raise_for_status()
            message = response.json().get("message", {})
            content = _ollama_message_text(message)
        elif provider == "gemini":
            url = f"{base_url.rstrip('/')}/v1beta/models/{model}:generateContent"
            params = {"key": api_key} if api_key else None
            response = await client.post(
                url,
                params=params,
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": f"{system_prompt}\n\n{user_prompt}\n\nRespond with JSON only."}
                            ]
                        }
                    ]
                },
            )
            response.raise_for_status()
            parts = response.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            content = parts[0].get("text", "{}") if parts else "{}"
        elif is_grok_connection(connection):
            content = await _grok_complete(
                client,
                connection,
                system_prompt=system_prompt,
                user_prompt=f"{user_prompt}\n\nRespond with JSON only.",
                json_mode=True,
                temperature=0.2,
                web_search=web_search,
            )
        else:
            headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
            response = await client.post(
                _openai_chat_url(base_url),
                headers=headers,
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]

    parsed = _extract_json_content(content)
    return parsed if isinstance(parsed, dict) else None


async def chat_text(
    connection: dict[str, Any],
    *,
    system_prompt: str,
    user_prompt: str,
    timeout: float = 120,
) -> str:
    provider = connection.get("provider", "self_hosted")
    base_url = connection.get("base_url", "")
    model = connection.get("model", "")
    api_key = connection.get("api_key")

    timeout = _grok_timeout(timeout) if is_grok_connection(connection) else timeout
    async with httpx.AsyncClient(timeout=timeout) as client:
        if is_ollama_connection(connection):
            response = await client.post(
                _ollama_chat_url(base_url),
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                    "options": _ollama_request_options(connection),
                },
            )
            response.raise_for_status()
            message = response.json().get("message", {})
            return _ollama_message_text(message).strip()
        if provider == "gemini":
            url = f"{base_url.rstrip('/')}/v1beta/models/{model}:generateContent"
            params = {"key": api_key} if api_key else None
            response = await client.post(
                url,
                params=params,
                json={
                    "contents": [
                        {
                            "parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]
                        }
                    ]
                },
            )
            response.raise_for_status()
            parts = response.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            return (parts[0].get("text", "") if parts else "").strip()
        if is_grok_connection(connection):
            return await _grok_complete(
                client,
                connection,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3,
            )

        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        response = await client.post(
            _openai_chat_url(base_url),
            headers=headers,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
            },
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"].strip()


async def generate_search_plan(prompt: str, connection: dict[str, Any] | None = None) -> dict[str, Any]:
    fallback = deterministic_search_plan(prompt)
    if not connection:
        return fallback

    provider = connection.get("provider", "self_hosted")
    if provider == "gemini":
        return fallback | {"generated_by": "deterministic_fallback_gemini_pending"}

    try:
        system_prompt = (
            "Convert historical newspaper research prompts into strict JSON for the "
            "Library of Congress Chronicling America collection. Return only JSON with "
            "query_terms (2-4 distinct searchable phrases: full names, offices, events, "
            "or places as separate strings), date_start, date_end, source, filters, and download. "
            "Prefer narrow date windows (days, weeks, or a few months) unless the prompt "
            "explicitly requests a multi-year span. Use YYYY-MM-DD dates."
        )
        body = {
            "model": connection.get("model"),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        headers = {}
        if connection.get("api_key"):
            headers["Authorization"] = f"Bearer {connection['api_key']}"

        async with httpx.AsyncClient(timeout=_grok_timeout(25) if is_grok_connection(connection) else 25) as client:
            if is_ollama_connection(connection):
                response = await client.post(
                    _ollama_chat_url(connection["base_url"]),
                    json={
                        "model": connection.get("model"),
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                        "format": "json",
                        "stream": False,
                        "options": _ollama_request_options(connection),
                    },
                )
                response.raise_for_status()
                content = response.json().get("message", {}).get("content", "{}")
            elif is_grok_connection(connection):
                content = await _grok_complete(
                    client,
                    connection,
                    system_prompt=system_prompt,
                    user_prompt=f"{prompt}\n\nRespond with JSON only.",
                    json_mode=True,
                    temperature=0,
                )
            else:
                response = await client.post(
                    _openai_chat_url(connection["base_url"]),
                    headers=headers,
                    json=body,
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]

        plan = json.loads(content)
        return normalize_plan(prompt, plan, generated_by="llm")
    except Exception:  # noqa: BLE001
        return fallback


def normalize_plan(prompt: str, plan: dict[str, Any], generated_by: str) -> dict[str, Any]:
    fallback = deterministic_search_plan(prompt)
    query_terms = plan.get("query_terms") or fallback["query_terms"]
    if isinstance(query_terms, str):
        query_terms = [query_terms]

    return {
        "query_terms": _sanitize_query_terms(
            [str(term).strip() for term in query_terms if str(term).strip()],
            prompt,
        ),
        "date_start": plan.get("date_start") or fallback["date_start"],
        "date_end": plan.get("date_end") or fallback["date_end"],
        "source": "loc_chronicling_america",
        "filters": {
            "format": "newspapers",
            "collection": "chronicling-america",
            **(plan.get("filters") if isinstance(plan.get("filters"), dict) else {}),
        },
        "download": {
            "ocr": True,
            "images": True,
            "max_results": plan.get("download", {}).get("max_results", fallback["download"]["max_results"])
            if isinstance(plan.get("download"), dict)
            else fallback["download"]["max_results"],
        },
        "generated_by": generated_by,
    }


def _sanitize_query_terms(terms: list[str], prompt: str) -> list[str]:
    cleaned: list[str] = []
    for term in terms:
        value = str(term).strip()
        if not value or len(value) > 100 or len(value.split()) > 12:
            continue
        if value not in cleaned:
            cleaned.append(value)
    if cleaned:
        return cleaned[:4]
    return deterministic_search_plan(prompt)["query_terms"]


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        ordered = [
            existing
            for existing in ordered
            if not (
                existing.casefold().startswith(key)
                and existing.casefold() != key
            )
        ]
        if any(key.startswith(existing.casefold()) and key != existing.casefold() for existing in ordered):
            continue
        seen.add(key)
        ordered.append(value)
    return ordered


def _is_useful_query_phrase(phrase: str) -> bool:
    cleaned = re.sub(r"\s+", " ", phrase).strip(" .,\n\t")
    if len(cleaned) < 3 or len(cleaned) > 80:
        return False
    if re.fullmatch(r"[A-Z][a-z]+\s+[A-Z]\.?", cleaned):
        return False
    lower = cleaned.casefold()
    skip_prefixes = (
        "search ",
        "focus on ",
        "include ",
        "november ",
        "december ",
        "january ",
        "february ",
        "march ",
        "april ",
        "may ",
        "june ",
        "july ",
        "august ",
        "september ",
        "october ",
    )
    if any(lower.startswith(prefix) for prefix in skip_prefixes):
        return False
    skip_exact = {
        "new york",
        "new york city",
        "evening post",
        "president",
        "search newspapers",
        "official announcements",
        "political reactions",
        "political commentary",
    }
    if lower in skip_exact:
        return False
    if any(
        paper in lower
        for paper in ("new york times", "new york herald", "new york tribune", "evening post")
    ):
        return False
    return True


def _prioritize_query_terms(terms: list[str], prompt: str) -> list[str]:
    subject = _extract_subject(prompt).casefold()

    def sort_key(term: str) -> tuple[int, int, int]:
        lower = term.casefold()
        in_subject = int(any(word in subject for word in lower.split() if len(word) >= 4))
        is_office = int(
            any(marker in lower for marker in ("collector", "custom", "port", "house", "murphy"))
        )
        return (-in_subject, -is_office, len(lower))

    return sorted(terms, key=sort_key)


def _extract_proper_noun_phrases(prompt: str) -> list[str]:
    phrases: list[str] = []

    for match in re.finditer(
        r"\b([A-Z][a-z]+(?:\s+[A-Z]\.(?:\s+)?)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b",
        prompt,
    ):
        phrase = match.group(1).strip()
        if _is_useful_query_phrase(phrase):
            phrases.append(phrase)

    for pattern in (
        r"Collector of the Port(?: of New York)?",
        r"customs house",
        r"Custom House",
    ):
        for match in re.finditer(pattern, prompt, flags=re.IGNORECASE):
            phrase = match.group(0).strip()
            if phrase.casefold() == "customs house":
                phrase = "customs house"
            if _is_useful_query_phrase(phrase):
                phrases.append(phrase)

    return _dedupe_preserve_order(phrases)


def deterministic_search_plan(prompt: str) -> dict[str, Any]:
    dates = _extract_date_range(prompt)
    query_terms: list[str] = []

    for quoted in re.findall(r'"([^"]+)"', prompt):
        cleaned = quoted.strip()
        if _is_useful_query_phrase(cleaned):
            query_terms.append(cleaned)

    for phrase in _extract_proper_noun_phrases(prompt):
        query_terms.append(phrase)

    subject = _extract_subject(prompt)
    if subject:
        head = re.split(r"\s+by\s+", subject, maxsplit=1)[0].strip()
        head = head.split(".")[0].strip()
        if _is_useful_query_phrase(head):
            query_terms.insert(0, head)

    query_terms = _prioritize_query_terms(_dedupe_preserve_order(query_terms), prompt)[:4]

    if not query_terms:
        query_terms = ["historical newspaper research"]

    return {
        "query_terms": query_terms,
        "date_start": dates[0],
        "date_end": dates[1],
        "source": "loc_chronicling_america",
        "filters": {
            "format": "newspapers",
            "collection": "chronicling-america",
        },
        "download": {"ocr": True, "images": True, "max_results": 25},
        "generated_by": "deterministic_fallback",
    }


def _extract_subject(prompt: str) -> str:
    patterns = (
        r"articles?\s+about\s+(.*?)(?:\s+by\s+[A-Z]|\.\s|,\s+(?:focus|include)|$)",
        r"mention(?:ing|s)?\s+(.*?)(?:\s+dated|,\s*dated|\.?\s+from|\.\s*$)",
        r"regarding\s+(.*?)(?:\.|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, prompt, flags=re.IGNORECASE | re.DOTALL)
        if match:
            subject = _clean_subject(match.group(1))
            if subject and len(subject) <= 120:
                return subject

    quoted = re.findall(r'"([^"]+)"', prompt)
    if quoted:
        return _clean_subject(quoted[0])

    return ""


def _clean_subject(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip(" .,\n\t")
    value = re.sub(r"^find me news articles that\s+", "", value, flags=re.IGNORECASE)
    return value or "historical newspaper research"


def _extract_date_range(prompt: str) -> tuple[str, str]:
    date_matches = re.findall(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+"
        r"(\d{1,2}),?\s*(\d{4})",
        prompt,
        flags=re.IGNORECASE,
    )
    parsed: list[str] = []
    for month_name, day, year in date_matches[:2]:
        parsed_date = date(int(year), MONTHS[month_name.lower()], int(day))
        parsed.append(parsed_date.isoformat())

    if len(parsed) == 1:
        return parsed[0], parsed[0]
    if len(parsed) >= 2:
        return parsed[0], parsed[1]

    year = re.search(r"\b(17\d{2}|18\d{2}|19\d{2}|20\d{2})\b", prompt)
    if year:
        return f"{year.group(1)}-01-01", f"{year.group(1)}-12-31"

    return "1871-11-15", "1871-12-05"


def build_search_preview(prompt: str, structured: dict[str, Any] | None = None) -> dict[str, Any]:
    from .loc import build_loc_preview_url, build_loc_query

    if structured and structured.get("query_terms"):
        plan = normalize_plan(prompt, structured, generated_by="explore")
    else:
        plan = deterministic_search_plan(prompt)

    return {
        "query_terms": plan["query_terms"],
        "date_start": plan["date_start"],
        "date_end": plan["date_end"],
        "loc_query": build_loc_query(plan),
        "loc_url": build_loc_preview_url(plan),
    }
