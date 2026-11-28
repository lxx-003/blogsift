import json
from argparse import Namespace

from blogsift import index, status
from blogsift.discover import Discovery
from blogsift.sources import source_for

from conftest import article_html, rss, web_platform


def opts(**kw):
    base = dict(since=None, limit=None, all=False, force=False, probe_dates=0, new=False)
    base.update(kw)
    return Namespace(**base)


def test_overrides_and_presets(make_app):
    app = make_app([web_platform()], config={"overrides": {"demo": {"baseline": "2026-01-01"}}}, use_presets=True)
    assert app.registry.load("demo")["baseline"] == "2026-01-01"
    assert "langchain" in app.registry.ids()


def test_fetch_since_with_rss_and_index(make_app):
    pages = {
        "https://demo.dev/rss.xml": rss(("https://demo.dev/blog/new", "Wed, 26 Nov 2026 00:30:00 GMT"),
                                        ("https://demo.dev/blog/old", "Mon, 03 Nov 2026 10:00:00 GMT")),
        # page date is a day earlier (time zone) but RSS confirmed it: must not be rolled back
        "https://demo.dev/blog/new": article_html("New post", "2026-11-25"),
    }
    app = make_app([web_platform()], pages=pages)
    pf = app.registry.load("demo")
    assert source_for(pf).fetch(app, pf, opts(since="2026-11-20", limit=5)) == 1
    assert "https://demo.dev/blog/old" not in app.http.requested
    d = app.store.articles("demo") / "2026-11-25-new"
    meta = json.loads((d / "meta.json").read_text())
    assert meta["title"] == "New post" and meta["summary_status"] == "pending"
    assert "- Source: https://demo.dev/blog/new" in (d / "raw.md").read_text()

    assert status.collect(app)["pending_summary"] == ["demo/2026-11-25-new"]
    (d / "summary.md").write_text("# 标题\n\n正文")
    meta.update(digest="两句导读。", value={"tier": "signal"})
    (d / "meta.json").write_text(json.dumps(meta))
    assert index.build_root_index(app) == 1
    readme = (app.store.root / "README.md").read_text()
    assert "Latest picks" in readme and "两句导读。" in readme
    assert status.collect(app)["pending_summary"] == []


def test_undated_candidate_rolled_back_when_stale(make_app):
    pf = web_platform(discover={"sources": [{"type": "html_links", "url": "https://demo.dev/blog",
                                             "pattern": 'href="(/blog/[a-z-]+)"', "base": "https://demo.dev"}],
                                "include": "^https://demo\\.dev/blog/.+"})
    pages = {"https://demo.dev/blog": '<a href="/blog/old-one">x</a>',
             "https://demo.dev/blog/old-one": article_html("Old", "2026-01-02")}
    app = make_app([pf], pages=pages)
    pf = app.registry.load("demo")
    assert source_for(pf).fetch(app, pf, opts(since="2026-11-01")) == 0
    assert not list(app.store.articles("demo").iterdir())


def test_list_meta_md_rows_and_html_window(make_app):
    md = ("Markdown Content:\n[Post A Research Oct 30, 2026](https://site.dev/index/post-a)\n"
          "[Post B Sept 28, 2026](https://site.dev/index/post-b)\n")
    html = '<a href="/blog/k-one">K</a><p class="card-date">2026-11-02</p><a href="/blog/k-two">K2</a>'
    app = make_app(pages={"https://site.dev/news": md, "https://k.dev/blog": html})
    d1 = Discovery(app, {"id": "a", "list_meta": {"type": "md_rows", "url": "https://site.dev/news",
        "row_re": r"(?P<date>[A-Z][a-z]{2,3} \d{1,2}, \d{4})\]\(https://site\.dev/index/(?P<slug>[a-z0-9\-]+)"}})
    assert d1.list_meta() == {"post-a": {"published": "2026-10-30"}, "post-b": {"published": "2026-09-28"}}
    d2 = Discovery(app, {"id": "b", "list_meta": {"type": "html_window", "url": "https://k.dev/blog",
        "slug_re": r'href="/blog/([a-z0-9\-]+)"', "date_re": r"card-date[^>]*>\s*(\d{4}-\d{2}-\d{2})", "window": 60}})
    assert d2.list_meta() == {"k-one": {"published": "2026-11-02"}}


def test_baseline_probes_all_and_caches(make_app):
    pages = {"https://demo.dev/a": '<script>{"datePublished": "2026-11-27"}</script>',
             "https://demo.dev/b": '<time datetime="2026-10-01">x</time>'}
    app = make_app(pages=pages)
    disc = Discovery(app, {"id": "demo", "baseline": "2026-11-01"})
    res = disc.resolve(["https://demo.dev/a", "https://demo.dev/b"], since="2026-11-20")
    assert res.confirmed == [("2026-11-27", "https://demo.dev/a")] and res.stats["baseline"] == 1
    app.http.requested.clear()
    res2 = Discovery(app, {"id": "demo", "baseline": "2026-11-01"}).resolve(
        ["https://demo.dev/a", "https://demo.dev/b"], since="2026-11-20")
    assert app.http.requested == [] and res2.stats["probed_cached"] == 2


def test_fetch_url_routes_to_platform_or_inbox(make_app):
    inbox = {"id": "inbox", "name": "Inbox", "discover": {"sources": [], "include": "."},
             "channels": [{"id": "adhoc", "name": "Ad-hoc"}], "channel_from": {"fallback": "adhoc"},
             "filters": {"min_chars": 10}, "extract": {"meta_types": ["Article"], "body": {"tag": "article"}}}
    app = make_app([web_platform(), inbox])
    assert app.registry.for_url("https://demo.dev/blog/x")["id"] == "demo"
    assert app.registry.for_url("https://unknown.example/post")["id"] == "inbox"
    x = app.registry.for_url("https://x.com/someone/status/42")
    assert x["id"] == "inbox" and x["source_type"] == "tikhub_x" and x["x"]["screen_name"] == "someone"
