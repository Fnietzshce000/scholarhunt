import requests
import re
from typing import List
from api.base import BaseSearchAPI, Paper


class HALAPI(BaseSearchAPI):
    """
    HAL — Hyper Articles en Ligne (France).
    French national open archive for scholarly works across all disciplines.
    Uses Solr search API. Excellent for humanities, social sciences, arts, and architecture.
    """
    name = "HAL"
    BASE_URL = "https://api.archives-ouvertes.fr/search/"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "q": query,
            "rows": min(max_results, 100),
            "wt": "json",
            "fl": "title_s,authFullName_s,producedDateY_i,abstract_s,doiId_s,uri_s,fileMain_s,journalTitle_s,openAccess_bool",
            "sort": "producedDateY_i desc",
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
                # Title (can be list or string)
                title_raw = doc.get("title_s", "")
                if isinstance(title_raw, list):
                    title = title_raw[0] if title_raw else ""
                else:
                    title = str(title_raw)
                if not title:
                    continue

                # Authors
                authors = doc.get("authFullName_s", [])
                if isinstance(authors, str):
                    authors = [authors]

                # Year
                year = doc.get("producedDateY_i")

                # Abstract
                abstract = ""
                abs_raw = doc.get("abstract_s", "")
                if isinstance(abs_raw, list):
                    abstract = abs_raw[0] if abs_raw else ""
                elif isinstance(abs_raw, str):
                    abstract = abs_raw
                abstract = re.sub(r'<[^>]+>', '', str(abstract))[:500]

                # DOI
                doi = doc.get("doiId_s")

                # URL
                url = doc.get("uri_s", "")

                # PDF URL
                pdf_url = doc.get("fileMain_s")

                # Journal
                journal_raw = doc.get("journalTitle_s", "")
                if isinstance(journal_raw, list):
                    journal = journal_raw[0] if journal_raw else "HAL"
                else:
                    journal = journal_raw or "HAL"

                # Open Access
                oa = doc.get("openAccess_bool", False)

                papers.append(
                    Paper(
                        title=title,
                        authors=authors[:10],
                        year=year,
                        abstract=abstract,
                        doi=doi,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=journal,
                        open_access=oa or bool(pdf_url),
                    )
                )

            return papers
        except Exception:
            return []
