import requests
from typing import List
from .base import BaseSearchAPI, Paper


class PubMedAPI(BaseSearchAPI):
    """PubMed — 36M+ biomedical literature via NCBI E-utilities."""

    name = "PubMed"
    SEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    FETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    SUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            headers = {
                "User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)",
            }
            search_term = query
            if year_from and year_to:
                search_term += f" AND {year_from}:{year_to}[pdat]"
            elif year_from:
                search_term += f" AND {year_from}:3000[pdat]"
            elif year_to:
                search_term += f" AND 1900:{year_to}[pdat]"

            search_params = {
                "db": "pubmed",
                "term": search_term,
                "retmax": min(max_results, 100),
                "retmode": "json",
                "sort": "relevance",
            }

            resp = requests.get(self.SEARCH_URL, params=search_params, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            id_list = data.get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return papers

            summary_params = {
                "db": "pubmed",
                "id": ",".join(id_list),
                "retmode": "json",
            }

            resp2 = requests.get(self.SUMMARY_URL, params=summary_params, headers=headers, timeout=10)
            resp2.raise_for_status()
            summary_data = resp2.json()

            results = summary_data.get("result", {})

            for pmid in id_list:
                item = results.get(pmid, {})
                if not item or isinstance(item, str):
                    continue

                authors = []
                for author in item.get("authors", []):
                    name = author.get("name")
                    if name:
                        authors.append(name)

                year = None
                pubdate = item.get("pubdate", "")
                if pubdate and len(pubdate) >= 4:
                    try:
                        year = int(pubdate[:4])
                    except ValueError:
                        pass

                doi = None
                article_ids = item.get("articleids", [])
                for aid in article_ids:
                    if aid.get("idtype") == "doi":
                        doi = aid.get("value")
                        break

                pmcid = None
                for aid in article_ids:
                    if aid.get("idtype") == "pmc":
                        pmcid = aid.get("value")
                        break

                pdf_url = None
                if pmcid:
                    pdf_url = f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/pdf/"

                papers.append(Paper(
                    title=item.get("title", ""),
                    authors=authors,
                    year=year,
                    abstract="",
                    doi=doi,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    citation_count=None,
                    journal=item.get("fulljournalname") or item.get("source"),
                    open_access=bool(pmcid),
                ))
        except Exception:
            return papers
        return papers
