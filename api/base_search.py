import requests
from typing import List
from .base import BaseSearchAPI, Paper


class BASEAPI(BaseSearchAPI):
    """BASE (Bielefeld Academic Search Engine) — 150M+ documents, %60 open access."""

    name = "BASE"
    BASE_URL = "https://api.base-search.net/cgi-bin/BaseHttpSearchInterface.fcgi"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            search_query = query
            if year_from and year_to:
                search_query += f" dcyear:[{year_from} TO {year_to}]"
            elif year_from:
                search_query += f" dcyear:[{year_from} TO *]"
            elif year_to:
                search_query += f" dcyear:[* TO {year_to}]"

            params = {
                "func": "PerformSearch",
                "query": search_query,
                "format": "json",
                "hits": min(max_results, 100),
                "filter": "dcoa:1",  # open access only
            }

            resp = requests.get(self.BASE_URL, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            response = data.get("response", {})
            docs = response.get("docs", [])

            for item in docs:
                title = item.get("dctitle", "")
                if isinstance(title, list):
                    title = title[0] if title else ""

                authors = []
                creators = item.get("dccreator", [])
                if isinstance(creators, str):
                    creators = [creators]
                for creator in creators:
                    authors.append(creator)

                year = None
                dcyear = item.get("dcyear")
                if dcyear:
                    try:
                        year = int(str(dcyear)[:4])
                    except ValueError:
                        pass

                doi = item.get("dcdoi")
                if isinstance(doi, list):
                    doi = doi[0] if doi else None

                abstract = item.get("dcdescription", "")
                if isinstance(abstract, list):
                    abstract = " ".join(abstract)

                url = item.get("dclink")
                if isinstance(url, list):
                    url = url[0] if url else None

                pdf_url = None
                if url and url.endswith(".pdf"):
                    pdf_url = url

                source_name = item.get("dcsource", "")
                if isinstance(source_name, list):
                    source_name = source_name[0] if source_name else ""

                papers.append(Paper(
                    title=title,
                    authors=authors[:5],
                    year=year,
                    abstract=abstract[:500] if abstract else "",
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=url,
                    citation_count=None,
                    journal=source_name[:100] if source_name else None,
                    open_access=True,
                ))

        except Exception as e:
            print(f"[BASE] Error: {e}")
        return papers
