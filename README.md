# PDF Letter Processor - Web Application

A self-contained web application for processing PDF contribution letters. This application splits a master PDF into individual family letters and creates an even-page version suitable for duplex printing.

## Features

- **Web-based Interface**: Simple drag-and-drop or click-to-upload interface
- **Bot Protection**: Google reCAPTCHA v3 integration to prevent automated abuse
- **PDF Splitting**: Automatically splits a master PDF into individual family letters based on "Page X of Y" footers
- **Even-Page Generation**: Creates a version of the PDF with blank pages inserted to ensure each letter has an even number of pages (ideal for duplex printing)
- **Automated Naming**: Individual PDFs are named using envelope numbers and family names extracted from the letters
- **ZIP Download**: All processed PDFs are packaged into a single ZIP file for easy download

## reCAPTCHA Configuration

This application uses Google reCAPTCHA v3 to prevent bot submissions. To enable reCAPTCHA protection:

### 1. Get reCAPTCHA Keys

1. Go to [Google reCAPTCHA Admin Console](https://www.google.com/recaptcha/admin/create)
2. Choose **reCAPTCHA v3**
3. Add your domain (e.g., `ps-pdf.squyres.com`)
4. For localhost testing, add `localhost`
5. Get your **Site Key** and **Secret Key**

### 2. Set Environment Variables

The application uses two environment variables:

- `RECAPTCHA_SITE_KEY`: Your reCAPTCHA site key (public)
- `RECAPTCHA_SECRET_KEY`: Your reCAPTCHA secret key (private)

**Note**: These environment variables are optional. Using reCAPTCHA is not recommended for local testing or debugging. If these variables are not set, the application will skip reCAPTCHA verification.

## Installing on an Ubuntu Server

To install the app on a fresh Ubuntu 26.04 server, with HTTPS and
automatic updates, run this on the server:

```bash
curl -fsSL https://raw.githubusercontent.com/jsquyres/ps-pdf/main/deploy/install.sh | sudo bash
```

The app's image (`ghcr.io/jsquyres/ps-pdf`) is public, so the server
needs no GitHub credentials.

Before running it:

- Give the server at least 1 GB of RAM: the script refuses to
  install on less.
- Point a DNS name (e.g., `pdf.example.com`) at the server.
- Open ports 80 and 443 to the internet (e.g., in your cloud
  provider's firewall or security group).
- If you use reCAPTCHA, add the DNS name to the reCAPTCHA key's
  domains in the reCAPTCHA admin console.  Until you do, uploads
  fail, and it can take a few minutes to take effect.  The script
  warns if Google says the key does not allow the DNS name, or if
  the keys do not look like a pair.

The script prompts for the DNS name, an optional email address for
Let's Encrypt notices, and the optional reCAPTCHA keys (see above).
It then:

- Installs Docker from Ubuntu's packages (unless Docker and Docker
  Compose are already installed).
- Runs the app behind [Caddy](https://caddyserver.com), which gets and
  renews an HTTPS certificate from Let's Encrypt.  The app logs the
  real client addresses (see `TRUSTED_PROXY_COUNT`, below).
- Installs a systemd timer that, every day between 03:00 and 04:00
  (server time), pulls the latest images (the app's `:latest` tag,
  which is published on every merge to `main`, and Caddy), restarts
  anything that changed, and removes the old images it replaced
  (other images on the server are left alone).  Every merge to
  `main` therefore reaches the server within a day.
- Rotates the app's logs weekly.

Everything lives in `/opt/ps-pdf`.  To change settings, or to update
right away, run the script again: it uses the previous answers as
defaults.  Other useful commands:

```bash
sudo systemctl start ps-pdf-update    # Update now
cd /opt/ps-pdf && sudo docker compose logs -f    # Service logs
ls /opt/ps-pdf/logs/                  # App (gunicorn) logs
```

Where there is no terminal to prompt on (e.g., in cloud-init
user-data), give the settings as environment variables instead:

```bash
curl -fsSL https://raw.githubusercontent.com/jsquyres/ps-pdf/main/deploy/install.sh \
  | sudo DOMAIN=pdf.example.com ACME_EMAIL=you@example.com \
      RECAPTCHA_SITE_KEY=... RECAPTCHA_SECRET_KEY=... bash
```

## Container Setup

### Building the Docker Image

From the top-level directory of this repository:

```bash
docker build -t pdf-letter-processor .
```

### Running the Container

#### Basic Run (without persistent logs)

```bash
docker run -d \
  -p 5000:5000 \
  -e RECAPTCHA_SITE_KEY='your_site_key_here' \
  -e RECAPTCHA_SECRET_KEY='your_secret_key_here' \
  --name pdf-processor \
  pdf-letter-processor
```

#### Run with Persistent Logs

To preserve web server logs even after the container is stopped or removed, map the log directory to your host:

```bash
docker run -d \
  -p 5000:5000 \
  -e RECAPTCHA_SITE_KEY='your_site_key_here' \
  -e RECAPTCHA_SECRET_KEY='your_secret_key_here' \
  -v /path/on/host/logs:/var/log/pdf-processor \
  --name pdf-processor \
  pdf-letter-processor
```

Replace `/path/on/host/logs` with an actual directory on your host system, for example:

```bash
# macOS/Linux example
docker run -d \
  -p 5000:5000 \
  -e RECAPTCHA_SITE_KEY='your_site_key_here' \
  -e RECAPTCHA_SECRET_KEY='your_secret_key_here' \
  -v ~/pdf-processor-logs:/var/log/pdf-processor \
  --name pdf-processor \
  pdf-letter-processor
```

#### Run with Custom Port

```bash
docker run -d \
  -p 8080:5000 \
  -e RECAPTCHA_SITE_KEY='your_site_key_here' \
  -e RECAPTCHA_SECRET_KEY='your_secret_key_here' \
  -v ~/pdf-processor-logs:/var/log/pdf-processor \
  --name pdf-processor \
  pdf-letter-processor
```

This will make the application available on port 8080 on your host.

#### Run Behind a Reverse Proxy

When the container is behind a reverse proxy (e.g., Caddy or nginx),
every request appears to come from the proxy.  To log the real client
addresses instead, set `TRUSTED_PROXY_COUNT` to the number of proxies
in front of the app (usually 1):

```bash
docker run -d \
  -e TRUSTED_PROXY_COUNT=1 \
  ...
```

The app then takes the client address from the `X-Forwarded-For`
header that the proxy adds, in both the app and the gunicorn access
log.  Only set this when there really is a proxy in front of the app:
otherwise, clients can make the logs show any address they like.  It
defaults to 0 (no proxy).

## Accessing the Application

Once the container is running, open your web browser and navigate to:

```
http://localhost:5000
```

Or if you mapped to a different port:

```
http://localhost:8080
```

## Using the Application

1. **Upload PDF**: Click the upload area or drag and drop a PDF file
2. **Process**: Click the "Process PDF" button
3. **Wait**: The application will show a processing indicator
4. **Download**: Once complete, click "Download ZIP File" to get your processed letters

## Container Management

### View Logs

#### Live logs
```bash
docker logs -f pdf-processor
```

#### Access log files (if using persistent volume)
```bash
# On your host system
tail -f ~/pdf-processor-logs/access.log
tail -f ~/pdf-processor-logs/error.log
```

### Stop the Container

```bash
docker stop pdf-processor
```

### Start the Container

```bash
docker start pdf-processor
```

### Remove the Container

```bash
docker stop pdf-processor
docker rm pdf-processor
```

### Restart the Container

```bash
docker restart pdf-processor
```

## Output Structure

The downloaded ZIP file contains:

```
processed_letters.zip
├── individual-letters/
│   ├── 12345_John_Doe.pdf
│   ├── 12346_Jane_Smith.pdf
│   └── ...
└── even_page_letters.pdf
```

- **individual-letters/**: Directory containing one PDF per family letter
  - Files are named with format: `{envelope_number}_{family_name}.pdf`
- **even_page_letters.pdf**: Single PDF with blank pages inserted to make each letter an even number of pages

## Technical Details

### Components

- **Flask**: Web framework
- **Gunicorn**: Production-grade WSGI HTTP server (4 workers)
- **pypdf**: PDF manipulation library
- **pdfplumber**: PDF text extraction library

### Processing Logic

1. **Letter Detection**: Uses "Page X of Y" footer pattern to identify letter boundaries
2. **Information Extraction**: Extracts envelope number and family name from the first page
3. **Individual PDFs**: Creates separate PDF files for each family letter
4. **Even-Page PDF**: Analyzes page counts and inserts blank pages after odd-page letters
5. **ZIP Creation**: Packages all files for convenient download

### Timeouts and Limits

- Upload size limit: 100MB
- Request timeout: 300 seconds (5 minutes)
- Worker processes: 4

## Troubleshooting

### Container won't start

Check logs:
```bash
docker logs pdf-processor
```

### Can't access the web interface

1. Verify container is running: `docker ps`
2. Check port mapping: Ensure `-p 5000:5000` matches your browser URL
3. Check firewall settings on host

### Processing fails

1. Check error logs in the mapped volume directory
2. Ensure PDF has "Page X of Y" footers on each page
3. Verify PDF is not corrupted or password-protected

### Permission issues with log directory

```bash
# On Linux/macOS, ensure the log directory has proper permissions
mkdir -p ~/pdf-processor-logs
chmod 755 ~/pdf-processor-logs
```

## Development Mode

To run the application without Docker (for development):

```bash
# Install dependencies
pip install -r requirements.txt

# Run with Flask development server
python app.py
```

The application will be available at `http://localhost:5000`

## Running the Tests

The tests generate their own sample master PDF (made-up letters laid
out the way the app expects), so no real data is needed:

```bash
pip install -r requirements-dev.txt
pytest
```

The tests also run in GitHub Actions on every push and pull request,
using the same Python version as the `Dockerfile`.  The Docker image
is only built (and, for the `main` branch, pushed to `ghcr.io`) if the
tests pass.

The workflow can also deploy the image to a server over SSH after
each push to `main`.  That step is disabled unless the
`DEPLOY_ENABLED` repository variable is set to `true`.

## Security Notes

- **Bot Protection**: reCAPTCHA v3 is implemented to prevent automated abuse (requires configuration)
- **Search Engine Protection**: robots.txt endpoint prevents search engine indexing
- **Temporary File Cleanup**: Uploaded PDFs and generated files are
  removed when the ZIP is downloaded (so each result can be downloaded
  only once) or when processing fails.  Results that are never
  downloaded are removed once they are more than an hour old, the
  next time anyone loads the page or uploads a PDF; on an idle server,
  they remain until then.
- No user authentication is implemented
- For production use, consider adding:
  - User authentication/authorization
  - HTTPS/TLS (required for reCAPTCHA in production)
  - Rate limiting at reverse proxy level
  - Resource limits and monitoring
  - Regular security updates

## License

This application is provided as-is for internal use.
