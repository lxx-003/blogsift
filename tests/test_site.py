import json
import re

from blogsift.site.build import build

from conftest import article_html, rss, web_platform


def test_site_build(make_app, tmp_path):
    pages = {"https://demo.dev/rss.xml": rss(("https://demo.dev/blog/a", "Wed, 26 Nov 2026 00:30:00 GMT")),
             "https://demo.dev/blog/a": article_html("Post A", "2026-11-26")}
    app = make_app([web_platform()], pages=pages)
    from argparse import Namespace
    from blogsift.sources import source_for
    pf = app.registry.load("demo")
    source_for(pf).fetch(app, pf, Namespace(since=None, limit=5, all=False, force=False, probe_dates=0))
    d = next(app.store.articles("demo").iterdir())
    (d / "summary.md").write_text("# 中文标题\n\n## 要点\n- 一\n")
    meta = json.loads((d / "meta.json").read_text())
    meta.update(digest="第一句。第二句。", value={"tier": "signal"}, **{"from": {"type": "manual"}})
    (d / "meta.json").write_text(json.dumps(meta))

    out = tmp_path / "dist" / "index.html"
    stats = build(app, out)
    assert stats["articles"] == 1 and stats["from"] == {"manual": 1}
    html = out.read_text()
    assert "/*__APP_" not in html
    data = json.loads(re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1).replace("<\\/", "</"))
    a = data["articles"][0]
    assert a["headline"] == "中文标题" and a["platformName"] == "Demo Blog" and a["fromType"] == "manual"
    assert (out.parent / a["rawFile"]).read_text().startswith("## Post A\n\nBody text")
    assert (out.parent / "icons" / "favicon-32.png").exists()
