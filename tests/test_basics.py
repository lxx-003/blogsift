import pytest

from blogsift.dates import norm_date, require_day
from blogsift.errors import UsageError
from blogsift.extract import extract_article, html_to_md, is_reader_md
from blogsift.platforms import PRESET_DIR, validate_platform
from blogsift.sources import registry
from blogsift.urls import normalize_url, parse_x_status, sitemap_key

from conftest import article_html, web_platform


@pytest.mark.parametrize("raw,want", [
    ("2026-11-26T08:00:00Z", "2026-11-26"),
    ("Wed, 26 Nov 2026 00:30:00 GMT", "2026-11-26"),
    ("Sept 28, 2026", "2026-09-28"),
    ("Oct 3, 2026", "2026-10-03"),
    ("28 November 2026", "2026-11-28"),
    ("garbage", ""),
])
def test_norm_date(raw, want):
    assert norm_date(raw) == want


def test_require_day():
    assert require_day("2026-11-01") == "2026-11-01"
    with pytest.raises(UsageError):
        require_day("2026/11/01")


def test_urls():
    assert normalize_url("example.com/a/") == "https://example.com/a"
    assert sitemap_key("https://www.a.com/x/") == "https://a.com/x"
    assert parse_x_status("https://twitter.com/OpenAI/status/123") == ("OpenAI", "123")
    assert parse_x_status("https://example.com") == (None, None)


def test_extract_html_truncates_and_reads_jsonld():
    meta, body = extract_article(article_html("Hello", "2026-11-20"), web_platform())
    assert meta["title"] == "Hello" and meta["published"] == "2026-11-20"
    assert "Body text" in body and "Related" not in body and "menu" not in body


def test_extract_reader_markdown():
    text = "Title: Reader Page\nURL Source: https://x\n\nMarkdown Content:\nIntro line here.\n\n## Part\nMore\nKeep reading\nnoise"
    assert is_reader_md(text)
    pf = web_platform(extract={"body": {"truncate_at": ["Keep reading"]}})
    meta, body = extract_article(text, pf)
    assert meta["title"] == "Reader Page" and "noise" not in body and meta["description"] == "Intro line here."


def test_html_to_md_dedupes_carousel_lines():
    line = "This testimonial is definitely longer than twenty-five characters."
    md = html_to_md(f"<div><p>{line}</p><p>{line}</p><ul><li>a item</li></ul></div>")
    assert md.count(line) == 1 and "- a item" in md


def test_all_presets_valid():
    import json
    types = registry().keys()
    for f in PRESET_DIR.glob("*.json"):
        assert validate_platform(json.loads(f.read_text()), types) == [], f.name


def test_validate_catches_bad_rules():
    errs = validate_platform(web_platform(discover={"sources": [{"type": "nope"}], "include": "("}), registry().keys())
    assert any("type must be" in e for e in errs) and any("invalid regex" in e for e in errs)
    errs = validate_platform({"id": "w", "name": "W", "source_type": "tikhub_wechat", "wechat": {"gh_id": "v2_x"}},
                             registry().keys())
    assert errs == ["tikhub_wechat needs wechat.gh_id starting with gh_"]
