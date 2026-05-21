import requests
from typing import List
from .base import BaseSearchAPI, Paper


class InternetArchiveScholarAPI(BaseSearchAPI):
    """Internet Archive Scholar — 35M+ open access research papers."""

    name = "IA Scholar"
    BASE_URL = "https://scholar.archive.org"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "q": query,
                "limit": min(max_results, 50),
                "format": "json",
            }

            if year_from:
                params["filter_start_year"] = year_from
            if year_to:
                params["filter_end_year"] = year_to

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            resp = requests.get(f"{self.BASE_URL}/search", params=params, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            for hit in data.get("results", []):
                bib = hit.get("biblio", {})

                authors = []
                contribs = bib.get("contrib_names") or []
                for name in contribs:
                    if name:
                        authors.append(name)

                year = bib.get("release_year")

                doi = bib.get("doi")

                pdf_url = None
                access = hit.get("access", [])
                for a in access:
                    if a.get("mimetype") == "application/pdf":
                        pdf_url = a.get("access_url")
                        break
                if not pdf_url:
                    fulltext = hit.get("fulltext", {})
                    if fulltext.get("access_url"):
                        pdf_url = fulltext["access_url"]

                abstract = hit.get("abstracts", [{}])
                abstract_text = abstract[0].get("body", "") if abstract else ""

                papers.append(Paper(
                    title=bib.get("title", ""),
                    authors=authors,
                    year=year,
                    abstract=abstract_text,
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=bib.get("release_ident"),
                    citation_count=None,
                    journal=bib.get("container_name"),
                    open_access=bool(pdf_url),
                ))
        except Exception:
            return papers
        return papers
