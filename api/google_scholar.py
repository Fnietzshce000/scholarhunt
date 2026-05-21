from typing import List
from .base import BaseSearchAPI, Paper

try:
    from scholarly import scholarly as _scholarly
    SCHOLARLY_AVAILABLE = True
except ImportError:
    SCHOLARLY_AVAILABLE = False


class GoogleScholarAPI(BaseSearchAPI):
    """Google Scholar search via scholarly library."""

    name = "Google Scholar"

    def search(self, query: str, max_results: int = 10, year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        if not SCHOLARLY_AVAILABLE:
            return []

        papers = []
        try:
            search_query = _scholarly.search_pubs(query, year_low=year_from, year_high=year_to)

            count = 0
            for result in search_query:
                if count >= max_results:
                    break

                bib = result.get("bib", {})

                authors = bib.get("author", [])
                if isinstance(authors, str):
                    authors = [a.strip() for a in authors.split(" and ")]

                year = None
                year_str = bib.get("pub_year")
                if year_str:
                    try:
                        year = int(year_str)
                    except ValueError:
                        pass

                pdf_url = None
                eprint = result.get("eprint_url")
                if eprint:
                    pdf_url = eprint

                papers.append(Paper(
                    title=bib.get("title", ""),
                    authors=authors,
                    year=year,
                    abstract=bib.get("abstract", ""),
                    doi=None,
                    pdf_url=pdf_url,
                    source=self.name,
                    url=result.get("pub_url"),
                    citation_count=result.get("num_citations"),
                    journal=bib.get("venue"),
                    open_access=bool(eprint),
                ))
                count += 1

        except Exception:
            return papers
        return papers
