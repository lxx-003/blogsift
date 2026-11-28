import json
from collections import Counter

import pytest

from blogsift.app import App


class FakeHttp:
    """Maps URL -> text; records requested URLs."""

    def __init__(self, pages=None):
        self.pages = dict(pages or {})
        self.requested = []

    def transport_for(self, url, transport=None):
        return transport or "plain"

    def get(self, url, *, transport=None, retries=None, timeout=None):
        self.requested.append(url)
        if url not in self.pages:
            raise RuntimeError(f"unexpected fetch {url}")
        return self.pages[url]

    get_via_reader = get

    def head_html(self, url, max_bytes=0):
        self.requested.append(url)
        return self.pages.get(url)


class FakeTikHub:
    def __init__(self, get=None, post=None):
        self._get, self._post = get or {}, post or (lambda path, body: {})
        self.calls = Counter()

    def get(self, path, params, *, tag, timeout=None):
        self.calls[tag] += 1
        return self._get[path](params)

    def post(self, path, body, *, tag, timeout=None):
        self.calls[tag] += 1
        return self._post(path, body)

    def cost_line(self, tag):
        return f"[tikhub] {tag}: {self.calls[tag]}"


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    def _make(platforms=None, config=None, pages=None, use_presets=False):
        (tmp_path / "platforms").mkdir(exist_ok=True)
        for pf in platforms or []:
            (tmp_path / "platforms" / f"{pf['id']}.json").write_text(json.dumps(pf))
        cfg = {"data_root": "data", "use_presets": use_presets, "request": {"delay_ms": 1, "retries": 0}}
        cfg.update(config or {})
        (tmp_path / "blogsift.json").write_text(json.dumps(cfg))
        app = App.create(str(tmp_path))
        app.http = FakeHttp(pages)
        return app
    monkeypatch.setattr("time.sleep", lambda *_: None)
    return _make


def web_platform(**kw):
    pf = {
        "id": "demo", "name": "Demo Blog", "home": "https://demo.dev/blog",
        "discover": {"sources": [{"type": "rss", "url": "https://demo.dev/rss.xml"}],
                     "include": "^https://demo\\.dev/blog/.+"},
        "channels": [{"id": "blog", "name": "Blog", "enabled": True}],
        "channel_from": {"fallback": "blog"},
        "filters": {"min_chars": 20},
        "extract": {"meta_types": ["BlogPosting"], "body": {"tag": "article", "truncate_at": ["Related posts"]}},
    }
    pf.update(kw)
    return pf


def article_html(title, date=None, body="Body text that is long enough to keep."):
    ld = {"@type": "BlogPosting", "headline": title}
    if date:
        ld["datePublished"] = date
    return (f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head>'
            f"<body><nav>menu</nav><article><h1>{title}</h1><p>{body}</p>"
            f"<div>Related posts</div><p>Other</p></article></body></html>")


def rss(*items):
    xs = "".join(f"<item><link>{u}</link><pubDate>{d}</pubDate></item>" for u, d in items)
    return f"<rss><channel>{xs}</channel></rss>"
