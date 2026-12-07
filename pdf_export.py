"""PDF versions of the timetable and the seating charts (uses the reportlab library).

Every function takes the same tables that the app shows on screen and returns the PDF as bytes.
"""
import io
from datetime import datetime
from math import ceil
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

APP_NAME = "SeatWise: Exam Timetable and Seating Planner"
BLUE = colors.HexColor("#2563EB")
LIGHT = colors.HexColor("#EEF3FC")

styles = getSampleStyleSheet()
TITLE = ParagraphStyle("title", parent=styles["Title"], fontSize=18, textColor=BLUE, alignment=0, spaceAfter=2)
SMALL = ParagraphStyle("small", parent=styles["Normal"], fontSize=8, textColor=colors.grey)
HEAD2 = ParagraphStyle("head2", parent=styles["Heading2"], fontSize=13, spaceBefore=10, spaceAfter=4)
HEAD3 = ParagraphStyle("head3", parent=styles["Heading3"], fontSize=11, spaceBefore=6, spaceAfter=3)
CELL = ParagraphStyle("cell", parent=styles["Normal"], fontSize=8.5, leading=10.5)
CELL_HEAD = ParagraphStyle("cellhead", parent=CELL, textColor=colors.white, fontName="Helvetica-Bold")
NOTE = ParagraphStyle("note", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#555555"))


# ---------- building blocks ----------
def _text(value):
    return escape(str(value))


def _table(df, widths=None):
    """A table with a coloured header row that repeats on every page."""
    page_width = landscape(A4)[0] - 3 * cm
    if widths is None:                                   # width of each column follows the length of its text
        weights = [max(len(str(c)), min(max([len(str(v)) for v in df[c]] + [1]), 28)) + 2 for c in df.columns]
        widths = [page_width * w / sum(weights) for w in weights]
    data = [[Paragraph(_text(c), CELL_HEAD) for c in df.columns]]
    for row in df.itertuples(index=False):
        data.append([Paragraph(_text(v), CELL) for v in row])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CEDD")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def _seat_grid(seats):
    """Seat / Roll No (/ Name) groups side by side so a whole room fits on a small part of the page.

    `seats` is a list of (seat number, roll text, name). The Name column appears only if there are names.
    """
    n = len(seats)
    with_names = any(name for _, _, name in seats)
    groups = (1 if n <= 20 else 2) if with_names else (1 if n <= 15 else 2 if n <= 30 else 3)
    rows = ceil(n / groups)
    titles = ["Seat No", "Roll No"] + (["Name"] if with_names else [])
    widths = [2.0 * cm, 3.0 * cm] + ([5.5 * cm] if with_names else [])
    data = [[Paragraph(t, CELL_HEAD) for t in titles] * groups]
    for r in range(rows):
        line = []
        for g in range(groups):
            index = g * rows + r                         # read down each column: seats 1, 2, 3 ...
            if index < n:
                seat, roll, name = seats[index]
                line += [Paragraph(str(seat), CELL), Paragraph(_text(roll), CELL)]
                line += [Paragraph(_text(name), CELL)] if with_names else []
            else:
                line += [""] * len(titles)
        data.append(line)
    table = Table(data, colWidths=widths * groups, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), BLUE), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CEDD")),
             ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    for g in range(groups):                              # light background on the seat-number columns
        style.append(("BACKGROUND", (len(titles) * g, 1), (len(titles) * g, -1), LIGHT))
    table.setStyle(TableStyle(style))
    return table


def _page_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(1.5 * cm, 0.9 * cm, APP_NAME)
    canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 0.9 * cm, f"Page {doc.page}")
    canvas.restoreState()


def _build(story, title, compress=True):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.6 * cm, title=title, author=APP_NAME,
                            pageCompression=1 if compress else 0)
    head = [Paragraph(_text(title), TITLE),
            Paragraph(f"{_text(APP_NAME)}  |  Made on {datetime.now():%d %b %Y}", SMALL), Spacer(1, 6)]
    doc.build(head + story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return buffer.getvalue()


# ---------- sections (story pieces) ----------
def _timetable_story(timetable, holiday_lines):
    if timetable.empty:
        return [Paragraph("No exams were placed.", NOTE)]
    story = [_table(timetable)]
    for line in holiday_lines:
        story.append(Paragraph(_text(line), NOTE))
    return story


def _class_timetable_story(classes, timetable):
    story = []
    for name in classes:
        mine = timetable[timetable["Classes"].apply(lambda text: name in text.split(", "))] if len(timetable) else timetable
        block = [Paragraph(f"Timetable of {_text(name)}", HEAD3)]
        block.append(_table(mine.drop(columns=["Classes"])) if len(mine) else Paragraph("No exams.", NOTE))
        story.append(KeepTogether(block))
    return story


def _seating_story(seating):
    """One page for every exam, with a seat chart for each room used."""
    if seating.empty:
        return [Paragraph("No seating to show.", NOTE)]
    story = []
    exams = list(dict.fromkeys(zip(seating["Subject"], seating["Date"], seating["Time"])))
    for number, (subject, day, time_text) in enumerate(exams):
        if number:
            story.append(PageBreak())
        story.append(Paragraph(f"{_text(subject)} - {_text(day)}, {_text(time_text)}", HEAD2))
        this_exam = seating[(seating["Subject"] == subject) & (seating["Date"] == day) & (seating["Time"] == time_text)]
        for room, rows in this_exam.groupby("Room", sort=False):
            block = [Paragraph(f"{_text(room)}  ({len(rows)} students)", HEAD3)]
            if rows["Class"].nunique() > 1:
                block.append(Paragraph("This room has students of different classes: the class is written next to "
                                       "the roll number.", NOTE))
            block.append(Spacer(1, 3))
            block.append(_seat_grid(list(zip(rows["Seat No"], rows["Shown As"], rows["Name"]))))
            story.append(KeepTogether(block))
    return story


def _ranges_story(ranges, classes):
    if ranges.empty:
        return [Paragraph("Nothing to show.", NOTE)]
    story = []
    for name in classes:
        mine = ranges[ranges["Class"] == name].drop(columns=["Class"])
        if mine.empty:
            continue
        story.append(KeepTogether([Paragraph(f"{_text(name)}: roll numbers and rooms", HEAD3), _table(mine)]))
    return story


# ---------- the PDFs the app offers ----------
def timetable_pdf(timetable, holiday_lines=(), compress=True):
    return _build(_timetable_story(timetable, holiday_lines), "Exam Timetable", compress)


def room_seating_pdf(seating, compress=True):
    return _build(_seating_story(seating), "Room-wise Seating Chart", compress)


def class_rooms_pdf(ranges, classes, compress=True):
    return _build(_ranges_story(ranges, classes), "Class-wise Roll Numbers and Rooms", compress)


def everything_pdf(timetable, seating, ranges, classes, holiday_lines=(), compress=True):
    """All charts in one file: timetable, class timetables, room-wise seating, class-wise rooms."""
    story = [Paragraph("Exam Timetable", HEAD2)] + _timetable_story(timetable, holiday_lines)
    story += [PageBreak(), Paragraph("Class Timetables", HEAD2)] + _class_timetable_story(classes, timetable)
    story += [PageBreak(), Paragraph("Room-wise Seating Charts", HEAD2)] + _seating_story(seating)
    story += [PageBreak(), Paragraph("Class-wise Roll Numbers and Rooms", HEAD2)] + _ranges_story(ranges, classes)
    return _build(story, "SeatWise Exam Report", compress)
