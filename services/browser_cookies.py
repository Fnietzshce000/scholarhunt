import threading
import time
from dataclasses import dataclass
from typing import Iterable, List
from urllib.parse import urlparse

from requests.cookies import RequestsCookieJar

try:
    import browser_cookie3
except ImportError:
    browser_cookie3 = None


@dataclass(frozen=True)
class CookieFetchResult:
    jar: RequestsCookieJar
    browsers: tuple[str, ...]
    cookie_count: int

    @property
    def found(self) -> bool:
        return self.cookie_count > 0


class BrowserCookieBridge:
    """Loads browser cookies for a target URL and caches them briefly."""

    def __init__(self, browsers: Iterable[str], cache_ttl_seconds: int = 900):
        self.browsers = tuple(dict.fromkeys(browser for browser in browsers if browser))
        self.cache_ttl_seconds = max(0, int(cache_ttl_seconds))
        self._cache = {}
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return browser_cookie3 is not None

    def load_for_url(self, url: str) -> CookieFetchResult:
        host = self._extract_host(url)
        if not host or not self.available:
            return CookieFetchResult(RequestsCookieJar(), tuple(), 0)

        now = time.time()
        with self._lock:
            cached = self._cache.get(host)
            if cached and now - cached["created_at"] < self.cache_ttl_seconds:
                return self._clone_result(cached["result"])

        result = self._load_from_browsers(host)
        if result.found:
            with self._lock:
                self._cache[host] = {
                    "created_at": now,
                    "result": result,
                }
        return self._clone_result(result)

    def _load_from_browsers(self, host: str) -> CookieFetchResult:
        merged = RequestsCookieJar()
        used_browsers: List[str] = []

        for browser_name in self.browsers:
            loader = getattr(browser_cookie3, browser_name, None)
            if loader is None:
                continue

            for candidate in self._domain_candidates(host):
                try:
                    jar = loader(domain_name=candidate)
                except Exception:
                    continue

                added = self._merge_jars(merged, jar)
                if added:
                    used_browsers.append(browser_name)
                    break

        return CookieFetchResult(
            jar=merged,
            browsers=tuple(used_browsers),
            cookie_count=len(merged),
        )

    @staticmethod
    def _extract_host(url: str) -> str:
        try:
            parsed = urlparse(url)
        except Exception:
            return ""
        return (parsed.hostname or "").lower().strip(".")

    @staticmethod
    def _merge_jars(target: RequestsCookieJar, source) -> int:
        added = 0
        if not source:
            return added

        for cookie in source:
            target.set_cookie(cookie)
            added += 1
        return added

    @staticmethod
    def _clone_result(result: CookieFetchResult) -> CookieFetchResult:
        cloned = RequestsCookieJar()
        for cookie in result.jar:
            cloned.set_cookie(cookie)
        return CookieFetchResult(
            jar=cloned,
            browsers=result.browsers,
            cookie_count=result.cookie_count,
        )

    @staticmethod
    def _domain_candidates(host: str) -> List[str]:
        parts = [part for part in host.split(".") if part]
        candidates = [host]

        if host.startswith("www.") and len(host) > 4:
            candidates.append(host[4:])

        if len(parts) >= 2:
            candidates.append(".".join(parts[-2:]))

        if len(parts) >= 3:
            candidates.append(".".join(parts[-3:]))

        # Preserve order while removing duplicates.
        return list(dict.fromkeys(candidate for candidate in candidates if candidate))
