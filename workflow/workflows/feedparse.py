"""Feed discovery and RSS/Atom parsing helpers (plain stdlib, no I/O)."""

import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

from workflows.models import RawItem
from workflows.sources import Source

_LINK_TAG_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_REL_ALTERNATE_RE = re.compile(r"rel=[\"']alternate[\"']", re.IGNORECASE)
_FEED_TYPE_RE = re.compile(r"type=[\"']application/(rss|atom)\+xml[\"']", re.IGNORECASE)
_HREF_RE = re.compile(r"href=[\"']([^\"']+)[\"']", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = _TAG_RE.sub(" ", value)
    return _WS_RE.sub(" ", html.unescape(text)).strip()


def discover_feeds(html_text: str, base_url: str) -> list[str]:
    feeds: list[str] = []
    for tag in _LINK_TAG_RE.findall(html_text or ""):
        if not _REL_ALTERNATE_RE.search(tag) or not _FEED_TYPE_RE.search(tag):
            continue
        match = _HREF_RE.search(tag)
        if match:
            feeds.append(urljoin(base_url, html.unescape(match.group(1))))
    return feeds


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ET.Element, names: set[str]) -> str:
    for child in element:
        if _local_name(child.tag) in names:
            return child.text or ""
    return ""


def _child_attr(element: ET.Element, names: set[str], attr: str) -> str:
    for child in element:
        if _local_name(child.tag) in names:
            value = child.get(attr)
            if value:
                return value
    return ""


def parse_feed(xml_bytes: bytes, source: Source, feed_url: str, max_items: int = 10) -> list[RawItem]:
    root = ET.fromstring(xml_bytes)
    items: list[RawItem] = []
    for entry in root.iter():
        kind = _local_name(entry.tag)
        if kind not in ("item", "entry"):
            continue
        title = _child_text(entry, {"title"})
        if kind == "item":
            link = _child_text(entry, {"link"}) or _child_text(entry, {"guid"})
            content = _child_text(entry, {"encoded"}) or _child_text(
                entry, {"description", "summary", "content"}
            )
            published = _child_text(entry, {"pubdate", "published", "updated", "date"})
        else:
            link = _child_attr(entry, {"link"}, "href") or _child_text(entry, {"id"})
            content = _child_text(entry, {"content", "summary", "encoded"})
            published = _child_text(entry, {"published", "updated", "pubdate"})
        url = link.strip()
        if not url or not title.strip():
            continue
        items.append(
            RawItem(
                source_name=source.name,
                source_url=urljoin(feed_url, url),
                feed_url=feed_url,
                title=strip_html(title),
                content=strip_html(content),
                published_at=published.strip() or None,
            )
        )
        if len(items) >= max_items:
            break
    return items
