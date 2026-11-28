"""Settings: `blogsift.json` (found via --config, $BLOGSIFT_CONFIG, or cwd/parents) merged over defaults."""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass
from pathlib import Path

from .errors import BlogsiftError

CONFIG_NAME = "blogsift.json"
DEFAULT_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

DEFAULTS: dict = {
    "data_root": "data",
    "platform_dirs": ["platforms"],
    "use_presets": True,
    "user_agent": DEFAULT_UA,
    "default_limit": 3,
    "request": {
        "timeout": 40,
        "retries": 2,
        "delay_ms": 1200,
        "accept_language": "en-US,en;q=0.9,zh-CN;q=0.8",
        "direct_hosts": [],
        "reader_hosts": ["openai.com", "mp.weixin.qq.com"],
    },
    "overrides": {},
    "summary": {"language": "zh-CN"},
}


def deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_dotenv(path: Path) -> None:
    """Minimal .env loader; never overrides variables already set in the environment."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k = k.strip().removeprefix("export ").strip()
        os.environ.setdefault(k, v.strip().strip("'\""))


@dataclass
class Settings:
    root: Path
    data: dict
    path: Path | None = None

    def resolve(self, p: str) -> Path:
        path = Path(os.path.expanduser(p))
        return path if path.is_absolute() else self.root / path

    @property
    def data_root(self) -> Path:
        return self.resolve(self.data["data_root"])

    @property
    def platform_dirs(self) -> list[Path]:
        return [self.resolve(p) for p in self.data.get("platform_dirs") or []]

    @property
    def request(self) -> dict:
        return self.data["request"]

    def overrides_for(self, pid: str) -> dict:
        return (self.data.get("overrides") or {}).get(pid) or {}


def find_config(explicit: str | None = None) -> Path | None:
    cand = explicit or os.environ.get("BLOGSIFT_CONFIG")
    if cand:
        p = Path(cand).expanduser()
        if p.is_dir():
            p = p / CONFIG_NAME
        if not p.is_file():
            raise BlogsiftError(f"config not found: {p}")
        return p.resolve()
    cur = Path.cwd()
    for d in (cur, *cur.parents):
        if (d / CONFIG_NAME).is_file():
            return (d / CONFIG_NAME).resolve()
    return None


def load_settings(explicit: str | None = None, data_root: str | None = None) -> Settings:
    path = find_config(explicit)
    raw: dict = {}
    if path:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise BlogsiftError(f"invalid JSON in {path}: {e}") from e
    req = raw.get("request") or {}
    if "jina_hosts" in req and "reader_hosts" not in req:  # legacy blog-collect key
        req["reader_hosts"] = req.pop("jina_hosts")
    data = deep_merge(DEFAULTS, raw)
    root = path.parent if path else Path.cwd()
    load_dotenv(root / ".env")
    if data_root:
        data["data_root"] = str(Path(data_root).expanduser().resolve())
    return Settings(root=root, data=data, path=path)
