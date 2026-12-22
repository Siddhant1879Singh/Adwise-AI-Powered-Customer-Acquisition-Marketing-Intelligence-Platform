import csv
import io
from typing import Any, Dict

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _sanitize_csv_cell(val: Any) -> str:
    text = "" if val is None else str(val)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def export_report_csv(report_title: str, content: Dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["AdWise Marketing Intelligence Report", _sanitize_csv_cell(report_title)])
    writer.writerow([])

    overview = content.get("overview", {}).get("metrics", {})
    if overview:
        writer.writerow(["OVERALL METRICS", "Value"])
        for k in ["total_spend", "total_revenue", "total_customers", "cac", "roas", "conversion_rate", "ctr", "cpc", "cpl", "profit_value"]:
            writer.writerow([k, _sanitize_csv_cell(overview.get(k))])
        writer.writerow([])

    channels = content.get("overview", {}).get("channels", [])
    if channels:
        writer.writerow(["CHANNEL PERFORMANCE"])
        writer.writerow(["Channel", "Spend", "Revenue", "Customers", "CAC", "ROAS", "Conversion Rate %"])
        for c in channels:
            writer.writerow([
                _sanitize_csv_cell(c.get("channel")),
                _sanitize_csv_cell(c.get("total_spend")),
                _sanitize_csv_cell(c.get("total_revenue")),
                _sanitize_csv_cell(c.get("total_customers")),
                _sanitize_csv_cell(c.get("cac")),
                _sanitize_csv_cell(c.get("roas")),
                _sanitize_csv_cell(c.get("conversion_rate")),
            ])
        writer.writerow([])

    recs = content.get("recommendations", [])
    if recs:
        writer.writerow(["PRIORITIZED RECOMMENDATIONS"])
        writer.writerow(["Priority", "Title", "Category", "Action", "Expected Impact"])
        for r in recs:
            writer.writerow([
                _sanitize_csv_cell(r.get("priority")),
                _sanitize_csv_cell(r.get("title")),
                _sanitize_csv_cell(r.get("category")),
                _sanitize_csv_cell(r.get("action")),
                _sanitize_csv_cell(r.get("expected_impact")),
            ])

    return buf.getvalue().encode("utf-8")


def export_report_pdf(report_title: str, executive_summary: str, content: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Heading1"], textColor=colors.HexColor("#0f172a"), spaceAfter=10)
    h2_style = ParagraphStyle("H2Custom", parent=styles["Heading2"], textColor=colors.HexColor("#1e293b"), spaceBefore=14, spaceAfter=6)
    body_style = ParagraphStyle("BodyCustom", parent=styles["BodyText"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#334155"))

    story = []
    story.append(Paragraph(f"AdWise — {report_title}", title_style))
    story.append(Paragraph("AI-Powered Marketing Intelligence Report", styles["Italic"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Executive Summary", h2_style))
    story.append(Paragraph(executive_summary.replace("\n", "<br/>"), body_style))

    overview = content.get("overview", {}).get("metrics", {})
    if overview:
        story.append(Paragraph("Key Performance Metrics", h2_style))
        data = [
            ["Metric", "Value"],
            ["Total Ad Spend", f"{overview.get('total_spend', 0):,.2f}"],
            ["Total Revenue", f"{overview.get('total_revenue', 0):,.2f}"],
            ["Customers Acquired", str(overview.get("total_customers") or "N/A")],
            ["Average CAC", f"{overview['cac']:,.2f}" if overview.get("cac") is not None else "N/A"],
            ["Average ROAS", f"{overview['roas']:.2f}x" if overview.get("roas") is not None else "N/A"],
            ["Conversion Rate", f"{overview['conversion_rate']:.2f}%" if overview.get("conversion_rate") is not None else "N/A"],
            [overview.get("profit_label", "Contribution Estimate"), f"{overview.get('profit_value', 0):,.2f}"],
        ]
        t = Table(data, colWidths=[3.0 * inch, 2.5 * inch])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(t)

    channels = content.get("overview", {}).get("channels", [])
    if channels:
        story.append(Paragraph("Channel Performance", h2_style))
        cdata = [["Channel", "Spend", "Revenue", "Customers", "CAC", "ROAS"]]
        for c in channels[:12]:
            cdata.append([
                str(c.get("channel", "")),
                f"{c.get('total_spend', 0):,.0f}",
                f"{c.get('total_revenue', 0):,.0f}",
                f"{c['total_customers']:,.0f}" if c.get("total_customers") is not None else "N/A",
                f"{c['cac']:,.2f}" if c.get("cac") is not None else "N/A",
                f"{c['roas']:.2f}x" if c.get("roas") is not None else "N/A",
            ])
        ct = Table(cdata, colWidths=[1.6 * inch, 1.0 * inch, 1.1 * inch, 0.9 * inch, 0.9 * inch, 0.8 * inch])
        ct.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(ct)

    recs = content.get("recommendations", [])
    if recs:
        story.append(Paragraph("Prioritized Strategic Recommendations", h2_style))
        for r in recs[:8]:
            story.append(
                Paragraph(
                    f"<b>#{r.get('priority')} {r.get('title')}</b> ({r.get('category', 'Strategy')})<br/>"
                    f"Action: {r.get('action')}<br/>"
                    f"Expected Impact: {r.get('expected_impact')}",
                    body_style,
                )
            )
            story.append(Spacer(1, 6))

    doc.build(story)
    return buf.getvalue()
