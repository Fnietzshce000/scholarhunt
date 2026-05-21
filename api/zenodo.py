import requests
from typing import List
from api.base import BaseSearchAPI, Paper


class ZenodoAPI(BaseSearchAPI):
    """
    Zenodo — CERN's open science platform.
    Hosts datasets, papers, software, and more with open access.
    """
    name = "Zenodo"
    BASE_URL = "https://zenodo.org/api/records"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "q": query,
            "size": min(max_results, 100),
            "type": "publication",
            "access_right": "open",
            "sort": "bestmatch",
        }

        try:
            resp = requests.get(self.BASE_URL, params=params, timeout=12)
            if resp.status_code != 200:
                return []

            data = resp.json()
            hits = data.get("hits", {}).get("hits", [])
            papers = []

            for item in hits:
                meta = item.get("metadata", {})
                title = meta.get("title", "")
                
                authors = []
                for creator in meta.get("creators", []):
                    authors.append(creator.get("name", ""))

                year = None
                pub_date = meta.get("publication_date", "")
                if pub_date:
                    try:
                        year = int(pub_date[:4])
                    except:
                        pass

                abstract = meta.get("description", "")
                # Strip HTML tags from abstract
                import re
                abstract = re.sub(r'<[^>]+>', '', abstract)[:500]

                doi = meta.get("doi")

                # Find PDF file in the record
                pdf_url = None
                for f in item.get("files", []):
                    if f.get("key", "").lower().endswith(".pdf"):
                        pdf_url = f.get("links", {}).get("self")
                        break

                url = item.get("links", {}).get("html") or f"https://zenodo.org/records/{item.get('id')}"
                journal = meta.get("journal", {}).get("title") if meta.get("journal") else None

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract=abstract,
                        doi=doi,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=journal or "Zenodo",
                        open_access=True,
                    )
                )

            return papers
        except Exception as e:
            print(f"[Zenodo] Error: {e}")
            return []
