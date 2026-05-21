import requests
from typing import List
from .base import BaseSearchAPI, Paper


class CoreAPI(BaseSearchAPI):
    """CORE API — 300M+ open access research papers."""

    name = "CORE"
    BASE_URL = "https://api.core.ac.uk/v3"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "q": query,
                "limit": min(max_results, 100),
            }

            resp = requests.get(
                f"{self.BASE_URL}/search/works",
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()

            for item in data.get("results", []):
                year = item.get("yearPublished")
                if year_from and year and year < year_from:
                    continue
                if year_to and year and year > year_to:
                    continue

                authors = []
                for author in (item.get("authors") or []):
                    name = author.get("name")
                    if name:
                        authors.append(name)

                doi = None
                for ext_id in (item.get("identifiers") or []):
                    if isinstance(ext_id, str) and "doi.org" in ext_id:
                        doi = ext_id.split("doi.org/")[-1]
                        break

                if not doi:
                    doi_field = item.get("doi")
                    if doi_field:
                        doi = doi_field.replace("https://doi.org/", "")

                pdf_url = None
                download_url = item.get("downloadUrl")
                if download_url:
                    pdf_url = download_url
                elif item.get("fullTextIdentifier"):
                    pdf_url = item["fullTextIdentifier"]

                papers.append(Paper(
                    title=item.get("title") or "",
                    authors=authors,
                    year=year,
                    abstract=item.get("abstract") or "",
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=item.get("sourceFulltextUrls", [None])[0] if item.get("sourceFulltextUrls") else None,
                    citation_count=item.get("citationCount"),
                    journal=item.get("publisher"),
                    open_access=True,
                ))
        except Exception:
            return papers
        return papers
