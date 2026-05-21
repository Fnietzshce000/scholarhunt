"""Quick diagnostic: test each search API individually."""
import sys, time, traceback

sys.path.insert(0, ".")

from api.openalex import OpenAlexAPI
from api.arxiv_api import ArxivAPI
from api.europepmc import EuropePMCAPI
from api.crossref import CrossRefAPI
from api.plos import PLOSAPI
from api.dblp import DBLPAPI
from api.eric import ERICAPI

QUERY = "machine learning"
MAX = 3

apis = [
    OpenAlexAPI(),
    ArxivAPI(),
    EuropePMCAPI(),
    CrossRefAPI(),
    PLOSAPI(),
    DBLPAPI(),
    ERICAPI(),
]

print("=" * 60)
print(f"Testing search APIs with query: '{QUERY}'")
print("=" * 60)

total_ok = 0
total_fail = 0

for api in apis:
    name = api.name
    try:
        t0 = time.time()
        results = api.search(QUERY, max_results=MAX)
        elapsed = round(time.time() - t0, 2)
        count = len(results)
        if count > 0:
            print(f"  [OK]   {name:25s} -> {count} results ({elapsed}s)")
            print(f"         First: {results[0].title[:80]}")
            total_ok += 1
        else:
            print(f"  [EMPTY] {name:24s} -> 0 results ({elapsed}s)")
            total_fail += 1
    except Exception as exc:
        print(f"  [FAIL] {name:25s} -> {exc}")
        traceback.print_exc()
        total_fail += 1

print()
print(f"Summary: {total_ok} OK, {total_fail} failed/empty")
print()

# Now test the full search engine
print("=" * 60)
print("Testing full SearchEngine...")
print("=" * 60)
try:
    from services.search_engine import SearchEngine
    se = SearchEngine()
    t0 = time.time()
    papers, stats, health = se.search(QUERY, max_results=5)
    elapsed = round(time.time() - t0, 2)
    print(f"  Total papers: {len(papers)} ({elapsed}s)")
    print(f"  Source stats: {stats}")
    for s, h in health.items():
        err = h.get("last_error", "")
        status = "OK" if h.get("success_runs", 0) > 0 else "FAIL"
        print(f"    {s:25s} [{status}] results={h.get('result_count',0)} errors={h.get('error_runs',0)} {err[:60] if err else ''}")
    if papers:
        print(f"\n  First result: {papers[0].title[:100]}")
except Exception as exc:
    print(f"  SearchEngine FAILED: {exc}")
    traceback.print_exc()
