import requests
from typing import List
from .base import BaseSearchAPI, Paper


class CrossRefAPI(BaseSearchAPI):
    """CrossRef — DOI metadata for 150M+ scholarly works."""

    name = "CrossRef"
    BASE_URL = "https://api.crossref.org"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "query": query,
                "rows": min(max_results, 100),
                "select": "DOI,title,author,published-print,published-online,abstract,container-title,is-referenced-by-count,link,URL",
                "mailto": "scholar-app@example.com",
            }

            filters = []
            if year_from:
                filters.append(f"from-pub-date:{year_from}")
            if year_to:
                filters.append(f"until-pub-date:{year_to}")
            filters.append("has-full-text:true")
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

            items = data.get("message", {}).get("items", [])

            for item in items:
                title_list = item.get("title", [])
                title = title_list[0] if title_list else ""

                authors = []
                for author in item.get("author", []):
                    given = author.get("given", "")
                    family = author.get("family", "")
                    name = f"{given} {family}".strip()
                    if name:
                        authors.append(name)

                year = None
                published = item.get("published-print") or item.get("published-online")
                if published:
                    date_parts = published.get("date-parts", [[]])
                    if date_parts and date_parts[0]:
                        year = date_parts[0][0]

                doi = item.get("DOI", "")

                pdf_url = None
                for link in item.get("link", []):
                    ct = link.get("content-type", "")
                    if "pdf" in ct or "unspecified" in ct:
                        pdf_url = link.get("URL")
                        break

                abstract = item.get("abstract", "")
                if abstract:
                    import re
                    abstract = re.sub(r"<[^>]+>", "", abstract).strip()

                journal_list = item.get("container-title", [])
                journal = journal_list[0] if journal_list else ""

                papers.append(Paper(
                    title=title,
                    authors=authors,
                    year=year,
                    abstract=abstract,
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=item.get("URL"),
                    citation_count=item.get("is-referenced-by-count"),
                    journal=journal,
                    open_access=bool(pdf_url),
                ))

        except Exception:
            return papers
        return papers
