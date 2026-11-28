"""Source registry: built-ins + third-party sources from the `blogsift.sources` entry-point group."""
from __future__ import annotations

import sys
from importlib.metadata import entry_points

from ..errors import BlogsiftError
from .base import ScanResult, Source
from .web import WebSource
from .wechat import WechatSource
from .x import XSource

BUILTIN: dict[str, type[Source]] = {
    "web": WebSource,
    "html": WebSource,  # legacy alias
    "tikhub_x": XSource,
    "tikhub_wechat": WechatSource,
}
_REGISTRY: dict[str, type[Source]] | None = None


def registry() -> dict[str, type[Source]]:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = dict(BUILTIN)
        for ep in entry_points(group="blogsift.sources"):
            try:
                _REGISTRY.setdefault(ep.name, ep.load())
            except Exception as e:  # noqa: BLE001
                print(f"[warn] failed to load source plugin {ep.name}: {e}", file=sys.stderr)
    return _REGISTRY


def source_type(pf: dict) -> str:
    return pf.get("source_type") or "web"


def source_for(pf: dict) -> Source:
    cls = registry().get(source_type(pf))
    if not cls:
        raise BlogsiftError(f"[{pf.get('id')}] unknown source_type '{source_type(pf)}'")
    return cls()


__all__ = ["ScanResult", "Source", "registry", "source_for", "source_type"]
