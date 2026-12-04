"""PDF via WeasyPrint (pure Python + Pango; no browser needed)."""

from __future__ import annotations


def html_to_pdf(html: str) -> bytes:
    from weasyprint import HTML

    return bytes(HTML(string=html).write_pdf())
