"""Render synthetic mentor CVs using ReportLab and a Vietnamese-capable TTF."""

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[1] / "output" / "pdf" / "mentor-cvs-2026"
NAME_FONT = "MentorName"
FONT_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    Path("C:/Windows/Fonts/arialbd.ttf"),
)
DOMAIN_LABELS = {
    "backend": "Backend",
    "frontend": "Frontend",
    "fullstack": "Fullstack",
    "devops": "DevOps / Cloud",
    "data": "Data / AI",
    "mobile": "Mobile",
}

INK = colors.HexColor("#172839")
MUTED = colors.HexColor("#465D70")
ACCENT = colors.HexColor("#00645C")
LINE = colors.HexColor("#CAD5D9")
PAGE_W, PAGE_H = A4
MARGIN = 50

BODY = ParagraphStyle(
    "Body", alignment=TA_LEFT, fontName="Helvetica", fontSize=12,
    leading=17, textColor=INK, splitLongWords=False,
)


def render(mentor, path):
    cv = mentor["cv"]
    edition = cv["edition"]
    document = Canvas(str(path), pagesize=A4, invariant=True, pageCompression=1)
    document.setTitle(f"{mentor['displayName']} | Fictional mentor CV | {edition}")
    document.setAuthor("Mentor Matching Platform demo")
    document.setSubject("Fictional CV for local product demos and CV parsing tests")

    x = MARGIN
    right = PAGE_W - MARGIN
    content_width = right - x
    y = PAGE_H - 58

    def line(text, font, size, color, gap):
        nonlocal y
        assert document.stringWidth(text, font, size) <= content_width, text
        document.setFont(font, size)
        document.setFillColor(color)
        document.drawString(x, y, text)
        y -= gap

    def paragraph(text, gap=26):
        nonlocal y
        wrapped = Paragraph(escape(text), BODY)
        width, height = wrapped.wrap(content_width, PAGE_H)
        wrapped.drawOn(document, x, y - height + 11)
        y -= height + gap

    def heading(label):
        nonlocal y
        document.setStrokeColor(LINE)
        document.line(x, y + 17, right, y + 17)
        line(label, "Helvetica-Bold", 15, ACCENT, 25)

    document.setFillColor(ACCENT)
    document.rect(0, PAGE_H - 6, PAGE_W, 6, stroke=0, fill=1)

    line(f"Fictional demo CV  /  {edition} edition", "Helvetica-Bold", 11, ACCENT, 42)
    line(mentor["displayName"], NAME_FONT, 36, INK, 31)
    line(mentor["headline"], "Helvetica-Bold", 17, INK, 24)
    label = DOMAIN_LABELS[mentor["domain"]]
    line(f"{label}  |  {mentor['yearsExperience']} years of experience",
         "Helvetica", 12, MUTED, 57)

    heading("Skills")
    paragraph(", ".join(mentor["skills"]))

    heading("Projects")
    line(f"{cv['project']} ({edition - 1} - {edition})", "Helvetica-Bold", 13, INK, 23)
    paragraph(cv["projectDetails"])

    heading("Work experience")
    line(f"Earlier work through {edition - 2}", "Helvetica-Bold", 13, INK, 23)
    paragraph(cv["priorExperience"])

    heading("Mentoring")
    paragraph(cv["mentoring"])
    assert y > 72, f"CV content overlaps footer for {mentor['id']}"

    document.setStrokeColor(LINE)
    document.line(x, 66, right, 66)
    document.setFillColor(MUTED)
    document.setFont("Helvetica", 10)
    document.drawString(x, 47, "Synthetic profile for product demos and CV parsing.")
    document.drawRightString(right, 47, mentor["id"])
    document.showPage()
    document.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", type=Path, help="Bold TrueType font with Vietnamese glyphs")
    args = parser.parse_args()
    path = args.font or next((font for font in FONT_CANDIDATES if font.is_file()), None)
    if path is None or not path.is_file():
        parser.error("Provide a Vietnamese-capable TrueType font with --font")

    mentors = json.loads((HERE / "mentor_profiles.json").read_text(encoding="utf-8"))
    font = TTFont(NAME_FONT, str(path))
    if any(not font.face.charToGlyph.get(ord(char)) for mentor in mentors for char in mentor["displayName"]):
        parser.error(f"{path} is missing glyphs used by the mentor names")
    pdfmetrics.registerFont(font)

    for mentor in mentors:
        path = OUTPUT / mentor["domain"] / f"{mentor['id']}.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        render(mentor, path)


if __name__ == "__main__":
    main()
