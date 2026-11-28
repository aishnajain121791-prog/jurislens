"""Export cached legal document summaries to PDF and DOCX in memory."""

import io
import textwrap

import docx
import pymupdf

from app.schemas.analysis import DocumentSummaryData

_DISCLAIMER = "Informational research assistant only — not legal advice."


def _build_summary_sections(data: DocumentSummaryData) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = [
        ("Overview", [data.overview]),
        ("Parties", data.parties or ["Not specified in document."]),
        ("Important Dates", data.important_dates or ["Not specified in document."]),
        ("Key Obligations", data.key_obligations or ["Not specified in document."]),
        ("Termination", [data.termination or "Not specified in document."]),
        ("Payment Terms", [data.payment or "Not specified in document."]),
        ("Penalties & Remedies", [data.penalties or "Not specified in document."]),
        ("Confidentiality", [data.confidentiality or "Not specified in document."]),
    ]
    if data.section_summaries:
        sec_lines = [
            f"[{sec.section_heading} | pp. {sec.page_start}-{sec.page_end}] {sec.summary}"
            for sec in data.section_summaries
        ]
        sections.append(("Section-by-Section Summary", sec_lines))
    return sections


def export_summary_to_docx(
    *,
    document_name: str,
    length: str,
    data: DocumentSummaryData,
) -> bytes:
    """Render structured document summary as an in-memory DOCX document."""
    doc = docx.Document()
    doc.add_heading(f"Legal Summary: {document_name}", level=1)
    doc.add_paragraph(f"Summary Mode: {length.capitalize()} | {_DISCLAIMER}")

    for heading, items in _build_summary_sections(data):
        doc.add_heading(heading, level=2)
        if len(items) == 1 and heading not in {"Parties", "Important Dates", "Key Obligations"}:
            doc.add_paragraph(items[0])
        else:
            for item in items:
                doc.add_paragraph(item, style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_summary_to_pdf(
    *,
    document_name: str,
    length: str,
    data: DocumentSummaryData,
) -> bytes:
    """Render structured document summary as an in-memory PDF document."""
    pdf = pymupdf.open()
    page = pdf.new_page(width=612, height=792)
    y = 54.0
    margin_x = 50.0

    def _write_line(text: str, *, fontsize: float = 10.5, bold: bool = False) -> None:
        nonlocal page, y
        for wrapped in textwrap.wrap(text, width=82) or [""]:
            if y > 738:
                page = pdf.new_page(width=612, height=792)
                y = 54.0
            page.insert_text(
                (margin_x, y),
                wrapped,
                fontsize=fontsize,
                fontname="helv" if not bold else "hebo",
            )
            y += fontsize * 1.45

    _write_line(f"Legal Summary: {document_name}", fontsize=14, bold=True)
    _write_line(f"Mode: {length.capitalize()} | {_DISCLAIMER}", fontsize=9)
    y += 8

    for heading, items in _build_summary_sections(data):
        _write_line(heading, fontsize=12, bold=True)
        for item in items:
            prefix = "- " if heading in {"Parties", "Important Dates", "Key Obligations"} else ""
            _write_line(f"{prefix}{item}", fontsize=10)
        y += 6

    raw = pdf.tobytes()
    pdf.close()
    return raw
