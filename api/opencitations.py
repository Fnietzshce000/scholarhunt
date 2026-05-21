import concurrent.futures
import re
from typing import List
from urllib.parse import quote

import requests

from api.base import Paper


class OpenCitationsAPI:
    """OpenCitations COCI DOI-to-DOI citation graph helper."""

    name = "OpenCitations"
    COCI_URL = "https://opencitations.net/index/coci/api/v1"
    CROSSREF_WORKS_URL = "https://api.crossref.org/works/{doi}"

    def get_references(self, doi: str, max_results: int = 15) -> List[Paper]:
        dois = self._linked_dois(doi, direction="references", max_results=max_results)
        return self._resolve_dois(dois, max_results=max_results)

    def get_citations(self, doi: str, max_results: int = 15) -> List[Paper]:
        dois = self._linked_dois(doi, direction="citations", max_results=max_results)
        return self._resolve_dois(dois, max_results=max_results)

    def _linked_dois(self, doi: str, direction: str, max_results: int) -> List[str]:
        clean_doi = self._clean_doi(doi)
        if not clean_doi:
            return []

        endpoint = "references" if direction == "references" else "citations"
        target_field = "cited" if endpoint == "references" else "citing"

        try:
            response = requests.get(
                f"{self.COCI_URL}/{endpoint}/{quote(clean_doi, safe='')}",
                headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
                timeout=12,
            )
            if response.status_code != 200:
                return []

            linked = []
            seen = set()
            for row in response.json():
                linked_doi = self._clean_doi(row.get(target_field))
                if not linked_doi or linked_doi in seen:
                    continue
                seen.add(linked_doi)
                linked.append(linked_doi)
                if len(linked) >= max_results:
                    break
            return linked
        except Exception:
            return []

    def _resolve_dois(self, dois: List[str], max_results: int) -> List[Paper]:
        target_dois = dois[:max_results]
        papers_by_doi = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(target_dois)))) as executor:
            futures = {executor.submit(self._crossref_lookup, doi): doi for doi in target_dois}
            for future in concurrent.futures.as_completed(futures):
                doi = futures[future]
                try:
                    paper = future.result()
                except Exception:
                    paper = None
                papers_by_doi[doi] = paper or self._doi_stub(doi)
        return [papers_by_doi[doi] for doi in target_dois if doi in papers_by_doi]

    def _crossref_lookup(self, doi: str) -> Paper:
        try:
            response = requests.get(
                self.CROSSREF_WORKS_URL.format(doi=quote(doi, safe="")),
                params={"mailto": "scholar-app@example.com"},
                headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
                timeout=6,
            )
            if response.status_code != 200:
                return None
            item = response.json().get("message") or {}

            title_list = item.get("title") or []
            title = title_list[0] if title_list else f"DOI {doi}"
            authors = []
            for author in item.get("author") or []:
                name = f"{author.get('given', '')} {author.get('family', '')}".strip()
                if name:
                    authors.append(name)

            year = None
            published = item.get("published-print") or item.get("published-online") or item.get("published")
            if published:
                date_parts = published.get("date-parts") or [[]]
                if date_parts and date_parts[0]:
                    year = date_parts[0][0]

            abstract = re.sub(r"<[^>]+>", "", item.get("abstract") or "").strip()
            journal_list = item.get("container-title") or []
            pdf_url = self._first_pdf_link(item)

            return Paper(
                title=title,
                authors=authors,
                year=year,
                abstract=abstract[:900],
                doi=item.get("DOI") or doi,
                pdf_url=pdf_url,
                source=self.name,
                url=item.get("URL") or f"https://doi.org/{doi}",
                citation_count=item.get("is-referenced-by-count"),
                journal=journal_list[0] if journal_list else "",
                open_access=bool(pdf_url),
            )
        except Exception:
            return None

    @staticmethod
    def _first_pdf_link(item: dict) -> str:
        for link in item.get("link") or []:
            content_type = str(link.get("content-type") or "").lower()
            url = str(link.get("URL") or "")
            if url and ("pdf" in content_type or url.lower().endswith(".pdf")):
                return url
        return ""

    @staticmethod
    def _doi_stub(doi: str) -> Paper:
        return Paper(
            title=f"DOI {doi}",
            doi=doi,
            source=OpenCitationsAPI.name,
            url=f"https://doi.org/{doi}",
            open_access=False,
        )

    @staticmethod
    def _clean_doi(value) -> str:
        text = str(value or "").strip()
        text = re.sub(r"^(doi:|https?://(dx\.)?doi\.org/)", "", text, flags=re.IGNORECASE).strip()
        return text.lower()
