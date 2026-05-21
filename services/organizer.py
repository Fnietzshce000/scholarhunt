import os
import shutil
import re
from typing import List
from api.base import Paper


class FileOrganizer:
    """Organizes downloaded PDFs into structured folders."""

    def organize(self, download_dir: str, papers: List[Paper], mode: str = "year"):
        for paper in papers:
            src = os.path.join(download_dir, paper.safe_filename)
            if not os.path.exists(src):
                continue

            if mode == "year":
                subfolder = str(paper.year) if paper.year else "Unknown_Year"
            elif mode == "source":
                subfolder = paper.source.replace(" ", "_")
            elif mode == "topic":
                subfolder = self._extract_topic(paper)
            else:
                subfolder = ""

            if subfolder:
                dest_dir = os.path.join(download_dir, subfolder)
                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, paper.safe_filename)
                if src != dest and not os.path.exists(dest):
                    shutil.move(src, dest)

    @staticmethod
    def _extract_topic(paper: Paper) -> str:
        if paper.journal:
            safe = re.sub(r'[<>:"/\\|?*]', '', paper.journal)
            return safe[:50].strip() or "General"
        return "General"
