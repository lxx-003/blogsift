import json
from argparse import Namespace

from blogsift.sources import source_for
from blogsift.sources.wechat import P_ARTICLES, P_DETAIL, canonical_url, slugify
from blogsift.sources.x import DETAIL, TIMELINE, x_date

from conftest import FakeTikHub

X_PF = {"id": "x_demo", "name": "X · Demo", "source_type": "tikhub_x",
        "x": {"screen_name": "demo", "min_chars": 5}, "channels": [{"id": "tweets", "name": "Tweets"}]}
WX_PF = {"id": "wechat_demo", "name": "Demo MP", "source_type": "tikhub_wechat",
         "wechat": {"gh_id": "gh_abc"}, "channels": [{"id": "mp", "name": "WeChat"}]}


def opts(**kw):
    base = dict(since=None, limit=None, all=False, force=False, new=False, pages=1, refresh=False, timeout=None)
    base.update(kw)
    return Namespace(**base)


def test_x_fetch_filters_and_writes(make_app, monkeypatch):
    monkeypatch.setattr("blogsift.sources.x.expand_all", lambda tcos, pause=0, known=None: {
        "urls": [{"tco": t, "url": "https://blog.dev/p"} for t in tcos], "primary": "https://blog.dev/p"})
    timeline = {"user": {"name": "Demo"}, "timeline": [
        {"tweet_id": "1", "text": "We shipped a thing https://t.co/abc", "created_at": "Thu Nov 26 07:46:39 +0000 2026",
         "conversation_id": "1"},
        {"tweet_id": "2", "text": "RT @other: noise", "created_at": "Thu Nov 26 07:46:39 +0000 2026"},
        {"tweet_id": "3", "text": "@someone reply", "created_at": "Thu Nov 26 07:46:39 +0000 2026"},
        {"tweet_id": "4", "text": "Old news here", "created_at": "Mon Oct 05 07:46:39 +0000 2026"}]}
    app = make_app([X_PF])
    app._tikhub = FakeTikHub(get={TIMELINE: lambda p: timeline})
    pf = app.registry.load("x_demo")
    assert source_for(pf).fetch(app, pf, opts(since="2026-11-01", limit=5)) == 1
    meta = json.loads((app.store.articles("x_demo") / "2026-11-26-1" / "meta.json").read_text())
    assert meta["source"] == "x" and meta["outbound"]["primary"] == "https://blog.dev/p"
    assert meta["url"] == "https://x.com/demo/status/1" and app._tikhub.calls["x"] == 1
    assert source_for(pf).scan(app, pf, "2026-11-01", opts()).new == 0


def test_x_links_prefer_tikhub_entities(make_app, monkeypatch):
    hit = []
    monkeypatch.setattr("blogsift.outbound.expand_tco", lambda tco: hit.append(tco) or (None, "unreachable"))
    monkeypatch.setattr("blogsift.outbound.time.sleep", lambda s: None)
    timeline = {"user": {"name": "Demo"}, "timeline": [
        {"tweet_id": "7", "text": "Read the post https://t.co/AAA and https://t.co/BBB",
         "created_at": "Thu Nov 26 07:46:39 +0000 2026",
         "entities": {"urls": [{"url": "https://t.co/AAA", "expanded_url": "https://blog.dev/post"}]}}]}
    app = make_app([X_PF])
    app._tikhub = FakeTikHub(get={TIMELINE: lambda p: timeline})
    pf = app.registry.load("x_demo")
    assert source_for(pf).fetch(app, pf, opts(limit=1)) == 1
    d = app.store.articles("x_demo") / "2026-11-26-7"
    meta = json.loads((d / "meta.json").read_text())
    assert hit == ["https://t.co/BBB"] and meta["outbound"]["primary"] == "https://blog.dev/post"

    from blogsift import outbound
    monkeypatch.setattr(outbound, "fetch_linked", lambda app, url: ("Post", "x" * 500, "direct", None))
    hit.clear()
    assert outbound.process(app, d, force=False)[0] == "ok"
    meta = json.loads((d / "meta.json").read_text())
    assert hit == ["https://t.co/BBB"] and meta["outbound"]["primary"] == "https://blog.dev/post"


def test_x_fetch_url_uses_detail(make_app, monkeypatch):
    monkeypatch.setattr("blogsift.sources.x.expand_all", lambda tcos, pause=0, known=None: {"urls": [], "primary": None})
    app = make_app([X_PF])
    app._tikhub = FakeTikHub(get={DETAIL: lambda p: {"tweet": {"legacy": {
        "full_text": "Detail text body", "created_at": "Thu Nov 26 07:46:39 +0000 2026"}}}})
    pf = app.registry.load("x_demo")
    rec = source_for(pf).fetch_url(app, pf, "https://x.com/demo/status/99", opts(), {"type": "manual"})
    assert rec["slug"] == "99" and rec["from"]["type"] == "manual" and rec["published"] == "2026-11-26"


def test_wechat_fetch_dedupes_and_caches(make_app):
    url = "https://mp.weixin.qq.com/s?__biz=MzA==&mid=100&idx=1&sn=abc&chksm=zz&scene=126"

    def post(path, body):
        if path == P_ARTICLES:
            return {"data": {"articles": [{"url": url, "title": "腾讯技术：多 Agent 协作", "create_time": 1795000000}],
                             "is_end": 1}}
        assert path == P_DETAIL and body["url"] == canonical_url(url)
        return {"data": {"content": {"title": "腾讯技术：多 Agent 协作", "content_text": "正文内容", "author": "A"}}}

    app = make_app([WX_PF])
    app._tikhub = FakeTikHub(post=post)
    pf = app.registry.load("wechat_demo")
    src = source_for(pf)
    assert src.fetch(app, pf, opts()) == 1
    assert src.fetch(app, pf, opts()) == 0                 # dedupe hit, list served from cache
    assert app._tikhub.calls["wechat"] == 2               # 1 list + 1 detail
    assert src.scan(app, pf, "2026-01-01", opts()).new == 0


def test_wechat_helpers():
    assert canonical_url("https://mp.weixin.qq.com/s?__biz=MzA==&mid=1&idx=2&sn=s&chksm=x") == \
        "https://mp.weixin.qq.com/s?__biz=MzA==&mid=1&idx=2&sn=s"
    assert slugify("Building Agents With Memory", "1", "1") == "building-agents-with-memory"
    assert slugify("腾讯技术：多 Agent 协作", "1", "1") == "腾讯技术"
    assert x_date("Fri Oct 30 07:46:39 +0000 2026") == "2026-10-30"
