from typing import List

import requests

import config
from api.base import BaseSearchAPI, Paper


class GoogleBooksAPI(BaseSearchAPI):
    """Google Books public Volumes API for books and public-domain PDFs."""

    name = "Google Books"
    BASE_URL = "https://www.googleapis.com/books/v1/volumes"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        params = {
            "q": query,
            "maxResults": min(max_results, 40),
            "printType": "books",
            "orderBy": "relevance",
            "projection": "lite",
        }
        if config.GOOGLE_BOOKS_API_KEY:
            params["key"] = config.GOOGLE_BOOKS_API_KEY

        try:
            response = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            response.raise_for_status()

            papers = []
            for item in response.json().get("items", []):
                info = item.get("volumeInfo") or {}
                access = item.get("accessInfo") or {}
                title = info.get("title") or ""
                if not title:
                    continue

                year = self._parse_year(info.get("publishedDate"))
                if year_from and year and year < year_from:
                    continue
                if year_to and year and year > year_to:
                    continue

                pdf_url = self._pdf_download_link(access)
                viewability = str(access.get("viewability") or "").upper()
                is_open = bool(pdf_url) or viewability in {"ALL_PAGES", "FULL_PUBLIC_DOMAIN"}

                papers.append(
                    Paper(
                        title=title,
                        authors=info.get("authors") or [],
                        year=year,
                        abstract=(info.get("description") or "")[:900],
                        doi=None,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=info.get("canonicalVolumeLink") or info.get("infoLink"),
                        citation_count=None,
                        journal=info.get("publisher") or "Google Books",
                        open_access=is_open,
                        is_book=True,
                    )
                )

            return papers
        except Exception:
            return []

    @staticmethod
    def _parse_year(value):
        if not value:
            return None
        try:
            return int(str(value)[:4])
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _pdf_download_link(access: dict) -> str:
        pdf_info = access.get("pdf") or {}
        if not isinstance(pdf_info, dict):
            return ""
        if not pdf_info.get("isAvailable"):
            return ""
        return pdf_info.get("downloadLink") or ""
