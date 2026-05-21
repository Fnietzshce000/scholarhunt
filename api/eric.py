import requests
import re
from typing import List
from api.base import BaseSearchAPI, Paper


class ERICAPI(BaseSearchAPI):
    """
    ERIC — Education Resources Information Center.
    U.S. Department of Education's digital library of education research.
    Free JSON API, no key required.
    """
    name = "ERIC"
    BASE_URL = "https://api.ies.ed.gov/eric/"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "search": query,
            "rows": min(max_results, 200),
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
            docs = data.get("response", {}).get("docs", [])
            papers = []

            for doc in docs:
                title = doc.get("title", "")
                if not title:
                    continue

                # Authors
                authors = doc.get("author", [])
                if isinstance(authors, str):
                    authors = [a.strip() for a in authors.split(";")]

                # Year
                year = None
                pub_date = doc.get("publicationdateyear")
                if pub_date:
                    try:
                        year = int(pub_date)
                    except:
                        pass

                # Abstract
                abstract = doc.get("description", "")
                if isinstance(abstract, list):
                    abstract = abstract[0] if abstract else ""
                abstract = re.sub(r'<[^>]+>', '', str(abstract))[:500]

                # URL and PDF
                eric_id = doc.get("id", "")
                url = f"https://eric.ed.gov/?id={eric_id}" if eric_id else None

                pdf_url = doc.get("url")
                if not pdf_url and eric_id and eric_id.startswith("ED"):
                    pdf_url = f"https://files.eric.ed.gov/fulltext/{eric_id}.pdf"

                # Source / Journal
                source_name = doc.get("source", "")
                if isinstance(source_name, list):
                    source_name = source_name[0] if source_name else ""

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract=abstract,
                        doi=None,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=source_name or "ERIC",
                        open_access=bool(pdf_url),
                    )
                )

            return papers
        except Exception:
            return []
