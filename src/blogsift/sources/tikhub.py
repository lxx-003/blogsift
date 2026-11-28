"""Shared TikHub client (paid API, https://api.tikhub.io). Key from $TIKHUB_API_KEY only."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

from ..errors import BlogsiftError

BASE = "https://api.tikhub.io"
COST_PER_CALL = {"wechat": 0.01}


class TikHubError(BlogsiftError):
    pass


class TikHub:
    def __init__(self, user_agent: str, timeout: int):
        self.ua, self.timeout = user_agent, timeout
        self.calls: Counter = Counter()

    @staticmethod
    def key() -> str:
        key = (os.environ.get("TIKHUB_API_KEY") or "").strip()
        if not key:
            raise TikHubError("TIKHUB_API_KEY is not set (needed by tikhub_* sources). "
                              "Export it, or put it in a .env next to blogsift.json.")
        return key

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.key()}", "User-Agent": self.ua, "Accept": "application/json"}

    def get(self, path: str, params: dict, *, tag: str, timeout: int | None = None) -> dict:
        """GET -> payload["data"]; raises on transport errors or code != 200."""
        req = urllib.request.Request(f"{BASE}{path}?{urllib.parse.urlencode(params)}", headers=self._headers())
        self.calls[tag] += 1
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise TikHubError(f"TikHub HTTP {e.code} on {path}: {e.read().decode('utf-8', 'replace')[:300]}") from e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            raise TikHubError(f"TikHub request failed on {path}: {e}") from e
        if data.get("code") != 200:
            raise TikHubError(f"TikHub returned {data.get('code')}: {data.get('message') or data.get('message_zh')}")
        return data.get("data") or {}

    def post(self, path: str, body: dict, *, tag: str, timeout: int | None = None) -> dict:
        """POST -> full payload, or {"_error": "..."} (callers decide; failed calls are still billed)."""
        req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={**self._headers(), "Content-Type": "application/json"})
        self.calls[tag] += 1
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return {"_error": f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}"}
        except Exception as e:  # noqa: BLE001
            return {"_error": f"{type(e).__name__}: {e}"}
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return {"_error": "non-JSON response: " + raw[:200]}
        code = payload.get("code")
        if code not in (200, "200", None):
            return {"_error": f"code={code} {payload.get('message') or payload.get('msg') or ''}".strip()}
        return payload

    def cost(self, tag: str) -> float:
        return self.calls[tag] * COST_PER_CALL.get(tag, 0.0)

    def cost_line(self, tag: str) -> str:
        unit = COST_PER_CALL.get(tag)
        price = f" ≈ ${self.cost(tag):.2f}" if unit else " (unit price not verified)"
        return f"[tikhub] {tag}: {self.calls[tag]} request(s){price}"
