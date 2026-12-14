"""Shared pytest fixtures for the PDF letter processor tests."""

import io

import pytest

import app as app_module
from sample_pdf import write_sample_pdf


@pytest.fixture(scope="session")
def letters_pdf(tmp_path_factory):
    """Path to a generated master PDF (see sample_pdf.LETTERS)."""
    path = tmp_path_factory.mktemp("pdf") / "master.pdf"
    write_sample_pdf(path)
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
