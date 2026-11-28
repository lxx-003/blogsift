import json

from blogsift import cover

from conftest import web_platform

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def summarized_article(app, slug="2026-11-26-post-a"):
    d = app.store.articles("demo") / slug
    d.mkdir(parents=True)
    (d / "summary.md").write_text("# 中文标题\n\n## 要点\n- 一\n")
    (d / "meta.json").write_text(json.dumps({"platform": "demo", "value": {"tier": "signal"}}))
    return d


def test_bundled_styles_are_xenho_dirs(make_app):
    app = make_app([web_platform()])
    styles = cover.load_styles(app.settings, cover.DEFAULTS)
    assert sorted(styles) == ["anthropic-research", "dot-matrix-spec", "grainy-gradient", "notion-doodle", "riso-two-ink"]
    assert styles["grainy-gradient"]["name"] == "颗粒渐变光晕"
    assert all(s["style"].is_file() for s in styles.values()) and cover.BLUEPRINT.is_file()
    banned = cover.load_styles(app.settings, {**cover.DEFAULTS, "style_blacklist": ["riso-two-ink"]})
    assert "riso-two-ink" not in banned


def test_cover_waits_for_agent_prompt_then_renders(make_app, monkeypatch):
    app = make_app([web_platform()])
    d = summarized_article(app)
    calls = []

    class FakeProvider:
        name, model = "fake", "fake-1"

        def __init__(self, cfg):
            pass

        def generate(self, prompt):
            calls.append(prompt)
            return PNG

    monkeypatch.setitem(cover.PROVIDERS, "grsai", FakeProvider)

    res = cover.run(app)
    meta = json.loads((d / "meta.json").read_text())
    assert res["needs_prompt"] == 1 and res["ok"] == 0 and not calls
    assert meta["cover"]["status"] == "needs-prompt"
    style = meta["cover"]["style"]

    (d / cover.PROMPT_FILE).write_text(json.dumps([{"id": "cover", "prompt": "编译好的提示词"}]))
    res = cover.run(app)
    meta = json.loads((d / "meta.json").read_text())
    assert res["ok"] == 1 and calls == ["编译好的提示词"]
    assert meta["cover"]["status"] == "done" and meta["cover"]["style"] == style
    assert (d / "cover.png").read_bytes() == PNG


def test_grsai_payload_per_model_family(monkeypatch):
    sent = []
    monkeypatch.setenv("GRSAI_API_KEY", "k")
    monkeypatch.setattr(cover, "_post", lambda url, key, payload, timeout: sent.append(payload) or
                        {"status": "succeeded", "results": [{"url": "u"}]})
    monkeypatch.setattr(cover, "_download", lambda url, timeout: PNG)
    base = {**cover.DEFAULTS}
    cover.Grsai({**base, "model": "nano-banana-fast"}).generate("p")
    cover.Grsai({**base, "model": "gpt-image-2.6", "quality": "high"}).generate("p")
    assert sent[0]["imageSize"] == "2K" and "quality" not in sent[0]
    assert "imageSize" not in sent[1] and sent[1]["quality"] == "high" and sent[1]["aspectRatio"] == "4:3"
