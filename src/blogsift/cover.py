"""`blogsift cover`: one 4:3 card cover per summarized article, via a pluggable image API.

Styles are xenho-cover style dirs (`<id>/META.md` + `STYLE.md`, vendored verbatim, MIT). The
CLI only assigns a style (seeded random choice, seed = article dir, minus
`cover.style_blacklist`); the agent compiles `cover_prompt.json` from `summary.md`, the blueprint
and that style's files. Articles without a prompt are marked `needs-prompt` and listed; articles
with one are rendered. One request per cover; failures are recorded, never retried automatically.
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
BLUEPRINT = STYLE_DIR / "cover-prompt-blueprint.md"
PROMPT_FILE = "cover_prompt.json"
SKIP_STATUSES = {"done", "rejected", "skipped", "skipped-historical"}
DEFAULTS = {"provider": "grsai", "model": None, "ratio": "4:3", "size": "2K", "styles": "all",
            "style_blacklist": [], "styles_dirs": [], "workers": 4, "timeout": 300,
            "quality": None, "base_url": None, "api_key_env": None}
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
    """https://grsai.com — nano-banana and gpt-image models. Response: {status, results: [{url}]}."""

    name, default_model = "grsai", "nano-banana-fast"

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.url = cfg.get("base_url") or os.environ.get("GRSAI_BASE_URL") or "https://grsai.dakka.com.cn/v1/api/generate"
        self.model = cfg.get("model") or self.default_model
        self.key = _key(cfg.get("api_key_env") or "GRSAI_API_KEY")

    def generate(self, prompt: str) -> bytes:
        payload = {"model": self.model, "prompt": prompt, "images": [], "aspectRatio": self.cfg["ratio"],
                   "replyType": "json"}
        if self.model.startswith("nano-banana"):  # gpt-image-* models take no imageSize
            payload["imageSize"] = self.cfg["size"]
        if self.cfg.get("quality"):
            payload["quality"] = self.cfg["quality"]
        data = _post(self.url, self.key, payload, self.cfg["timeout"])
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
def style_name(meta_md: str, fallback: str) -> str:
    m = re.search(r"^name:\s*(.+?)\s*$", meta_md, re.M)
    return m.group(1).strip("\"'") if m else fallback


def load_styles(settings, cfg: dict) -> dict[str, dict]:
    """{style_id: {name, dir, meta, style}} from every `<dir>/<id>/META.md` (+ STYLE.md)."""
    out: dict[str, dict] = {}
    for root in [STYLE_DIR, *[settings.resolve(p) for p in cfg.get("styles_dirs") or []]]:
        for meta in sorted(root.glob("*/META.md")) if root.is_dir() else []:
            d = meta.parent
            out[d.name] = {"name": style_name(meta.read_text(encoding="utf-8"), d.name), "dir": d,
                           "meta": meta, "style": d / "STYLE.md"}
    allow = cfg.get("styles")
    if isinstance(allow, list):
        out = {k: v for k, v in out.items() if k in allow}
    ban = set(cfg.get("style_blacklist") or [])
    return {k: v for k, v in out.items() if k not in ban}


def pick_style(styles: dict, seed: str) -> str:
    if not styles:
        raise BlogsiftError("no cover styles available (check cover.styles / cover.style_blacklist)")
    return random.Random(seed).choice(sorted(styles))


def read_prompt(d: Path) -> str:
    data = read_json(d / PROMPT_FILE)
    item = data[0] if isinstance(data, list) and data else data
    return ((item or {}).get("prompt") or "").strip() if isinstance(item, dict) else ""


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
        retry_failed: bool = False, dry_run: bool = False, limit: int | None = None,
        workers: int | None = None) -> dict:
    cfg = {**DEFAULTS, **(app.settings.data.get("cover") or {})}
    provider_cls = PROVIDERS.get(cfg["provider"])
    if not provider_cls:
        raise BlogsiftError(f"unknown cover.provider '{cfg['provider']}' (known: {', '.join(PROVIDERS)})")
    styles = load_styles(app.settings, cfg)

    jobs = []
    for pid in ([platform] if platform else app.store.platform_ids()):
        for d, meta in app.store.iter_metas(pid):
            if slug and slug not in d.name:
                continue
            if eligible(d, meta, force, retry_failed)[0]:
                jobs.append((pid, d, meta))
    jobs = jobs[: limit or None]
    print(f"{len(jobs)} article(s) need a cover · provider={cfg['provider']} · styles={', '.join(sorted(styles))}")
    result = {"ok": 0, "failed": 0, "needs_prompt": 0}
    if not jobs:
        return result

    ready, pending = [], []
    for pid, d, meta in jobs:
        prompt = read_prompt(d)
        style_id = (prompt and (meta.get("cover") or {}).get("style")) or pick_style(styles, d.name)
        (ready if prompt else pending).append((pid, d, meta, style_id, prompt))
        print(f"  - {pid}/{d.name}  style={style_id}  {'prompt ready' if prompt else 'needs prompt'}")

    if pending:
        result["needs_prompt"] = len(pending)
        print(f"\n{len(pending)} article(s) need a {PROMPT_FILE} written by the agent "
              f'(format: [{{"id": "cover", "prompt": "..."}}]). Compile it from summary.md + {BLUEPRINT}')
        for pid, d, meta, style_id, _ in pending:
            st = styles[style_id]
            print(f"  - {d}\n      style {style_id} ({st['name']}): {st['meta']} + {st['style']}")
            if not dry_run:
                fresh = read_json(d / "meta.json", meta)
                fresh["cover"] = {"status": "needs-prompt", "style": style_id, "seed": d.name,
                                  "assigned_at": now_str()}
                write_json(d / "meta.json", fresh)
    if dry_run:
        print("[dry-run] nothing written, nothing generated")
        return result
    if not ready:
        return result

    provider = provider_cls(cfg)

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

    print(f"\ngenerating {len(ready)} cover(s) · model={provider.model}")
    with ThreadPoolExecutor(max_workers=max(1, workers or int(cfg["workers"]))) as ex:
        list(ex.map(one, ready))
    print(f"done: {result['ok']} ok, {result['failed']} failed (failures are not retried; --retry-failed)")
    return result
