import requests
from typing import List
from api.base import BaseSearchAPI, Paper

class DOAB_API(BaseSearchAPI):
    """
    Search Directory of Open Access Books (DOAB).
    Focuses on peer-reviewed open access academic books.
    """
    name = "DOAB"
    base_url = "https://directory.doabooks.org/rest/search"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "query": query,
            "expand": "metadata,bitstreams",
            "limit": max_results
        }
        
        try:
            resp = requests.get(self.base_url, params=params, timeout=12)
            if resp.status_code != 200:
                return []
                
            data = resp.json()
            papers = []
            
            # DOAB returns a list of items directly or empty string/list if nothing found
            if not isinstance(data, list):
                return []
                
            for item in data:
                metadata = item.get("metadata", [])
                
                title = ""
                authors = []
                year = None
                abstract = ""
                doi = None
                publisher = ""
                
                for m in metadata:
                    key = m.get("key")
                    val = m.get("value", "")
                    if not val:
                        continue
                        
                    if key == "dc.title":
                        title = val
                    elif key == "dc.contributor.author":
                        authors.append(val)
                    elif key == "dc.date.issued":
                        try:
                            year = int(val[:4])
                        except:
                            pass
                    elif key == "dc.description.abstract":
                        abstract = val
                    elif key == "dc.identifier.doi":
                        doi = val.replace("https://doi.org/", "").replace("http://doi.org/", "")
                    elif key == "dc.publisher":
                        publisher = val
                
                if not title:
                    continue
                    
                # Try to find a PDF bitstream download link
                pdf_url = None
                bitstreams = item.get("bitstreams", [])
                if bitstreams:
                    for bs in bitstreams:
                        if bs.get("bundleName") == "ORIGINAL" and bs.get("format") == "Adobe PDF":
                            bs_link = bs.get("link")
                            if bs_link:
                                pdf_url = "https://directory.doabooks.org" + bs_link
                                break
                
                # Public URL for the book's handle
                handle = item.get("handle")
                url = f"https://directory.doabooks.org/handle/{handle}" if handle else ""
                
                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract=abstract,
                        doi=doi,
                        url=url,
                        pdf_url=pdf_url,
                        source=self.name,
                        journal=publisher or "DOAB Book",
                        open_access=True,
                        is_book=True
                    )
                )
                
            return papers
        except Exception as e:
            return []
