import xml.etree.ElementTree as ET
from typing import Optional

import requests


class PMCOAResolver:
    """Resolve DOI/PMID/PMCID values to open-access PubMed Central PDFs."""

    IDCONV_URL = "https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/"
    OA_URL = "https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi"

    def find_pdf(self, doi: str = "", pmcid: str = "", pmid: str = "") -> str:
        try:
            resolved_pmcid = self._normalize_pmcid(pmcid)
            if not resolved_pmcid:
                resolved_pmcid = self._lookup_pmcid(doi=doi, pmid=pmid)
            if not resolved_pmcid:
                return ""

            pdf_url = self._lookup_oa_pdf(resolved_pmcid)
            if pdf_url:
                return pdf_url
            return f"https://pmc.ncbi.nlm.nih.gov/articles/{resolved_pmcid}/pdf/"
        except Exception:
            return ""

    def _lookup_pmcid(self, doi: str = "", pmid: str = "") -> str:
        identifier = (doi or pmid or "").strip()
        if not identifier:
            return ""

        response = requests.get(
            self.IDCONV_URL,
            params={
                "ids": identifier,
                "format": "json",
                "tool": "ScholarHunt",
                "email": "scholar-app@example.com",
            },
            headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
            timeout=6,
        )
        if response.status_code != 200:
            return ""

        for record in response.json().get("records", []):
            pmcid = self._normalize_pmcid(record.get("pmcid"))
            if pmcid:
                return pmcid
        return ""

    def _lookup_oa_pdf(self, pmcid: str) -> str:
        response = requests.get(
            self.OA_URL,
            params={"id": pmcid},
            headers={"User-Agent": "ScholarHunt/1.0 (mailto: scholar-app@example.com)"},
            timeout=6,
        )
        if response.status_code != 200:
            return ""

        root = ET.fromstring(response.text)
        for link in root.iter():
            if not str(link.tag).endswith("link"):
                continue
            fmt = str(link.attrib.get("format") or "").lower()
            href = str(link.attrib.get("href") or "").strip()
            if href and fmt == "pdf" and href.startswith(("http://", "https://")):
                return href
        return ""

    @staticmethod
    def _normalize_pmcid(value: Optional[str]) -> str:
        text = str(value or "").strip().upper()
        if not text:
            return ""
        digits = "".join(ch for ch in text if ch.isdigit())
        if not digits:
            return ""
        return f"PMC{digits}"
