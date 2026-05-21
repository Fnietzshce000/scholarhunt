import os
import re
import threading
import time
import uuid

from flask import Flask, jsonify, render_template, request, send_file, url_for

import config
from api.opencitations import OpenCitationsAPI
from api.semantic_scholar import SemanticScholarAPI
from database import Database
from services.download_profiles import summarize_download_strategies, summarize_pdf_statuses
from services.downloader import DownloadManager
from services.exporter import Exporter
from services.organizer import FileOrganizer
from services.search_engine import SearchEngine


app = Flask(__name__, template_folder="templates", static_folder="static")

search_engine = SearchEngine()
download_manager = DownloadManager()
organizer = FileOrganizer()
exporter = Exporter()
db = Database()
opencitations = OpenCitationsAPI()

_result_sessions = {}
_exports = {}
_state_lock = threading.Lock()
_MAX_RESULT_SESSIONS = 50
_MAX_EXPORTS = 50

VALID_ORGANIZE_MODES = {"year", "source", "topic"}
VALID_EXPORT_FORMATS = {"pdf", "notebook", "csv", "bibtex"}
VALID_SEARCH_MODES = {"balanced", "fast", "wide", "pdf", "books", "biomedical", "ai"}


def _prune_store(store: dict, limit: int):
    overflow = len(store) - limit
    if overflow <= 0:
        return

    oldest_keys = sorted(store, key=lambda key: store[key]["created_at"])[:overflow]
    for key in oldest_keys:
        store.pop(key, None)


def _store_result_session(query: str, papers: list, source_health: dict = None) -> str:
    result_id = uuid.uuid4().hex
    with _state_lock:
        _result_sessions[result_id] = {
            "query": query,
            "papers": list(papers),
            "source_health": dict(source_health or {}),
            "created_at": time.time(),
        }
        _prune_store(_result_sessions, _MAX_RESULT_SESSIONS)
    return result_id


def _get_result_session(result_id: str):
    if not result_id:
        return None

    with _state_lock:
        session = _result_sessions.get(result_id)
        if not session:
            return None
        return {
            "query": session["query"],
            "papers": list(session["papers"]),
            "source_health": dict(session.get("source_health") or {}),
        }


def _store_export(filepath: str) -> str:
    export_id = uuid.uuid4().hex
    with _state_lock:
        _exports[export_id] = {
            "filepath": filepath,
            "created_at": time.time(),
        }
        _prune_store(_exports, _MAX_EXPORTS)
    return export_id


def _get_export_path(export_id: str) -> str:
    with _state_lock:
        export = _exports.get(export_id)
        return export["filepath"] if export else ""


def _parse_optional_int(value, field_name: str, minimum: int = None, maximum: int = None):
    if value in (None, ""):
        return None

    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} sayisal olmali") from exc

    if minimum is not None and parsed < minimum:
        raise ValueError(f"{field_name} en az {minimum} olmali")
    if maximum is not None and parsed > maximum:
        raise ValueError(f"{field_name} en fazla {maximum} olmali")
    return parsed


def _safe_export_stem(query: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (query or "").strip())
    cleaned = cleaned.strip("._")
    return (cleaned or "arama")[:40]


def _apply_settings(settings: dict):
    download_dir = settings.get("download_dir")
    if isinstance(download_dir, str) and download_dir.strip():
        config.DOWNLOAD_DIR = download_dir.strip()

    max_results = settings.get("max_results")
    if isinstance(max_results, int) and max_results > 0:
        config.DEFAULT_MAX_RESULTS = max_results

    organize_by = settings.get("organize_by")
    if organize_by in VALID_ORGANIZE_MODES:
        config.ORGANIZE_BY = organize_by

    max_concurrent = settings.get("max_concurrent")
    if isinstance(max_concurrent, int) and max_concurrent > 0:
        config.MAX_CONCURRENT_DOWNLOADS = max_concurrent


def _normalize_settings_payload(data: dict) -> dict:
    updates = {}

    if "download_dir" in data:
        download_dir = str(data.get("download_dir", "")).strip()
        if not download_dir:
            raise ValueError("Indirme klasoru bos olamaz")
        updates["download_dir"] = download_dir

    if "max_results" in data:
        updates["max_results"] = _parse_optional_int(data.get("max_results"), "Maksimum sonuc", 1, 1000)

    if "organize_by" in data:
        organize_by = data.get("organize_by")
        if organize_by not in VALID_ORGANIZE_MODES:
            raise ValueError("Gecersiz organizasyon tipi")
        updates["organize_by"] = organize_by

    if "max_concurrent" in data:
        updates["max_concurrent"] = _parse_optional_int(data.get("max_concurrent"), "Eszamanli indirme", 1, 20)

    return updates


def _load_persisted_settings():
    _apply_settings(db.get_settings())


def _paper_downloadable_count(papers: list) -> int:
    return sum(1 for paper in papers if getattr(paper, "can_download", False))


def _extract_doi_identifier(value: str) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^DOI:", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text, flags=re.IGNORECASE).strip()
    return text if text.lower().startswith("10.") else ""


_load_persisted_settings()
os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/search", methods=["POST"])
def api_search():
    data = request.get_json(silent=True) or {}
    query = data.get("query", "").strip()
    if not query:
        return jsonify({"error": "Arama terimi gerekli"}), 400

    try:
        max_results = _parse_optional_int(
            data.get("max_results", config.DEFAULT_MAX_RESULTS),
            "Maksimum sonuc",
            1,
            1000,
        ) or config.DEFAULT_MAX_RESULTS
        year_from = _parse_optional_int(data.get("year_from"), "Baslangic yili", 1900, 2100)
        year_to = _parse_optional_int(data.get("year_to"), "Bitis yili", 1900, 2100)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if year_from and year_to and year_from > year_to:
        return jsonify({"error": "Baslangic yili bitis yilindan buyuk olamaz"}), 400

    include_experimental = bool(data.get("include_experimental", False))
    available_sources = search_engine.get_all_sources()
    sources = data.get("sources")
    if sources is not None:
        if not isinstance(sources, list):
            return jsonify({"error": "Kaynak listesi gecersiz"}), 400
        if not sources:
            return jsonify({"error": "En az bir kaynak secin"}), 400
        sources = [source for source in sources if source in available_sources]
        if not sources:
            return jsonify({"error": "Gecerli kaynak bulunamadi"}), 400

    language = data.get("language")
    deep_search = bool(data.get("deep_search", False))
    search_mode = str(data.get("search_mode") or "balanced").strip()
    if search_mode not in VALID_SEARCH_MODES:
        return jsonify({"error": "Gecersiz arama modu"}), 400
    mode_uses_wide_sources = search_mode in {"wide", "books", "biomedical", "ai"}
    used_sources = sources or (
        search_engine.get_all_sources()
        if include_experimental or mode_uses_wide_sources
        else search_engine.get_available_sources()
    )

    start_time = time.time()
    papers, source_stats, source_health = search_engine.search(
        query=query,
        max_results=max_results,
        year_from=year_from,
        year_to=year_to,
        sources=sources,
        language=language,
        deep_search=deep_search,
        include_experimental=include_experimental,
        search_mode=search_mode,
    )
    search_time = round(time.time() - start_time, 2)
    result_id = _store_result_session(query, papers, source_health)

    db.save_search(query, papers, used_sources, year_from, year_to)

    downloadable_count = _paper_downloadable_count(papers)
    pdf_status_summary = summarize_pdf_statuses(papers)
    download_strategy_summary = summarize_download_strategies(papers)
    db.save_stats(query, source_stats, len(papers), downloadable_count, search_time, health_stats=source_health)

    return jsonify(
        {
            "result_id": result_id,
            "query": query,
            "total": len(papers),
            "papers": [paper.to_dict() for paper in papers],
            "source_stats": source_stats,
            "source_health": source_health,
            "search_time": search_time,
            "pdf_count": downloadable_count,
            "downloadable_count": downloadable_count,
            "pdf_status_summary": pdf_status_summary,
            "download_strategy_summary": download_strategy_summary,
        }
    )


@app.route("/api/sources")
def api_sources():
    sources = search_engine.get_available_sources()
    experimental_sources = search_engine.get_experimental_sources()
    all_sources = search_engine.get_all_sources()
    return jsonify(
        {
            "sources": sources,
            "experimental_sources": experimental_sources,
            "all_sources": all_sources,
            "count": len(sources),
            "all_count": len(all_sources),
        }
    )


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(silent=True) or {}
    result_id = str(data.get("result_id", "")).strip()
    session = _get_result_session(result_id)
    if not session:
        return jsonify({"error": "Arama oturumu bulunamadi. Lutfen tekrar arama yapin"}), 410

    indices = []
    for raw_index in data.get("indices", []):
        try:
            index = int(raw_index)
        except (TypeError, ValueError):
            continue
        if 0 <= index < len(session["papers"]):
            indices.append(index)

    papers_to_download = [session["papers"][index] for index in indices if session["papers"][index].can_download]
    if not papers_to_download:
        return jsonify({"error": "Indirilecek makale yok"}), 400
    if download_manager.get_progress().get("status") == "downloading":
        return jsonify({"error": "Baska bir indirme zaten suruyor"}), 409

    download_dir = str(data.get("download_dir", config.DOWNLOAD_DIR)).strip() or config.DOWNLOAD_DIR
    organize_mode = data.get("organize", config.ORGANIZE_BY)
    if organize_mode not in VALID_ORGANIZE_MODES:
        return jsonify({"error": "Gecersiz organizasyon tipi"}), 400

    def do_download():
        download_results = download_manager.download_papers(papers_to_download, download_dir)
        succeeded_titles = set(download_results.keys())
        organizer.organize(
            download_dir,
            [paper for paper in papers_to_download if paper.title in succeeded_titles],
            mode=organize_mode,
        )

    thread = threading.Thread(target=do_download, daemon=True)
    thread.start()
    return jsonify({"status": "started", "total": len(papers_to_download)})


@app.route("/api/download/progress")
def api_download_progress():
    return jsonify(download_manager.get_progress())


@app.route("/api/download/cancel", methods=["POST"])
def api_download_cancel():
    download_manager.cancel()
    return jsonify({"status": "cancelled"})


@app.route("/api/export", methods=["POST"])
def api_export():
    data = request.get_json(silent=True) or {}
    fmt = data.get("format", "notebook")
    if fmt not in VALID_EXPORT_FORMATS:
        return jsonify({"error": "Gecersiz format"}), 400

    result_id = str(data.get("result_id", "")).strip()
    session = _get_result_session(result_id)
    if not session:
        return jsonify({"error": "Arama oturumu bulunamadi. Lutfen tekrar arama yapin"}), 410

    papers = session["papers"]
    if not papers:
        return jsonify({"error": "Disa aktarilacak sonuc yok"}), 400

    query = data.get("query") or session["query"] or "arama"
    export_dir = config.DOWNLOAD_DIR
    os.makedirs(export_dir, exist_ok=True)

    safe_query = _safe_export_stem(query)
    timestamp = time.strftime("%Y%m%d_%H%M%S")

    if fmt == "pdf":
        filepath = os.path.join(export_dir, f"rapor_{safe_query}_{timestamp}.pdf")
        exporter.export_pdf_report(papers, query, filepath)
    elif fmt == "notebook":
        filepath = os.path.join(export_dir, f"notebook_{safe_query}_{timestamp}.md")
        exporter.export_notebook(papers, query, filepath)
    elif fmt == "csv":
        filepath = os.path.join(export_dir, f"sonuclar_{safe_query}_{timestamp}.csv")
        exporter.export_csv(papers, filepath)
    else:
        filepath = os.path.join(export_dir, f"referanslar_{safe_query}_{timestamp}.bib")
        exporter.export_bibtex(papers, filepath)

    export_id = _store_export(filepath)
    return jsonify(
        {
            "status": "success",
            "export_id": export_id,
            "format": fmt,
            "filename": os.path.basename(filepath),
            "download_url": url_for("api_export_download", export_id=export_id),
        }
    )


@app.route("/api/export/download/<export_id>")
def api_export_download(export_id):
    filepath = _get_export_path(export_id)
    if not filepath or not os.path.exists(filepath):
        return jsonify({"error": "Dosya bulunamadi"}), 404
    return send_file(filepath, as_attachment=True, download_name=os.path.basename(filepath))


@app.route("/api/history")
def api_history():
    return jsonify({"history": db.get_search_history()})


@app.route("/api/history/<int:search_id>", methods=["DELETE"])
def api_history_delete(search_id):
    db.delete_search(search_id)
    return jsonify({"status": "deleted"})


@app.route("/api/favorites")
def api_favorites():
    return jsonify({"favorites": db.get_favorites()})


@app.route("/api/favorites", methods=["POST"])
def api_favorites_add():
    data = request.get_json(silent=True) or {}
    query = data.get("query", "").strip()
    if not query:
        return jsonify({"error": "Arama terimi gerekli"}), 400

    fav_id = db.add_favorite(
        query=query,
        sources=data.get("sources"),
        year_from=data.get("year_from"),
        year_to=data.get("year_to"),
        language=data.get("language"),
        note=data.get("note", ""),
    )
    if fav_id == -1:
        return jsonify({"error": "Bu arama zaten favorilerde"}), 409
    return jsonify({"status": "added", "id": fav_id})


@app.route("/api/favorites/<int:fav_id>", methods=["DELETE"])
def api_favorites_delete(fav_id):
    db.delete_favorite(fav_id)
    return jsonify({"status": "deleted"})


@app.route("/api/snowball", methods=["POST"])
def api_snowball():
    data = request.get_json(silent=True) or {}
    paper_id = str(data.get("paper_id") or "").strip()
    direction = data.get("direction", "references")

    if not paper_id:
        return jsonify({"error": "paper_id (DOI or Corpus ID) gerekli"}), 400
    if direction not in {"references", "citations"}:
        return jsonify({"error": "Yon references veya citations olmali"}), 400

    doi = _extract_doi_identifier(paper_id)
    semantic_paper_id = f"DOI:{doi}" if doi else paper_id

    start_time = time.time()
    ss_api = SemanticScholarAPI()

    if direction == "citations":
        semantic_papers = ss_api.get_citations(semantic_paper_id)
        coci_papers = opencitations.get_citations(doi) if doi else []
    else:
        semantic_papers = ss_api.get_references(semantic_paper_id)
        coci_papers = opencitations.get_references(doi) if doi else []

    papers = search_engine._deduplicate(semantic_papers + coci_papers)
    papers = [search_engine._annotate_paper(paper) for paper in papers]
    source_stats = {}
    for paper in papers:
        source_stats[paper.source] = source_stats.get(paper.source, 0) + 1
    if not source_stats:
        source_stats = {"Semantic Scholar": 0, "OpenCitations": 0}

    source_health = {
        source: {
            "source": source,
            "result_count": count,
            "category": "citation_graph" if source == "OpenCitations" else "metadata",
        }
        for source, count in source_stats.items()
    }

    search_time = round(time.time() - start_time, 2)
    result_id = _store_result_session(f"{direction}:{paper_id}", papers, source_health)
    downloadable_count = _paper_downloadable_count(papers)

    return jsonify(
        {
            "result_id": result_id,
            "query": f"[Kar Topu] {direction.capitalize()} for {paper_id}",
            "total": len(papers),
            "papers": [paper.to_dict() for paper in papers],
            "source_stats": source_stats,
            "source_health": source_health,
            "search_time": search_time,
            "pdf_count": downloadable_count,
            "downloadable_count": downloadable_count,
            "pdf_status_summary": summarize_pdf_statuses(papers),
            "download_strategy_summary": summarize_download_strategies(papers),
        }
    )


@app.route("/api/library/scan", methods=["POST"])
def api_library_scan():
    data = request.get_json(silent=True) or {}
    dir_path = data.get("dir_path")
    if not dir_path:
        return jsonify({"error": "Klasor yolu gerekli"}), 400

    from services.library_manager import LibraryManager

    try:
        manager = LibraryManager()
        result = manager.scan_directory(dir_path)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/stats")
def api_stats():
    return jsonify(db.get_stats_summary())


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "GET":
        return jsonify(
            {
                "download_dir": config.DOWNLOAD_DIR,
                "max_results": config.DEFAULT_MAX_RESULTS,
                "organize_by": config.ORGANIZE_BY,
                "max_concurrent": config.MAX_CONCURRENT_DOWNLOADS,
            }
        )

    data = request.get_json(silent=True) or {}
    try:
        updates = _normalize_settings_payload(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    db.save_settings(updates)
    _apply_settings(updates)
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)
    return jsonify(
        {
            "status": "updated",
            "settings": {
                "download_dir": config.DOWNLOAD_DIR,
                "max_results": config.DEFAULT_MAX_RESULTS,
                "organize_by": config.ORGANIZE_BY,
                "max_concurrent": config.MAX_CONCURRENT_DOWNLOADS,
            },
        }
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
