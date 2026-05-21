import re
from typing import List

import requests

from api.base import BaseSearchAPI, Paper


class InternetArchiveTextsAPI(BaseSearchAPI):
    """Internet Archive Advanced Search for open texts and scanned books."""

    name = "Internet Archive"
    SEARCH_URL = "https://archive.org/advancedsearch.php"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        params = [
            ("q", f'({query}) AND mediatype:"texts"'),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "creator"),
            ("fl[]", "date"),
            ("fl[]", "description"),
            ("fl[]", "downloads"),
            ("fl[]", "collection"),
            ("fl[]", "subject"),
            ("rows", min(max(max_results * 3, 15), 30)),
            ("page", 1),
            ("output", "json"),
            ("sort[]", "downloads desc"),
        ]

        try:
            response = requests.get(
                self.SEARCH_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=(3, 6),
            )
            if response.status_code != 200:
                return []

            docs = response.json().get("response", {}).get("docs", [])
            papers = []
            for item in docs:
                identifier = str(item.get("identifier") or "").strip()
                title = self._first_text(item.get("title"))
                if not identifier or not title:
                    continue
                if not self._matches_query(item, query):
                    continue

                year = self._parse_year(item.get("date"))
                if year_from and year and year < year_from:
                    continue
                if year_to and year and year > year_to:
                    continue

                papers.append(
                    Paper(
                        title=title,
                        authors=self._authors(item.get("creator")),
                        year=year,
                        abstract=self._description(item.get("description")),
                        doi=None,
                        pdf_url="",
                        source=self.name,
                        url=f"https://archive.org/details/{identifier}",
                        citation_count=self._parse_int(item.get("downloads")),
                        journal=self._first_text(item.get("collection")) or "Internet Archive",
                        open_access=True,
                        is_book=True,
                    )
                )
                if len(papers) >= max_results:
                    break

            return papers
        except Exception:
            return []

    @staticmethod
    def _first_text(value) -> str:
        if isinstance(value, list):
            return str(value[0]).strip() if value else ""
        return str(value or "").strip()

    @staticmethod
    def _authors(value) -> List[str]:
        if isinstance(value, list):
            return [str(author).strip() for author in value if str(author).strip()]
        text = str(value or "").strip()
        if not text:
            return []
        return [part.strip() for part in re.split(r";|\band\b", text) if part.strip()][:8]

    @staticmethod
    def _description(value) -> str:
        text = InternetArchiveTextsAPI._first_text(value)
        text = re.sub(r"<[^>]+>", "", text)
        return text[:900]

    @staticmethod
    def _matches_query(item: dict, query: str) -> bool:
        terms = [term.lower() for term in query.split() if len(term) > 2]
        if not terms:
            return True

        haystack = " ".join(
            [
                InternetArchiveTextsAPI._first_text(item.get("title")),
                InternetArchiveTextsAPI._description(item.get("description")),
                InternetArchiveTextsAPI._first_text(item.get("subject")),
                InternetArchiveTextsAPI._first_text(item.get("collection")),
            ]
        ).lower()
        matches = sum(1 for term in terms if term in haystack)
        return matches >= max(1, min(len(terms), (len(terms) + 1) // 2))

    @staticmethod
    def _parse_year(value):
        match = re.search(r"(18|19|20)\d{2}", str(value or ""))
        if not match:
            return None
        try:
            return int(match.group(0))
        except ValueError:
            return None

    @staticmethod
    def _parse_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
