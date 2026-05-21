# ScholarHunt

ScholarHunt is a local academic search and PDF discovery app. It searches many open scholarly sources at once, ranks the results, tries to resolve legal open-access PDF candidates, and helps organize downloaded papers.

The project is designed for students, researchers, designers, and curious people who need a practical research desk instead of opening ten academic websites one by one.

## What It Does

- Searches multiple academic sources in parallel.
- Supports focused search modes: balanced, fast, wide, PDF-only, books/theses, biomedical, and AI/ML.
- Resolves open-access PDF candidates through Unpaywall, PubMed Central, arXiv, bioRxiv, medRxiv, Internet Archive, source metadata, and landing-page probes.
- Handles common download issues with clearer statuses: bot challenge, login required, no real PDF, timeout, no candidate, browser required.
- Can retry some downloads with browser cookies or Playwright browser fallback.
- Saves search history, favorites, stats, exports, and local library scan results.
- Exports results as PDF report, Markdown notebook, CSV, and BibTeX.

## Source Coverage

Stable sources:

- OpenAlex
- arXiv
- Europe PMC
- CrossRef
- DataCite
- PLOS
- DBLP
- ERIC

Wide/experimental sources:

- Semantic Scholar
- CORE
- Google Scholar
- BASE
- Internet Archive Scholar
- Internet Archive Advanced Search
- PubMed
- bioRxiv
- medRxiv
- DergiPark
- DOAJ
- DOAB
- Google Books
- HAL
- Open Library
- OpenAIRE
- Zenodo
- OpenCitations COCI for citation snowballing

Some external services can rate-limit requests. ScholarHunt is best used as a research assistant, not as a high-volume scraper.

## Screens

- Search: source chips, search modes, filters, quality score, PDF status, and snowball buttons.
- Downloads: progress, status summary, failure reason, and next action advice.
- Stats: source health, PDF status distribution, and recent searches.
- Library: scans local PDFs and tries to rename them from metadata.

## Requirements

- Windows, macOS, or Linux
- Python 3.10+
- Chromium browser for Playwright fallback

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python app.py
```

Flask-only mode:

```powershell
.\.venv\Scripts\python server.py
```

The default Flask server runs on:

```text
http://127.0.0.1:5000
```

## Optional API Keys

ScholarHunt works without paid keys, but some APIs are more reliable with keys.

Create a `.env` file or set environment variables:

```powershell
$env:SEMANTIC_SCHOLAR_API_KEY="your_key"
$env:GOOGLE_BOOKS_API_KEY="your_key"
```

See [.env.example](.env.example).

## Restore From GitHub

```powershell
git clone <repo-url>
cd scholarhunt
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python app.py
```

Local runtime files are intentionally not committed:

- `.venv/`
- `.deps/`
- `scholar.db`
- downloaded PDFs
- temporary smoke-test folders
- `.env`

If you want to preserve personal search history and downloaded PDFs, back those up separately with a private drive or encrypted archive.

## Architecture

```text
api/                  Source adapters and metadata clients
services/search_engine.py
                      Multi-source orchestration, deduplication, scoring
services/pdf_resolver.py
                      Open PDF candidate resolver hub
services/downloader.py
                      Download queue, validation, browser fallback
services/download_profiles.py
                      Source reliability and domain strategy profiles
server.py             Flask API routes
app.py                Desktop/webview launcher
templates/            HTML UI
static/               CSS and JavaScript
database.py           SQLite persistence layer
```

## Ethical Use

ScholarHunt is built to discover legal open-access copies and organize research workflows. It does not bypass paywalls. If a publisher requires institutional login, subscription, or human verification, the app reports that status and suggests the next legitimate action.

## Roadmap Ideas

- One-click retry queue for recoverable failed downloads.
- Better project/workspace organization for research topics.
- Local full-text search across downloaded PDFs.
- Optional Docker setup.
- More source-specific PDF resolvers.
- Screenshots and demo video for the GitHub page.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT License. See [LICENSE](LICENSE).
