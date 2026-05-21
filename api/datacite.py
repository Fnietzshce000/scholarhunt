import re
from typing import List

import requests

from .base import BaseSearchAPI, Paper


class DataCiteAPI(BaseSearchAPI):
    """DataCite public DOI metadata search."""

    name = "DataCite"
    BASE_URL = "https://api.datacite.org/dois"

    def search(
        self,
        query: str,
        max_results: int = 10,
        year_from: int = None,
        year_to: int = None,
        **kwargs,
    ) -> List[Paper]:
        papers = []
        try:
            params = {
                "query": query,
                "resource-type-id": "text",
                "page[size]": min(max_results, 100),
                "sort": "relevance",
            }
            if year_from and year_to and year_to - year_from <= 9:
                params["published"] = ",".join(str(year) for year in range(year_from, year_to + 1))
            elif year_from and year_to:
                params["query"] = f"{query} published:[{year_from} TO {year_to}]"
            elif year_from:
                params["query"] = f"{query} published:[{year_from} TO *]"
            elif year_to:
                params["query"] = f"{query} published:[* TO {year_to}]"

            response = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
                timeout=8,
            )
            if response.status_code != 200:
                return []

            payload = response.json()
            for item in payload.get("data", []):
                attributes = item.get("attributes") or {}
                title = self._first_title(attributes)
                if not title:
                    continue

                year = self._parse_year(attributes.get("publicationYear"))
                if year_from and year and year < year_from:
                    continue
                if year_to and year and year > year_to:
                    continue

                url = attributes.get("url") or attributes.get("landingPage")
                content_url = self._first_content_url(attributes)
                pdf_url = content_url if self._looks_like_pdf(content_url) else None

                papers.append(
                    Paper(
                        title=title,
                        authors=self._authors(attributes),
                        year=year,
                        abstract=self._abstract(attributes),
                        doi=attributes.get("doi") or item.get("id"),
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url or (f"https://doi.org/{attributes.get('doi')}" if attributes.get("doi") else None),
                        citation_count=attributes.get("citationCount"),
                        journal=attributes.get("publisher") or "DataCite",
                        open_access=bool(pdf_url),
                    )
                )
        except Exception:
            return papers
        return papers

    @staticmethod
    def _first_title(attributes: dict) -> str:
        titles = attributes.get("titles") or []
        if not titles:
            return ""
        first = titles[0]
        if isinstance(first, dict):
            return str(first.get("title") or "").strip()
        return str(first).strip()

    @staticmethod
    def _authors(attributes: dict) -> List[str]:
        names = []
        for creator in attributes.get("creators") or []:
            if not isinstance(creator, dict):
                continue
            name = creator.get("name")
            if not name:
                given = creator.get("givenName") or ""
                family = creator.get("familyName") or ""
                name = f"{given} {family}".strip()
            if name:
                names.append(name)
        return names

    @staticmethod
    def _abstract(attributes: dict) -> str:
        for description in attributes.get("descriptions") or []:
            if not isinstance(description, dict):
                continue
            if description.get("descriptionType") not in {"Abstract", "Other", None}:
                continue
            text = re.sub(r"<[^>]+>", "", str(description.get("description") or ""))
            if text:
                return text[:800]
        return ""

    @staticmethod
    def _first_content_url(attributes: dict) -> str:
        content = attributes.get("contentUrl") or attributes.get("contentURL") or []
        if isinstance(content, str):
            return content
        if isinstance(content, list) and content:
            return str(content[0])
        return ""

    @staticmethod
    def _parse_year(value):
        if value in (None, ""):
            return None
        try:
            return int(str(value)[:4])
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _looks_like_pdf(url: str) -> bool:
        lowered = (url or "").lower()
        return lowered.endswith(".pdf") or ".pdf?" in lowered or "/pdf/" in lowered
