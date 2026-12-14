"""Tests for splitting letters and building the even-page PDF."""

import io
import zipfile

from pypdf import PdfReader

import app as app_module
from conftest import LETTERS, expected_filename


def page_count(pdf):
    """Number of pages in a PDF given as a path or bytes."""
    if isinstance(pdf, bytes):
        pdf = io.BytesIO(pdf)
    return len(PdfReader(pdf).pages)


def test_split_into_letters(letters_pdf, tmp_path):
    mapping = app_module.split_pdf_into_letters(str(letters_pdf),
                                                str(tmp_path))

    assert sorted(mapping) == [env for env, _, _ in LETTERS]
    for envelope, name, num_pages in LETTERS:
        info = mapping[envelope]
        assert info["salutation"] == name
        assert info["filename"] == expected_filename(envelope, name)
        assert info["page_count"] == num_pages
        assert page_count(tmp_path / info["filename"]) == num_pages


def test_even_page_pdf_starts_each_letter_on_a_front(letters_pdf,
                                                     tmp_path):
    output = tmp_path / "even.pdf"
    app_module.create_even_page_pdf(str(letters_pdf), str(output), {})

    pages = PdfReader(output).pages
    expected_total = sum(n + n % 2 for _, _, n in LETTERS)
    assert len(pages) == expected_total

    # Each letter must start on an odd (1-based) page, i.e., the front
    # of a sheet when printed double-sided
    index = 0
    for envelope, _, num_pages in LETTERS:
        text = pages[index].extract_text()
        assert f"{envelope} Date Printed:" in text
        assert f"Page 1 of {num_pages}" in text
        index += num_pages + num_pages % 2


def test_upload_and_download_zip(client, process_id):
    response = client.get(f"/download/{process_id}")
    assert response.status_code == 200
    assert response.mimetype == "application/zip"
    assert "processed_letters.zip" in \
        response.headers["Content-Disposition"]

    archive = zipfile.ZipFile(io.BytesIO(response.data))
    expected = {f"individual-letters/{expected_filename(env, name)}"
                for env, name, _ in LETTERS}
    expected.add("even_page_letters.pdf")
    assert set(archive.namelist()) == expected

    for envelope, name, num_pages in LETTERS:
        member = f"individual-letters/{expected_filename(envelope, name)}"
        assert page_count(archive.read(member)) == num_pages


def test_upload_reports_letter_count(upload):
    response = upload()
    assert response.status_code == 200
    assert response.get_json()["letters_count"] == len(LETTERS)


def test_upload_rejects_non_pdf_filename(client):
    response = client.post(
        "/upload",
        data={"pdf": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "File must be a PDF"


def test_upload_requires_a_file(client):
    response = client.post("/upload", data={},
                           content_type="multipart/form-data")
    assert response.status_code == 400


def test_index_and_robots(client):
    assert client.get("/").status_code == 200

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Disallow: /" in robots.get_data(as_text=True)
