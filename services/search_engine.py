import concurrent.futures
import re
import time
from datetime import datetime
from typing import Dict, List, Tuple

from deep_translator import GoogleTranslator

import config
from api.arxiv_api import ArxivAPI
from api.base import Paper
from api.base_search import BASEAPI
from api.core_api import CoreAPI
from api.crossref import CrossRefAPI
from api.datacite import DataCiteAPI
from api.dblp import DBLPAPI
from api.dergipark import DergiParkAPI
from api.doab import DOAB_API
from api.doaj import DOAJAPI
from api.eric import ERICAPI
from api.europepmc import EuropePMCAPI
from api.google_books import GoogleBooksAPI
from api.google_scholar import GoogleScholarAPI
from api.hal import HALAPI
from api.internet_archive import InternetArchiveScholarAPI
from api.internet_archive_texts import InternetArchiveTextsAPI
from api.openalex import OpenAlexAPI
from api.openaire import OpenAIREAPI
from api.openlibrary import OpenLibraryAPI
from api.plos import PLOSAPI
from api.preprint_servers import BioRxivAPI, MedRxivAPI
from api.pubmed import PubMedAPI
from api.semantic_scholar import SemanticScholarAPI
from api.zenodo import ZenodoAPI
from services.download_profiles import (
    get_source_profile,
    infer_download_strategy,
    infer_oa_confidence,
    infer_pdf_status,
    is_downloadable,
    pdf_status_weight,
    quality_signal_tuple,
)
from services.pdf_resolver import PDFResolver


class SearchEngine:
    """Orchestrates searches across multiple academic APIs."""

    def __init__(self):
        self.current_year = datetime.now().year
        stable_apis = [
            OpenAlexAPI(),
            ArxivAPI(),
            EuropePMCAPI(),
            CrossRefAPI(),
            DataCiteAPI(),
            PLOSAPI(),
            DBLPAPI(),
            ERICAPI(),
        ]
        experimental_apis = [
            SemanticScholarAPI(),
            CoreAPI(),
            GoogleScholarAPI(),
            BASEAPI(),
            InternetArchiveScholarAPI(),
            InternetArchiveTextsAPI(),
            PubMedAPI(),
            BioRxivAPI(),
            MedRxivAPI(),
            DergiParkAPI(),
            DOAJAPI(),
            DOAB_API(),
            GoogleBooksAPI(),
            HALAPI(),
            OpenLibraryAPI(),
            OpenAIREAPI(),
            ZenodoAPI(),
        ]
        self.stable_apis = list(stable_apis)
        self.experimental_apis = list(experimental_apis)
        self.apis = self.stable_apis + self.experimental_apis
        self.pdf_resolver = PDFResolver()
        self.last_source_stats: Dict[str, int] = {}
        self.last_source_health: Dict[str, dict] = {}
        self.translator = GoogleTranslator(source="auto", target="en")

    def search(
        self,
        query: str,
        max_results: int = 20,
        year_from: int = None,
        year_to: int = None,
        sources: List[str] = None,
        language: str = None,
        deep_search: bool = False,
        include_experimental: bool = False,
        search_mode: str = "balanced",
    ) -> Tuple[List[Paper], Dict[str, int], Dict[str, dict]]:
        mode_profile = self._mode_profile(search_mode)
        active_apis = self.stable_apis
        if include_experimental or config.SEARCH_ENABLE_EXPERIMENTAL_SOURCES or mode_profile.get("wide"):
            active_apis = self.apis
        if mode_profile.get("sources") and not sources:
            mode_sources = set(mode_profile["sources"])
            active_apis = [api for api in self.apis if api.name in mode_sources]
        if sources:
            active_apis = [api for api in self.apis if api.name in sources]

        queries_to_run = [query]
        if deep_search:
            try:
                translated = self.translator.translate(query)
                if translated and translated.lower() != query.lower():
                    queries_to_run.append(translated)
                    print(f"[SearchEngine] Deep Search added translated query '{translated}'")
            except Exception as exc:
                print(f"[SearchEngine] Translation failed: {exc}")

        all_papers: List[Paper] = []
        source_health = {
            api.name: {
                "source": api.name,
                "category": get_source_profile(api.name).category,
                "reliability": get_source_profile(api.name).reliability,
                "query_runs": 0,
                "success_runs": 0,
                "error_runs": 0,
                "result_count": 0,
                "pdf_candidates": 0,
                "kept_count": 0,
                "duplicate_count": 0,
                "avg_latency_ms": 0.0,
                "health_score": 0.0,
                "last_error": "",
            }
            for api in active_apis
        }

        per_api = min(50, max_results)
        if len(queries_to_run) > 1:
            per_api = max(10, per_api // 2)

        max_workers = min(config.SEARCH_MAX_WORKERS, max(1, len(active_apis) * max(1, len(queries_to_run))))
        experimental_names = {api.name for api in self.experimental_apis}
        has_experimental_source = any(api.name in experimental_names for api in active_apis)
        deadline_seconds = (
            config.SEARCH_WIDE_DEADLINE_SECONDS
            if has_experimental_source
            else config.SEARCH_STABLE_DEADLINE_SECONDS
        )
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
        futures = {}
        try:
            for api in active_apis:
                for current_query in queries_to_run:
                    future = executor.submit(
                        api.search,
                        current_query,
                        max_results=per_api,
                        year_from=year_from,
                        year_to=year_to,
                    )
                    futures[future] = {
                        "api_name": api.name,
                        "started_at": time.time(),
                    }
                    source_health[api.name]["query_runs"] += 1

            pending = set(futures)
            deadline_at = time.time() + deadline_seconds
            while pending:
                remaining = deadline_at - time.time()
                if remaining <= 0:
                    break

                done, pending = concurrent.futures.wait(
                    pending,
                    timeout=min(remaining, 0.75),
                    return_when=concurrent.futures.FIRST_COMPLETED,
                )
                for future in done:
                    self._collect_future_result(future, futures[future], source_health, all_papers)

            for future in pending:
                meta = futures[future]
                api_name = meta["api_name"]
                elapsed_ms = round((time.time() - meta["started_at"]) * 1000, 1)
                snapshot = source_health[api_name]
                snapshot["error_runs"] += 1
                snapshot["avg_latency_ms"] += elapsed_ms
                snapshot["last_error"] = f"Kaynak zaman asimina ugradi ({deadline_seconds}s)"
                future.cancel()
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        merged = self._deduplicate(all_papers)
        merged = self._enrich_with_pdf_resolver(merged, search_mode, max_results)
        merged = [self._annotate_paper(paper) for paper in merged]

        if language:
            merged = self._filter_by_language(merged, language)
        if search_mode == "pdf":
            merged = [paper for paper in merged if paper.can_download]

        query_words = set(word.lower() for word in query.split() if len(word) > 2)
        if len(queries_to_run) > 1:
            query_words.update(word.lower() for word in queries_to_run[1].split() if len(word) > 2)

        for paper in merged:
            paper.quality_score = self._score_paper(paper, query, query_words, search_mode)

        merged.sort(key=lambda paper: paper.quality_score, reverse=True)
        final_papers = merged[:max_results]

        final_source_counts: Dict[str, int] = {}
        for paper in final_papers:
            final_source_counts[paper.source] = final_source_counts.get(paper.source, 0) + 1

        for source, snapshot in source_health.items():
            query_runs = snapshot["query_runs"] or 1
            result_count = snapshot["result_count"]
            success_runs = snapshot["success_runs"]
            availability = success_runs / query_runs
            kept_count = final_source_counts.get(source, 0)
            pdf_ratio = (snapshot["pdf_candidates"] / result_count) if result_count else 0.0
            kept_ratio = (kept_count / result_count) if result_count else 0.0
            snapshot["kept_count"] = kept_count
            snapshot["duplicate_count"] = max(0, result_count - kept_count)
            snapshot["avg_latency_ms"] = round(snapshot["avg_latency_ms"] / query_runs, 1)
            snapshot["health_score"] = round(
                100
                * (
                    (availability * 0.4)
                    + (pdf_ratio * 0.2)
                    + (kept_ratio * 0.15)
                    + (snapshot["reliability"] * 0.25)
                ),
                1,
            )

        source_stats = {source: data["result_count"] for source, data in source_health.items()}
        self.last_source_stats = dict(source_stats)
        self.last_source_health = dict(source_health)
        return final_papers, dict(source_stats), dict(source_health)

    def _collect_future_result(
        self,
        future,
        meta: dict,
        source_health: Dict[str, dict],
        all_papers: List[Paper],
    ):
        api_name = meta["api_name"]
        elapsed_ms = round((time.time() - meta["started_at"]) * 1000, 1)
        snapshot = source_health[api_name]

        try:
            results = future.result()
            snapshot["success_runs"] += 1
            snapshot["avg_latency_ms"] += elapsed_ms

            annotated_results = [self._annotate_paper(paper) for paper in results]
            snapshot["result_count"] += len(annotated_results)
            snapshot["pdf_candidates"] += sum(1 for paper in annotated_results if paper.can_download)
            all_papers.extend(annotated_results)
        except Exception as exc:
            snapshot["error_runs"] += 1
            snapshot["avg_latency_ms"] += elapsed_ms
            snapshot["last_error"] = str(exc)[:180]
            print(f"[SearchEngine] {api_name} failed: {exc}")

    @staticmethod
    def _filter_by_language(papers: List[Paper], lang: str) -> List[Paper]:
        if lang == "all":
            return papers

        turkish_chars = set(
            "\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00c7\u011e\u0130\u00d6\u015e\u00dc"
        )
        filtered = []
        for paper in papers:
            text = f"{paper.title or ''} {paper.abstract or ''}"
            has_turkish = any(char in turkish_chars for char in text)
            if lang == "tr" and has_turkish:
                filtered.append(paper)
            elif lang == "en" and not has_turkish:
                filtered.append(paper)
            elif lang not in ("tr", "en"):
                filtered.append(paper)
        return filtered

    def _deduplicate(self, papers: List[Paper]) -> List[Paper]:
        unique: Dict[str, Paper] = {}

        for paper in papers:
            key = self._paper_key(paper)
            if key not in unique:
                unique[key] = paper
                continue
            unique[key] = self._merge_papers(unique[key], paper)

        return list(unique.values())

    @staticmethod
    def _paper_key(paper: Paper) -> str:
        if paper.doi:
            return f"doi:{paper.doi.lower().strip()}"
        title = re.sub(r"\W+", "", (paper.title or "").lower())
        return f"title:{title[:140]}"

    def _merge_papers(self, left: Paper, right: Paper) -> Paper:
        winner = left
        other = right
        if self._merge_rank(right) > self._merge_rank(left):
            winner, other = right, left

        if not winner.title and other.title:
            winner.title = other.title
        if len(other.abstract or "") > len(winner.abstract or ""):
            winner.abstract = other.abstract
        if len(other.authors) > len(winner.authors):
            winner.authors = list(other.authors)
        if not winner.doi and other.doi:
            winner.doi = other.doi
        if (other.citation_count or 0) > (winner.citation_count or 0):
            winner.citation_count = other.citation_count
        if not winner.url and other.url:
            winner.url = other.url
        if not winner.journal and other.journal:
            winner.journal = other.journal
        if not winner.year and other.year:
            winner.year = other.year
        if other.open_access:
            winner.open_access = True
        if pdf_status_weight(getattr(other, "pdf_status", "no_pdf")) > pdf_status_weight(
            getattr(winner, "pdf_status", "no_pdf")
        ):
            winner.pdf_url = other.pdf_url
            winner.pdf_status = other.pdf_status
            winner.download_strategy = other.download_strategy
            winner.oa_confidence = other.oa_confidence

        return self._annotate_paper(winner)

    @staticmethod
    def _merge_rank(paper: Paper) -> Tuple[float, float, int, int]:
        completeness = sum(
            1
            for value in (
                paper.abstract,
                paper.doi,
                paper.pdf_url,
                paper.url,
                paper.journal,
                paper.year,
            )
            if value
        )
        quality = quality_signal_tuple(paper)
        return (
            quality[0] + quality[1],
            float(paper.citation_count or 0),
            quality[2],
            completeness,
        )

    def _enrich_with_pdf_resolver(self, papers: List[Paper], search_mode: str, max_results: int) -> List[Paper]:
        if search_mode in {"balanced", "fast", "pdf"} and sum(1 for paper in papers if paper.can_download) >= max_results:
            return papers

        resolver_limit = 4
        if search_mode in {"wide", "biomedical", "ai", "books"}:
            resolver_limit = config.PDF_RESOLVER_SEARCH_LIMIT
        if search_mode == "pdf":
            resolver_limit = config.PDF_RESOLVER_SEARCH_LIMIT * 2

        candidates = [
            paper
            for paper in papers
            if not paper.can_download and self._has_pdf_resolution_signal(paper)
        ][:resolver_limit]

        for paper in candidates:
            resolution = self.pdf_resolver.resolve_for_search(paper)
            if resolution.found:
                self.pdf_resolver.apply(paper, resolution)
                self._annotate_paper(paper)
        return papers

    @staticmethod
    def _has_pdf_resolution_signal(paper: Paper) -> bool:
        if paper.doi:
            return True
        if paper.source in {"arXiv", "bioRxiv", "medRxiv"}:
            return True
        url = (paper.url or "").lower()
        return bool(SearchEngine._extract_pmcid(url)) or "pmc.ncbi.nlm.nih.gov" in url or "arxiv.org" in url

    @staticmethod
    def _extract_pmcid(value: str) -> str:
        match = re.search(r"\bPMC\d+\b", value or "", re.IGNORECASE)
        return match.group(0).upper() if match else ""

    def _annotate_paper(self, paper: Paper) -> Paper:
        source_profile = get_source_profile(paper.source)
        paper.source_category = source_profile.category
        paper.source_reliability = source_profile.reliability
        if not paper.url and paper.doi:
            paper.url = f"https://doi.org/{paper.doi}"

        paper.download_strategy = infer_download_strategy(paper.pdf_url, paper.url, paper.source)
        paper.pdf_status = infer_pdf_status(paper.pdf_url, paper.url, paper.source, paper.open_access)
        paper.oa_confidence = infer_oa_confidence(paper.pdf_status, paper.open_access, paper.source)
        paper.open_access = bool(paper.open_access or paper.oa_confidence >= 0.62)
        if not is_downloadable(paper.pdf_status, paper.pdf_url, paper.url, paper.download_strategy):
            if paper.download_status == "not_started":
                paper.download_reason = paper.download_reason or "Indirilebilir PDF adayi bulunamadi"
        return paper

    @staticmethod
    def _mode_profile(search_mode: str) -> dict:
        profiles = {
            "fast": {"wide": False},
            "wide": {"wide": True},
            "pdf": {"wide": False, "pdf_first": True},
            "books": {
                "wide": True,
                "sources": ["DataCite", "DOAB", "Open Library", "Google Books", "Internet Archive"],
            },
            "biomedical": {
                "wide": True,
                "sources": ["Europe PMC", "PubMed", "bioRxiv", "medRxiv", "PLOS", "OpenAlex"],
            },
            "ai": {
                "wide": True,
                "sources": ["arXiv", "DBLP", "Semantic Scholar", "OpenAlex", "CORE", "OpenAIRE"],
            },
        }
        return profiles.get(search_mode or "balanced", {})

    def _score_paper(self, paper: Paper, query: str, query_words: set, search_mode: str = "balanced") -> float:
        title_str = (paper.title or "").lower()
        abstract_str = (paper.abstract or "").lower()
        score = 0.0

        if query.lower() in title_str:
            score += 36

        title_matches = sum(1 for word in query_words if word in title_str)
        abstract_matches = sum(1 for word in query_words if word in abstract_str)
        total_terms = max(1, len(query_words))
        title_coverage = title_matches / total_terms
        abstract_coverage = abstract_matches / total_terms
        score += title_matches * 5.5
        score += abstract_matches * 0.9
        score += title_coverage * 18
        score += abstract_coverage * 6
        if title_matches == total_terms:
            score += 16
        if title_matches == 0 and abstract_matches == 0:
            score -= 18

        citations = float(min(paper.citation_count or 0, 1500))
        score += citations / 50
        score += paper.source_reliability * 20
        score += paper.oa_confidence * 16
        score += pdf_status_weight(paper.pdf_status) * 3.2

        if paper.doi:
            score += 3
        if paper.abstract:
            score += 2
        if paper.can_download:
            score += 8

        if paper.year:
            age = max(0, self.current_year - int(paper.year))
            score += max(0, 6 - min(age, 6))

        if search_mode == "pdf":
            score += 28 if paper.can_download else -45
            score += 10 if paper.pdf_status == "verified_pdf" else 0
        elif search_mode == "books":
            score += 24 if paper.is_book or paper.source_category in {"book", "archive"} else -12
        elif search_mode == "biomedical":
            if paper.source_category in {"biomedical", "preprint", "oa_journal"}:
                score += 14
            if paper.source in {"Europe PMC", "PubMed", "bioRxiv", "medRxiv", "PLOS"}:
                score += 8
        elif search_mode == "ai":
            if paper.source in {"arXiv", "DBLP", "Semantic Scholar", "OpenAlex", "CORE"}:
                score += 10
            if any(term in title_str for term in ("learning", "neural", "model", "vision", "language", "ai")):
                score += 6

        if paper.is_book and search_mode != "books":
            score -= 4

        return round(score, 3)

    def get_available_sources(self) -> List[str]:
        return [api.name for api in self.stable_apis]

    def get_experimental_sources(self) -> List[str]:
        return [api.name for api in self.experimental_apis]

    def get_all_sources(self) -> List[str]:
        return [api.name for api in self.apis]
