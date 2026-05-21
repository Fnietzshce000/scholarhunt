import requests
from typing import List
from .base import BaseSearchAPI, Paper


class EuropePMCAPI(BaseSearchAPI):
    """Europe PMC REST API — 40M+ biomedical & life science papers."""

    name = "Europe PMC"
    BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            search_query = query
            if year_from and year_to:
                search_query += f" AND (FIRST_PDATE:[{year_from}-01-01 TO {year_to}-12-31])"
            elif year_from:
                search_query += f" AND (FIRST_PDATE:[{year_from}-01-01 TO *])"
            elif year_to:
                search_query += f" AND (FIRST_PDATE:[* TO {year_to}-12-31])"

            params = {
                "query": search_query,
                "format": "json",
                "pageSize": min(max_results, 100),
                "resultType": "core",
            }

            resp = requests.get(
                f"{self.BASE_URL}/search",
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            resp.raise_for_status()
            data = resp.json()

            result_list = data.get("resultList", {}).get("result", [])

            for item in result_list:
                authors = []
                author_list = item.get("authorList", {}).get("author", [])
                for a in author_list:
                    full = a.get("fullName")
                    if full:
                        authors.append(full)

                year = None
                pub_year = item.get("pubYear")
                if pub_year:
                    try:
                        year = int(pub_year)
                    except ValueError:
                        pass

                doi = item.get("doi")

                pdf_url = None
                is_oa = item.get("isOpenAccess") == "Y"
                pmcid = item.get("pmcid")
                if is_oa and pmcid:
                    pdf_url = f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf"
                urls = item.get("fullTextUrlList", {}).get("fullTextUrl", [])
                for u in urls:
                    if u.get("documentStyle") == "pdf" and u.get("availability") == "Open access":
                        pdf_url = u.get("url")
                        break

                papers.append(Paper(
                    title=item.get("title", ""),
                    authors=authors,
                    year=year,
                    abstract=item.get("abstractText") or "",
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=f"https://europepmc.org/article/{item.get('source', 'MED')}/{item.get('id', '')}",
                    citation_count=item.get("citedByCount"),
                    journal=item.get("journalTitle"),
                    open_access=is_oa,
                ))
        except Exception:
            return papers
        return papers
