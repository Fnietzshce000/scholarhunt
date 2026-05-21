import requests
from typing import List

from .base import BaseSearchAPI, Paper


class DergiParkAPI(BaseSearchAPI):
    """DergiPark search adapter."""

    name = "DergiPark"
    SEARCH_URL = "https://dergipark.org.tr/tr/search"

    def search(self, query: str, max_results: int = 10,
               year_from: int = None, year_to: int = None, **kwargs) -> List[Paper]:
        papers = []
        try:
            params = {
                "q": query,
                "section": "articles",
            }
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8",
            }

            resp = requests.get(self.SEARCH_URL, params=params, headers=headers, timeout=15)
            resp.raise_for_status()
            papers = self._parse_results(resp.text, max_results, year_from, year_to)
        except Exception as exc:
            print(f"[DergiPark] Error: {exc}")
        return papers

    def _parse_results(self, html: str, max_results: int,
                       year_from: int, year_to: int) -> List[Paper]:
        papers = []
        try:
            from html.parser import HTMLParser

            class DergiParkParser(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.papers = []
                    self.current = {}
                    self.in_title = False
                    self.in_author = False
                    self.in_journal = False
                    self.in_year = False
                    self.in_article = False

                def handle_starttag(self, tag, attrs):
                    attrs_dict = dict(attrs)
                    class_name = attrs_dict.get("class", "")

                    if tag == "div" and "article-card" in class_name:
                        self.in_article = True
                        self.current = {
                            "title": "",
                            "authors": [],
                            "url": "",
                            "journal": "",
                            "year": None,
                            "doi": None,
                        }

                    if not self.in_article:
                        return

                    if tag == "a" and "article-title" in class_name:
                        self.in_title = True
                        href = attrs_dict.get("href", "")
                        if href and not href.startswith("http"):
                            href = f"https://dergipark.org.tr{href}"
                        self.current["url"] = href
                    elif tag == "span" and "article-author" in class_name:
                        self.in_author = True
                    elif tag == "a" and "journal-title" in class_name:
                        self.in_journal = True
                    elif tag == "span" and "article-year" in class_name:
                        self.in_year = True

                def handle_data(self, data):
                    data = data.strip()
                    if not data:
                        return

                    if self.in_title:
                        self.current["title"] += data
                    elif self.in_author:
                        self.current["authors"].append(data)
                    elif self.in_journal:
                        self.current["journal"] = data
                    elif self.in_year:
                        try:
                            self.current["year"] = int(data)
                        except ValueError:
                            pass

                def handle_endtag(self, tag):
                    if tag == "a" and self.in_title:
                        self.in_title = False
                    elif tag == "span" and self.in_author:
                        self.in_author = False
                    elif tag == "a" and self.in_journal:
                        self.in_journal = False
                    elif tag == "span" and self.in_year:
                        self.in_year = False
                    elif tag == "div" and self.in_article and self.current.get("title"):
                        self.papers.append(dict(self.current))
                        self.in_article = False

            parser = DergiParkParser()
            parser.feed(html)

            for item in parser.papers[:max_results]:
                year = item.get("year")
                if year_from and year and year < year_from:
                    continue
                if year_to and year and year > year_to:
                    continue

                papers.append(
                    Paper(
                        title=item.get("title", ""),
                        authors=item.get("authors", []),
                        year=year,
                        abstract="",
                        doi=item.get("doi"),
                        pdf_url=None,
                        source=self.name,
                        url=item.get("url", ""),
                        citation_count=None,
                        journal=item.get("journal"),
                        open_access=True,
                    )
                )
        except Exception as exc:
            print(f"[DergiPark] Parse error: {exc}")

        return papers
