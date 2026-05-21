import requests
from typing import List

from api.base import BaseSearchAPI, Paper


class OpenLibraryAPI(BaseSearchAPI):
    """
    Search academic and scientific books on Internet Archive Open Library.
    """

    name = "Open Library"
    base_url = "https://openlibrary.org/search.json"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "q": query,
            "limit": max_results,
            "fields": "key,title,author_name,first_publish_year,has_fulltext,cover_i",
        }

        try:
            resp = requests.get(self.base_url, params=params, timeout=10)
            if resp.status_code != 200:
                return []

            data = resp.json()
            docs = data.get("docs", [])
            papers = []

            for item in docs:
                title = item.get("title", "")
                authors = item.get("author_name", [])
                year = item.get("first_publish_year")

                has_fulltext = item.get("has_fulltext", False)
                key = item.get("key", "")
                url = f"https://openlibrary.org{key}" if key else ""

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=int(year) if year else None,
                        abstract=(
                            "Tam metin varsa Open Library veya Internet Archive sayfasindan incelenebilir."
                            if has_fulltext else
                            "Sadece meta veri mevcuttur."
                        ),
                        url=url,
                        pdf_url=None,
                        source=self.name,
                        open_access=has_fulltext,
                        is_book=True,
                    )
                )

            return papers
        except Exception:
            return []
