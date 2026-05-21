import requests
from typing import List, Optional
from api.base import BaseSearchAPI, Paper
import config


class UnpaywallSearchAPI(BaseSearchAPI):
    """
    Unpaywall — uses CrossRef search + Unpaywall enrichment to find
    open access versions of papers.
    API: https://api.unpaywall.org/v2/search
    """
    name = "Unpaywall"
    SEARCH_URL = "https://api.unpaywall.org/v2/search"
    SINGLE_URL = "https://api.unpaywall.org/v2"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "query": query,
                "is_oa": "true",
                "email": config.UNPAYWALL_EMAIL,
                "page": 1,
            }
            resp = requests.get(self.SEARCH_URL, params=params, timeout=6)
            if resp.status_code != 200:
                return []

            data = resp.json()
            results = data.get("results", [])

            for item in results[:max_results]:
                result = item.get("response", {})
                title = result.get("title", "")
                doi = result.get("doi")
                year = result.get("year")

                authors = []
                for author in result.get("z_authors", []) or []:
                    name = ""
                    if author.get("given"):
                        name = author["given"]
                    if author.get("family"):
                        name = (name + " " + author["family"]).strip()
                    if name:
                        authors.append(name)

                best_oa = result.get("best_oa_location") or {}
                pdf_url = best_oa.get("url_for_pdf") or best_oa.get("url")
                
                url = result.get("doi_url") or (f"https://doi.org/{doi}" if doi else None)
                journal = result.get("journal_name")

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract="",
                        doi=doi,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=journal,
                        open_access=True,
                    )
                )

            return papers
        except Exception:
            return []

    @staticmethod
    def find_pdf(doi: str) -> Optional[str]:
        """Find open access PDF for a given DOI."""
        if not doi:
            return None
        try:
            url = f"https://api.unpaywall.org/v2/{doi}"
            params = {"email": config.UNPAYWALL_EMAIL}
            resp = requests.get(url, params=params, timeout=4)
            resp.raise_for_status()
            data = resp.json()
            best_oa = data.get("best_oa_location") or {}
            return best_oa.get("url_for_pdf") or best_oa.get("url")
        except Exception:
            return None
