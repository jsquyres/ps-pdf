"""Tests for the lifecycle and cleanup of processing directories."""

import io
import os
import shutil
import time
import zipfile

import pytest

import app as app_module


def make_job_dir(root, name, age_seconds=0):
    """Create a fake processing directory, backdated by age_seconds."""
    job = root / name
    job.mkdir()
    (job / "processed_letters.zip").write_bytes(b"x")
    when = time.time() - age_seconds
    os.utime(job, (when, when))
    return job


def test_download_removes_processing_dir(client, processing_root,
                                        process_id):
    assert (processing_root / process_id).is_dir()

    response = client.get(f"/download/{process_id}")
    body = response.data
    response.close()

    assert response.status_code == 200
    assert response.headers["Content-Length"] == str(len(body))
    assert zipfile.ZipFile(io.BytesIO(body)).testzip() is None
    assert not (processing_root / process_id).exists()


def test_second_download_gets_html_error_page(client, process_id):
    client.get(f"/download/{process_id}").close()

    response = client.get(f"/download/{process_id}")
    assert response.status_code == 404
    assert response.mimetype == "text/html"
    text = response.get_data(as_text=True)
    assert "no longer available" in text
    assert 'href="/"' in text


def test_head_does_not_consume_download(client, processing_root,
                                        process_id):
    head = client.head(f"/download/{process_id}")
    assert head.status_code == 200
    assert int(head.headers["Content-Length"]) > 0
    assert "attachment" in head.headers["Content-Disposition"]
    assert (processing_root / process_id).is_dir()

    response = client.get(f"/download/{process_id}")
    response.close()
    assert response.status_code == 200
    assert not (processing_root / process_id).exists()


@pytest.mark.parametrize("bad_id", ["not-a-uuid", "..", "%2e%2e"])
def test_download_rejects_non_uuid_ids(client, bad_id):
    assert client.get(f"/download/{bad_id}").status_code == 404


def test_failed_upload_leaves_nothing_behind(upload, processing_root):
    response = upload(b"this is not a PDF")
    assert response.status_code == 500
    assert response.is_json
    assert list(processing_root.iterdir()) == []


def test_failed_upload_hides_details(upload, caplog):
    response = upload(b"this is not a PDF")
    assert response.status_code == 500
    message = app_module.PROCESSING_FAILED_MESSAGE
    assert response.get_json() == {"error": message}
    # The details go to the log instead
    assert "Traceback" in caplog.text


@pytest.mark.parametrize("trigger", ["upload", "index"])
def test_stale_dirs_are_swept(trigger, client, upload, processing_root):
    max_age = app_module.STALE_DIR_MAX_AGE
    stale = make_job_dir(processing_root, "stale", max_age + 60)
    fresh = make_job_dir(processing_root, "fresh", max_age - 60)

    if trigger == "upload":
        assert upload().status_code == 200
    else:
        assert client.get("/").status_code == 200

    assert not stale.exists()
    assert fresh.exists()


def test_missing_processing_root_is_recreated(client, upload,
                                              processing_root):
    shutil.rmtree(processing_root)

    assert client.get("/").status_code == 200
    assert upload().status_code == 200
    assert processing_root.is_dir()


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0,
                    reason="root can read any directory")
def test_unreadable_processing_root_fails_cleanly(client, upload,
                                                  processing_root):
    os.chmod(processing_root, 0)
    try:
        assert client.get("/").status_code == 200

        response = upload()
        assert response.status_code == 500
        assert response.is_json
    finally:
        os.chmod(processing_root, 0o755)
