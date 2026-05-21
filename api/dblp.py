import requests
from typing import List
from api.base import BaseSearchAPI, Paper


class DBLPAPI(BaseSearchAPI):
    """
    DBLP — The definitive Computer Science bibliography.
    Indexes proceedings, journals, and preprints from the CS world.
    """
    name = "DBLP"
    BASE_URL = "https://dblp.org/search/publ/api"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "q": query,
            "h": min(max_results, 100),
            "format": "json",
        }

        try:
            resp = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            hits = data.get("result", {}).get("hits", {}).get("hit", [])
            if not hits:
                return []

            papers = []
            for hit in hits:
                info = hit.get("info", {})
                title = info.get("title", "")
                if not title:
                    continue
                # Clean trailing dot from DBLP titles
                title = title.rstrip(".")

                # Authors
                authors_data = info.get("authors", {}).get("author", [])
                if isinstance(authors_data, dict):
                    authors_data = [authors_data]
                authors = []
                for a in authors_data:
                    if isinstance(a, dict):
                        authors.append(a.get("text", ""))
                    elif isinstance(a, str):
                        authors.append(a)

                # Year
                year = None
                try:
                    year = int(info.get("year", 0))
                except:
                    pass

                # DOI
                doi = info.get("doi")

                # URL — DBLP provides direct links
                url = info.get("ee", info.get("url", ""))
                if isinstance(url, list):
                    url = url[0] if url else ""

                # PDF URL — check if URL looks like a direct PDF
                pdf_url = None
                if url and url.lower().endswith(".pdf"):
                    pdf_url = url
                elif doi:
                    # Many CS papers on arxiv have open PDFs
                    # Try to construct DOI link
                    if not url:
                        url = f"https://doi.org/{doi}"

                # Journal / Venue
                venue = info.get("venue", "")
                if isinstance(venue, list):
                    venue = ", ".join(venue)
                journal = venue or info.get("type", "DBLP")

                # Type info
                pub_type = info.get("type", "")

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract="",  # DBLP doesn't provide abstracts
                        doi=doi,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=journal,
                        open_access=bool(pdf_url),
                    )
                )

            return papers
        except Exception:
            return []
