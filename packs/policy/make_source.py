"""Build the fictional ExampleCo handbook files in source/ (one DOCX, one PDF).

Everything in this handbook is made up. Run from the repo root with the dev
dependencies installed:  python packs/policy/make_source.py
"""

from pathlib import Path

import docx
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

SOURCE_DIR = Path(__file__).parent / "source"
NOTICE = (
    "ExampleCo is a fictional company. This is a synthetic document, "
    "written to test packrag."
)

# Each block is (kind, text). Kinds: title, h1, h2, p, bullet, and table
# (the leave table below; its text is unused).
LEAVE_AND_EXPENSES = [
    ("title", "ExampleCo Staff Handbook: Leave and Expenses"),
    ("p", NOTICE),
    ("h1", "Annual leave"),
    (
        "p",
        "Full-time staff get 25 days of paid annual leave each calendar year, "
        "plus public holidays. Part-time staff get the same entitlement in "
        "proportion to the hours in their contract.",
    ),
    ("h2", "Requesting leave"),
    ("bullet", "Request leave in the HR portal at least two weeks in advance."),
    ("bullet", "Your line manager approves or declines within five working days."),
    ("bullet", "Requests of more than ten days in a row need approval from HR too."),
    ("h2", "Carry-over"),
    (
        "p",
        "Up to 5 unused days can be carried over to the next year. Carried-over "
        "days must be taken before 31 March, after which they are lost.",
    ),
    ("h1", "Other types of leave"),
    (
        "p",
        "The table below shows the other types of paid leave and how much "
        "notice to give.",
    ),
    ("table", ""),
    ("h2", "Sick leave"),
    (
        "p",
        "Tell your manager before 10:00 on the first day of absence. For up to "
        "7 calendar days you can self-certify in the HR portal. From the 8th "
        "day you need a note from a doctor.",
    ),
    ("h1", "Expenses"),
    (
        "p",
        "ExampleCo pays back reasonable costs you have while working, when "
        "they are agreed in advance and supported by a receipt.",
    ),
    ("h2", "What you can claim"),
    ("bullet", "Train and bus fares in standard class."),
    ("bullet", "Mileage for your own car at 0.30 per kilometre."),
    ("bullet", "Meals while travelling, up to 25 per day."),
    ("bullet", "Hotels booked through the company travel desk."),
    ("h2", "How to claim"),
    (
        "p",
        "Submit claims in the expenses portal within 30 days, with a photo of "
        "each receipt. Your manager approves the claim and it is paid with the "
        "next monthly salary. Claims older than 90 days are not paid.",
    ),
]

LEAVE_TABLE = [
    ["Leave type", "Days per year", "Notice needed"],
    ["Compassionate leave", "5", "None"],
    ["Parental leave", "20", "Eight weeks"],
    ["Volunteering", "2", "Two weeks"],
    ["Study leave", "3", "One month"],
]

REMOTE_AND_SECURITY = [
    ("title", "ExampleCo Staff Handbook: Remote Work and IT Security"),
    ("p", NOTICE),
    ("h1", "Remote work"),
    (
        "p",
        "Staff may work from home up to three days a week once they have passed "
        "their probation period. Your manager agrees the days with you and the "
        "team, and records them in the HR portal.",
    ),
    ("h2", "Working hours"),
    (
        "p",
        "Core hours are 10:00 to 15:00, when everyone should be reachable by "
        "chat and phone. Outside core hours you can plan your own time, as long "
        "as you work the hours in your contract.",
    ),
    ("h2", "Equipment"),
    (
        "p",
        "ExampleCo provides a laptop, a monitor and a headset. Staff who work "
        "from home get a one-off allowance of 300 for a desk and chair, claimed "
        "through the expenses portal. Company equipment must be returned when "
        "you leave ExampleCo.",
    ),
    ("h2", "Working from abroad"),
    (
        "p",
        "Working from another country for more than 10 working days a year "
        "needs written approval from HR, because of tax and insurance rules. "
        "Ask at least one month before you travel.",
    ),
    ("h1", "IT security"),
    (
        "p",
        "Everyone at ExampleCo is responsible for keeping company and customer "
        "information safe. These rules apply in the office and at home.",
    ),
    ("h2", "Passwords and sign-in"),
    ("bullet", "Use a password of at least 14 characters for your company account."),
    ("bullet", "Never reuse your company password on another website."),
    ("bullet", "Multi-factor authentication is required for every company system."),
    ("h2", "Phishing"),
    (
        "p",
        "If an email asks for your password, payment or personal data, do not "
        "click any link. Report it with the Report Phishing button in your mail "
        "app. The security team answers every report within one working day.",
    ),
    ("h2", "Lost or stolen devices"),
    (
        "p",
        "Report a lost or stolen laptop or phone to the IT service desk within "
        "one hour, by phone on extension 4400. IT will lock the device remotely "
        "and wipe it if it is not found within 24 hours.",
    ),
    ("h2", "Handling data"),
    (
        "p",
        "Information is labelled Public, Internal or Confidential. Confidential "
        "information may only be stored in company systems and must never be "
        "sent to a personal email address or printed at home.",
    ),
]


def write_docx(path: Path) -> None:
    document = docx.Document()
    # Word page header: the loader ignores it, but anyone opening the file sees it.
    document.sections[0].header.paragraphs[0].text = NOTICE
    styles = {"title": "Title", "h1": "Heading 1", "h2": "Heading 2", "p": "Normal"}
    for kind, text in LEAVE_AND_EXPENSES:
        if kind == "table":
            table = document.add_table(rows=len(LEAVE_TABLE), cols=3)
            table.style = "Table Grid"
            for row_index, row in enumerate(LEAVE_TABLE):
                for column_index, cell_text in enumerate(row):
                    table.cell(row_index, column_index).text = cell_text
        elif kind == "bullet":
            document.add_paragraph(text, style="List Bullet")
        else:
            document.add_paragraph(text, style=styles[kind])
    document.save(str(path))


PAGE_LEFT = 72
PAGE_TOP = 770
PAGE_BOTTOM = 80
TEXT_WIDTH = A4[0] - 2 * PAGE_LEFT
# kind -> (font, size, bookmark level); level 0 means no bookmark.
PDF_STYLES = {
    "title": ("Helvetica-Bold", 16, 1),
    "h1": ("Helvetica-Bold", 14, 1),
    "h2": ("Helvetica-Bold", 12, 2),
    "p": ("Helvetica", 11, 0),
    "bullet": ("Helvetica", 11, 0),
}


def draw_header_and_footer(pdf: canvas.Canvas, page_number: int) -> None:
    pdf.setFont("Helvetica", 9)
    pdf.drawString(PAGE_LEFT, 810, "ExampleCo Staff Handbook (fictional company)")
    pdf.drawString(PAGE_LEFT, 40, f"Synthetic document - page {page_number}")


def write_pdf(path: Path) -> None:
    # invariant=1: the same content always gives the same bytes (no timestamp).
    pdf = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    page_number = 1
    draw_header_and_footer(pdf, page_number)
    y: float = PAGE_TOP

    for index, (kind, text) in enumerate(REMOTE_AND_SECURITY):
        font, size, level = PDF_STYLES[kind]
        if kind == "bullet":
            # "-", not "•": pypdf reads reportlab's bullet back as a control character.
            text = "- " + text
        if level > 0:
            # Space above a heading, so it does not touch the paragraph before.
            y -= 10

        lines = simpleSplit(text, font, size, TEXT_WIDTH)
        for line_index, line in enumerate(lines):
            if y < PAGE_BOTTOM:
                pdf.showPage()
                page_number += 1
                draw_header_and_footer(pdf, page_number)
                y = PAGE_TOP
            if level > 0 and line_index == 0:
                key = f"heading-{index}"
                pdf.bookmarkPage(key)
                # reportlab counts outline levels from 0.
                pdf.addOutlineEntry(text, key, level=level - 1)
            pdf.setFont(font, size)
            pdf.drawString(PAGE_LEFT, y, line)
            y -= size * 1.5
        y -= 6

    pdf.showPage()
    pdf.save()


def main() -> None:
    SOURCE_DIR.mkdir(exist_ok=True)
    write_docx(SOURCE_DIR / "handbook-leave-expenses.docx")
    write_pdf(SOURCE_DIR / "handbook-remote-security.pdf")
    print(f"written to {SOURCE_DIR}")


if __name__ == "__main__":
    main()
