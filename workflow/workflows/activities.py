"""Activities: all network I/O and model calls live here, never in workflow code."""

from datetime import timedelta

import mistralai.workflows as workflows
from mistralai.workflows import Depends
from mistralai.workflows.client import get_mistral_client

from workflows.feedparse import discover_feeds, parse_feed
from workflows.models import FetchResult, PublishResult, RawItem, TranslatedItem
from workflows.sources import Source

DEFAULT_FEED_PATHS = ("feed/", "rss.xml", "atom.xml", "feed")
MAX_CONTENT_CHARS = 15000
TRANSLATION_MODEL = "mistral-large-latest"

TRANSLATION_INSTRUCTIONS = """You are a professional translator into Persian (Farsi) working for an Iranian research audience.
Detect the language of the article below and translate it into natural, accurate Persian (Farsi).
Rules:
- Preserve names of people, organizations, places, numbers, dates and links exactly.
- Do not add, remove or summarize away any information; translate the full text.
- If the text is already in Persian, keep it with light editing only.
- Choose one short Persian category (1 to 3 words) for the article topic, for example "امنیت منطقه‌ای" or "اقتصاد جهانی".
Answer with a single JSON object and nothing else, with exactly these keys:
- "title": the Persian title
- "content": the full Persian text as plain text, paragraphs separated by \n\n
- "excerpt": a Persian summary of at most 40 words
- "category": the short Persian category"""


def _wordpress_config() -> tuple[str, str]:
    import os

    base = os.environ.get("RASAD_WORDPRESS_URL", "").rstrip("/")
    token = os.environ.get("RASAD_WORDPRESS_TOKEN", "")
    if not base or not token:
        raise RuntimeError("RASAD_WORDPRESS_URL and RASAD_WORDPRESS_TOKEN must be set")
    return base, token


async def _fetch_source_items(source: Source) -> list[RawItem]:
    import httpx

    candidates: list[str] = []
    if source.feed_url:
        candidates.append(source.feed_url)
    base = source.url if source.url.endswith("/") else source.url + "/"
    for path in DEFAULT_FEED_PATHS:
        candidates.append(base + path)
    seen: set[str] = set()
    async with httpx.AsyncClient(
        timeout=25,
        follow_redirects=True,
        headers={"User-Agent": "RasadBot/0.1 (feed reader)"},
    ) as client:
        try:
            home = await client.get(source.url)
            if home.status_code == 200:
                for feed_url in discover_feeds(home.text, str(home.url)):
                    if feed_url not in candidates:
                        candidates.insert(0, feed_url)
        except Exception:
            pass
        for feed_url in candidates:
            if feed_url in seen:
                continue
            seen.add(feed_url)
            try:
                response = await client.get(feed_url)
                if response.status_code != 200:
                    continue
                items = parse_feed(response.content, source, feed_url)
                if items:
                    return items
            except Exception:
                continue
    raise RuntimeError(f"no readable feed found for {source.url}")


@workflows.activity(start_to_close_timeout=timedelta(minutes=2), retry_policy_max_attempts=2)
async def fetch_source(source: Source) -> FetchResult:
    try:
        items = await _fetch_source_items(source)
        return FetchResult(source_name=source.name, items=items)
    except Exception as exc:
        return FetchResult(source_name=source.name, error=str(exc))


@workflows.activity(start_to_close_timeout=timedelta(minutes=2))
async def check_existing(urls: list[str]) -> list[str]:
    import httpx

    base, token = _wordpress_config()
    existing: list[str] = []
    async with httpx.AsyncClient(timeout=30) as client:
        for index in range(0, len(urls), 100):
            batch = urls[index : index + 100]
            response = await client.post(
                f"{base}/wp-json/rasad/v1/check",
                json={"urls": batch},
                headers={"X-Rasad-Token": token},
            )
            response.raise_for_status()
            existing.extend(response.json().get("existing", []))
    return existing


def _extract_translation_json(text: str) -> dict:
    import json

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("model did not return a JSON object")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("translation result is not a JSON object")
    return data


@workflows.activity(start_to_close_timeout=timedelta(minutes=5), retry_policy_max_attempts=3)
async def translate_item(item: RawItem, client=Depends(get_mistral_client)) -> TranslatedItem:
    prompt = (
        f'Article from "{item.source_name}" ({item.source_url})\n\n'
        f"TITLE: {item.title}\n\nCONTENT:\n{item.content[:MAX_CONTENT_CHARS]}"
    )
    response = await client.chat.complete_async(
        model=TRANSLATION_MODEL,
        messages=[
            {"role": "system", "content": TRANSLATION_INSTRUCTIONS},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    data = _extract_translation_json(response.choices[0].message.content or "")
    content = str(data.get("content") or "").strip()
    if not content:
        raise ValueError("translation returned an empty content field")
    return TranslatedItem(
        title=str(data.get("title") or item.title).strip(),
        content=content,
        excerpt=str(data.get("excerpt") or "").strip(),
        category=str(data.get("category") or "متفرقه").strip(),
        source_name=item.source_name,
        source_url=item.source_url,
    )


@workflows.activity(start_to_close_timeout=timedelta(minutes=2))
async def publish_item(item: TranslatedItem) -> PublishResult:
    import os

    import httpx

    base, token = _wordpress_config()
    status = os.environ.get("RASAD_POST_STATUS", "draft")
    if status not in ("draft", "publish"):
        status = "draft"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{base}/wp-json/rasad/v1/posts",
            json={
                "title": item.title,
                "content": item.content,
                "excerpt": item.excerpt,
                "categories": [item.category] if item.category else [],
                "source_name": item.source_name,
                "source_url": item.source_url,
                "status": status,
            },
            headers={"X-Rasad-Token": token},
        )
        response.raise_for_status()
        data = response.json()
    return PublishResult(
        source_url=item.source_url,
        status=data.get("status", "unknown"),
        post_id=data.get("id"),
    )
