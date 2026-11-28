"""`blogsift site`: bundle the library into a self-contained static site (dist/index.html).

Summaries, Q&A and card fields are inlined into the HTML; raw bodies are written to
dist/raw/<id>.md and fetched on demand by the reader's "原文" tab (needs http(s), not file://).
Covers go to dist/covers/ (720px JPEG via macOS `sips`, else copied as-is), platform icons to dist/icons/.
Sources: template.html (page shell) + css/ + js/ in this directory, concatenated in order.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from ..errors import BlogsiftError

HERE = Path(__file__).resolve().parent
ICONS_DIR = HERE / "icons"
COVER_EXTS = (".jpg", ".jpeg", ".png", ".webp")
ICON_EXTS = (".png", ".svg", ".jpg", ".jpeg", ".webp", ".ico")
PLACEHOLDER = "/*__APP_DATA__*/"
CSS_PLACEHOLDER = "/*__APP_CSS__*/"
JS_PLACEHOLDER = "/*__APP_JS__*/"
CSS_FILES = ("css/chrome.css", "css/list.css", "css/reader.css", "css/weekly.css")
APP_BANNER = (
    "// build.py 拼接顺序：本段 → js/md.js → 状态段 → js/list.js + js/weekly.js + js/reader.js → 事件段。\n"
    "// 下面两行标记会被替换掉，不要删。\n"
)
MD_MARK = "/*__APP_MD__*/\n"
REST_MARK = "/*__APP_REST__*/\n"


def assemble_html(template: Path | None = None) -> str:
    """Splice css/ and js/ into the page shell in run order; the output is still one HTML file."""
    shell_path = template or (HERE / "template.html")
    shell = shell_path.read_text(encoding="utf-8")
    if CSS_PLACEHOLDER not in shell or JS_PLACEHOLDER not in shell:
        raise BlogsiftError(f"template is missing CSS/JS placeholders: {shell_path}")
    css = "".join((HERE / name).read_text(encoding="utf-8") for name in CSS_FILES)
    app = (HERE / "js/app.js").read_text(encoding="utf-8")
    if app.startswith(APP_BANNER):
        app = app[len(APP_BANNER):]
    try:
        utils, rest = app.split(MD_MARK, 1)
        state, events = rest.split(REST_MARK, 1)
    except ValueError:
        raise BlogsiftError("js/app.js is missing /*__APP_MD__*/ or /*__APP_REST__*/") from None
    js = ("const DATA = /*__APP_DATA__*/;\n\n" + utils
          + (HERE / "js/md.js").read_text(encoding="utf-8") + state
          + "".join((HERE / f).read_text(encoding="utf-8") for f in ("js/list.js", "js/weekly.js", "js/reader.js"))
          + events)
    html = shell.replace(CSS_PLACEHOLDER + "\n", css, 1).replace(JS_PLACEHOLDER + "\n", js, 1)
    if CSS_PLACEHOLDER in html or JS_PLACEHOLDER in html:
        raise BlogsiftError("unreplaced CSS/JS placeholder in template")
    return html


def clean_md(text: str) -> str:
    """Markdown -> one line of plain text (excerpt fallback and length counting)."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = re.sub(r"[*_`|]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def first_paragraph(md: str) -> str:
    """First informative paragraph (skip headings, meta lists, rules, bylines, short lines)."""
    body = md.split("\n---\n", 1)[-1]
    byline = re.compile(r"^(作者|撰文|编辑|来源|文|By|Written by|Posted by)[:：\s]", re.I)
    for block in re.split(r"\n\s*\n", body):
        line = block.strip()
        if not line or line.startswith(("#", "|", ">", "-", "*", "!", "```", "—", "http")):
            continue
        txt = clean_md(line)
        if len(txt) >= 30 and not byline.match(txt):
            return txt
    return ""


def excerpt_of(md: str, limit: int = 150) -> str:
    txt = first_paragraph(md) or clean_md(md)
    return txt[:limit].rstrip() + ("…" if len(txt) > limit else "")


def strip_yaml_frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return text
    m = re.match(r"\A---\s*\n.*?\n---\s*\n?", text, re.S)
    return text[m.end():].lstrip() if m else text


def summary_title(summary: str) -> str:
    m = re.search(r"^#\s+(.+?)\s*$", summary, re.M)
    return m.group(1).strip() if m else ""


def split_digest(digest: str) -> tuple[str, str]:
    """Digest -> (conclusion sentence, boundary sentence)."""
    m = re.match(r"^(.+?[。！？])\s*(.*)$", digest.strip(), re.S)
    return (m.group(1), m.group(2).strip()) if m else (digest.strip(), "")


def strip_overlap(head: str, body: str) -> str:
    """Drop a body prefix that repeats the title (common on English sites without a digest)."""
    if not head or not body:
        return body
    n = 0
    while n < min(len(head), len(body)) and head[n] == body[n]:
        n += 1
    return body[n:].lstrip(" ··—-|:：") if n >= 30 else body


def card_text(meta: dict, summary: str, digest: str, raw: str) -> tuple[str, str, str]:
    """(card headline, original-title subline, body): summary H1 > digest sentence 1 > original title."""
    title = (meta.get("title") or "").strip()
    zh = summary_title(summary)
    d1, d2 = split_digest(digest)
    fallback = strip_overlap(title, excerpt_of(raw))
    if zh:
        return zh, title, digest or fallback
    if (meta.get("digest") or "").strip():
        return d1, title, d2 or fallback
    return title, "", fallback


def clean_raw(raw: str) -> str:
    """Remove the `# title` + `- Source/Published/...` header block; the reader shows it separately."""
    m = re.match(r"\A\s*#\s+[^\n]*\n(?:\s*\n)?(?:-[^\n]*\n)+\s*---\s*\n", raw)
    return raw[m.end():].lstrip() if m else raw


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def find_cover(art_dir: Path, meta: dict) -> Path | None:
    declared = meta.get("cover")
    declared = declared.get("file") if isinstance(declared, dict) else None
    if declared and (art_dir / declared).is_file():
        return art_dir / declared
    for ext in COVER_EXTS:
        if (art_dir / ("cover" + ext)).is_file():
            return art_dir / ("cover" + ext)
    return None


def icon_sources(extra_dirs: list[Path]) -> dict[str, Path]:
    """platform id -> icon file; later dirs (user icons) override the bundled ones."""
    out: dict[str, Path] = {}
    for d in [ICONS_DIR, *extra_dirs]:
        if not d.is_dir():
            continue
        for p in d.iterdir():
            if p.is_file() and not p.name.startswith("_") and p.suffix.lower() in ICON_EXTS:
                out[p.stem] = p
    return out


def collect(app, icons: dict[str, Path]):
    data_root = app.store.root
    names = {pid: app.registry.load(pid).get("name") or pid for pid in app.registry.ids()}
    articles, covers, raws = [], [], []
    for meta_path in sorted(data_root.glob("*/articles/*/meta.json")):
        art_dir = meta_path.parent
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"  [warn] skipping broken meta: {meta_path} ({exc})", file=sys.stderr)
            continue
        summary = read(art_dir / "summary.md")
        qa = strip_yaml_frontmatter(read(art_dir / "qa.md"))
        raw = clean_raw(read(art_dir / "raw.md"))           # X with a followed link: the linked article
        tweet_full = read(art_dir / "tweet.md")
        tweet = clean_raw(tweet_full) if tweet_full else ""
        linked_meta = meta.get("linked") or {}
        if len(qa) > 60000:
            qa = qa[:60000] + "\n\n> （构建时截断）\n"
        pid = meta.get("platform") or art_dir.parents[1].name
        pname = (meta.get("account") or "").strip() or names.get(pid) or pid
        channel = meta.get("channel_name") or meta.get("channel") or ""
        if channel in ("mp", "公众号", "WeChat"):
            channel = "微信公众号"
        value = ((meta.get("value") or {}).get("tier") or "").strip()

        cover_rel = ""
        cover_src = find_cover(art_dir, meta)
        if cover_src:
            ext = ".jpg" if shutil.which("sips") else cover_src.suffix.lower()
            name = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{pid}-{art_dir.name}{ext}")
            cover_rel = f"covers/{name}"
            covers.append((cover_src, name))

        digest = (meta.get("digest") or "").strip() or (excerpt_of(summary) if summary else excerpt_of(raw))
        from_meta = meta.get("from") if isinstance(meta.get("from"), dict) else {}
        headline, subtitle, body = card_text(meta, summary, digest, raw)
        linked_title = (linked_meta.get("title") or "").strip()
        linked_url = (linked_meta.get("url") or (meta.get("outbound") or {}).get("primary") or "").strip()
        if linked_title and not summary_title(summary):
            headline, subtitle = linked_title, (meta.get("title") or "").strip()
        if len(raw) > 80000:
            raw = raw[:80000] + "\n\n> （构建时截断，完整见外链）\n"
        if len(tweet) > 20000:
            tweet = tweet[:20000] + "\n\n> （构建时截断）\n"
        raw_name = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{pid}-{art_dir.name}") + ".md"
        raws.append((f"raw/{raw_name}", raw))
        articles.append({
            "id": art_dir.name, "platform": pid, "platformName": pname, "channel": channel,
            "title": (meta.get("title") or art_dir.name).strip(),
            "headline": headline, "subtitle": subtitle if subtitle != headline else "", "body": body,
            "url": meta.get("url", ""), "linkedUrl": linked_url, "cover": cover_rel,
            "published": meta.get("published") or "", "estimated": bool(meta.get("published_estimated")),
            "author": meta.get("author") or "", "chars": linked_meta.get("chars") or meta.get("chars") or 0,
            "lang": meta.get("lang") or "", "metrics": meta.get("metrics") or None,
            "digest": digest, "value": value, "rank": meta.get("rank") or None,
            "fromType": (from_meta.get("type") or "").strip(),
            "hasLinked": bool(tweet and linked_url),
            "summaryChars": len(clean_md(summary).replace(" ", "")),
            "hasSummary": bool(summary.strip()), "summary": summary,
            "hasQa": bool(qa.strip()), "qa": qa,
            "rawFile": f"raw/{raw_name}", "tweet": tweet,
        })
    articles.sort(key=lambda a: (a["published"] or "0000-00-00", a["id"]), reverse=True)

    platforms = {}
    for a in articles:
        p = platforms.setdefault(a["platform"], {
            "id": a["platform"], "name": a["platformName"], "count": 0, "summarized": 0,
            "icon": f"icons/{icons[a['platform']].name}" if a["platform"] in icons else ""})
        p["count"] += 1
        p["summarized"] += a["hasSummary"]
        a["platformIcon"] = p["icon"]

    value_counts = {"signal": 0, "pulse": 0, "noise": 0, "untagged": 0}
    for a in articles:
        value_counts[a["value"] if a["value"] in value_counts else "untagged"] += 1
    payload = {
        "build": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "stats": {
            "articles": len(articles), "platforms": len(platforms),
            "summarized": sum(a["hasSummary"] for a in articles),
            "chars": sum(a["chars"] for a in articles), "value": value_counts,
            "from": {"manual": sum(1 for a in articles if a["platform"] == "inbox" or a["fromType"])},
        },
        "platforms": sorted(platforms.values(), key=lambda p: -p["count"]),
        "articles": articles,
    }
    return payload, covers, raws


def shrink_cover(src: Path, dst: Path, max_side: int = 720) -> None:
    """Downscale to max_side and re-encode as JPEG with macOS `sips` when available (else a plain copy)."""
    if shutil.which("sips"):
        r = subprocess.run(["sips", "-Z", str(max_side), "-s", "format", "jpeg", "-s", "formatOptions", "80",
                            str(src), "--out", str(dst)], capture_output=True)
        if r.returncode == 0 and dst.exists():
            return
    shutil.copy2(src, dst)


def build(app, out: Path, icon_dirs: list[Path] | None = None, template: Path | None = None) -> dict:
    if not app.store.root.is_dir():
        raise BlogsiftError(f"data root does not exist: {app.store.root}")
    icons = icon_sources(icon_dirs or [])
    payload, covers, raws = collect(app, icons)
    if not payload["articles"]:
        raise BlogsiftError(f"no articles found ({app.store.root}/*/articles/*/meta.json)")
    html = assemble_html(template)
    if PLACEHOLDER not in html:
        raise BlogsiftError("assembled page has no /*__APP_DATA__*/ placeholder")
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(PLACEHOLDER, blob), encoding="utf-8")

    cover_dir = out.parent / "covers"
    if covers:
        cover_dir.mkdir(parents=True, exist_ok=True)
        keep = {name for _, name in covers}
        for old in cover_dir.iterdir():
            if old.is_file() and old.name not in keep:
                old.unlink()
        for src, name in covers:
            shrink_cover(src, cover_dir / name)
    raw_dir = out.parent / "raw"
    if raw_dir.exists():
        shutil.rmtree(raw_dir)
    raw_dir.mkdir(parents=True)
    for rel, text in raws:
        (out.parent / rel).write_text(text, encoding="utf-8")
    icon_dir = out.parent / "icons"
    if icon_dir.exists():
        shutil.rmtree(icon_dir)
    icon_dir.mkdir(parents=True)
    for p in icons.values():
        shutil.copy2(p, icon_dir / p.name)

    st = payload["stats"]
    print(f"[ok] {st['articles']} articles / {st['platforms']} platforms / {st['summarized']} summarized"
          f" / {len(covers)} covers / {len(raws)} raw / {len(icons)} icons")
    print(f"  -> {out}  ({out.stat().st_size / 1024:.0f} KB)")
    return st
