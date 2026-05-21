import json
import sqlite3
from typing import Dict

import config


class Database:
    """SQLite database for search history, favorites, paper records, and settings."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or config.DATABASE_PATH
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS searches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    result_count INTEGER,
                    sources TEXT,
                    year_from INTEGER,
                    year_to INTEGER,
                    created_at TEXT DEFAULT (datetime('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS papers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    search_id INTEGER,
                    title TEXT,
                    authors TEXT,
                    year INTEGER,
                    abstract TEXT,
                    doi TEXT,
                    pdf_url TEXT,
                    source TEXT,
                    url TEXT,
                    citation_count INTEGER,
                    journal TEXT,
                    downloaded INTEGER DEFAULT 0,
                    download_path TEXT,
                    pdf_status TEXT DEFAULT 'no_pdf',
                    source_category TEXT,
                    oa_confidence REAL DEFAULT 0,
                    source_reliability REAL DEFAULT 0,
                    quality_score REAL DEFAULT 0,
                    download_strategy TEXT DEFAULT 'auto',
                    FOREIGN KEY (search_id) REFERENCES searches(id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS favorites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    sources TEXT,
                    year_from INTEGER,
                    year_to INTEGER,
                    language TEXT,
                    note TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT,
                    source_stats TEXT,
                    total_results INTEGER,
                    total_pdfs INTEGER,
                    search_time REAL,
                    health_stats TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

            self._ensure_column(conn, "papers", "pdf_status", "TEXT DEFAULT 'no_pdf'")
            self._ensure_column(conn, "papers", "source_category", "TEXT")
            self._ensure_column(conn, "papers", "oa_confidence", "REAL DEFAULT 0")
            self._ensure_column(conn, "papers", "source_reliability", "REAL DEFAULT 0")
            self._ensure_column(conn, "papers", "quality_score", "REAL DEFAULT 0")
            self._ensure_column(conn, "papers", "download_strategy", "TEXT DEFAULT 'auto'")
            self._ensure_column(conn, "stats", "health_stats", "TEXT")

            conn.execute("CREATE INDEX IF NOT EXISTS idx_papers_search_id ON papers(search_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_papers_source ON papers(source)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_papers_pdf_status ON papers(pdf_status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_searches_created_at ON searches(created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_stats_created_at ON stats(created_at DESC)")
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_favorites_lookup
                ON favorites(query, sources, year_from, year_to, language, note)
                """
            )

            self._migrate_favorites_table(conn)
            conn.commit()

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str):
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _migrate_favorites_table(self, conn: sqlite3.Connection):
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'favorites'"
        ).fetchone()
        table_sql = row[0] if row else ""
        normalized_sql = " ".join(table_sql.split()).lower()
        if "query text not null unique" not in normalized_sql:
            return

        conn.execute("ALTER TABLE favorites RENAME TO favorites_legacy")
        conn.execute(
            """
            CREATE TABLE favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT NOT NULL,
                sources TEXT,
                year_from INTEGER,
                year_to INTEGER,
                language TEXT,
                note TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """
        )

        legacy_rows = conn.execute(
            """
            SELECT query, sources, year_from, year_to, language, note, created_at
            FROM favorites_legacy
            ORDER BY created_at DESC
            """
        ).fetchall()

        for query, sources, year_from, year_to, language, note, created_at in legacy_rows:
            if self._favorite_exists(conn, query, sources, year_from, year_to, language, note):
                continue

            conn.execute(
                """
                INSERT INTO favorites (query, sources, year_from, year_to, language, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (query, sources, year_from, year_to, language, note, created_at),
            )

        conn.execute("DROP TABLE favorites_legacy")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_favorites_lookup
            ON favorites(query, sources, year_from, year_to, language, note)
            """
        )

    @staticmethod
    def _favorite_exists(
        conn: sqlite3.Connection,
        query: str,
        sources: str,
        year_from: int = None,
        year_to: int = None,
        language: str = None,
        note: str = "",
    ) -> bool:
        row = conn.execute(
            """
            SELECT 1
            FROM favorites
            WHERE query = ?
              AND COALESCE(sources, '[]') = COALESCE(?, '[]')
              AND COALESCE(year_from, -1) = COALESCE(?, -1)
              AND COALESCE(year_to, -1) = COALESCE(?, -1)
              AND COALESCE(language, '') = COALESCE(?, '')
              AND COALESCE(note, '') = COALESCE(?, '')
            LIMIT 1
            """,
            (query, sources, year_from, year_to, language, note or ""),
        ).fetchone()
        return row is not None

    def save_search(
        self,
        query: str,
        papers: list,
        sources: list = None,
        year_from: int = None,
        year_to: int = None,
    ) -> int:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO searches (query, result_count, sources, year_from, year_to)
                VALUES (?, ?, ?, ?, ?)
                """,
                (query, len(papers), json.dumps(sources or []), year_from, year_to),
            )
            search_id = cursor.lastrowid
            for paper in papers:
                conn.execute(
                    """
                    INSERT INTO papers (
                        search_id, title, authors, year, abstract, doi, pdf_url, source, url,
                        citation_count, journal, pdf_status, source_category, oa_confidence,
                        source_reliability, quality_score, download_strategy
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        search_id,
                        paper.title,
                        json.dumps(paper.authors),
                        paper.year,
                        paper.abstract,
                        paper.doi,
                        paper.pdf_url,
                        paper.source,
                        paper.url,
                        paper.citation_count,
                        paper.journal,
                        paper.pdf_status,
                        paper.source_category,
                        paper.oa_confidence,
                        paper.source_reliability,
                        paper.quality_score,
                        paper.download_strategy,
                    ),
                )
            conn.commit()
            return search_id

    def save_stats(
        self,
        query: str,
        source_stats: dict,
        total: int,
        pdfs: int,
        search_time: float,
        health_stats: dict = None,
    ):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO stats (query, source_stats, total_results, total_pdfs, search_time, health_stats)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    query,
                    json.dumps(source_stats),
                    total,
                    pdfs,
                    search_time,
                    json.dumps(health_stats or {}),
                ),
            )
            conn.commit()

    def get_search_history(self, limit: int = 20) -> list:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM searches ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_papers_by_search(self, search_id: int) -> list:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM papers WHERE search_id = ?", (search_id,)).fetchall()
            return [dict(row) for row in rows]

    def delete_search(self, search_id: int):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM papers WHERE search_id = ?", (search_id,))
            conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
            conn.commit()

    def add_favorite(
        self,
        query: str,
        sources: list = None,
        year_from: int = None,
        year_to: int = None,
        language: str = None,
        note: str = "",
    ) -> int:
        sources_json = json.dumps(sources or [])
        with sqlite3.connect(self.db_path) as conn:
            if self._favorite_exists(conn, query, sources_json, year_from, year_to, language, note):
                return -1

            cursor = conn.execute(
                """
                INSERT INTO favorites (query, sources, year_from, year_to, language, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (query, sources_json, year_from, year_to, language, note),
            )
            conn.commit()
            return cursor.lastrowid

    def get_favorites(self) -> list:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM favorites ORDER BY created_at DESC").fetchall()
            return [dict(row) for row in rows]

    def delete_favorite(self, fav_id: int):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM favorites WHERE id = ?", (fav_id,))
            conn.commit()

    def get_stats_summary(self) -> dict:
        with sqlite3.connect(self.db_path) as conn:
            total_searches = conn.execute("SELECT COUNT(*) FROM searches").fetchone()[0]
            total_papers = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
            total_favorites = conn.execute("SELECT COUNT(*) FROM favorites").fetchone()[0]

            source_totals: Dict[str, int] = {}
            source_health: Dict[str, dict] = {}
            rows = conn.execute("SELECT source_stats, health_stats FROM stats").fetchall()
            for source_stats_raw, health_stats_raw in rows:
                try:
                    stats = json.loads(source_stats_raw or "{}")
                    for source, count in stats.items():
                        source_totals[source] = source_totals.get(source, 0) + int(count or 0)
                except (json.JSONDecodeError, TypeError, ValueError):
                    pass

                try:
                    health_stats = json.loads(health_stats_raw or "{}")
                except (json.JSONDecodeError, TypeError):
                    health_stats = {}

                for source, snapshot in health_stats.items():
                    item = source_health.setdefault(
                        source,
                        {
                            "source": source,
                            "category": snapshot.get("category", "metadata"),
                            "reliability": 0.0,
                            "query_runs": 0,
                            "success_runs": 0,
                            "error_runs": 0,
                            "result_count": 0,
                            "pdf_candidates": 0,
                            "kept_count": 0,
                            "duplicate_count": 0,
                            "avg_latency_ms_sum": 0.0,
                            "health_score_sum": 0.0,
                            "samples": 0,
                            "last_error": "",
                        },
                    )
                    item["reliability"] = max(item["reliability"], float(snapshot.get("reliability", 0.0) or 0.0))
                    item["query_runs"] += int(snapshot.get("query_runs", 0) or 0)
                    item["success_runs"] += int(snapshot.get("success_runs", 0) or 0)
                    item["error_runs"] += int(snapshot.get("error_runs", 0) or 0)
                    item["result_count"] += int(snapshot.get("result_count", 0) or 0)
                    item["pdf_candidates"] += int(snapshot.get("pdf_candidates", 0) or 0)
                    item["kept_count"] += int(snapshot.get("kept_count", 0) or 0)
                    item["duplicate_count"] += int(snapshot.get("duplicate_count", 0) or 0)
                    item["avg_latency_ms_sum"] += float(snapshot.get("avg_latency_ms", 0.0) or 0.0)
                    item["health_score_sum"] += float(snapshot.get("health_score", 0.0) or 0.0)
                    item["samples"] += 1
                    if snapshot.get("last_error"):
                        item["last_error"] = snapshot["last_error"]

            recent_stats = []
            rows2 = conn.execute(
                """
                SELECT query, source_stats, total_results, total_pdfs, search_time, created_at
                FROM stats
                ORDER BY created_at DESC
                LIMIT 10
                """
            ).fetchall()
            for row in rows2:
                recent_stats.append(
                    {
                        "query": row[0],
                        "source_stats": json.loads(row[1]) if row[1] else {},
                        "total_results": row[2],
                        "total_pdfs": row[3],
                        "search_time": row[4],
                        "created_at": row[5],
                    }
                )

            pdf_status_totals = {
                row[0] or "unknown": row[1]
                for row in conn.execute(
                    "SELECT COALESCE(pdf_status, 'unknown'), COUNT(*) FROM papers GROUP BY COALESCE(pdf_status, 'unknown')"
                ).fetchall()
            }
            download_strategy_totals = {
                row[0] or "unknown": row[1]
                for row in conn.execute(
                    """
                    SELECT COALESCE(download_strategy, 'unknown'), COUNT(*)
                    FROM papers
                    GROUP BY COALESCE(download_strategy, 'unknown')
                    """
                ).fetchall()
            }

            normalized_health = []
            for item in source_health.values():
                samples = max(1, item.pop("samples"))
                avg_latency_ms = round(item.pop("avg_latency_ms_sum") / samples, 1)
                health_score = round(item.pop("health_score_sum") / samples, 1)
                item["avg_latency_ms"] = avg_latency_ms
                item["health_score"] = health_score
                normalized_health.append(item)

            normalized_health.sort(key=lambda item: item["health_score"], reverse=True)

            return {
                "total_searches": total_searches,
                "total_papers": total_papers,
                "total_favorites": total_favorites,
                "source_totals": source_totals,
                "source_health": normalized_health,
                "pdf_status_totals": pdf_status_totals,
                "download_strategy_totals": download_strategy_totals,
                "recent_searches": recent_stats,
            }

    def get_settings(self) -> dict:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()

        settings = {}
        for key, raw_value in rows:
            try:
                settings[key] = json.loads(raw_value)
            except (json.JSONDecodeError, TypeError):
                settings[key] = raw_value
        return settings

    def save_settings(self, settings: dict):
        if not settings:
            return

        with sqlite3.connect(self.db_path) as conn:
            for key, value in settings.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value)
                    VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (key, json.dumps(value)),
                )
            conn.commit()
