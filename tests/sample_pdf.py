"""
Generate a sample ParishSoft-style master PDF (made-up letters), for
the tests and for smoke-testing the desktop app builds.

Run directly to write one: python tests/sample_pdf.py OUTPUT.pdf
"""

import sys

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

# The letters in the generated master PDF:
# (envelope number, family name, number of pages)
LETTERS = [
    (1001, "John and Mary Doe", 1),
    (1002, "Jane Smith", 2),
    (1003, "The O'Brien Family", 3),
    (1004, "Bob Jones", 1),
    (1005, "Ann Lee", 2),
]


def expected_filename(envelope, name):
    """The individual-letter filename the app should produce."""
    return f"{envelope}_{name.replace(' ', '_')}.pdf"


def draw_letter(pdf, envelope, name, num_pages, footer_total=None):
    """
    Draw one letter, laid out the way the app expects a ParishSoft
    contribution letter to be: "<envelope> Date Printed:" with the
    family name on the next line, and a "Page X of Y" footer.

    footer_total is the Y in the footers (by default, num_pages): a
    bigger one makes a letter whose last page is missing.
    """
    footer_total = footer_total or num_pages
    for page in range(1, num_pages + 1):
        if page == 1:
            pdf.drawString(72, 700, f"{envelope} Date Printed: 12/13/2026")
            pdf.drawString(72, 685, name)
            pdf.drawString(72, 670, "123 Main St")
        pdf.drawString(72, 500, f"Body of the letter for {name}")
        pdf.drawString(250, 40, f"Page {page} of {footer_total}")
        pdf.showPage()


def write_sample_pdf(path, letters=LETTERS):
    """
    Write a master PDF to path, with the given letters: (envelope
    number, family name, number of pages[, footer total]).
    """
    pdf = canvas.Canvas(str(path), pagesize=letter)
    for spec in letters:
        draw_letter(pdf, *spec)
    pdf.save()


def write_pdf_without_footers(path, num_pages=3):
    """Write a PDF with no "Page X of Y" footers (not a master PDF)."""
    pdf = canvas.Canvas(str(path), pagesize=letter)
    for page in range(num_pages):
        pdf.drawString(72, 700, "This is not a contribution letter")
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    write_sample_pdf(sys.argv[1])
