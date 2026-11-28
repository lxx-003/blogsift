"""Body extraction: JSON-LD metadata + tag-pair slicing (no readability dependency)."""
from __future__ import annotations

import json
import re
from html import unescape

from .dates import norm_date

DROP_BLOCKS = ("script", "style", "svg", "noscript", "iframe", "form",
               "nav", "header", "footer", "template", "aside", "button")


def slice_element(html: str, tag: str = "div", marker: str | None = None) -> str | None:
    """Slice the full element containing `marker` (or the first <tag>) by matching open/close tags."""
    if marker:
        i = html.find(marker)
        if i < 0:
            return None
        start = html.rfind("<" + tag, 0, i)
        if start < 0:
            return None
    else:
        start = html.find("<" + tag)
        if start < 0:
            return None
    pat = re.compile(r"</?%s\b[^>]*>" % tag, re.I)
    depth = 0
    for m in pat.finditer(html, start):
        s = m.group(0)
        if s.startswith("</"):
            depth -= 1
            if depth == 0:
                return html[start:m.end()]
        elif not s.rstrip(">").endswith("/"):
            depth += 1
    return html[start:]


def _link(m) -> str:
    text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
    return f"[{text}]({m.group(1)})" if m.group(1).startswith("http") else m.group(2)


def clean_inline(s: str) -> str:
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", s)
    s = re.sub(r"(?is)<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", _link, s)
    s = re.sub(r"(?i)<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", unescape(s)).strip()


def html_to_md(frag: str) -> str:
    frag = re.sub(r"(?s)<[a-zA-Z/][^>]*$", "", frag)  # truncation may cut a tag in half
    for t in DROP_BLOCKS:
        frag = re.sub(r"(?is)<%s\b.*?</%s\s*>" % (t, t), " ", frag)
    frag = re.sub(r"(?is)<!--.*?-->", " ", frag)
    frag = re.sub(r"(?is)<h([1-6])\b[^>]*>(.*?)</h\1\s*>",
                  lambda m: "\n\n%s %s\n\n" % ("#" * (int(m.group(1)) + 1), clean_inline(m.group(2))), frag)
    frag = re.sub(r"(?is)<li\b[^>]*>(.*?)</li\s*>", lambda m: "\n- " + clean_inline(m.group(1)), frag)
    frag = re.sub(r"(?is)<blockquote\b[^>]*>(.*?)</blockquote\s*>",
                  lambda m: "\n\n> " + clean_inline(m.group(1)) + "\n\n", frag)
    frag = re.sub(r"(?i)<br\s*/?>", "\n", frag)
    frag = re.sub(r"(?i)</t[dh]\s*>", " | ", frag)
    frag = re.sub(r"(?i)</tr\s*>", "\n", frag)
    blocks = "p|div|section|article|main|figure|figcaption|ul|ol|table|h[1-6]"
    frag = re.sub(r"(?i)</(%s)\s*>" % blocks, "\n\n", frag)
    frag = re.sub(r"(?i)<(%s)\b[^>]*>" % blocks, "\n\n", frag)
    frag = re.sub(r"(?is)<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a\s*>", _link, frag)
    frag = unescape(re.sub(r"<[^>]+>", "", frag))

    lines = []
    for raw in frag.split("\n"):
        line = re.sub(r"[ \t\u00a0]+", " ", raw).strip()
        if line and set(line) <= set("|-: "):
            continue
        if re.fullmatch(r"[\W_]{1,3}", line or ""):
            continue
        lines.append(line)

    # carousels / testimonials render twice: keep the first copy of long lines
    seen, deduped = set(), []
    for line in lines:
        if len(line) >= 25 and not line.startswith(("#", "|")):
            if line in seen:
                continue
            seen.add(line)
        deduped.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(deduped)).strip()


def parse_meta(html: str, pf: dict) -> dict:
    """title/date/author/description from JSON-LD; fall back to og meta and <title>."""
    wanted = set((pf.get("extract") or {}).get("meta_types") or [])
    ld: dict = {}
    for m in re.finditer(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html):
        try:
            data = json.loads(m.group(1).strip())
        except Exception:  # noqa: BLE001
            continue
        items = data.get("@graph") if isinstance(data, dict) and "@graph" in data else data
        if isinstance(items, dict):
            items = [items]
        for it in items or []:
            if not isinstance(it, dict):
                continue
            t = it.get("@type")
            t = t[0] if isinstance(t, list) and t else t
            if t in wanted:
                ld = it
                break
        if ld:
            break

    title = ld.get("headline") or ld.get("name")
    if not title:
        m = re.search(r'property="og:title"\s+content="([^"]*)"', html)
        title = unescape(m.group(1)) if m else None
    if not title:
        m = re.search(r"(?is)<title>(.*?)</title>", html)
        title = unescape(m.group(1)).split("|")[0].strip() if m else None

    author = ld.get("author")
    if isinstance(author, list):
        author = ", ".join(a.get("name", "") for a in author if isinstance(a, dict))
    elif isinstance(author, dict):
        author = author.get("name")
    if not author:
        m = re.search(r'name="author"\s+content="([^"]*)"', html)
        author = m.group(1) if m else ""

    published = norm_date(ld.get("datePublished") or "")
    if not published:
        pats = list((pf.get("extract") or {}).get("date_regex") or []) + [
            r'property="article:published_time"\s+content="([^"]+)"',
            r'<time[^>]*datetime="([^"]+)"',
        ]
        for pat in pats:
            m = re.search(pat, html, re.I)
            if m and norm_date(m.group(1)):
                published = norm_date(m.group(1))
                break
    keywords = ld.get("keywords") or ""
    if isinstance(keywords, list):
        keywords = ", ".join(str(k) for k in keywords)
    return {
        "title": (title or "").strip(),
        "published": published,
        "author": (author or "").strip(),
        "description": (ld.get("description") or "").strip(),
        "keywords": str(keywords)[:400],
        "ld_json": ld,
    }


def is_reader_md(text: str) -> bool:
    """Reader responses start with `Title:` / `URL Source:` / `Markdown Content:` headers."""
    head = text[:1500]
    return "Markdown Content:" in head and re.search(r"(?m)^Title:", head) is not None


def md_plain(s: str) -> str:
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\s*\((?:opens in a new (?:window|tab))\)", "", s)
    s = re.sub(r"[*_`#>]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_md_article(text: str, pf: dict) -> tuple[dict, str]:
    """Reader branch: the body is already markdown. Dates come from list pages (caller fills them)."""
    m = re.search(r"(?m)^Title:\s*(.+?)\s*$", text)
    body = text.split("Markdown Content:", 1)[-1].strip("\n")
    spec = (pf.get("extract") or {}).get("body") or {}
    for mk in spec.get("skip_until") or []:
        i = body.find(mk)
        if i > 0:
            nl = body.find("\n", i)
            body = body[nl + 1:] if nl > 0 else body[i + len(mk):]
            break
    for mk in spec.get("truncate_at") or []:
        i = body.find(mk)
        if i > 0:
            body = body[:i].rstrip()
    desc = ""
    for line in body.split("\n"):
        s = line.strip()
        if s and not s.startswith(("#", "!", "[", "*", "-", ">", "|", "```")):
            desc = md_plain(s)[:300]
            break
    meta = {"title": (m.group(1) if m else "").strip(), "published": "", "author": "",
            "description": desc, "keywords": "", "ld_json": {}}
    return meta, body


def extract_article(html: str, pf: dict) -> tuple[dict, str]:
    if is_reader_md(html):
        return extract_md_article(html, pf)
    meta = parse_meta(html, pf)
    spec = (pf.get("extract") or {}).get("body") or {}
    frag = slice_element(html, tag=spec.get("tag", "div"), marker=spec.get("marker"))
    if not frag:
        frag = slice_element(html, tag="main") or html
    for mk in spec.get("skip_until") or []:  # breadcrumbs / "Back to blog" before the body
        i = frag.find(mk)
        if i > 0:
            end = frag.find(">", i)
            frag = frag[end + 1:] if end > 0 else frag[i + len(mk):]
            break
    for mk in spec.get("truncate_at") or []:  # related posts / CTA after the body
        i = frag.find(mk)
        if i > 0:
            frag = frag[:i]
    return meta, html_to_md(frag)


def probe_date(html: str) -> str:
    for pat in (r'"datePublished"\s*:\s*"([^"]+)"',
                r'property="article:published_time"\s+content="([^"]+)"',
                r'<time[^>]*datetime="([^"]+)"'):
        m = re.search(pat, html, re.I)
        if m and norm_date(m.group(1)):
            return norm_date(m.group(1))
    return ""
