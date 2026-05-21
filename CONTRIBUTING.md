# Contributing

Thanks for considering a contribution to ScholarHunt.

## Good First Contributions

- Add a new open academic source adapter under `api/`.
- Improve a source-specific PDF resolver.
- Add better download status messages.
- Improve UI labels and accessibility.
- Add tests for deduplication, scoring, or source parsing.
- Write setup notes for Linux/macOS.

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
```

Run the app:

```powershell
.\.venv\Scripts\python app.py
```

Run a quick compile check:

```powershell
.\.venv\Scripts\python -m compileall api services server.py config.py
```

Check frontend syntax:

```powershell
node --check static\js\app.js
```

## Source Adapter Guidelines

- Keep adapters small and defensive.
- Return a list of `Paper` objects from `api/base.py`.
- Use public APIs where possible.
- Add timeouts to every network call.
- Do not print noisy logs for expected API failures.
- Respect rate limits.
- Do not add paywall bypass logic.

## Download Guidelines

- Prefer legal open-access PDF URLs.
- Validate downloaded files as real PDFs.
- Report blocked/login-required states honestly.
- Add clear recovery advice when automatic download fails.

## Pull Request Checklist

- Code compiles.
- UI still loads.
- New source has a timeout.
- No API keys, cookies, database files, virtual environments, or downloaded PDFs are committed.
- README or docs are updated if behavior changes.
