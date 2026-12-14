#!/usr/bin/env python3

import os
import uuid
import shutil
import time
import zipfile
import requests
from pathlib import Path
from flask import Flask, render_template, request, send_file, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

from letters import (
    DOUBLE_SIDED_PDF,
    INDIVIDUAL_LETTERS_DIR,
    output_path,
    process_master_pdf,
)

def trusted_proxy_count():
    """
    The number of reverse proxies (e.g., Caddy) in front of the app,
    from the TRUSTED_PROXY_COUNT environment variable (default: 0).
    """
    value = os.environ.get('TRUSTED_PROXY_COUNT', '0') or '0'
    try:
        count = int(value)
    except ValueError:
        count = -1
    if count < 0:
        raise ValueError('TRUSTED_PROXY_COUNT must be a non-negative '
                         f'integer, not {value!r}')
    return count

def trust_proxies(wsgi_app, count):
    """
    When the app is behind `count` reverse proxies, take the client's
    address from the X-Forwarded-For header that they add.  This
    rewrites REMOTE_ADDR, which is also what gunicorn's access log
    shows, so the logs show the real client instead of the proxy.

    Only do this when there really is a proxy in front of the app:
    otherwise clients could log any address they like.
    """
    if count == 0:
        return wsgi_app
    return ProxyFix(wsgi_app, x_for=count)

app = Flask(__name__)
app.wsgi_app = trust_proxies(app.wsgi_app, trusted_proxy_count())
app.config['UPLOAD_FOLDER'] = '/tmp/pdf-processor/uploads'
app.config['PROCESSING_FOLDER'] = '/tmp/pdf-processor/processing'
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max file size

# Processing directories older than this (in seconds) are assumed to be
# abandoned (i.e., processed but never downloaded) and are removed.
STALE_DIR_MAX_AGE = 60 * 60

# reCAPTCHA configuration
RECAPTCHA_SITE_KEY = os.environ.get('RECAPTCHA_SITE_KEY', '')
RECAPTCHA_SECRET_KEY = os.environ.get('RECAPTCHA_SECRET_KEY', '')
RECAPTCHA_VERIFY_URL = 'https://www.google.com/recaptcha/api/siteverify'

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['PROCESSING_FOLDER'], exist_ok=True)

def verify_recaptcha(token):
    """Verify reCAPTCHA token with Google."""
    if not RECAPTCHA_SITE_KEY and not RECAPTCHA_SECRET_KEY:
        return True

    if not RECAPTCHA_SECRET_KEY:
        # If reCAPTCHA is not configured, skip verification (for development)
        app.logger.warning('reCAPTCHA not configured, skipping verification')
        return True

    try:
        response = requests.post(RECAPTCHA_VERIFY_URL, data={
            'secret': RECAPTCHA_SECRET_KEY,
            'response': token
        }, timeout=5)

        result = response.json()

        # Check if verification was successful and score is above threshold
        # reCAPTCHA v3 returns a score from 0.0 to 1.0 (1.0 is very likely a good interaction)
        if result.get('success') and result.get('score', 0) >= 0.5:
            return True

        app.logger.warning(f"reCAPTCHA verification failed: {result}")
        return False
    except Exception as e:
        app.logger.error(f"reCAPTCHA verification error: {e}")
        return False

def create_zip_file(processing_dir, zip_filename, input_pdf_path):
    """Create a zip file containing all the PDFs generated from
    input_pdf_path."""
    zip_path = Path(processing_dir) / zip_filename

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Add individual letters
        letters_dir = Path(processing_dir) / INDIVIDUAL_LETTERS_DIR
        if letters_dir.exists():
            for pdf_file in letters_dir.glob('*.pdf'):
                zipf.write(pdf_file,
                           f'{INDIVIDUAL_LETTERS_DIR}/{pdf_file.name}')

        # Add the double-sided PDF
        double_sided_pdf = output_path(input_pdf_path, processing_dir,
                                       DOUBLE_SIDED_PDF)
        if double_sided_pdf.exists():
            zipf.write(double_sided_pdf, double_sided_pdf.name)

    return zip_path

def remove_processing_dir(processing_dir):
    """Remove a processing directory; log (don't raise) on failure."""
    try:
        shutil.rmtree(processing_dir)
    except FileNotFoundError:
        # Another worker may have already removed it
        pass
    except OSError as e:
        app.logger.error(f"Error cleaning up {processing_dir}: {e}")

def list_processing_dirs():
    """
    Return the entries in the processing folder.  Return an empty list
    if the folder is missing (e.g., removed by a /tmp cleaner; uploads
    will recreate it) or cannot be read.
    """
    try:
        return list(Path(app.config['PROCESSING_FOLDER']).iterdir())
    except FileNotFoundError:
        return []
    except OSError as e:
        app.logger.error(f"Error listing processing folder: {e}")
        return []

def remove_stale_processing_dirs():
    """
    Remove processing directories older than STALE_DIR_MAX_AGE.
    These are left behind by uploads that were never downloaded.
    This is best-effort housekeeping: it never raises.
    """
    cutoff = time.time() - STALE_DIR_MAX_AGE
    for entry in list_processing_dirs():
        try:
            is_stale = entry.is_dir() and entry.stat().st_mtime < cutoff
        except OSError:
            continue
        if is_stale:
            remove_processing_dir(entry)

DOWNLOAD_GONE_MESSAGE = (
    'This download is no longer available.  Each result can be '
    'downloaded only once, and results that are not downloaded are '
    'deleted after an hour.  Please process the PDF again.'
)
DOWNLOAD_FAILED_MESSAGE = (
    'The download could not be opened.  Please process the PDF again.'
)

# The details of a processing failure go to the log, not to the
# browser: they can include internal details such as file paths
PROCESSING_FAILED_MESSAGE = (
    'This PDF could not be processed.  Make sure that it is a '
    'ParishSoft contribution-letter PDF, and that it is not '
    'password-protected.'
)

def download_error_page(message, status):
    """
    Render an HTML error page for a failed download.  Downloads are
    browser navigations (not fetch() calls), so a JSON error would
    replace the app with raw JSON.
    """
    return render_template('download_error.html', message=message), status

def send_zip(zip_file):
    """Build a response that sends an open zip file as an attachment."""
    response = send_file(
        zip_file,
        as_attachment=True,
        download_name='processed_letters.zip',
        mimetype='application/zip'
    )
    # send_file() only sets Content-Length when given a path
    response.content_length = os.fstat(zip_file.fileno()).st_size
    return response

@app.route('/')
def index():
    """Display the upload form."""
    remove_stale_processing_dirs()
    return render_template('index.html', recaptcha_site_key=RECAPTCHA_SITE_KEY)

@app.route('/robots.txt')
def robots_txt():
    """Serve robots.txt to prevent indexing."""
    return """User-agent: *
Disallow: /
""", 200, {'Content-Type': 'text/plain; charset=utf-8'}

@app.route('/upload', methods=['POST'])
def upload_file():
    """Handle file upload and processing."""
    # Verify reCAPTCHA
    recaptcha_token = request.form.get('recaptcha_token', '')
    if not verify_recaptcha(recaptcha_token):
        return jsonify({'error': 'reCAPTCHA verification failed. Please try again.'}), 400

    if 'pdf' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['pdf']

    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not file.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'File must be a PDF'}), 400

    remove_stale_processing_dirs()

    # Create unique processing directory
    process_id = str(uuid.uuid4())
    processing_dir = Path(app.config['PROCESSING_FOLDER']) / process_id

    try:
        processing_dir.mkdir(parents=True, exist_ok=True)

        # Save uploaded file
        filename = secure_filename(file.filename)
        upload_path = processing_dir / filename
        file.save(upload_path)

        # Split into individual letters, and create the double-sided
        # PDF
        family_mapping = process_master_pdf(
            upload_path, processing_dir).family_mapping

        # Create zip file
        zip_filename = 'processed_letters.zip'
        zip_path = create_zip_file(processing_dir, zip_filename,
                                   upload_path)

        # Return the process_id so the client can download the zip
        return jsonify({
            'success': True,
            'process_id': process_id,
            'letters_count': len(family_mapping)
        })

    except Exception:
        app.logger.exception(f"Processing {process_id} failed")
        remove_processing_dir(processing_dir)
        return jsonify({'error': PROCESSING_FAILED_MESSAGE}), 500

@app.route('/download/<uuid:process_id>')
def download_file(process_id):
    """
    Download the processed zip file, and remove its processing
    directory.

    The zip file is opened and then the whole processing directory is
    removed before the response is sent.  On POSIX systems, an open
    file remains readable after it is unlinked, so the download still
    succeeds, and the disk space is freed when the file is closed.

    (Using response.call_on_close() for this cleanup does not work:
    send_file() returns a direct-passthrough response, and Werkzeug
    never calls close() on those.)
    """
    processing_root = Path(app.config['PROCESSING_FOLDER'])
    processing_dir = processing_root / str(process_id)
    zip_path = processing_dir / 'processed_letters.zip'

    try:
        zip_file = open(zip_path, 'rb')
    except FileNotFoundError:
        return download_error_page(DOWNLOAD_GONE_MESSAGE, 404)
    except OSError as e:
        app.logger.error(f"Error opening {zip_path}: {e}")
        return download_error_page(DOWNLOAD_FAILED_MESSAGE, 500)

    response = send_zip(zip_file)

    if request.method == 'HEAD':
        # A HEAD response has no body, so it must not use up the
        # one-time download
        zip_file.close()
    else:
        remove_processing_dir(processing_dir)

    return response

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
