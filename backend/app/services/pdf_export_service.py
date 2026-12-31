"""PDF export service for generated study notes using ReportLab."""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.study_material import Summary


def export_summary_to_pdf(summary: Summary, *, subject_name: str) -> bytes:
    """Render a saved Summary into a clean, multi-page PDF document."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2.0 * cm,
        rightMargin=2.0 * cm,
        topMargin=2.0 * cm,
        bottomMargin=2.0 * cm,
        title=summary.title,
        author="Memora AI",
    )

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "MemoraBrand",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#6366F1"),
        spaceAfter=4,
    )
    title_style = ParagraphStyle(
        "MemoraTitle",
        parent=styles["Heading1"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#111827"),
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "MemoraMeta",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=14,
    )
    heading_style = ParagraphStyle(
        "MemoraHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E1B4B"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "MemoraBody",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=5,
    )
    bullet_style = ParagraphStyle(
        "MemoraBullet",
        parent=body_style,
        leftIndent=14,
        bulletIndent=4,
        spaceAfter=4,
    )

    story = [
        Paragraph("MEMORA AI · STUDY NOTES (LLM-GENERATED FROM YOUR MATERIALS)", brand_style),
        Paragraph(escape(summary.title), title_style),
        Paragraph(
            escape(
                f"Subject: {subject_name}  |  Type: {summary.material_type.replace('_', ' ').title()}  |  "
                f"Difficulty: {summary.difficulty}  |  Length: {summary.answer_length.title()}"
            ),
            meta_style,
        ),
    ]

    for raw_line in summary.content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 5))
            continue

        clean_text = escape(line.replace("**", "").replace("`", ""))
        if line.startswith("### ") or line.startswith("## ") or line.startswith("# "):
            heading_text = escape(line.lstrip("# ").replace("**", ""))
            story.append(Paragraph(heading_text, heading_style))
        elif line.startswith("- ") or line.startswith("* "):
            bullet_text = escape(line[2:].strip().replace("**", "").replace("`", ""))
            story.append(Paragraph(f"&bull; {bullet_text}", bullet_style))
        else:
            story.append(Paragraph(clean_text, body_style))

    if summary.sources:
        story.append(Spacer(1, 14))
        story.append(Paragraph("Grounded Source Documents", heading_style))
        table_rows = [["Document", "Page", "Excerpt"]]
        for src in summary.sources[:15]:
            doc_name = escape(str(src.get("document_name", "Document")))
            page_num = escape(str(src.get("page_number", "-")))
            excerpt = escape(str(src.get("excerpt", ""))[:95])
            table_rows.append([Paragraph(doc_name, meta_style), page_num, Paragraph(excerpt, meta_style)])

        table = Table(table_rows, colWidths=[5.2 * cm, 1.8 * cm, 10.0 * cm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2FF")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#111827")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)

    doc.build(story)
    return buffer.getvalue()
