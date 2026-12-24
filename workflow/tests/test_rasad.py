import httpx
import pytest

from workflows.activities import (
    _extract_translation_json,
    check_existing,
    publish_item,
)
from workflows.feedparse import discover_feeds, parse_feed, strip_html
from workflows.models import TranslatedItem
from workflows.select import dedupe_items, select_new_items
from workflows.sources import SOURCES, Source

SOURCE = Source(name="Brookings", url="https://www.brookings.edu/")

RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>Brookings</title>
    <item>
      <title>  New report on trade  </title>
      <link>https://www.brookings.edu/articles/trade-report/</link>
      <description><![CDATA[<p>Summary with <b>bold</b> text.</p>]]></description>
      <content:encoded><![CDATA[<p>Full body.</p><p>Second paragraph.</p>]]></content:encoded>
      <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Missing link item</title>
      <description>no link here</description>
    </item>
  </channel>
</rss>
"""

ATOM_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom</title>
  <entry>
    <title>Atom entry title</title>
    <link href="https://example.org/posts/atom-entry"/>
    <summary>Atom summary</summary>
    <published>2024-01-01T00:00:00Z</published>
  </entry>
</feed>
"""


def make_item(url: str, source: str = "Brookings"):
    from workflows.models import RawItem

    return RawItem(
        source_name=source,
        source_url=url,
        feed_url="https://example.org/feed/",
        title="Title",
        content="Content",
    )


def test_strip_html_removes_tags_and_decodes_entities():
    assert strip_html("<p>Hello <b>world</b> &amp; friends</p>") == "Hello world & friends"
    assert strip_html("") == ""
    assert strip_html(None) == ""


def test_discover_feeds_finds_rss_and_atom_links():
    page = """
    <html><head>
      <link rel="alternate" type="application/rss+xml" title="RSS" href="/feed/">
      <link href="/atom.xml" type="application/atom+xml" rel="alternate">
      <link rel="stylesheet" type="text/css" href="/style.css">
      <link rel="alternate" type="text/html" href="/other/">
    </head></html>
    """
    feeds = discover_feeds(page, "https://www.brookings.edu/")
    assert feeds == [
        "https://www.brookings.edu/feed/",
        "https://www.brookings.edu/atom.xml",
    ]


def test_parse_rss_extracts_items_and_skips_incomplete():
    items = parse_feed(RSS_XML, SOURCE, "https://www.brookings.edu/feed/")
    assert len(items) == 1
    item = items[0]
    assert item.title == "New report on trade"
    assert item.source_url == "https://www.brookings.edu/articles/trade-report/"
    assert item.source_name == "Brookings"
    assert item.content == "Full body. Second paragraph."
    assert item.published_at == "Mon, 01 Jan 2024 00:00:00 GMT"


def test_parse_atom_extracts_entries():
    items = parse_feed(ATOM_XML, SOURCE, "https://example.org/atom.xml")
    assert len(items) == 1
    assert items[0].source_url == "https://example.org/posts/atom-entry"
    assert items[0].content == "Atom summary"
    assert items[0].published_at == "2024-01-01T00:00:00Z"


def test_parse_feed_relative_links_are_resolved():
    xml = b"""<rss version="2.0"><channel><item>
      <title>Relative</title><link>/articles/relative/</link>
    </item></channel></rss>"""
    items = parse_feed(xml, SOURCE, "https://www.brookings.edu/feed/")
    assert items[0].source_url == "https://www.brookings.edu/articles/relative/"


def test_dedupe_items_removes_duplicate_urls():
    items = [make_item("https://a/1"), make_item("https://a/1"), make_item("https://a/2")]
    assert [i.source_url for i in dedupe_items(items)] == ["https://a/1", "https://a/2"]


def test_select_new_items_skips_existing_and_caps_per_site():
    items = [
        make_item("https://a/1", "SiteA"),
        make_item("https://a/2", "SiteA"),
        make_item("https://a/3", "SiteA"),
        make_item("https://b/1", "SiteB"),
    ]
    selected = select_new_items(items, existing={"https://a/1"}, max_per_site=1, max_total=10)
    assert [i.source_url for i in selected] == ["https://a/2", "https://b/1"]


def test_select_new_items_caps_total():
    items = [make_item(f"https://a/{i}", f"Site{i % 3}") for i in range(10)]
    selected = select_new_items(items, existing=set(), max_per_site=20, max_total=3)
    assert len(selected) == 3


def test_extract_translation_json_parses_plain_json():
    data = _extract_translation_json('{"title": "t", "content": "c", "excerpt": "e", "category": "k"}')
    assert data["title"] == "t"


def test_extract_translation_json_tolerates_surrounding_prose():
    text = 'Sure! Here is the translation:\n{"title": "t", "content": "c"}\nHope this helps.'
    assert _extract_translation_json(text)["content"] == "c"


def test_extract_translation_json_rejects_non_json():
    with pytest.raises(ValueError):
        _extract_translation_json("no json here")


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeClient:
    requests: list[dict] = []
    response_payload: dict = {}

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json=None, headers=None):
        FakeClient.requests.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(FakeClient.response_payload)


@pytest.fixture
def fake_wordpress(monkeypatch):
    monkeypatch.setenv("RASAD_WORDPRESS_URL", "https://example.wordpress.com/")
    monkeypatch.setenv("RASAD_WORDPRESS_TOKEN", "secret-token")
    monkeypatch.delenv("RASAD_POST_STATUS", raising=False)
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    FakeClient.requests = []
    FakeClient.response_payload = {}


async def test_check_existing_calls_wordpress_with_token(fake_wordpress):
    FakeClient.response_payload = {"existing": ["https://a/1"]}
    result = await check_existing(["https://a/1", "https://a/2"])
    assert result == ["https://a/1"]
    request = FakeClient.requests[0]
    assert request["url"] == "https://example.wordpress.com/wp-json/rasad/v1/check"
    assert request["headers"]["X-Rasad-Token"] == "secret-token"
    assert request["json"] == {"urls": ["https://a/1", "https://a/2"]}


async def test_check_existing_batches_urls(fake_wordpress):
    FakeClient.response_payload = {"existing": []}
    urls = [f"https://a/{i}" for i in range(205)]
    await check_existing(urls)
    assert len(FakeClient.requests) == 3
    assert len(FakeClient.requests[0]["json"]["urls"]) == 100
    assert len(FakeClient.requests[2]["json"]["urls"]) == 5


async def test_publish_item_sends_translation_payload(fake_wordpress):
    FakeClient.response_payload = {"status": "draft", "id": 42}
    item = TranslatedItem(
        title="عنوان",
        content="متن",
        excerpt="چکیده",
        category="سیاست",
        source_name="Brookings",
        source_url="https://a/1",
    )
    result = await publish_item(item)
    assert result.status == "draft"
    assert result.post_id == 42
    request = FakeClient.requests[0]
    assert request["url"] == "https://example.wordpress.com/wp-json/rasad/v1/posts"
    assert request["json"]["categories"] == ["سیاست"]
    assert request["json"]["status"] == "draft"
    assert request["json"]["source_url"] == "https://a/1"


async def test_publish_item_status_from_env(fake_wordpress, monkeypatch):
    monkeypatch.setenv("RASAD_POST_STATUS", "publish")
    FakeClient.response_payload = {"status": "published", "id": 43}
    item = TranslatedItem(
        title="t", content="c", excerpt="e", category="k",
        source_name="s", source_url="https://a/1",
    )
    result = await publish_item(item)
    assert FakeClient.requests[0]["json"]["status"] == "publish"
    assert result.status == "published"


async def test_publish_item_invalid_status_falls_back_to_draft(fake_wordpress, monkeypatch):
    monkeypatch.setenv("RASAD_POST_STATUS", "public")
    FakeClient.response_payload = {"status": "draft", "id": 1}
    item = TranslatedItem(
        title="t", content="c", excerpt="e", category="k",
        source_name="s", source_url="https://a/1",
    )
    await publish_item(item)
    assert FakeClient.requests[0]["json"]["status"] == "draft"


async def test_wordpress_config_missing_raises(monkeypatch):
    monkeypatch.delenv("RASAD_WORDPRESS_URL", raising=False)
    monkeypatch.delenv("RASAD_WORDPRESS_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        await check_existing(["https://a/1"])


def test_sources_list_is_unique_and_substantial():
    urls = [source.url for source in SOURCES]
    assert len(urls) == len(set(urls))
    assert len(SOURCES) > 100


def test_workflow_is_discoverable():
    import mistralai.workflows as workflows

    from workflows import rasad  # noqa: F401

    classes = workflows.discover_all_workflows_in_package("workflows")
    names = [workflows.get_workflow_definition(wf).name for wf in classes]
    assert "rasad-publish" in names
