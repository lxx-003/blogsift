from __future__ import annotations

from dataclasses import dataclass, field

from .config import Settings, load_settings
from .http import Http
from .platforms import Registry
from .store import Store


@dataclass
class App:
    settings: Settings
    http: Http
    store: Store
    registry: Registry
    _tikhub: object = field(default=None, repr=False)

    @classmethod
    def create(cls, config: str | None = None, data_root: str | None = None) -> "App":
        s = load_settings(config, data_root)
        return cls(settings=s, http=Http(s), store=Store(s.data_root), registry=Registry(s))

    def delay(self, pf: dict) -> float:
        ms = (pf.get("request") or {}).get("delay_ms") or self.settings.request["delay_ms"]
        return ms / 1000.0

    def transport(self, pf: dict) -> str | None:
        return (pf.get("request") or {}).get("transport")

    @property
    def default_limit(self) -> int:
        return int(self.settings.data.get("default_limit") or 3)

    def tikhub(self):
        if self._tikhub is None:
            from .sources.tikhub import TikHub
            self._tikhub = TikHub(self.settings.data["user_agent"], self.settings.request["timeout"])
        return self._tikhub
