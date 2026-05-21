import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "ScholarHunt_Makaleler")
DATABASE_PATH = os.path.join(BASE_DIR, "scholar.db")

MAX_CONCURRENT_DOWNLOADS = 5
DEFAULT_MAX_RESULTS = 100
SEARCH_MAX_WORKERS = 8
SEARCH_ENABLE_EXPERIMENTAL_SOURCES = False
SEARCH_STABLE_DEADLINE_SECONDS = 28
SEARCH_WIDE_DEADLINE_SECONDS = 35
PDF_RESOLVER_SEARCH_LIMIT = 8
SEMANTIC_SCHOLAR_API_KEY = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "").strip()
GOOGLE_BOOKS_API_KEY = os.environ.get("GOOGLE_BOOKS_API_KEY", "").strip()

ENABLE_BROWSER_COOKIE_BRIDGE = True
BROWSER_COOKIE_BROWSERS = ("edge", "chrome", "brave", "chromium", "firefox", "vivaldi")
BROWSER_COOKIE_CACHE_TTL_SECONDS = 900
ENABLE_HEADFUL_BROWSER_FALLBACK = True
HEADFUL_BROWSER_WAIT_SECONDS = 90

API_RATE_LIMITS = {
    "semantic_scholar": 1.0,
    "openalex": 0.5,
    "core": 1.0,
    "arxiv": 3.0,
    "europepmc": 0.5,
    "google_scholar": 5.0,
    "unpaywall": 0.1,
}

UNPAYWALL_EMAIL = "scholar-app@example.com"

ORGANIZE_BY = "year"  # "year", "source", "topic"

FILE_NAME_FORMAT = "{authors}_{year}_{title}"
