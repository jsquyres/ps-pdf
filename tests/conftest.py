"""Shared pytest fixtures for the PDF letter processor tests."""

import io

import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import app as app_module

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


def draw_letter(pdf, envelope, name, num_pages):
    """
    Draw one letter, laid out the way the app expects a ParishSoft
    contribution letter to be: "<envelope> Date Printed:" with the
    family name on the next line, and a "Page X of Y" footer.
    """
    for page in range(1, num_pages + 1):
        if page == 1:
            pdf.drawString(72, 700, f"{envelope} Date Printed: 12/13/2026")
            pdf.drawString(72, 685, name)
            pdf.drawString(72, 670, "123 Main St")
        pdf.drawString(72, 500, f"Body of the letter for {name}")
        pdf.drawString(250, 40, f"Page {page} of {num_pages}")
        pdf.showPage()


@pytest.fixture(scope="session")
def letters_pdf(tmp_path_factory):
    """Path to a generated master PDF containing all of LETTERS."""
    path = tmp_path_factory.mktemp("pdf") / "master.pdf"
    pdf = canvas.Canvas(str(path), pagesize=letter)
    for envelope, name, num_pages in LETTERS:
        draw_letter(pdf, envelope, name, num_pages)
    pdf.save()
    return path


@pytest.fixture
def processing_root(tmp_path, monkeypatch):
    """Point the app's processing folder at a fresh temp directory."""
    root = tmp_path / "processing"
    root.mkdir()
    monkeypatch.setitem(app_module.app.config, "PROCESSING_FOLDER",
                        str(root))
    return root


@pytest.fixture
def client(processing_root, monkeypatch):
    """A Flask test client with reCAPTCHA disabled."""
    monkeypatch.setattr(app_module, "RECAPTCHA_SITE_KEY", "")
    monkeypatch.setattr(app_module, "RECAPTCHA_SECRET_KEY", "")
    return app_module.app.test_client()


@pytest.fixture
def upload(client, letters_pdf):
    """
    Return a function that uploads PDF bytes (by default, the
    generated master PDF) and returns the response.
    """
    def _upload(data=None):
        if data is None:
            data = letters_pdf.read_bytes()
        return client.post(
            "/upload",
            data={"pdf": (io.BytesIO(data), "master.pdf")},
            content_type="multipart/form-data",
        )
    return _upload


@pytest.fixture
def process_id(upload):
    """Upload the generated master PDF; return its process ID."""
    response = upload()
    assert response.status_code == 200
    return response.get_json()["process_id"]
