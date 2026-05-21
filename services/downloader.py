import concurrent.futures
import html
import json
import os
import re
import threading
from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional
from urllib.parse import urljoin, urlparse

import requests

from api.base import Paper
import config
from services.browser_cookies import BrowserCookieBridge
from services.download_profiles import infer_download_strategy
from services.pdf_resolver import PDFResolver

try:
    import cloudscraper
except ImportError:
    cloudscraper = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


ANTI_BOT_MARKERS = (
    "access denied",
    "attention required",
    "bot challenge",
    "captcha",
    "cf-browser-verification",
    "cf-chl",
    "cloudflare",
    "ddos protection",
    "just a moment",
    "prove you are human",
    "security check",
    "verify you are human",
)

ACCESS_GATE_MARKERS = (
    "institutional access",
    "purchase access",
    "sign in to your account",
    "log in",
    "subscribe to this journal",
)

LANDING_PAGE_LINK_RE = re.compile(
    r"""(?:href|src|data-pdf-url|data-download-url|data-url)\s*=\s*["']([^"'#]+)["']""",
    re.IGNORECASE,
)


@dataclass
class DownloadResult:
    success: bool = False
    status: str = "failed"
    reason: str = ""
    method: str = ""
    filepath: str = ""
    strategy: str = "auto"
    blocked: bool = False
    url_used: str = ""
    recoverable: bool = False
    next_action: str = ""

    def to_progress_dict(self) -> dict:
        return asdict(self)


class DownloadManager:
    """Manages bulk PDF downloads with progress tracking."""

    def __init__(self):
        self._progress: Dict[str, dict] = {}
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self.cookie_bridge = BrowserCookieBridge(
            browsers=config.BROWSER_COOKIE_BROWSERS if config.ENABLE_BROWSER_COOKIE_BRIDGE else (),
            cache_ttl_seconds=config.BROWSER_COOKIE_CACHE_TTL_SECONDS,
        )
        self.pdf_resolver = PDFResolver()

    @staticmethod
    def _build_http_client():
        if cloudscraper is not None:
            return cloudscraper.create_scraper(
                browser={"browser": "chrome", "platform": "windows", "desktop": True}
            )
        return requests.Session()

    def download_papers(
        self,
        papers: List[Paper],
        download_dir: str = None,
        on_progress: Callable = None,
    ) -> Dict[str, str]:
        download_dir = download_dir or config.DOWNLOAD_DIR
        os.makedirs(download_dir, exist_ok=True)
        self._cancel.clear()

        downloadable = [paper for paper in papers if paper.can_download]
        total = len(downloadable)

        with self._lock:
            self._progress = {
                "total": total,
                "completed": 0,
                "failed": 0,
                "current": "",
                "status": "downloading",
                "results": {},
                "summary": {},
                "needs_attention": 0,
            }

        results: Dict[str, str] = {}

        with concurrent.futures.ThreadPoolExecutor(max_workers=config.MAX_CONCURRENT_DOWNLOADS) as executor:
            futures = {}
            for paper in downloadable:
                if self._cancel.is_set():
                    break
                futures[executor.submit(self._download_single, paper, download_dir)] = paper

            for future in concurrent.futures.as_completed(futures):
                paper = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = DownloadResult(
                        success=False,
                        status="failed",
                        reason=str(exc),
                        method="internal_error",
                        strategy=paper.download_strategy,
                    )

                result = self._attach_recovery_advice(result)
                paper.download_status = result.status
                paper.download_reason = result.reason

                with self._lock:
                    self._progress["results"][paper.title] = result.to_progress_dict()
                    self._progress["summary"][result.status] = self._progress["summary"].get(result.status, 0) + 1
                    if result.success:
                        self._progress["completed"] += 1
                    else:
                        self._progress["failed"] += 1
                    if result.recoverable:
                        self._progress["needs_attention"] = self._progress.get("needs_attention", 0) + 1

                if result.success and result.filepath:
                    results[paper.title] = result.filepath

                if on_progress:
                    on_progress(self.get_progress())

        with self._lock:
            self._progress["current"] = ""
            self._progress["status"] = "cancelled" if self._cancel.is_set() else "done"

        return results

    def _download_single(self, paper: Paper, download_dir: str) -> DownloadResult:
        if self._cancel.is_set():
            return DownloadResult(status="cancelled", reason="Indirme iptal edildi", strategy=paper.download_strategy)

        strategy = paper.download_strategy or infer_download_strategy(paper.pdf_url, paper.url, paper.source)
        filepath = os.path.join(download_dir, paper.safe_filename)
        target_pdf_url = paper.pdf_url or ""
        headers = self._build_headers(paper)
        last_result = DownloadResult(status="failed", reason="Indirme baslatilamadi", strategy=strategy)

        with self._lock:
            self._progress["current"] = paper.title[:80]

        if not paper.can_download:
            return DownloadResult(
                success=False,
                status="no_candidate",
                reason=paper.download_reason or "Indirilebilir bir PDF adayi yok",
                strategy=strategy,
            )

        if os.path.exists(filepath) and self._validate_downloaded_file(filepath):
            return self._success_result(
                paper=paper,
                filepath=filepath,
                strategy=strategy,
                method="already_present",
                status="already_present",
                reason="Dosya zaten mevcut",
                url_used=target_pdf_url or (paper.url or ""),
            )

        if not target_pdf_url:
            resolution = self.pdf_resolver.resolve_for_download(paper)
            if resolution.found:
                self.pdf_resolver.apply(paper, resolution)
                target_pdf_url = resolution.pdf_url
                strategy = infer_download_strategy(paper.pdf_url, paper.url, paper.source)
                paper.download_strategy = strategy
                last_result = DownloadResult(
                    status="resolved",
                    reason=resolution.reason,
                    method=resolution.method,
                    strategy=strategy,
                    url_used=target_pdf_url,
                )

        if not target_pdf_url and paper.url and strategy == "landing_page":
            resolved_url, resolved_result = self._resolve_pdf_candidate_url(
                page_url=paper.url,
                headers=headers,
                strategy=strategy,
                method="landing_page_probe",
            )
            if resolved_url:
                target_pdf_url = resolved_url
                paper.pdf_url = resolved_url
                paper.pdf_status = "likely_pdf"
            elif resolved_result is not None:
                last_result = resolved_result

        if target_pdf_url:
            last_result = self._attempt_http_download(
                target_url=target_pdf_url,
                referer=paper.url or target_pdf_url,
                filepath=filepath,
                headers=headers,
                strategy=strategy,
                method="http_direct",
            )
            if last_result.success:
                return self._success_result(
                    paper=paper,
                    filepath=filepath,
                    strategy=strategy,
                    method=last_result.method,
                    reason="PDF indirildi",
                    url_used=target_pdf_url,
                )
            if paper.url and strategy in {"landing_page", "manual_browser"}:
                resolved_url, resolved_result = self._resolve_pdf_candidate_url(
                    page_url=paper.url,
                    headers=headers,
                    strategy=strategy,
                    method="landing_page_retry",
                )
                if resolved_url and resolved_url != target_pdf_url:
                    target_pdf_url = resolved_url
                    paper.pdf_url = resolved_url
                    paper.pdf_status = "likely_pdf"
                    retry_result = self._attempt_http_download(
                        target_url=target_pdf_url,
                        referer=paper.url or target_pdf_url,
                        filepath=filepath,
                        headers=headers,
                        strategy=strategy,
                        method="http_resolved_landing_page",
                    )
                    if retry_result.success:
                        return self._success_result(
                            paper=paper,
                            filepath=filepath,
                            strategy=strategy,
                            method=retry_result.method,
                            reason="Makale sayfasindan PDF cozuldu",
                            url_used=target_pdf_url,
                        )
                    if retry_result.reason:
                        last_result = retry_result
                elif resolved_result is not None and resolved_result.reason:
                    last_result = resolved_result

            if self._should_try_cookie_bridge(strategy, last_result):
                if not target_pdf_url and paper.url and strategy == "landing_page":
                    resolved_url, resolved_result = self._resolve_pdf_candidate_with_browser_cookies(
                        paper=paper,
                        headers=headers,
                        strategy=strategy,
                    )
                    if resolved_url:
                        target_pdf_url = resolved_url
                        paper.pdf_url = resolved_url
                        paper.pdf_status = "likely_pdf"
                    elif resolved_result is not None and resolved_result.reason:
                        last_result = resolved_result

                cookie_result = self._attempt_with_browser_cookies(
                    paper=paper,
                    filepath=filepath,
                    headers=headers,
                    strategy=strategy,
                )
                if cookie_result.success:
                    return self._success_result(
                        paper=paper,
                        filepath=filepath,
                        strategy=strategy,
                        method=cookie_result.method,
                        reason="Tarayici oturumu ile indirildi",
                        url_used=target_pdf_url,
                    )
                if cookie_result.reason:
                    last_result = cookie_result

        if self._should_try_browser_fallback(strategy, last_result, paper):
            browser_result = self._fallback_playwright_download(
                paper=paper,
                filepath=filepath,
                strategy=strategy,
                headed=False,
            )
            if browser_result.success:
                return self._success_result(
                    paper=paper,
                    filepath=filepath,
                    strategy=strategy,
                    method=browser_result.method,
                    reason="Tarayici otomasyonu ile indirildi",
                    url_used=browser_result.url_used,
                )
            if browser_result.reason:
                last_result = browser_result

        if config.ENABLE_HEADFUL_BROWSER_FALLBACK and self._should_try_headed_browser(strategy, last_result):
            print(f"[Download] Opening visible browser for manual verification: {paper.title[:40]}")
            headed_result = self._fallback_playwright_download(
                paper=paper,
                filepath=filepath,
                strategy=strategy,
                headed=True,
            )
            if headed_result.success:
                return self._success_result(
                    paper=paper,
                    filepath=filepath,
                    strategy=strategy,
                    method=headed_result.method,
                    reason="Kullanici dogrulamasi ile indirildi",
                    url_used=headed_result.url_used,
                )
            if headed_result.reason:
                last_result = headed_result

        self._cleanup_file(filepath)
        return last_result

    @staticmethod
    def _build_headers(paper: Paper) -> dict:
        return {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "application/pdf,application/octet-stream,*/*",
            "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
            "Referer": paper.url or paper.pdf_url or "",
        }

    def _attempt_with_browser_cookies(
        self,
        paper: Paper,
        filepath: str,
        headers: dict,
        strategy: str,
    ) -> DownloadResult:
        cookie_result = self.cookie_bridge.load_for_url(paper.pdf_url or paper.url or "")
        if not cookie_result.found:
            return DownloadResult(
                success=False,
                status="cookie_missing",
                reason="Tarayici oturumu bulunamadi",
                method="browser_cookie_lookup",
                strategy=strategy,
                url_used=paper.pdf_url or paper.url or "",
            )

        browser_list = ", ".join(cookie_result.browsers)
        print(f"[Download] Retrying with browser session for {paper.title[:40]} ({browser_list})")

        target_url = paper.pdf_url or paper.url or ""
        method = "http_browser_cookie"
        if not paper.pdf_url and paper.url and strategy == "landing_page":
            resolved_url, resolved_result = self._resolve_pdf_candidate_url(
                page_url=paper.url,
                headers=headers,
                strategy=strategy,
                method="landing_page_browser_cookie",
                cookies=cookie_result.jar,
            )
            if resolved_url:
                target_url = resolved_url
                paper.pdf_url = resolved_url
                paper.pdf_status = "likely_pdf"
                method = "http_browser_cookie_resolved"
            elif resolved_result is not None:
                return resolved_result

        return self._attempt_http_download(
            target_url=target_url,
            referer=paper.url or paper.pdf_url or "",
            filepath=filepath,
            headers=headers,
            strategy=strategy,
            method=method,
            cookies=cookie_result.jar,
        )

    def _resolve_pdf_candidate_with_browser_cookies(
        self,
        paper: Paper,
        headers: dict,
        strategy: str,
    ) -> tuple[str, Optional[DownloadResult]]:
        cookie_result = self.cookie_bridge.load_for_url(paper.url or paper.pdf_url or "")
        if not cookie_result.found:
            return "", DownloadResult(
                success=False,
                status="cookie_missing",
                reason="Tarayici oturumu bulunamadi",
                method="landing_page_browser_cookie",
                strategy=strategy,
                url_used=paper.url or paper.pdf_url or "",
            )

        return self._resolve_pdf_candidate_url(
            page_url=paper.url or paper.pdf_url or "",
            headers=headers,
            strategy=strategy,
            method="landing_page_browser_cookie",
            cookies=cookie_result.jar,
        )

    def _resolve_pdf_candidate_url(
        self,
        page_url: str,
        headers: dict,
        strategy: str,
        method: str,
        cookies=None,
    ) -> tuple[str, Optional[DownloadResult]]:
        if not page_url:
            return "", None

        client = self._build_http_client()
        response = None
        request_headers = dict(headers)
        request_headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        request_headers["Referer"] = page_url
        if cookies is not None:
            client.cookies.update(cookies)

        try:
            response = client.get(
                page_url,
                headers=request_headers,
                timeout=30,
                allow_redirects=True,
            )
            preview_text = response.text[:12000] if getattr(response, "text", None) else ""
            gating_result = self._detect_access_gate(response, preview_text)
            if gating_result:
                return "", DownloadResult(
                    success=False,
                    status=gating_result["status"],
                    reason=gating_result["reason"],
                    method=method,
                    strategy=strategy,
                    blocked=gating_result["status"] == "blocked_by_bot_check",
                    url_used=page_url,
                )

            if "pdf" in str(response.headers.get("Content-Type", "")).lower():
                return response.url or page_url, None

            candidate = self._extract_pdf_candidate(preview_text, response.url or page_url)
            if candidate:
                return candidate, None

            return "", DownloadResult(
                success=False,
                status="no_candidate",
                reason="Makale sayfasinda PDF baglantisi bulunamadi",
                method=method,
                strategy=strategy,
                url_used=response.url or page_url,
            )
        except requests.exceptions.RequestException as exc:
            return "", DownloadResult(
                success=False,
                status="failed",
                reason=str(exc),
                method=method,
                strategy=strategy,
                url_used=page_url,
            )
        finally:
            if response is not None:
                response.close()
            client.close()

    @staticmethod
    def _extract_pdf_candidate(page_html: str, base_url: str) -> str:
        if not page_html:
            return ""

        base_host = (urlparse(base_url).hostname or "").lower()
        candidates = []
        for raw_value in LANDING_PAGE_LINK_RE.findall(page_html):
            absolute = urljoin(base_url, html.unescape(raw_value.strip()))
            score = DownloadManager._score_pdf_candidate(absolute, base_host)
            if score > 0:
                candidates.append((score, absolute))

        if not candidates:
            return ""

        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    @staticmethod
    def _score_pdf_candidate(candidate_url: str, base_host: str) -> int:
        lowered = candidate_url.lower()
        if lowered.startswith(("javascript:", "mailto:")):
            return -10
        if any(marker in lowered for marker in (".png", ".jpg", ".jpeg", ".gif", ".svg")):
            return -10

        score = 0
        if lowered.endswith(".pdf"):
            score += 8
        if ".pdf?" in lowered:
            score += 7
        if any(marker in lowered for marker in ("/pdf", "/content/pdf", "/download", "/fulltext", "/epdf")):
            score += 5
        if any(marker in lowered for marker in ("supplement", "figure", "references", "citation")):
            score -= 3

        candidate_host = (urlparse(candidate_url).hostname or "").lower()
        if candidate_host and candidate_host == base_host:
            score += 2
        if candidate_host and base_host and candidate_host.endswith(f".{base_host}"):
            score += 1

        return score

    def _attempt_http_download(
        self,
        target_url: str,
        referer: str,
        filepath: str,
        headers: dict,
        strategy: str,
        method: str,
        cookies=None,
    ) -> DownloadResult:
        if not target_url:
            return DownloadResult(
                success=False,
                status="no_candidate",
                reason="Hedef URL bulunamadi",
                method=method,
                strategy=strategy,
            )

        client = self._build_http_client()
        response = None
        preview_bytes = bytearray()
        request_headers = dict(headers)
        request_headers["Referer"] = referer
        if cookies is not None:
            client.cookies.update(cookies)

        try:
            if self._cancel.is_set():
                return DownloadResult(
                    success=False,
                    status="cancelled",
                    reason="Indirme iptal edildi",
                    method=method,
                    strategy=strategy,
                    url_used=target_url,
                )

            response = client.get(
                target_url,
                headers=request_headers,
                timeout=45,
                stream=True,
                allow_redirects=True,
            )

            gating_result = self._detect_access_gate(response)
            if gating_result:
                self._cleanup_file(filepath)
                return DownloadResult(
                    success=False,
                    status=gating_result["status"],
                    reason=gating_result["reason"],
                    method=method,
                    strategy=strategy,
                    blocked=gating_result["status"] == "blocked_by_bot_check",
                    url_used=target_url,
                )

            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "")
            first_bytes = b""

            with open(filepath, "wb") as handle:
                for chunk in response.iter_content(chunk_size=8192):
                    if self._cancel.is_set():
                        self._cleanup_file(filepath)
                        return DownloadResult(
                            success=False,
                            status="cancelled",
                            reason="Indirme iptal edildi",
                            method=method,
                            strategy=strategy,
                            url_used=target_url,
                        )

                    if not chunk:
                        continue
                    if len(preview_bytes) < 4096:
                        preview_bytes.extend(chunk[: 4096 - len(preview_bytes)])
                    if not first_bytes:
                        first_bytes = chunk[:5]
                    handle.write(chunk)

            preview_text = preview_bytes.decode("utf-8", errors="ignore")
            gating_result = self._detect_access_gate(response, preview_text)
            if gating_result:
                self._cleanup_file(filepath)
                return DownloadResult(
                    success=False,
                    status=gating_result["status"],
                    reason=gating_result["reason"],
                    method=method,
                    strategy=strategy,
                    blocked=gating_result["status"] == "blocked_by_bot_check",
                    url_used=target_url,
                )

            valid, reason = self._validate_downloaded_file(filepath, content_type=content_type, first_bytes=first_bytes)
            if not valid:
                self._cleanup_file(filepath)
                return DownloadResult(
                    success=False,
                    status="no_real_pdf",
                    reason=reason,
                    method=method,
                    strategy=strategy,
                    url_used=target_url,
                )

            return DownloadResult(
                success=True,
                status="downloaded",
                reason="PDF indirildi",
                method=method,
                filepath=filepath,
                strategy=strategy,
                url_used=target_url,
            )
        except requests.exceptions.Timeout:
            self._cleanup_file(filepath)
            return DownloadResult(
                success=False,
                status="timed_out",
                reason="Sunucu zaman asimina ugradi",
                method=method,
                strategy=strategy,
                url_used=target_url,
            )
        except requests.exceptions.RequestException as exc:
            self._cleanup_file(filepath)
            response = getattr(exc, "response", response)
            gating_result = self._detect_access_gate(response)
            if gating_result:
                return DownloadResult(
                    success=False,
                    status=gating_result["status"],
                    reason=gating_result["reason"],
                    method=method,
                    strategy=strategy,
                    blocked=gating_result["status"] == "blocked_by_bot_check",
                    url_used=target_url,
                )

            return DownloadResult(
                success=False,
                status="failed",
                reason=str(exc),
                method=method,
                strategy=strategy,
                url_used=target_url,
            )
        finally:
            if response is not None:
                response.close()
            client.close()

    @staticmethod
    def _detect_access_gate(response, preview_text: str = "") -> Optional[dict]:
        if response is None:
            return None

        status_code = getattr(response, "status_code", 0) or 0
        if status_code in {403, 429, 503}:
            return {"status": "blocked_by_bot_check", "reason": f"HTTP {status_code} bot korumasi"}
        if status_code in {401, 402}:
            return {"status": "login_required", "reason": f"HTTP {status_code} erisim kisitli"}

        content_type = str(response.headers.get("Content-Type", "")).lower()
        headers_blob = " ".join(f"{key}:{value}" for key, value in response.headers.items()).lower()
        haystack = " ".join(
            part
            for part in (
                content_type,
                headers_blob,
                preview_text.lower(),
                str(getattr(response, "url", "")).lower(),
            )
            if part
        )

        if "html" not in content_type and "xhtml" not in content_type and not preview_text:
            return None

        for marker in ANTI_BOT_MARKERS:
            if marker in haystack:
                return {"status": "blocked_by_bot_check", "reason": f"Bot challenge tespit edildi ({marker})"}

        for marker in ACCESS_GATE_MARKERS:
            if marker in haystack:
                return {"status": "login_required", "reason": f"Giris veya abonelik gerekiyor ({marker})"}

        return None

    def _fallback_playwright_download(
        self,
        paper: Paper,
        filepath: str,
        strategy: str,
        headed: bool,
    ) -> DownloadResult:
        wait_seconds = config.HEADFUL_BROWSER_WAIT_SECONDS if headed else 8
        target_url = self._browser_target_url(paper, strategy, headed)

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = self._launch_playwright_browser(playwright, headed=headed)
                context = browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    ),
                    accept_downloads=True,
                    ignore_https_errors=True,
                )
                page = context.new_page()
                download_info = [None]

                def handle_download(download):
                    download_info[0] = download

                page.on("download", handle_download)

                try:
                    response = page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
                except Exception as exc:
                    browser.close()
                    return DownloadResult(
                        success=False,
                        status="browser_failed",
                        reason=f"Tarayici acilamadi: {exc}",
                        method="playwright_headed" if headed else "playwright_headless",
                        strategy=strategy,
                        url_used=target_url,
                    )

                if self._cancel.is_set():
                    browser.close()
                    self._cleanup_file(filepath)
                    return DownloadResult(
                        success=False,
                        status="cancelled",
                        reason="Indirme iptal edildi",
                        method="playwright_headed" if headed else "playwright_headless",
                        strategy=strategy,
                        url_used=target_url,
                    )

                if headed:
                    print(
                        f"[Download] Browser opened for {paper.title[:40]}. "
                        f"Solve any challenge within {wait_seconds} seconds."
                    )
                page.wait_for_timeout(wait_seconds * 1000)

                if headed and not download_info[0] and paper.pdf_url and target_url != paper.pdf_url:
                    try:
                        response = page.goto(paper.pdf_url, wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(5000)
                    except Exception as exc:
                        print(f"Playwright PDF retry error: {exc}")

                if download_info[0]:
                    download_info[0].save_as(filepath)
                    browser.close()
                    valid, reason = self._validate_downloaded_file(filepath)
                    if valid:
                        return DownloadResult(
                            success=True,
                            status="downloaded",
                            reason="Tarayici indirmesi tamamlandi",
                            method="playwright_headed" if headed else "playwright_headless",
                            filepath=filepath,
                            strategy=strategy,
                            url_used=target_url,
                        )
                    self._cleanup_file(filepath)
                    return DownloadResult(
                        success=False,
                        status="no_real_pdf",
                        reason=reason,
                        method="playwright_headed" if headed else "playwright_headless",
                        strategy=strategy,
                        url_used=target_url,
                    )

                if response and "pdf" in response.headers.get("content-type", "").lower():
                    try:
                        pdf_bytes = response.body()
                        with open(filepath, "wb") as handle:
                            handle.write(pdf_bytes)
                        browser.close()
                        valid, reason = self._validate_downloaded_file(filepath)
                        if valid:
                            return DownloadResult(
                                success=True,
                                status="downloaded",
                                reason="Tarayici PDF cevabi kaydedildi",
                                method="playwright_headed" if headed else "playwright_headless",
                                filepath=filepath,
                                strategy=strategy,
                                url_used=target_url,
                            )
                        self._cleanup_file(filepath)
                        return DownloadResult(
                            success=False,
                            status="no_real_pdf",
                            reason=reason,
                            method="playwright_headed" if headed else "playwright_headless",
                            strategy=strategy,
                            url_used=target_url,
                        )
                    except Exception as exc:
                        self._cleanup_file(filepath)
                        browser.close()
                        return DownloadResult(
                            success=False,
                            status="browser_failed",
                            reason=str(exc),
                            method="playwright_headed" if headed else "playwright_headless",
                            strategy=strategy,
                            url_used=target_url,
                        )

                browser.close()
                return DownloadResult(
                    success=False,
                    status="browser_required",
                    reason="Tarayici akisi PDF uretmedi",
                    method="playwright_headed" if headed else "playwright_headless",
                    strategy=strategy,
                    blocked=headed,
                    url_used=target_url,
                )
        except Exception as exc:
            return DownloadResult(
                success=False,
                status="browser_failed",
                reason=str(exc),
                method="playwright_headed" if headed else "playwright_headless",
                strategy=strategy,
                url_used=target_url,
            )

    @staticmethod
    def _browser_target_url(paper: Paper, strategy: str, headed: bool) -> str:
        if strategy in {"landing_page", "manual_browser"}:
            return paper.url or paper.pdf_url or ""
        if headed and paper.url:
            return paper.url
        return paper.pdf_url or paper.url or ""

    def _launch_playwright_browser(self, playwright, headed: bool):
        errors = []

        for channel in ("msedge", "chrome"):
            try:
                print(f"[Download] Trying Playwright channel: {channel}")
                return playwright.chromium.launch(
                    headless=not headed,
                    channel=channel,
                )
            except Exception as exc:
                errors.append(f"channel={channel}: {exc}")

        for executable_path in self._installed_browser_paths():
            try:
                print(f"[Download] Trying Playwright executable: {executable_path}")
                return playwright.chromium.launch(
                    headless=not headed,
                    executable_path=executable_path,
                )
            except Exception as exc:
                errors.append(f"executable={executable_path}: {exc}")

        try:
            print("[Download] Trying bundled Playwright browser")
            return playwright.chromium.launch(headless=not headed)
        except Exception as exc:
            errors.append(f"bundled: {exc}")

        raise RuntimeError(" | ".join(errors))

    @staticmethod
    def _installed_browser_paths() -> List[str]:
        candidates = [
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        known_suffixes = (
            os.path.join("Google", "Chrome", "Application", "chrome.exe"),
            os.path.join("Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join("BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
            os.path.join("Chromium", "Application", "chrome.exe"),
            os.path.join("Vivaldi", "Application", "vivaldi.exe"),
        )

        paths = []
        for base in candidates:
            if not base:
                continue
            for suffix in known_suffixes:
                path = os.path.join(base, suffix)
                if os.path.exists(path):
                    paths.append(path)

        return list(dict.fromkeys(paths))

    def _success_result(
        self,
        paper: Paper,
        filepath: str,
        strategy: str,
        method: str,
        reason: str,
        url_used: str,
        status: str = "downloaded",
    ) -> DownloadResult:
        self._write_sidecar_metadata(paper, filepath, strategy, method)
        return DownloadResult(
            success=True,
            status=status,
            reason=reason,
            method=method,
            filepath=filepath,
            strategy=strategy,
            url_used=url_used,
        )

    @staticmethod
    def _attach_recovery_advice(result: DownloadResult) -> DownloadResult:
        if result.success:
            return result

        advice = {
            "blocked_by_bot_check": "Tarayici dogrulamasi gerekiyor. Chrome/Edge'de kaynaga giris yapip tekrar deneyin veya manuel tarayici akisini kullanin.",
            "browser_required": "Kaynak otomatik indirmeye izin vermedi. Manuel tarayici ile acip dogrulamayi tamamlamak gerekebilir.",
            "login_required": "Kurum hesabi, VPN veya abonelik gerekiyor. Giris yaptiktan sonra ayni indirmeyi tekrar deneyin.",
            "cookie_missing": "Tarayici oturumu bulunamadi. Kaynaga Chrome/Edge uzerinden giris yapip tekrar deneyin.",
            "no_candidate": "PDF baglantisi bulunamadi. Makale sayfasini acip PDF/Full text linkini kontrol edin.",
            "no_real_pdf": "Sunucu PDF yerine HTML veya farkli dosya dondurdu. Alternatif acik erisim kopyasi denenmeli.",
            "timed_out": "Kaynak zaman asimina ugradi. Biraz sonra tekrar denemek genelde ise yarar.",
            "browser_failed": "Tarayici otomasyonu basarisiz oldu. Playwright/Chrome kurulumu veya gorunur tarayici akisi kontrol edilmeli.",
            "failed": "Kaynak istegi basarisiz oldu. URL, ag durumu veya kaynak erisimi kontrol edilmeli.",
        }
        next_action = advice.get(result.status, "")
        if next_action:
            result.recoverable = True
            result.next_action = next_action
        return result

    @staticmethod
    def _should_try_cookie_bridge(strategy: str, last_result: DownloadResult) -> bool:
        if not config.ENABLE_BROWSER_COOKIE_BRIDGE:
            return False
        if strategy in {"browser_cookie", "manual_browser", "landing_page"}:
            return True
        return last_result.blocked

    @staticmethod
    def _should_try_browser_fallback(strategy: str, last_result: DownloadResult, paper: Paper) -> bool:
        if strategy in {"landing_page", "manual_browser", "browser_cookie"}:
            return bool(paper.url or paper.pdf_url)
        return last_result.blocked

    @staticmethod
    def _should_try_headed_browser(strategy: str, last_result: DownloadResult) -> bool:
        return strategy in {"landing_page", "manual_browser", "browser_cookie"} or last_result.blocked

    def _validate_downloaded_file(
        self,
        filepath: str,
        content_type: str = "",
        first_bytes: bytes = b"",
    ) -> tuple[bool, str]:
        if not filepath or not os.path.exists(filepath):
            return False, "Dosya bulunamadi"

        try:
            file_size = os.path.getsize(filepath)
            if file_size < 1000:
                return False, f"Dosya cok kucuk ({file_size} bayt)"

            if not first_bytes:
                with open(filepath, "rb") as handle:
                    first_bytes = handle.read(5)

            lowered_type = (content_type or "").lower()
            if first_bytes != b"%PDF-" and "pdf" not in lowered_type and "octet" not in lowered_type:
                return False, f"PDF imzasi bulunamadi (type={content_type or 'unknown'})"

            if PdfReader is not None:
                try:
                    reader = PdfReader(filepath)
                    if len(reader.pages) == 0:
                        return False, "PDF acildi ama sayfa bulunamadi"
                except Exception as exc:
                    return False, f"PDF dogrulama hatasi: {exc}"

            return True, ""
        except OSError as exc:
            return False, str(exc)

    @staticmethod
    def _write_sidecar_metadata(paper: Paper, filepath: str, strategy: str, method: str):
        sidecar_path = f"{filepath}.json"
        payload = {
            "paper": paper.to_dict(),
            "download": {
                "strategy": strategy,
                "method": method,
                "saved_at": os.path.basename(filepath),
            },
        }
        try:
            with open(sidecar_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_progress(self) -> dict:
        with self._lock:
            return dict(self._progress)

    def cancel(self):
        self._cancel.set()
        with self._lock:
            self._progress["status"] = "cancelled"

    @staticmethod
    def _cleanup_file(filepath: str):
        try:
            if filepath and os.path.exists(filepath):
                os.remove(filepath)
        except OSError:
            pass
