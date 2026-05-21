from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import List, Optional
from urllib.parse import urlparse


@dataclass
class Paper:
    """Unified paper representation across all API sources."""

    title: str = ""
    authors: List[str] = field(default_factory=list)
    year: Optional[int] = None
    abstract: str = ""
    doi: Optional[str] = None
    pdf_url: Optional[str] = None
    source: str = ""
    url: Optional[str] = None
    citation_count: Optional[int] = None
    journal: Optional[str] = None
    open_access: bool = False
    is_book: bool = False
    source_category: str = "metadata"
    pdf_status: str = "no_pdf"
    oa_confidence: float = 0.0
    source_reliability: float = 0.0
    quality_score: float = 0.0
    download_strategy: str = "auto"
    download_status: str = "not_started"
    download_reason: str = ""

    @property
    def has_pdf(self) -> bool:
        return bool(self.pdf_url)

    @property
    def pdf_host(self) -> str:
        target = self.pdf_url or self.url or ""
        try:
            return (urlparse(target).hostname or "").lower()
        except Exception:
            return ""

    @property
    def can_download(self) -> bool:
        if self.pdf_url and self.pdf_status in {"verified_pdf", "likely_pdf", "browser_required"}:
            return True
        if self.url and self.pdf_status == "landing_page_only" and self.download_strategy == "landing_page":
            return True
        return False

    @property
    def authors_str(self) -> str:
        if not self.authors:
            return "Unknown"
        if len(self.authors) <= 3:
            return ", ".join(self.authors)
        return f"{self.authors[0]} et al."

    @property
    def safe_filename(self) -> str:
        parts = []
        if self.authors:
            parts.append(self.authors[0].split()[-1])
        if self.year:
            parts.append(str(self.year))
        title_short = self.title[:60].strip() if self.title else "untitled"
        parts.append(title_short)
        name = "_".join(parts)
        for ch in '<>:"/\\|?*':
            name = name.replace(ch, "")
        return name + ".pdf"

    def to_dict(self) -> dict:
        data = asdict(self)
        data.update({
            "authors_str": self.authors_str,
            "has_pdf": self.has_pdf,
            "can_download": self.can_download,
            "pdf_host": self.pdf_host,
        })
        return data


class BaseSearchAPI(ABC):
    """Abstract base for all academic search APIs."""

    name: str = "base"

    @abstractmethod
    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        pass
