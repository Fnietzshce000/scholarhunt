import requests
from typing import List
from .base import BaseSearchAPI, Paper


class DOAJAPI(BaseSearchAPI):
    """DOAJ — Directory of Open Access Journals. 9M+ articles, all open access."""

    name = "DOAJ"
    BASE_URL = "https://doaj.org/api"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            search_query = query
            if year_from and year_to:
                search_query += f" AND bibjson.year:[{year_from} TO {year_to}]"
            elif year_from:
                search_query += f" AND bibjson.year:[{year_from} TO *]"
            elif year_to:
                search_query += f" AND bibjson.year:[* TO {year_to}]"

            params = {
                "page": 1,
                "pageSize": min(max_results, 100),
            }

            url = f"{self.BASE_URL}/search/articles/{requests.utils.quote(search_query)}"
            resp = requests.get(
                url,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()

            for item in data.get("results", []):
                bib = item.get("bibjson", {})

                authors = []
                for author in bib.get("author", []):
                    name = author.get("name")
                    if name:
                        authors.append(name)

                year = None
                year_str = bib.get("year")
                if year_str:
                    try:
                        year = int(year_str)
                    except ValueError:
                        pass

                doi = None
                for ident in bib.get("identifier", []):
                    if ident.get("type") == "doi":
                        doi = ident.get("id", "").replace("https://doi.org/", "")
                        break

                pdf_url = None
                for link in bib.get("link", []):
                    if link.get("type") == "fulltext":
                        pdf_url = link.get("url")
                        break

                abstract = bib.get("abstract", "")
                journal_title = bib.get("journal", {}).get("title", "")

                papers.append(Paper(
                    title=bib.get("title", ""),
                    authors=authors,
                    year=year,
                    abstract=abstract,
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=pdf_url,
                    citation_count=None,
                    journal=journal_title,
                    open_access=True,
                ))
        except Exception:
            return papers
        return papers
