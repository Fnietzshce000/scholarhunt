import requests
from typing import List
from .base import BaseSearchAPI, Paper


class OpenAlexAPI(BaseSearchAPI):
    """OpenAlex API integration — 250M+ works, free access."""

    name = "OpenAlex"
    BASE_URL = "https://api.openalex.org"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "search": query,
                "per_page": min(max_results, 50),
                "select": "id,title,authorships,publication_year,doi,open_access,primary_location,cited_by_count,abstract_inverted_index",
                "mailto": "scholar-app@example.com",
            }

            filters = ["is_oa:true"]
            if year_from:
                filters.append(f"publication_year:>{year_from - 1}")
            if year_to:
                filters.append(f"publication_year:<{year_to + 1}")
            if filters:
                params["filter"] = ",".join(filters)

            resp = requests.get(
                f"{self.BASE_URL}/works",
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()

            for item in data.get("results", []):
                authors = []
                for authorship in (item.get("authorships") or []):
                    author_info = authorship.get("author", {})
                    name = author_info.get("display_name")
                    if name:
                        authors.append(name)

                doi = item.get("doi", "")
                if doi and doi.startswith("https://doi.org/"):
                    doi = doi.replace("https://doi.org/", "")

                pdf_url = None
                oa_info = item.get("open_access") or {}
                if oa_info.get("oa_url"):
                    pdf_url = oa_info["oa_url"]
                primary = item.get("primary_location") or {}
                if not pdf_url and primary.get("pdf_url"):
                    pdf_url = primary["pdf_url"]

                abstract = self._reconstruct_abstract(item.get("abstract_inverted_index"))

                journal_name = None
                source = primary.get("source")
                if source:
                    journal_name = source.get("display_name")

                papers.append(Paper(
                    title=item.get("title") or "",
                    authors=authors,
                    year=item.get("publication_year"),
                    abstract=abstract,
                    doi=doi if doi else None,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=item.get("id"),
                    citation_count=item.get("cited_by_count"),
                    journal=journal_name,
                    open_access=oa_info.get("is_oa", False),
                ))
        except Exception:
            return papers
        return papers

    @staticmethod
    def _reconstruct_abstract(inverted_index: dict) -> str:
        if not inverted_index:
            return ""
        try:
            word_positions = []
            for word, positions in inverted_index.items():
                for pos in positions:
                    word_positions.append((pos, word))
            word_positions.sort()
            return " ".join(w for _, w in word_positions)
        except Exception:
            return ""
