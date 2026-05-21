import os
import csv
import io
from datetime import datetime
from typing import List
from api.base import Paper


class Exporter:
    """Exports search results in PDF, NotebookLM, CSV, and BibTeX formats."""

    def export_pdf_report(self, papers: List[Paper], query: str, filepath: str) -> str:
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.colors import HexColor
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib.units import mm
            from reportlab.lib.enums import TA_LEFT, TA_CENTER
        except ImportError:
            return self._export_pdf_fallback_text(papers, query, filepath)

        doc = SimpleDocTemplate(filepath, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'CustomTitle', parent=styles['Title'],
            fontSize=18, textColor=HexColor('#1a1a2e'),
            spaceAfter=12
        )
        heading_style = ParagraphStyle(
            'CustomHeading', parent=styles['Heading2'],
            fontSize=12, textColor=HexColor('#16213e'),
            spaceBefore=14, spaceAfter=6
        )
        body_style = ParagraphStyle(
            'CustomBody', parent=styles['Normal'],
            fontSize=9, leading=12, textColor=HexColor('#333333')
        )
        meta_style = ParagraphStyle(
            'Meta', parent=styles['Normal'],
            fontSize=8, textColor=HexColor('#666666'), spaceAfter=4
        )

        elements = []
        elements.append(Paragraph(f"Literatur Taramasi Raporu", title_style))
        elements.append(Paragraph(
            f"Arama: \"{query}\" | Tarih: {datetime.now().strftime('%Y-%m-%d')} | Sonuc: {len(papers)} makale",
            meta_style
        ))
        elements.append(Spacer(1, 10*mm))

        for i, paper in enumerate(papers, 1):
            elements.append(Paragraph(f"{i}. {self._safe(paper.title)}", heading_style))
            elements.append(Paragraph(
                f"<b>Yazarlar:</b> {self._safe(paper.authors_str)} | "
                f"<b>Yil:</b> {paper.year or 'N/A'} | "
                f"<b>Kaynak:</b> {self._safe(paper.source)}"
                + (f" | <b>Atif:</b> {paper.citation_count}" if paper.citation_count else ""),
                meta_style
            ))
            if paper.doi:
                elements.append(Paragraph(f"<b>DOI:</b> {self._safe(paper.doi)}", meta_style))
            if paper.journal:
                elements.append(Paragraph(f"<b>Dergi:</b> {self._safe(paper.journal)}", meta_style))
            if paper.abstract:
                abstract_short = paper.abstract[:400] + "..." if len(paper.abstract) > 400 else paper.abstract
                elements.append(Paragraph(self._safe(abstract_short), body_style))
            if paper.pdf_url:
                elements.append(Paragraph(f"<b>PDF:</b> {self._safe(paper.pdf_url[:80])}", meta_style))
            elements.append(Spacer(1, 5*mm))

        doc.build(elements)
        return filepath

    def export_notebook(self, papers: List[Paper], query: str, filepath: str) -> str:
        lines = []
        lines.append(f"# Literatur Taramasi: {query}")
        lines.append(f"Tarih: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"Toplam sonuc: {len(papers)} makale")
        lines.append("")
        lines.append("---")
        lines.append("")

        for i, paper in enumerate(papers, 1):
            lines.append(f"## {i}. {paper.title}")
            lines.append("")
            lines.append(f"- **Yazarlar:** {paper.authors_str}")
            lines.append(f"- **Yil:** {paper.year or 'Bilinmiyor'}")
            lines.append(f"- **Kaynak:** {paper.source}")
            if paper.journal:
                lines.append(f"- **Dergi:** {paper.journal}")
            if paper.doi:
                lines.append(f"- **DOI:** {paper.doi}")
            if paper.citation_count:
                lines.append(f"- **Atif Sayisi:** {paper.citation_count}")
            if paper.url:
                lines.append(f"- **Link:** {paper.url}")
            if paper.pdf_url:
                lines.append(f"- **PDF:** {paper.pdf_url}")
            lines.append("")
            if paper.abstract:
                lines.append("### Ozet")
                lines.append(paper.abstract)
                lines.append("")
            lines.append("---")
            lines.append("")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return filepath

    def export_csv(self, papers: List[Paper], filepath: str) -> str:
        with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["#", "Baslik", "Yazarlar", "Yil", "Dergi", "DOI",
                             "Kaynak", "Atif", "PDF URL", "Ozet"])
            for i, p in enumerate(papers, 1):
                writer.writerow([
                    i, p.title, p.authors_str, p.year or "", p.journal or "",
                    p.doi or "", p.source, p.citation_count or "",
                    p.pdf_url or "", p.abstract[:300] if p.abstract else ""
                ])
        return filepath

    def export_bibtex(self, papers: List[Paper], filepath: str) -> str:
        entries = []
        for i, paper in enumerate(papers, 1):
            first_author = paper.authors[0].split()[-1].lower() if paper.authors else "unknown"
            key = f"{first_author}{paper.year or 'nd'}_{i}"
            entry = f"@article{{{key},\n"
            entry += f'  title = {{{paper.title}}},\n'
            if paper.authors:
                entry += f'  author = {{{" and ".join(paper.authors)}}},\n'
            if paper.year:
                entry += f'  year = {{{paper.year}}},\n'
            if paper.journal:
                entry += f'  journal = {{{paper.journal}}},\n'
            if paper.doi:
                entry += f'  doi = {{{paper.doi}}},\n'
            if paper.url:
                entry += f'  url = {{{paper.url}}},\n'
            entry += "}\n"
            entries.append(entry)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(entries))
        return filepath

    def _export_pdf_fallback_text(self, papers, query, filepath):
        txt_path = filepath.replace(".pdf", ".txt")
        return self.export_notebook(papers, query, txt_path)

    @staticmethod
    def _safe(text: str) -> str:
        if not text:
            return ""
        for ch in ["&", "<", ">"]:
            text = text.replace(ch, {"&": "&amp;", "<": "&lt;", ">": "&gt;"}[ch])
        return text
