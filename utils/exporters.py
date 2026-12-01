"""Exports: CSV files for findings and queries, and the PDF engagement report."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# A cell starting with one of these is run as a formula by Excel or Sheets (CSV / formula injection).
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

INDIGO = colors.HexColor("#4F46E5")
MAGENTA = colors.HexColor("#C026D3")
INK = colors.HexColor("#1E1B4B")
MUTED = colors.HexColor("#6B6890")
STRIPE = colors.HexColor("#F5F3FF")
RULE = colors.HexColor("#DDD9F7")
SEV_COLOURS = {"Critical": "#BE123C", "High": "#EA580C", "Medium": "#CA8A04", "Low": "#059669", "Info": "#4F46E5"}


def safe_cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def _fmt(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def _csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(header)
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return buf.getvalue().encode("utf-8-sig")       # BOM so Excel opens UTF-8 correctly


def findings_csv(findings) -> bytes:
    return _csv(["Engagement", "Title", "Severity", "Status", "URL", "Dork", "Category", "Description",
                 "Remediation", "Created", "Updated"],
                [[f.engagement.name, f.title, f.severity, f.status, f.url, f.dork, f.category, f.description,
                  f.remediation, _fmt(f.created_at), _fmt(f.updated_at)] for f in findings])


def queries_csv(queries) -> bytes:
    return _csv(["Dork", "Label", "Pinned", "Category", "Operators", "Source", "Action", "Engagement", "Notes", "Created"],
                [[q.dork, q.label, "Yes" if q.pinned else "No", q.category, q.operators, q.source, q.action,
                  q.engagement.name if q.engagement else "", q.notes, _fmt(q.created_at)] for q in queries])


def engagement_pdf(eng, findings, queries, user) -> bytes:
    """A4 portrait assessment report: scope and authorisation, severity summary, findings, query log."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=18 * mm,
                            bottomMargin=16 * mm, title=f"Engagement report: {eng.name}", author=user.display_name)
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=20, textColor=MAGENTA, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=13, textColor=INDIGO, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=13, textColor=INK)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, textColor=MUTED)
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=11)
    mono = ParagraphStyle("m", parent=cell, fontName="Courier", fontSize=8)
    head = ParagraphStyle("hd", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    P = lambda t, s=cell: Paragraph(escape(str(t or "")), s)  # noqa: E731

    def grid(data, widths, header=True):
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.3, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), INDIGO),
                      ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, STRIPE])]
        t.setStyle(TableStyle(style))
        return t

    story = [Paragraph("Engagement Report", h1),
             Paragraph(f"{escape(eng.name)} &middot; prepared by {escape(user.display_name)} on "
                       f"{datetime.now():%d %B %Y}", small), Spacer(1, 8)]

    # 1. scope and authorisation
    story.append(Paragraph("1. Scope and authorisation", h2))
    window = " to ".join(d.strftime("%d %b %Y") for d in (eng.starts_on, eng.ends_on) if d) or "Not set"
    info = [["Domain owner", eng.owner or "Not given"], ["Domains in scope", ", ".join(eng.domains) or "None"],
            ["Authorised by", eng.authorised_by or "Not signed"], ["Reference", eng.auth_reference or "None"],
            ["Signed on", eng.signed_on.strftime("%d %b %Y") if eng.signed_on else "Not signed"],
            ["Testing window", window], ["Status", f"{eng.status} ({eng.gate_reason})"]]
    story.append(grid([[P(k, ParagraphStyle("k", parent=cell, fontName="Helvetica-Bold")), P(v)] for k, v in info],
                      [42, 136], header=False))
    story.append(Spacer(1, 4))
    story.append(Paragraph("Method: passive search-engine queries only. No scanning, no logins and no downloading "
                           "of exposed files.", small))

    # 2. summary
    story.append(Paragraph("2. Summary", h2))
    counts = Counter(f.severity for f in findings)
    open_n = sum(1 for f in findings if f.status in ("Open", "Reported"))
    sev_row = [Paragraph(f'<font color="{SEV_COLOURS[s]}"><b>{counts.get(s, 0)}</b></font><br/>{s}',
                         ParagraphStyle("sv", parent=body, alignment=1, fontSize=10, leading=14))
               for s in SEV_COLOURS]
    story.append(grid([sev_row], [178 / 5] * 5, header=False))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"{len(findings)} finding(s) recorded, {open_n} still open or reported, "
                           f"{len(queries)} query(ies) logged for this engagement.", body))

    # 3. findings
    story.append(Paragraph("3. Findings", h2))
    if findings:
        for i, f in enumerate(findings, 1):
            colour = SEV_COLOURS.get(f.severity, "#4F46E5")
            block = [Paragraph(f'<b>{i}. {escape(f.title)}</b> &nbsp; <font color="{colour}"><b>{f.severity}</b></font>'
                               f' &middot; {escape(f.status)}', body)]
            rows = [["URL", P(f.url or "Not recorded")], ["Dork", P(f.dork or "Not recorded", mono)],
                    ["What was found", P(f.description or "No description")],
                    ["Remediation", P(f.remediation or "No remediation recorded")]]
            block.append(grid([[P(k, ParagraphStyle("k2", parent=cell, fontName="Helvetica-Bold")), v] for k, v in rows],
                              [32, 146], header=False))
            block.append(Spacer(1, 8))
            story.append(KeepTogether(block))
    else:
        story.append(Paragraph("No findings were recorded for this engagement.", body))

    # 4. query log
    story.append(Paragraph("4. Query log", h2))
    if queries:
        data = [[P(x, head) for x in ("When", "Dork", "Source", "Action")]]
        for q in queries[:60]:
            data.append([P(_fmt(q.created_at)), P(q.dork, mono), P(q.source), P(q.action)])
        story.append(grid(data, [30, 110, 20, 18]))
        if len(queries) > 60:
            story.append(Paragraph(f"Showing the latest 60 of {len(queries)} queries.", small))
    else:
        story.append(Paragraph("No queries were logged for this engagement.", body))

    def decorate(canvas, d):
        canvas.saveState()
        canvas.setStrokeColor(MAGENTA)
        canvas.setLineWidth(1.4)
        canvas.line(16 * mm, d.pagesize[1] - 11 * mm, d.pagesize[0] - 16 * mm, d.pagesize[1] - 11 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 9 * mm, "DorkLab engagement report - confidential - for the domain owner only")
        canvas.drawRightString(d.pagesize[0] - 16 * mm, 9 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
