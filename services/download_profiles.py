from dataclasses import dataclass
from typing import Dict, Tuple
from urllib.parse import urlparse


@dataclass(frozen=True)
class SourceProfile:
    category: str
    reliability: float


@dataclass(frozen=True)
class DomainStrategyProfile:
    strategy: str
    label: str
    browser_required: bool = False
    prefer_landing_page: bool = False
    high_confidence_pdf: bool = False


SOURCE_PROFILES: Dict[str, SourceProfile] = {
    "Semantic Scholar": SourceProfile("metadata", 0.84),
    "OpenAlex": SourceProfile("metadata", 0.91),
    "CORE": SourceProfile("repository", 0.73),
    "arXiv": SourceProfile("preprint", 0.97),
    "Europe PMC": SourceProfile("biomedical", 0.93),
    "Google Scholar": SourceProfile("aggregator", 0.55),
    "DergiPark": SourceProfile("regional", 0.78),
    "DOAJ": SourceProfile("oa_journal", 0.82),
    "CrossRef": SourceProfile("metadata", 0.74),
    "DataCite": SourceProfile("metadata", 0.76),
    "BASE": SourceProfile("repository", 0.69),
    "IA Scholar": SourceProfile("archive", 0.58),
    "Internet Archive": SourceProfile("archive", 0.72),
    "PubMed": SourceProfile("biomedical", 0.89),
    "bioRxiv": SourceProfile("preprint", 0.9),
    "medRxiv": SourceProfile("preprint", 0.88),
    "DOAB": SourceProfile("book", 0.81),
    "Open Library": SourceProfile("book", 0.52),
    "Google Books": SourceProfile("book", 0.74),
    "Zenodo": SourceProfile("repository", 0.9),
    "OpenAIRE": SourceProfile("repository", 0.8),
    "PLOS": SourceProfile("oa_journal", 0.92),
    "DBLP": SourceProfile("metadata", 0.86),
    "ERIC": SourceProfile("education", 0.82),
    "HAL": SourceProfile("repository", 0.9),
    "Unpaywall": SourceProfile("oa_enrichment", 0.9),
    "OpenCitations": SourceProfile("citation_graph", 0.82),
}


DOMAIN_STRATEGIES: Dict[str, DomainStrategyProfile] = {
    "arxiv.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Arsiv PDF",
        high_confidence_pdf=True,
    ),
    "export.arxiv.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Arsiv PDF",
        high_confidence_pdf=True,
    ),
    "hal.science": DomainStrategyProfile(
        strategy="repository_document",
        label="Kurumsal depo",
        high_confidence_pdf=True,
    ),
    "zenodo.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Kurumsal depo",
        high_confidence_pdf=True,
    ),
    "www.nature.com": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "nature.com": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "link.springer.com": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "springer.com": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "pmc.ncbi.nlm.nih.gov": DomainStrategyProfile(
        strategy="repository_document",
        label="Acilan PDF",
        high_confidence_pdf=True,
    ),
    "www.ncbi.nlm.nih.gov": DomainStrategyProfile(
        strategy="repository_document",
        label="Acilan PDF",
        high_confidence_pdf=True,
    ),
    "europepmc.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Acilan PDF",
        high_confidence_pdf=True,
    ),
    "www.biorxiv.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Preprint PDF",
        high_confidence_pdf=True,
    ),
    "www.medrxiv.org": DomainStrategyProfile(
        strategy="repository_document",
        label="Preprint PDF",
        high_confidence_pdf=True,
    ),
    "plos.org": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "journals.plos.org": DomainStrategyProfile(
        strategy="direct_pdf",
        label="Dogrudan PDF",
        high_confidence_pdf=True,
    ),
    "epub.ub.uni-muenchen.de": DomainStrategyProfile(
        strategy="repository_document",
        label="Kurumsal depo",
        high_confidence_pdf=True,
    ),
    "archive.org": DomainStrategyProfile(
        strategy="landing_page",
        label="Arsiv sayfasi",
        prefer_landing_page=True,
    ),
    "books.google.com": DomainStrategyProfile(
        strategy="landing_page",
        label="Kitap sayfasi",
        prefer_landing_page=True,
    ),
    "dl.acm.org": DomainStrategyProfile(
        strategy="browser_cookie",
        label="Tarayici oturumu",
        browser_required=True,
    ),
    "ieeexplore.ieee.org": DomainStrategyProfile(
        strategy="browser_cookie",
        label="Tarayici oturumu",
        browser_required=True,
    ),
    "sciencedirect.com": DomainStrategyProfile(
        strategy="manual_browser",
        label="Tarayici dogrulamasi",
        browser_required=True,
    ),
    "www.sciencedirect.com": DomainStrategyProfile(
        strategy="manual_browser",
        label="Tarayici dogrulamasi",
        browser_required=True,
    ),
    "doi.org": DomainStrategyProfile(
        strategy="landing_page",
        label="Makale sayfasindan",
        prefer_landing_page=True,
    ),
}


DEFAULT_SOURCE_PROFILE = SourceProfile("metadata", 0.68)
DEFAULT_DOMAIN_PROFILE = DomainStrategyProfile("direct_pdf", "Otomatik")


def get_source_profile(source: str) -> SourceProfile:
    return SOURCE_PROFILES.get(source or "", DEFAULT_SOURCE_PROFILE)


def extract_host(url: str) -> str:
    if not url:
        return ""
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def get_domain_profile(url: str) -> DomainStrategyProfile:
    host = extract_host(url)
    if not host:
        return DEFAULT_DOMAIN_PROFILE

    if host in DOMAIN_STRATEGIES:
        return DOMAIN_STRATEGIES[host]

    for known_host, profile in DOMAIN_STRATEGIES.items():
        if host.endswith(f".{known_host}") or known_host.endswith(f".{host}"):
            return profile

    return DEFAULT_DOMAIN_PROFILE


def infer_download_strategy(pdf_url: str, url: str, source: str) -> str:
    profile = get_domain_profile(pdf_url or url)
    if profile.prefer_landing_page and not pdf_url and url:
        return profile.strategy

    if not pdf_url and url and source in {
        "CrossRef",
        "BASE",
        "DOAJ",
        "OpenAIRE",
        "Open Library",
        "Google Books",
        "Internet Archive",
    }:
        return "landing_page"

    if not pdf_url and not url:
        return "unavailable"

    return profile.strategy


def infer_pdf_status(pdf_url: str, url: str, source: str, open_access: bool = False) -> str:
    if pdf_url:
        domain_profile = get_domain_profile(pdf_url)
        if domain_profile.browser_required:
            return "browser_required"
        if domain_profile.high_confidence_pdf or looks_like_direct_pdf_url(pdf_url):
            return "verified_pdf"
        return "likely_pdf"

    if url and (
        open_access
        or source in {"CrossRef", "BASE", "DOAJ", "OpenAIRE", "Open Library", "Google Books", "Internet Archive"}
    ):
        return "landing_page_only"

    return "no_pdf"


def infer_oa_confidence(pdf_status: str, open_access: bool, source: str) -> float:
    base = {
        "verified_pdf": 0.95,
        "likely_pdf": 0.78,
        "browser_required": 0.58,
        "landing_page_only": 0.34,
        "no_pdf": 0.08,
    }.get(pdf_status, 0.2)

    source_reliability = get_source_profile(source).reliability
    if open_access:
        base += 0.08

    return max(0.0, min(1.0, round((base * 0.75) + (source_reliability * 0.25), 3)))


def is_downloadable(pdf_status: str, pdf_url: str, url: str, strategy: str) -> bool:
    if pdf_status in {"verified_pdf", "likely_pdf", "browser_required"} and pdf_url:
        return True
    if pdf_status == "landing_page_only" and url and strategy == "landing_page":
        return True
    return False


def pdf_status_weight(pdf_status: str) -> int:
    return {
        "verified_pdf": 5,
        "likely_pdf": 4,
        "browser_required": 3,
        "landing_page_only": 2,
        "no_pdf": 1,
    }.get(pdf_status, 1)


def looks_like_direct_pdf_url(url: str) -> bool:
    if not url:
        return False

    lowered = url.lower()
    return any(marker in lowered for marker in (".pdf", "/pdf/", "/content/pdf/", "/document", "/download"))


def summarize_pdf_statuses(papers) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    for paper in papers:
        key = getattr(paper, "pdf_status", "unknown") or "unknown"
        summary[key] = summary.get(key, 0) + 1
    return summary


def summarize_download_strategies(papers) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    for paper in papers:
        key = getattr(paper, "download_strategy", "unknown") or "unknown"
        summary[key] = summary.get(key, 0) + 1
    return summary


def quality_signal_tuple(paper) -> Tuple[float, float, int]:
    return (
        float(getattr(paper, "source_reliability", 0.0) or 0.0),
        float(getattr(paper, "oa_confidence", 0.0) or 0.0),
        pdf_status_weight(getattr(paper, "pdf_status", "no_pdf")),
    )
