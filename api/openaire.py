import requests
import re
from typing import List
from api.base import BaseSearchAPI, Paper


class OpenAIREAPI(BaseSearchAPI):
    """
    OpenAIRE — EU-funded open science aggregator.
    150M+ publications from repositories worldwide.
    """
    name = "OpenAIRE"
    BASE_URL = "https://api.openaire.eu/search/publications"

    def search(self, query: str, max_results: int = 10, **kwargs) -> List[Paper]:
        params = {
            "title": query,
            "size": min(max_results, 50),
            "format": "json",
            "sortBy": "resultdateofacceptance,descending",
        }

        try:
            resp = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": "ScholarHunt/1.0 (+local app)"},
                timeout=8,
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            response_obj = data.get("response", {})
            results_obj = response_obj.get("results")
            if not results_obj:
                return []
            
            results = results_obj.get("result", [])
            if not results:
                return []

            papers = []
            for item in results:
                meta = item.get("metadata") or {}
                entity = meta.get("oaf:entity") or {}
                result_meta = entity.get("oaf:result") or {}
                if not result_meta:
                    continue

                # Title
                title_obj = result_meta.get("title", {})
                if isinstance(title_obj, list):
                    title = title_obj[0].get("$", "") if title_obj else ""
                elif isinstance(title_obj, dict):
                    title = title_obj.get("$", "")
                else:
                    title = str(title_obj)

                if not title:
                    continue

                # Authors
                authors = []
                creator = result_meta.get("creator", [])
                if isinstance(creator, dict):
                    creator = [creator]
                for c in creator[:10]:
                    name = c.get("$", "")
                    if name:
                        authors.append(name)

                # Year
                year = None
                date_str = result_meta.get("dateofacceptance", {})
                if isinstance(date_str, dict):
                    date_str = date_str.get("$", "")
                if date_str:
                    try:
                        year = int(str(date_str)[:4])
                    except:
                        pass

                # Abstract
                abstract = ""
                desc = result_meta.get("description", {})
                if isinstance(desc, list):
                    abstract = desc[0].get("$", "") if desc else ""
                elif isinstance(desc, dict):
                    abstract = desc.get("$", "")
                abstract = re.sub(r'<[^>]+>', '', str(abstract))[:500]

                # DOI and PDF
                doi = None
                pdf_url = None
                url = None
                pids = result_meta.get("pid", [])
                if isinstance(pids, dict):
                    pids = [pids]
                for pid in pids:
                    if pid.get("@classid") == "doi":
                        doi = pid.get("$", "")
                        break

                # Check children/instance for URLs
                children = result_meta.get("children", {})
                instances = children.get("instance", [])
                if isinstance(instances, dict):
                    instances = [instances]
                for inst in instances:
                    web_urls = inst.get("webresource", [])
                    if isinstance(web_urls, dict):
                        web_urls = [web_urls]
                    for wu in web_urls:
                        u = wu.get("url", {})
                        if isinstance(u, dict):
                            u = u.get("$", "")
                        if u:
                            if not url:
                                url = u
                            if u.lower().endswith(".pdf"):
                                pdf_url = u
                                break

                if doi and not url:
                    url = f"https://doi.org/{doi}"

                # Journal
                journal = None
                journal_obj = result_meta.get("journal", {})
                if isinstance(journal_obj, dict):
                    journal = journal_obj.get("$")

                # Open access check
                oa = False
                best_access = result_meta.get("bestaccessright", {})
                if isinstance(best_access, dict):
                    oa = best_access.get("@classid", "") == "OPEN"

                papers.append(
                    Paper(
                        title=title,
                        authors=authors,
                        year=year,
                        abstract=abstract,
                        doi=doi,
                        pdf_url=pdf_url,
                        source=self.name,
                        url=url,
                        journal=journal or "OpenAIRE",
                        open_access=oa,
                    )
                )

            return papers
        except Exception:
            return []
