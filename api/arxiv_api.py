import requests
import feedparser
from typing import List
from .base import BaseSearchAPI, Paper


class ArxivAPI(BaseSearchAPI):
    """arXiv Atom API — open access STEM papers."""

    name = "arXiv"
    BASE_URL = "https://export.arxiv.org/api/query"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": min(max_results, 100),
                "sortBy": "relevance",
                "sortOrder": "descending",
            }

            resp = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            resp.raise_for_status()

            feed = feedparser.parse(resp.text)

            for entry in feed.entries:
                authors = [a.get("name", "") for a in entry.get("authors", [])]

                year = None
                published = entry.get("published", "")
                if published and len(published) >= 4:
                    try:
                        year = int(published[:4])
                    except ValueError:
                        pass

                doi = None
                for link in entry.get("links", []):
                    if link.get("title") == "doi":
                        doi_url = link.get("href", "")
                        if "doi.org/" in doi_url:
                            doi = doi_url.split("doi.org/")[-1]

                pdf_url = None
                for link in entry.get("links", []):
                    if link.get("type") == "application/pdf":
                        pdf_url = link.get("href")
                        break
                if not pdf_url:
                    entry_id = entry.get("id", "")
                    if "arxiv.org/abs/" in entry_id:
                        pdf_url = entry_id.replace("/abs/", "/pdf/") + ".pdf"

                abstract = entry.get("summary", "").strip().replace("\n", " ")

                papers.append(Paper(
                    title=entry.get("title", "").strip().replace("\n", " "),
                    authors=authors,
                    year=year,
                    abstract=abstract,
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=entry.get("id"),
                    citation_count=None,
                    journal=entry.get("arxiv_journal_ref"),
                    open_access=True,
                ))

        except Exception:
            return papers
        return papers
