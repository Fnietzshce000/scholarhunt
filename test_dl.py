import requests
import time
import sys

print("Testing download endpoint...")
r_search = requests.post("http://127.0.0.1:5000/api/search", json={"query": "machine learning", "max_results": 5})
print("Search Status:", r_search.status_code)

payload = r_search.json()
papers = payload.get("papers", [])
result_id = payload.get("result_id")
pdf_indices = [i for i, p in enumerate(papers) if p.get("pdf_url")]

if not pdf_indices:
    print("No PDFs found")
    sys.exit(0)
if not result_id:
    print("No result_id returned")
    sys.exit(1)

target_idx = pdf_indices[0]
print(f"Triggering download for paper at index {target_idx}")
r_down = requests.post(
    "http://127.0.0.1:5000/api/download",
    json={"indices": [target_idx], "result_id": result_id}
)
print("Download Status:", r_down.status_code, r_down.json())

for _ in range(10):
    time.sleep(1)
    r_prog = requests.get("http://127.0.0.1:5000/api/download/progress")
    print("Progress:", r_prog.json())
