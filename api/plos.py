import re
from typing import List

import requests

from api.base import BaseSearchAPI, Paper


class PLOSAPI(BaseSearchAPI):
    """
    PLOS (Public Library of Science) - premier open access publisher.
    """

    name = "PLOS"
    BASE_URL = "https://api.plos.org/search"
    JOURNAL_SLUGS = {
        "plos biology": "plosbiology",
        "plos climate": "plosclimate",
        "plos computational biology": "ploscompbiol",
        "plos digital health": "digitalhealth",
        "plos genetics": "plosgenetics",
        "plos global public health": "globalpublichealth",
        "plos medicine": "plosmedicine",
        "plos neglected tropical diseases": "plosntds",
        "plos one": "plosone",
        "plos pathogens": "plospathogens",
        "plos sustainability and transformation": "sustainabilitytransformation",
        "plos water": "ploswater",
    }

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "q": f'title:"{query}" OR abstract:"{query}"',
            "rows": min(max_results, 100),
            "fl": "id,title,author,publication_date,abstract,journal,article_type",
            "wt": "json",
            "sort": "score desc",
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

                authors = doc.get("author", [])
                if isinstance(authors, str):
                    authors = [authors]

                year = None
                pub_date = doc.get("publication_date", "")
                if pub_date:
                    try:
                        year = int(pub_date[:4])
                    except Exception:
                        pass

                abstract = ""
                abs_list = doc.get("abstract", [])
                if isinstance(abs_list, list) and abs_list:
                    abstract = abs_list[0]
                elif isinstance(abs_list, str):
                    abstract = abs_list
                abstract = re.sub(r"<[^>]+>", "", abstract)[:500]

                doi = doc.get("id", "")
                journal = doc.get("journal", "PLOS")

                pdf_url = None
                url = None
                if doi:
                    journal_slug = self.JOURNAL_SLUGS.get(str(journal).strip().lower())
                    if journal_slug:
                        url = f"https://journals.plos.org/{journal_slug}/article?id={doi}"
                        pdf_url = f"https://journals.plos.org/{journal_slug}/article/file?id={doi}&type=printable"
                    else:
                        url = f"https://doi.org/{doi}"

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
                        journal=journal,
                        open_access=True,
                    )
                )

            return papers
        except Exception:
            return []
