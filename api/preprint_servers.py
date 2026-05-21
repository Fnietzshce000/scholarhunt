from datetime import datetime, timedelta
from typing import List

import requests

from api.base import BaseSearchAPI, Paper


class _RxivAPI(BaseSearchAPI):
    """Shared client for bioRxiv and medRxiv public APIs."""

    name = "Rxiv"
    server = "biorxiv"
    host = "www.biorxiv.org"
    category_label = "preprint"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        start_date, end_date = self._date_window(year_from, year_to)
        papers = []
        cursor = 0
        max_pages = 2

        try:
            for _ in range(max_pages):
                url = f"https://api.biorxiv.org/details/{self.server}/{start_date}/{end_date}/{cursor}/json"
                response = requests.get(
                    url,
                    headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                    timeout=(3, 6),
                )
                if response.status_code != 200:
                    break

                collection = response.json().get("collection") or []
                if not collection:
                    break

                for item in collection:
                    paper = self._paper_from_item(item)
                    if not paper.title:
                        continue
                    if self._matches_query(paper, query):
                        papers.append(paper)
                    if len(papers) >= max_results:
                        return papers

                cursor += len(collection)
                if len(collection) < 100:
                    break

            return papers
        except Exception:
            return papers

    def _paper_from_item(self, item: dict) -> Paper:
        doi = str(item.get("doi") or "").strip()
        version = str(item.get("version") or "1").strip() or "1"
        title = str(item.get("title") or "").strip()
        date_text = item.get("date") or item.get("posted")
        year = self._parse_year(date_text)
        url = f"https://{self.host}/content/{doi}v{version}" if doi else ""
        pdf_url = f"{url}.full.pdf" if url else ""

        return Paper(
            title=title,
            authors=self._authors(item.get("authors")),
            year=year,
            abstract=str(item.get("abstract") or "")[:1200],
            doi=doi,
            pdf_url=pdf_url,
            source=self.name,
            url=url,
            citation_count=None,
            journal=self.name,
            open_access=bool(pdf_url),
        )

    @staticmethod
    def _date_window(year_from: int = None, year_to: int = None) -> tuple[str, str]:
        today = datetime.now().date()
        if year_from or year_to:
            start_year = year_from or max(1990, (year_to or today.year) - 2)
            end_year = year_to or today.year
            start = datetime(start_year, 1, 1).date()
            end = datetime(end_year, 12, 31).date()
            if end > today:
                end = today
            if (end - start).days > 365:
                start = end - timedelta(days=365)
            return start.isoformat(), end.isoformat()

        start = today - timedelta(days=365)
        return start.isoformat(), today.isoformat()

    @staticmethod
    def _matches_query(paper: Paper, query: str) -> bool:
        terms = [term.lower() for term in query.split() if len(term) > 2]
        if not terms:
            return True
        haystack = f"{paper.title} {paper.abstract} {' '.join(paper.authors)}".lower()
        matches = sum(1 for term in terms if term in haystack)
        return matches >= max(1, min(len(terms), (len(terms) + 1) // 2))

    @staticmethod
    def _authors(value) -> List[str]:
        if isinstance(value, list):
            return [str(author).strip() for author in value if str(author).strip()]
        text = str(value or "").strip()
        if not text:
            return []
        return [part.strip() for part in text.split(";") if part.strip()]

    @staticmethod
    def _parse_year(value):
        try:
            return int(str(value)[:4])
        except (TypeError, ValueError):
            return None


class BioRxivAPI(_RxivAPI):
    name = "bioRxiv"
    server = "biorxiv"
    host = "www.biorxiv.org"


class MedRxivAPI(_RxivAPI):
    name = "medRxiv"
    server = "medrxiv"
    host = "www.medrxiv.org"
