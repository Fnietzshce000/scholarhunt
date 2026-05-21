import os
import re
import requests
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

class LibraryManager:
    """Scans a local directory for PDFs, extracts DOIs, and renames them using CrossRef metadata."""
    
    def __init__(self):
        # Broad regex for DOI extraction. Matches 10.xxxx/yyyyy
        self.doi_regex = re.compile(r'\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b')
    
    def extract_doi_from_pdf(self, file_path: str) -> str:
        if not PdfReader:
            return None
        try:
            reader = PdfReader(file_path)
            num_pages = min(3, len(reader.pages))
            for i in range(num_pages):
                text = reader.pages[i].extract_text()
                if text:
                    match = self.doi_regex.search(text)
                    if match:
                        return match.group(1).rstrip('.')
        except Exception as e:
            pass
        return None

    def fetch_metadata(self, doi: str) -> dict:
        try:
            # Clean DOI
            doi = urllib.parse.unquote(doi).strip()
            url = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
            params = {"mailto": "info@scholarhunt.app"}
            resp = requests.get(url, params=params, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                message = data.get("message", {})
                
                title = message.get("title", [""])[0]
                
                author = ""
                authors_list = message.get("author", [])
                if authors_list:
                    author = authors_list[0].get("family", "")
                
                year = ""
                if "published-print" in message and "date-parts" in message["published-print"]:
                    year = str(message["published-print"]["date-parts"][0][0])
                elif "published-online" in message and "date-parts" in message["published-online"]:
                    year = str(message["published-online"]["date-parts"][0][0])
                
                return {"title": title, "author": author, "year": year}
        except Exception as e:
            pass
        return None

    def sanitize_filename(self, text: str) -> str:
        if not text:
            return ""
        # Remove invalid chars for Windows/Linux filenames
        return re.sub(r'[\\/:*?"<>|]', '', text).strip()

    def generate_new_filename(self, metadata: dict) -> str:
        parts = []
        if metadata.get("year"):
            parts.append(metadata["year"])
        if metadata.get("author"):
            parts.append(metadata["author"])
        if metadata.get("title"):
            title = self.sanitize_filename(metadata["title"])
            if len(title) > 90:
                title = title[:87] + "..."
            parts.append(title)
        
        if not parts:
            return None
            
        return "_".join(parts) + ".pdf"

    def process_file(self, file_path: str):
        result = {
            "old_path": file_path,
            "old_name": os.path.basename(file_path),
            "status": "error",
            "message": "",
            "new_name": "",
            "doi": ""
        }
        
        doi = self.extract_doi_from_pdf(file_path)
        if not doi:
            result["message"] = "DOI numarası çıkarılamadı"
            return result
            
        result["doi"] = doi
        metadata = self.fetch_metadata(doi)
        
        if not metadata or not metadata.get("title"):
            result["message"] = "DOI için metadata bulunamadı (CrossRef)"
            return result
            
        new_name = self.generate_new_filename(metadata)
        if not new_name:
            result["message"] = "Dosya adı oluşturulamadı"
            return result
            
        result["new_name"] = new_name
        
        dir_name = os.path.dirname(file_path)
        new_path = os.path.join(dir_name, new_name)
        
        if os.path.abspath(file_path) == os.path.abspath(new_path):
            result["status"] = "skipped"
            result["message"] = "İsim zaten doğru formatta"
            return result
            
        if os.path.exists(new_path):
            result["message"] = "Hedef dosya adı klasörde mevcut"
            return result
            
        try:
            os.rename(file_path, new_path)
            result["status"] = "success"
            result["message"] = "Başarıyla düzeltildi"
        except Exception as e:
            result["message"] = f"Adlandırma hatası: {e}"
            
        return result

    def scan_directory(self, dir_path: str) -> dict:
        if not os.path.exists(dir_path) or not os.path.isdir(dir_path):
            return {"error": "Geçersiz klasör yolu."}
            
        pdf_files = []
        for f in os.listdir(dir_path):
            if f.lower().endswith(".pdf"):
                pdf_files.append(os.path.join(dir_path, f))
                
        if not pdf_files:
            return {"total": 0, "stats": {"success": 0, "skipped": 0, "error": 0}, "results": [], "error": "Bu klasörde PDF bulunamadı."}

        results = []
        # Max 3 workers to not overwhelm CrossRef public API and local file descriptors
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(self.process_file, p) for p in pdf_files]
            for future in futures:
                results.append(future.result())
                
        stats = {"success": 0, "skipped": 0, "error": 0}
        for r in results:
            stats[r["status"]] += 1
            
        return {
            "total": len(pdf_files),
            "stats": stats,
            "results": results
        }
