"""`blogsift cover`: one 4:3 card cover per summarized article, via a pluggable image API.

Input is the article's summary (H1) plus optional agent-written `meta.cover_title` (4-8 chars)
and `meta.cover_brief` (one visual idea). An existing `cover_prompt.json` is used as-is, so an
agent can hand-craft a prompt. Style = seeded random choice (seed = article dir) over the
available templates, minus `cover.style_blacklist`. One request per cover; failures are recorded,
never retried automatically.
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .dates import now_str
from .errors import BlogsiftError
from .store import read_json, write_json

STYLE_DIR = Path(__file__).parent / "cover_styles"
PROMPT_FILE = "cover_prompt.json"
SKIP_STATUSES = {"done", "rejected", "skipped", "skipped-historical"}
DEFAULTS = {"provider": "grsai", "model": None, "ratio": "4:3", "size": "2K", "styles": "all",
            "style_blacklist": [], "styles_dirs": [], "workers": 4, "timeout": 300,
            "base_url": None, "api_key_env": None}
_lock = threading.Lock()


# ---------------------------------------------------------------- providers
def _post(url: str, key: str, payload: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "User-Agent": "blogsift-cover"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise BlogsiftError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from e


def _download(url: str, timeout: int) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "blogsift-cover"}),
                                timeout=timeout) as r:
        return r.read()


def _key(env_name: str) -> str:
    key = (os.environ.get(env_name) or "").strip()
    if not key:
        raise BlogsiftError(f"{env_name} is not set (needed by the cover provider). Export it or put it in .env.")
    return key


class Grsai:
    """https://grsai.com — nano-banana models. Response: {status, results: [{url}]}."""

    name, default_model = "grsai", "nano-banana-fast"

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.url = cfg.get("base_url") or os.environ.get("GRSAI_BASE_URL") or "https://grsai.dakka.com.cn/v1/api/generate"
        self.model = cfg.get("model") or self.default_model
        self.key = _key(cfg.get("api_key_env") or "GRSAI_API_KEY")

    def generate(self, prompt: str) -> bytes:
        data = _post(self.url, self.key, {"model": self.model, "prompt": prompt, "images": [],
                                          "aspectRatio": self.cfg["ratio"], "imageSize": self.cfg["size"],
                                          "replyType": "json"}, self.cfg["timeout"])
        if data.get("status") != "succeeded" or not data.get("results"):
            raise BlogsiftError(data.get("error") or f"status={data.get('status')} task={data.get('id')}")
        return _download(data["results"][0]["url"], self.cfg["timeout"])


class OpenAIImages:
    """Any OpenAI-compatible /images/generations endpoint (b64_json or url responses)."""

    name, default_model = "openai", "gpt-image-1"
    SIZES = {"landscape": "1536x1024", "portrait": "1024x1536", "square": "1024x1024"}

    def __init__(self, cfg: dict):
        self.cfg = cfg
        base = (cfg.get("base_url") or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.url = base + "/images/generations"
        self.model = cfg.get("model") or self.default_model
        self.key = _key(cfg.get("api_key_env") or "OPENAI_API_KEY")

    def _size(self) -> str:
        w, _, h = self.cfg["ratio"].partition(":")
        try:
            r = float(w) / float(h)
        except (ValueError, ZeroDivisionError):
            r = 1.0
        return self.SIZES["landscape" if r > 1.05 else "portrait" if r < 0.95 else "square"]

    def generate(self, prompt: str) -> bytes:
        data = _post(self.url, self.key, {"model": self.model, "prompt": prompt, "n": 1, "size": self._size()},
                     self.cfg["timeout"])
        item = (data.get("data") or [{}])[0]
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
        if item.get("url"):
            return _download(item["url"], self.cfg["timeout"])
        raise BlogsiftError(f"no image in response: {str(data)[:200]}")


PROVIDERS = {"grsai": Grsai, "openai": OpenAIImages}


def ext_for(blob: bytes) -> str:
    if blob[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return ".webp"
    return ".png"


# ---------------------------------------------------------------- styles / prompts
def load_styles(settings, cfg: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for d in [STYLE_DIR, *[settings.resolve(p) for p in cfg.get("styles_dirs") or []]]:
        for f in sorted(d.glob("*.json")) if d.is_dir() else []:
            st = read_json(f)
            if isinstance(st, dict) and st.get("prompt"):
                out[st.get("id") or f.stem] = st
    allow = cfg.get("styles")
    if isinstance(allow, list):
        out = {k: v for k, v in out.items() if k in allow}
    ban = set(cfg.get("style_blacklist") or [])
    return {k: v for k, v in out.items() if k not in ban}


def pick_style(styles: dict, seed: str) -> str:
    if not styles:
        raise BlogsiftError("no cover styles available (check cover.styles / cover.style_blacklist)")
    return random.Random(seed).choice(sorted(styles))


def short_title(summary: str, meta: dict) -> str:
    title = (meta.get("cover_title") or "").strip()
    if not title:
        m = re.search(r"^#\s+(.+?)\s*$", summary, re.M)
        title = (m.group(1) if m else meta.get("title") or "").strip()
        title = re.split(r"[：:，,。|｜]", title)[0].strip() or title
    return re.sub(r"[「」『』《》\"“”']", "", title)


def compile_prompt(style: dict, meta: dict, summary: str, pf: dict, ratio: str) -> str:
    brief = (meta.get("cover_brief") or meta.get("digest") or "").strip() or short_title(summary, meta)
    source = re.sub(r"[^\x20-\x7e]", "", pf.get("name") or meta.get("platform") or "").strip() or meta.get("platform", "")
    return style["prompt"].format(title=short_title(summary, meta), brief=brief, source=source,
                                  date=meta.get("published") or "", ratio=ratio)


# ---------------------------------------------------------------- run
def eligible(d: Path, meta: dict, force: bool, retry_failed: bool) -> tuple[bool, str]:
    if not (d / "summary.md").is_file():
        return False, "no summary.md"
    if ((meta.get("value") or {}).get("tier") or "") == "noise":
        return False, "noise"
    st = (meta.get("cover") or {}).get("status")
    if not force and (st in SKIP_STATUSES or (st == "failed" and not retry_failed)):
        return False, f"cover status={st}"
    return True, "ok"


def run(app, *, platform: str | None = None, slug: str | None = None, force: bool = False,
        retry_failed: bool = False, rebuild_prompt: bool = False, dry_run: bool = False,
        limit: int | None = None, workers: int | None = None) -> dict:
    cfg = {**DEFAULTS, **(app.settings.data.get("cover") or {})}
    provider_cls = PROVIDERS.get(cfg["provider"])
    if not provider_cls:
        raise BlogsiftError(f"unknown cover.provider '{cfg['provider']}' (known: {', '.join(PROVIDERS)})")
    styles = load_styles(app.settings, cfg)
    names = {pid: app.registry.load(pid) for pid in app.registry.ids()}

    jobs = []
    for pid in ([platform] if platform else app.store.platform_ids()):
        for d, meta in app.store.iter_metas(pid):
            if slug and slug not in d.name:
                continue
            ok, why = eligible(d, meta, force, retry_failed)
            if not ok:
                continue
            jobs.append((pid, d, meta))
    jobs = jobs[: limit or None]
    print(f"{len(jobs)} article(s) need a cover · provider={cfg['provider']} · styles={', '.join(sorted(styles))}")
    if not jobs:
        return {"ok": 0, "failed": 0}

    prepared = []
    for pid, d, meta in jobs:
        summary = (d / "summary.md").read_text(encoding="utf-8")
        style_id = pick_style(styles, d.name)
        pfile = d / PROMPT_FILE
        existing = read_json(pfile)
        if existing and not rebuild_prompt:
            prompt = existing[0]["prompt"] if isinstance(existing, list) else existing.get("prompt", "")
            style_id = (meta.get("cover") or {}).get("style") or "custom"
        else:
            pf = names.get(pid) or {"name": pid}
            prompt = compile_prompt(styles[style_id], meta, summary, pf, cfg["ratio"])
            if not dry_run:
                write_json(pfile, [{"id": "cover", "prompt": prompt}])
        prepared.append((pid, d, meta, style_id, prompt))
        print(f"  - {pid}/{d.name}  style={style_id}  title={short_title(summary, meta)}")
    if dry_run:
        print("[dry-run] prompts not written, nothing generated")
        return {"ok": 0, "failed": 0}

    provider = provider_cls(cfg)
    result = {"ok": 0, "failed": 0}

    def one(job):
        pid, d, meta, style_id, prompt = job
        base = {"style": style_id, "seed": d.name, "ratio": cfg["ratio"], "provider": provider.name,
                "model": provider.model, "prompt_file": PROMPT_FILE, "generated_at": now_str()}
        try:
            blob = provider.generate(prompt)
            name = "cover" + ext_for(blob)
            for old in d.glob("cover.*"):
                if old.suffix in (".jpg", ".png", ".webp") and old.name != name:
                    old.unlink()
            (d / name).write_bytes(blob)
            cover, msg = {"status": "done", **base, "file": name}, f"ok   {name} {len(blob) // 1024} KB"
        except Exception as e:  # noqa: BLE001
            cover, msg = {"status": "failed", **base, "error": str(e)[:300]}, f"FAIL {e}"
        fresh = read_json(d / "meta.json", meta)
        fresh["cover"] = cover
        write_json(d / "meta.json", fresh)
        with _lock:
            result["ok" if cover["status"] == "done" else "failed"] += 1
            print(f"  [{msg[:4].strip()}] {pid}/{d.name}  {msg[5:]}")

    with ThreadPoolExecutor(max_workers=max(1, workers or int(cfg["workers"]))) as ex:
        list(ex.map(one, prepared))
    print(f"done: {result['ok']} ok, {result['failed']} failed (failures are not retried; --retry-failed)")
    return result
