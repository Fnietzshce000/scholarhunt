import re
from dataclasses import dataclass
from urllib.parse import urlparse

import requests

from api.base import Paper
from api.pmc_oa import PMCOAResolver
from api.unpaywall import UnpaywallSearchAPI


@dataclass
class PDFResolution:
    pdf_url: str = ""
    method: str = ""
    reason: str = ""
    confidence: float = 0.0

    @property
    def found(self) -> bool:
        return bool(self.pdf_url)


class PDFResolver:
    """Finds open PDF candidates without making each source adapter know every trick."""

    IA_METADATA_URL = "https://archive.org/metadata/{identifier}"

    def __init__(self):
        self.unpaywall = UnpaywallSearchAPI()
        self.pmc = PMCOAResolver()

    def resolve_for_search(self, paper: Paper) -> PDFResolution:
        existing = self._existing_pdf(paper)
        if existing.found:
            return existing

        for resolver in (
            self._resolve_arxiv,
            self._resolve_rxiv,
            self._resolve_known_pmcid,
            self._resolve_unpaywall,
        ):
            result = resolver(paper)
            if result.found:
                return result
        return PDFResolution(reason="Arama sirasinda PDF adayi bulunamadi")

    def resolve_for_download(self, paper: Paper) -> PDFResolution:
        existing = self._existing_pdf(paper)
        if existing.found:
            return existing

        for resolver in (
            self._resolve_arxiv,
            self._resolve_rxiv,
            self._resolve_internet_archive,
            self._resolve_known_pmcid,
            self._resolve_unpaywall,
            self._resolve_pmc_by_doi,
        ):
            result = resolver(paper)
            if result.found:
                return result
        return PDFResolution(reason="PDF resolver aday bulamadi")

    @staticmethod
    def apply(paper: Paper, resolution: PDFResolution) -> Paper:
        if not resolution.found:
            return paper
        paper.pdf_url = resolution.pdf_url
        paper.open_access = True
        paper.download_reason = resolution.reason or paper.download_reason
        return paper

    @staticmethod
    def _existing_pdf(paper: Paper) -> PDFResolution:
        if paper.pdf_url:
            return PDFResolution(
                pdf_url=paper.pdf_url,
                method="existing",
                reason="Kaynak dogrudan PDF verdi",
                confidence=0.95,
            )
        return PDFResolution()

    @staticmethod
    def _resolve_arxiv(paper: Paper) -> PDFResolution:
        target = paper.url or paper.doi or ""
        if paper.source != "arXiv" and "arxiv.org" not in target.lower():
            return PDFResolution()

        arxiv_id = ""
        match = re.search(r"arxiv\.org/(?:abs|pdf)/([^?#]+)", target, re.IGNORECASE)
        if match:
            arxiv_id = match.group(1).replace(".pdf", "")
        elif paper.doi and paper.doi.lower().startswith("10.48550/arxiv."):
            arxiv_id = paper.doi.split(".", 1)[-1]

        if not arxiv_id:
            return PDFResolution()
        return PDFResolution(
            pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
            method="arxiv_pdf",
            reason="arXiv PDF adresi turetildi",
            confidence=0.98,
        )

    @staticmethod
    def _resolve_rxiv(paper: Paper) -> PDFResolution:
        doi = (paper.doi or "").strip()
        if not doi.startswith("10.1101/"):
            return PDFResolution()

        source = (paper.source or "").lower()
        host = "www.medrxiv.org" if "medrxiv" in source else "www.biorxiv.org"
        return PDFResolution(
            pdf_url=f"https://{host}/content/{doi}v1.full.pdf",
            method="rxiv_pdf",
            reason="bioRxiv/medRxiv PDF adresi turetildi",
            confidence=0.82,
        )

    def _resolve_known_pmcid(self, paper: Paper) -> PDFResolution:
        pmcid = self._extract_pmcid(" ".join([paper.url or "", paper.abstract or ""]))
        if not pmcid:
            return PDFResolution()

        pdf_url = self.pmc.find_pdf(pmcid=pmcid)
        if not pdf_url:
            return PDFResolution()
        return PDFResolution(
            pdf_url=pdf_url,
            method="pmc_oa",
            reason="PMCID uzerinden PubMed Central PDF bulundu",
            confidence=0.9,
        )

    def _resolve_unpaywall(self, paper: Paper) -> PDFResolution:
        if not paper.doi:
            return PDFResolution()
        pdf_url = self.unpaywall.find_pdf(paper.doi)
        if not pdf_url:
            return PDFResolution()
        return PDFResolution(
            pdf_url=pdf_url,
            method="unpaywall",
            reason="Unpaywall acik erisim PDF buldu",
            confidence=0.86,
        )

    def _resolve_pmc_by_doi(self, paper: Paper) -> PDFResolution:
        if not paper.doi:
            return PDFResolution()
        pdf_url = self.pmc.find_pdf(doi=paper.doi)
        if not pdf_url:
            return PDFResolution()
        return PDFResolution(
            pdf_url=pdf_url,
            method="pmc_idconv",
            reason="DOI PubMed Central kaydina eslendi",
            confidence=0.84,
        )

    def _resolve_internet_archive(self, paper: Paper) -> PDFResolution:
        if paper.source != "Internet Archive":
            return PDFResolution()

        identifier = self._internet_archive_identifier(paper.url or "")
        if not identifier:
            return PDFResolution()

        try:
            response = requests.get(
                self.IA_METADATA_URL.format(identifier=identifier),
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=(3, 8),
            )
            if response.status_code != 200:
                return PDFResolution()

            best_name = self._best_archive_pdf_name(response.json().get("files") or [], identifier)
            if not best_name:
                return PDFResolution()
            return PDFResolution(
                pdf_url=f"https://archive.org/download/{identifier}/{best_name}",
                method="internet_archive_metadata",
                reason="Internet Archive dosya listesinden PDF bulundu",
                confidence=0.82,
            )
        except Exception:
            return PDFResolution()

    @staticmethod
    def _best_archive_pdf_name(files: list, identifier: str) -> str:
        best_name = ""
        best_score = -100
        for file_info in files:
            name = str(file_info.get("name") or "")
            fmt = str(file_info.get("format") or "").lower()
            lowered = name.lower()
            if not lowered.endswith(".pdf") and "pdf" not in fmt:
                continue

            score = 0
            if "text pdf" in fmt:
                score += 8
            if lowered.endswith(".pdf"):
                score += 5
            if identifier.lower() in lowered:
                score += 3
            if any(marker in lowered for marker in ("_abbyy", "_meta", "_jp2", "_bw")):
                score -= 4
            if score > best_score:
                best_name = name
                best_score = score
        return best_name

    @staticmethod
    def _internet_archive_identifier(url: str) -> str:
        parsed = urlparse(url or "")
        if "archive.org" not in (parsed.hostname or ""):
            return ""
        match = re.search(r"/details/([^/?#]+)", parsed.path)
        return match.group(1) if match else ""

    @staticmethod
    def _extract_pmcid(value: str) -> str:
        match = re.search(r"\bPMC\d+\b", value or "", re.IGNORECASE)
        return match.group(0).upper() if match else ""
