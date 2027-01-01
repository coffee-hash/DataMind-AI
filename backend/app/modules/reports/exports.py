"""Render a frozen document without querying live data or evaluating user text."""

import base64
import csv
import json
from html import escape
from io import BytesIO, StringIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics import renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.core.csv import safe_cell

ink = "#14304A"
teal = "#087E77"
for name, suffix, fallback in [
    ("Body", "", "Vera.ttf"),
    ("Heavy", "-Bold", "VeraBd.ttf"),
]:
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans" + suffix + ".ttf")
    pdfmetrics.registerFont(TTFont(name, str(path) if path.exists() else fallback))


def display(value):
    if value is None:
        return "—"
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def figure(block):
    rows = block["rows"]
    values = [r[1] for r in rows]
    low = min(0, *values)
    span = max(0, *values) - low or 1
    chart = Drawing(490, 156)
    step = 470 / len(rows)
    zero = 32 - 90 * low / span
    prev = zero
    chart.add(Line(8, zero, 484, zero, strokeColor=colors.HexColor("#9CB7C6")))
    for i, (label, value, *_) in enumerate(rows):
        x = 10 + (i + 0.5) * step
        y = 32 + 90 * (value - low) / span
        if block["chart"] == "line":
            if i:
                chart.add(
                    Line(
                        x - step,
                        prev,
                        x,
                        y,
                        strokeColor=colors.HexColor(teal),
                        strokeWidth=2,
                    )
                )
            prev = y
            chart.add(Circle(x, y, 3, fillColor=colors.HexColor(teal), strokeWidth=0))
        else:
            width = min(step * 0.65, 68)
            chart.add(
                Rect(
                    x - width / 2,
                    min(y, zero),
                    width,
                    abs(y - zero),
                    strokeWidth=0,
                    fillColor=colors.HexColor(teal),
                )
            )
        for pos, text in [
            (8, str(label)[: min(24, int(step / 5))]),
            (y + (6 if value >= 0 else -11), display(value)),
        ]:
            chart.add(
                String(
                    x,
                    pos,
                    text,
                    textAnchor="middle",
                    fontName="Body",
                    fontSize=7,
                    fillColor=colors.HexColor(ink),
                )
            )
    return chart


def svg(block):
    return base64.b64encode(renderSVG.drawToString(figure(block)).encode()).decode()


def html(doc):
    env = Environment(loader=FileSystemLoader(Path(__file__).parent), autoescape=True)
    return env.get_template("report.html").render(doc=doc, svg=svg, display=display)


def pdf(doc):
    out = BytesIO()
    paper = SimpleDocTemplate(
        out,
        pagesize=A4,
        title=doc["title"],
        leftMargin=45,
        rightMargin=45,
        topMargin=54,
        bottomMargin=55,
    )

    def footer(c, unused):
        c.setFont("Body", 9)
        c.setFillColor(colors.HexColor(teal))
        c.drawString(50, 26, "DATAMIND AI   /   " + doc["generated"][:10])
        c.drawRightString(545, 26, f"Page {c.getPageNumber()}")
        if c.getPageNumber() > 1:
            c.drawString(50, 809, doc["title"][:55])
            c.drawRightString(545, 809, doc["template"])
            c.setStrokeColor(colors.HexColor("#CCE1E6"))
            c.line(50, 800, 545, 800)

    def para(text, size=10, bold=False, color=ink):
        style = ParagraphStyle(
            "body",
            fontName="Heavy" if bold else "Body",
            fontSize=size,
            leading=size * 1.4,
            textColor=colors.HexColor(color),
            spaceAfter=6 if size > 8 else 0,
        )
        return Paragraph(escape(display(text)).replace("\n", "<br/>"), style)

    story = [para("DATAMIND AI    /    " + doc["template"], 11, True, teal)]
    cover = doc["sections"][0]["key"] == "cover"
    if cover:
        story.append(Spacer(1, 160))
    story.extend(
        [
            para(doc["title"], 26, True),
            para(doc["project"] + " · " + doc["generated"]),
            para(" • ".join(s["label"] for s in doc["sources"])),
        ]
    )
    for i, s in enumerate(doc["sections"]):
        if s["key"] == "cover":
            continue
        if (i == 1 and cover) or (i and doc["sections"][i - 1]["key"] == "contents"):
            story.append(PageBreak())
        story.append(CondPageBreak(310 if s["blocks"][0]["chart"] else 135))
        story.extend([Spacer(1, 14), para(s["title"], 17, True)])
        for b in s["blocks"]:
            story.append(CondPageBreak(265 if b["chart"] else 80))
            story.append(para(b["label"], 11, True, teal))
            if b["text"]:
                story.append(para(b["text"]))
            if b["chart"]:
                story.append(figure(b))
            if b["columns"]:
                rows = [[para(v, 8, True, "#ffffff") for v in b["columns"]]] + [
                    [para(v, 8) for v in r] for r in b["rows"]
                ]
                story.append(
                    LongTable(
                        rows,
                        colWidths=[490 / len(b["columns"])] * len(b["columns"]),
                        repeatRows=1,
                        splitInRow=1,
                        style=[
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ink)),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            (
                                "ROWBACKGROUNDS",
                                (0, 1),
                                (-1, -1),
                                [colors.HexColor("#EDF5F7"), colors.white],
                            ),
                        ],
                    )
                )
                story.append(Spacer(1, 10))
    paper.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def csv_export(doc):
    out = StringIO()
    writer = csv.writer(out)
    for s in doc["sections"]:
        for b in s["blocks"]:
            if b["columns"]:
                writer.writerow(["Section", "Source", *map(safe_cell, b["columns"])])
                for r in b["rows"]:
                    writer.writerow(
                        [s["title"], safe_cell(b["label"]), *map(safe_cell, r)]
                    )
                writer.writerow([])
    return out.getvalue().encode("utf-8-sig")


def excel(doc):
    book = Workbook()
    book.remove(book.active)
    for s in doc["sections"]:
        sheet = book.create_sheet(s["title"][:31])
        sheet.freeze_panes = "A3"
        sheet.oddFooter.right.text = "Page &P of &N"
        sheet.sheet_view.showGridLines = False

        def line(values, fill=None, sheet=sheet):
            sheet.append(list(map(safe_cell, values)))
            for cell in sheet[sheet.max_row]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if fill:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor=fill[1:])

        line([doc["title"], doc["project"], doc["generated"]], ink)
        line([source["label"] for source in doc["sources"]])
        for b in s["blocks"]:
            line([b["label"]], teal)
            if b["text"]:
                line([b["text"]])
            if not b["columns"]:
                continue
            line(b["columns"], ink)
            start = sheet.max_row
            for row in b["rows"]:
                line(row)
            if b["chart"]:
                chart = LineChart() if b["chart"] == "line" else BarChart()
                chart.add_data(
                    Reference(sheet, min_col=2, min_row=start, max_row=sheet.max_row),
                    titles_from_data=True,
                )
                chart.set_categories(
                    Reference(
                        sheet, min_col=1, min_row=start + 1, max_row=sheet.max_row
                    )
                )
                sheet.add_chart(chart, "G" + str(start))
                sheet.append([])
                sheet.cell(row=max(sheet.max_row, start + 16), column=1, value="")
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = (
                48 if col == 1 else 30
            )
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def notebook(doc):
    import nbformat as nb

    encoded = base64.b64encode(json.dumps(doc).encode()).decode()
    code = f"""import base64, json
import pandas as pd
from IPython.display import display
report = json.loads(base64.b64decode('{encoded}'))
print(report['title'], report['generated'], report['sources'])
for section in report['sections']:
    print(section['title'])
    for block in section['blocks']:
        print(block['label'], block['text'])
        if block['columns']:
            display(pd.DataFrame(block['rows'], columns=block['columns']))
"""
    book = nb.v4.new_notebook(
        cells=[
            nb.v4.new_markdown_cell(
                "# DataMind AI\nRun with Python and pandas to reproduce the captured tables. No model retraining."
            ),
            nb.v4.new_code_cell(code),
        ]
    )
    nb.validate(book)
    return nb.writes(book)


formats = {
    "html": ("text/html", html),
    "pdf": ("application/pdf", pdf),
    "csv": ("text/csv", csv_export),
    "xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        excel,
    ),
    "ipynb": ("application/x-ipynb+json", notebook),
}
