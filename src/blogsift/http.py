"""HTTP transports: plain urllib, reader chain (r.jina.ai -> markdown.new), and direct (DoH + pinned IP)."""
from __future__ import annotations

import gzip
import http.client
import json
import os
import socket
import sys
import time
import urllib.parse
import urllib.request
import zlib

from .errors import FetchError
from .urls import host_matches, host_of

READERS = (("jina", "https://r.jina.ai/"), ("markdown.new", "https://markdown.new/"))
HTML_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
TRANSPORTS = ("plain", "reader", "direct")


def bare_url(url: str) -> str:
    """Strip a reader prefix so the URL can be retried through another transport."""
    for _, prefix in READERS:
        if url.startswith(prefix):
            return url[len(prefix):]
    return url


class Http:
    def __init__(self, settings):
        req = settings.request
        self.ua = settings.data["user_agent"]
        self.timeout = req["timeout"]
        self.retries = req["retries"]
        self.accept_language = req.get("accept_language") or "en-US,en;q=0.9"
        self.direct_hosts = {h.lower() for h in req.get("direct_hosts") or []}
        self.reader_hosts = {h.lower() for h in req.get("reader_hosts") or []}
        self._ip_cache: dict[str, str] = {}

    def headers(self, accept: str = HTML_ACCEPT) -> dict:
        return {"User-Agent": self.ua, "Accept": accept, "Accept-Language": self.accept_language}

    def transport_for(self, url: str, transport: str | None = None) -> str:
        if transport in TRANSPORTS:
            return transport
        host = host_of(bare_url(url))
        if host_matches(host, self.direct_hosts):
            return "direct"
        if host_matches(host, self.reader_hosts):
            return "reader"
        return "plain"

    def get(self, url: str, *, transport: str | None = None, retries: int | None = None,
            timeout: int | None = None) -> str:
        retries = self.retries if retries is None else retries
        timeout = self.timeout if timeout is None else timeout
        mode = self.transport_for(url, transport)
        if mode == "reader":
            return self.get_via_reader(url, retries=retries, timeout=timeout)
        target = bare_url(url)
        once = self._direct_once if mode == "direct" else self._plain_once
        return self._retry(lambda: once(target, timeout), retries, f"fetch failed {target}")

    @staticmethod
    def _retry(fn, retries: int, what: str):
        last = None
        for i in range(retries + 1):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                last = e
                if i < retries:
                    time.sleep(1.5 * (i + 1))
        raise FetchError(f"{what}: {last}")

    def _plain_once(self, url: str, timeout: int, reader: str | None = None) -> str:
        headers = self.headers()
        if reader:
            headers["Accept"] = "text/plain"
            key = (os.environ.get("JINA_API_KEY") or "").strip()
            if reader == "jina" and key:
                headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            if (r.headers.get("Content-Encoding") or "") == "gzip":
                data = gzip.decompress(data)
        text = data.decode("utf-8", "replace")
        if reader and "Markdown Content:" not in text:
            # readers sometimes answer 200 with a warning page instead of content
            raise FetchError(f"{reader} returned no content: {text[:160]}")
        return text

    def get_via_reader(self, url: str, retries: int | None = None, timeout: int | None = None) -> str:
        """URL -> Markdown: r.jina.ai first, then markdown.new (same Title/URL Source/Markdown Content shape)."""
        retries = self.retries if retries is None else retries
        timeout = self.timeout if timeout is None else timeout
        bare = bare_url(url)
        errors = []
        for name, prefix in READERS:
            try:
                return self._retry(lambda: self._plain_once(prefix + bare, timeout, reader=name),
                                   retries, name)
            except FetchError as e:
                errors.append(str(e))
                print(f"  [warn] reader {name} failed, trying next: {e}", file=sys.stderr)
        raise FetchError(f"fetch failed {bare}: " + "; ".join(errors))

    def resolve_ip(self, host: str) -> str:
        """Resolve the real IP over DoH (local proxies in fake-ip mode hand out 198.18.x)."""
        if host in self._ip_cache:
            return self._ip_cache[host]
        req = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A",
                                     headers={"Accept": "application/dns-json", "User-Agent": self.ua})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        ips = [a["data"] for a in data.get("Answer", []) if a.get("type") == 1]
        if not ips:
            raise FetchError(f"DoH lookup failed: {host}")
        self._ip_cache[host] = ips[0]
        return ips[0]

    def _direct_once(self, url: str, timeout: int) -> str:
        """Bypass the local proxy: connect to the real IP while keeping SNI/Host as the domain.

        Equivalent to `curl --noproxy '*' --resolve host:443:ip`. The instance's
        `_create_connection` must be patched; patching socket.create_connection does not
        work because HTTPConnection bound the original function at class definition.
        """
        parts = urllib.parse.urlsplit(url)
        ip = self.resolve_ip(parts.hostname)
        path = parts.path + (("?" + parts.query) if parts.query else "")
        conn = http.client.HTTPSConnection(parts.hostname, port=parts.port or 443, timeout=timeout)
        real_connect = socket.create_connection
        conn._create_connection = lambda addr, *a, **k: real_connect((ip, addr[1]), *a, **k)
        try:
            conn.request("GET", path or "/", headers={**self.headers(), "Accept-Encoding": "identity"})
            resp = conn.getresponse()
            data = resp.read()
            if resp.getheader("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            return data.decode("utf-8", "replace")
        finally:
            conn.close()

    def head_html(self, url: str, max_bytes: int = 512 * 1024) -> str | None:
        """Read only the first `max_bytes` of a page (date metadata lives in <head>). None on network error."""
        try:
            req = urllib.request.Request(url, headers=self.headers())
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = r.read(max_bytes)
                if (r.headers.get("Content-Encoding") or "") == "gzip":
                    data = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data)
            return data.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"  [probe] fetch failed {url}: {e}", file=sys.stderr)
            return None

    def get_bytes(self, url: str, timeout: int = 45, accept: str = "*/*") -> tuple[bytes, str | None]:
        headers = {"User-Agent": self.ua, "Accept": accept}
        if url.startswith(READERS[0][1]) and os.environ.get("JINA_API_KEY"):
            headers["Authorization"] = f"Bearer {os.environ['JINA_API_KEY'].strip()}"
            headers["Accept"] = "text/plain"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                return r.read(), None
        except Exception as e:  # noqa: BLE001
            return b"", f"{type(e).__name__}: {e}"
