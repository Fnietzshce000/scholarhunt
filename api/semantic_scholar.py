import requests
import time
from typing import List
import config
from .base import BaseSearchAPI, Paper


class SemanticScholarAPI(BaseSearchAPI):
    """Semantic Scholar Academic Graph API integration."""

    name = "Semantic Scholar"
    BASE_URL = "https://api.semanticscholar.org/graph/v1"

    def _parse_paper_data(self, item: dict) -> Paper:
        doi = None
        ext_ids = item.get("externalIds") or {}
        if ext_ids.get("DOI"):
            doi = ext_ids["DOI"]

        pdf_url = None
        oa_pdf = item.get("openAccessPdf")
        if oa_pdf and oa_pdf.get("url"):
            pdf_url = oa_pdf["url"]

        authors = [a.get("name", "") for a in (item.get("authors") or [])]
        journal_info = item.get("journal")
        journal_name = journal_info.get("name") if journal_info else None

        return Paper(
            title=item.get("title", ""),
            authors=authors,
            year=item.get("year"),
            abstract=item.get("abstract") or "",
            doi=doi,
            pdf_url=pdf_url,
            source=self.name,
            url=item.get("url"),
            citation_count=item.get("citationCount"),
            journal=journal_name,
            open_access=item.get("isOpenAccess", False),
        )

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "query": query,
                "limit": min(max_results, 100),
                "fields": "title,authors,year,abstract,externalIds,openAccessPdf,url,citationCount,journal,isOpenAccess",
            }
            if year_from and year_to:
                params["year"] = f"{year_from}-{year_to}"
            elif year_from:
                params["year"] = f"{year_from}-"
            elif year_to:
                params["year"] = f"-{year_to}"

            headers = {
                "User-Agent": "ScholarHunt/1.0 (+local app)",
            }
            if config.SEMANTIC_SCHOLAR_API_KEY:
                headers["x-api-key"] = config.SEMANTIC_SCHOLAR_API_KEY

            resp = requests.get(
                f"{self.BASE_URL}/paper/search",
                params=params,
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()

            for item in data.get("data", []):
                papers.append(self._parse_paper_data(item))
        except Exception:
            return papers
        return papers

    def get_references(self, paper_id: str, max_results: int = 50) -> List[Paper]:
        """Fetch papers cited by the given paper (Geriyedönük)."""
        papers = []
        try:
            params = {
                "limit": min(max_results, 100),
                "fields": "title,authors,year,abstract,externalIds,openAccessPdf,url,citationCount,journal,isOpenAccess",
            }
            resp = requests.get(f"{self.BASE_URL}/paper/{paper_id}/references", params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            for row in data.get("data", []):
                if "citedPaper" in row:
                    papers.append(self._parse_paper_data(row["citedPaper"]))
        except Exception:
            return papers
        return papers

    def get_citations(self, paper_id: str, max_results: int = 50) -> List[Paper]:
        """Fetch papers citing the given paper (İleriyedönük)."""
        papers = []
        try:
            params = {
                "limit": min(max_results, 100),
                "fields": "title,authors,year,abstract,externalIds,openAccessPdf,url,citationCount,journal,isOpenAccess",
            }
            resp = requests.get(f"{self.BASE_URL}/paper/{paper_id}/citations", params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            for row in data.get("data", []):
                if "citingPaper" in row:
                    papers.append(self._parse_paper_data(row["citingPaper"]))
        except Exception:
            return papers
        return papers
