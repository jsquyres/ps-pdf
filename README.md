# ParishSoft PDF Letter Processor

Takes a ParishSoft contribution-letter "master" PDF (one big PDF
with every family's letter in it) and makes:

- One PDF per family, named with the family's envelope number and
  name (e.g., `12345_John_Doe.pdf`).
- One PDF of all the letters, with a blank page added after every
  letter that has an odd number of pages, so that each letter starts
  on a new sheet of paper when it is printed double-sided.

> **The desktop app has moved.**  It is now
> [ParishKit Statements][statements], part of the
> [ParishKit][parishkit] repository, where it is developed and
> released (as `statements-v…` releases) from now on.  The website
> stays here.  Until ParishKit Statements makes its first release,
> use the desktop app's last release from here, [v1.0.0][v1.0.0].

It comes two ways:

- **[A desktop app](#the-desktop-app-windows-and-macos) for Windows
  and macOS.**  Download it and double-click it: nothing needs to be
  installed.
- **[A website](#the-website-installing-it-on-a-server) on your own
  server**, for people to use from their web browsers.  Installing it
  takes one command.

## The desktop app (Windows and macOS)

Download the file for your computer from the
[latest release][latest-release], then double-click it:

- **Windows:** `ParishKit-EOY-PDF-Contribution-Processor-...-Windows.exe`
- **Mac with Apple Silicon (M1 or later):**
  `ParishKit-EOY-PDF-Contribution-Processor-...-macOS-AppleSilicon.zip`
- **Mac with an Intel processor:**
  `ParishKit-EOY-PDF-Contribution-Processor-...-macOS-Intel.zip`

(To tell which kind of Mac you have, open the Apple menu → **About
This Mac**: "Chip" means Apple Silicon; "Processor" means Intel.)

The apps are not signed, so the first time you open one, your
computer warns you about it:

- **Windows:** in the "Windows protected your PC" window, click
  **More info**, then **Run anyway**.
- **macOS:** after macOS says that it cannot open the app, open
  **System Settings → Privacy & Security**, scroll down, and click
  **Open Anyway** next to "ParishKit EOY PDF contribution processor".

After that, the app opens normally.  To use it:

1. Click **Choose PDF…**, and choose the master PDF.
2. Click **Choose Folder…**, and choose the folder for the results.
3. Choose what to make (both are checked at first):
   - a new PDF that will be friendly for printing double sided
     (`<name>-double-sided.pdf`, for a master PDF named
     `<name>.pdf`: each letter has an even number of pages)
   - individual output letters (an `individual-letters` folder,
     with one PDF per family)
4. Click **Go**.

When it is done, the app shows a link to each result: click one to
open it.  Click **Start Over** to process another PDF, or **Quit**.
If the folder already has a result from an earlier run, the app asks
before replacing it.

[latest-release]: https://github.com/jsquyres/ps-pdf/releases/latest
[statements]: https://github.com/epiphany40223/parishkit/tree/main/src/parishkit/statements
[parishkit]: https://github.com/epiphany40223/parishkit
[v1.0.0]: https://github.com/jsquyres/ps-pdf/releases/tag/v1.0.0

## The website: installing it on a server

Installing takes one command, run on a new server.

### What you need first

1. **A server running Ubuntu 26.04 with at least 1 GB of memory.**
   A small cloud server (e.g., a 1 GB DigitalOcean droplet) is
   plenty.  The install stops with an error on a server with less
   than 1 GB.
2. **A web address for it.**  Pick a name, e.g.,
   `pdf.example.com`, and have whoever manages your domain's DNS add
   an "A record" that points that name at the server's IP address.
3. **Web traffic allowed in.**  If your cloud provider has a
   firewall for the server, allow HTTP (port 80) and HTTPS (port
   443).
4. **Recommended: reCAPTCHA keys**, which keep bots from using the
   site.  See [Getting reCAPTCHA keys](#getting-recaptcha-keys).
   You can skip them, and add them later.

### Run the install command

1. Log in to the server's command line as `root` (or as a user that
   can use `sudo`).  Most cloud providers have a "Console" button
   for this on the server's page.
2. Copy this command, paste it in, and press Enter:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/jsquyres/ps-pdf/main/deploy/install.sh | sudo bash
   ```

3. Answer the questions:

   - **DNS name of this server**: the web address, e.g.,
     `pdf.example.com`.
   - **Email for Let's Encrypt notices** (optional): an email address
     for notices about the site's HTTPS certificate, or just press
     Enter.
   - **reCAPTCHA v3 site key** (optional): the site key, or just
     press Enter.
   - **reCAPTCHA v3 secret key** (optional): the secret key, or just
     press Enter.  What you type is not shown.

4. Wait a few minutes.  When it is done, it prints:

   ```
   The PDF Letter Processor is installed: https://pdf.example.com/
   ```

   Open that address in a web browser.

**That's it.**  The site keeps itself up to date (it installs
updates every night), and renews its own HTTPS certificate.

### Getting reCAPTCHA keys

1. Go to the [Google reCAPTCHA admin console][recaptcha-admin] and
   sign in with a Google account.
2. Create a key, and choose **reCAPTCHA v3** (score based).
3. Add the server's web address (e.g., `pdf.example.com`) as a
   domain.
4. Copy the **site key** and the **secret key**: the install command
   asks for them.

If uploads fail with an error about the reCAPTCHA check, make sure
the web address is in the key's list of domains.  A change there can
take a few minutes to take effect.

[recaptcha-admin]: https://www.google.com/recaptcha/admin/create

### Changing settings

Run the install command again.  It shows the current answers in
`[brackets]`: press Enter to keep one, or type `-` to clear an
optional one.  The secret key is never shown: press Enter to keep
it.

### If something goes wrong

- **"ERROR: This server has N MiB of RAM, but the app needs at
  least 1 GB."**  Resize the server to 1 GB of memory or more, then run
  the command again.
- **"WARNING: pdf.example.com does not resolve yet."**  The DNS
  record is missing or has not taken effect yet.  Fix it, wait a few
  minutes, then run the command again.
- **"WARNING: https://pdf.example.com/ is not responding yet."**
  Check the DNS record and the firewall (ports 80 and 443), then run
  the command again.
- **A warning about the reCAPTCHA keys.**  See
  [Getting reCAPTCHA keys](#getting-recaptcha-keys).  The site still
  installs, but uploads fail until the keys are right.

Running the command again is always safe.

## Using the website

1. Open the site in a web browser.
2. Choose the master PDF (or drag and drop it onto the page), then
   click **Process PDF**.
3. Click **Download ZIP File**.

The ZIP contains:

```
processed_letters.zip
├── individual-letters/
│   ├── 12345_John_Doe.pdf
│   ├── 12346_Jane_Smith.pdf
│   └── ...
└── master-double-sided.pdf
```

The double-sided PDF is named after the PDF you chose (here,
`master.pdf`), with any spaces or unusual characters in its name
replaced (e.g., `Letters 2026.pdf` becomes
`Letters_2026-double-sided.pdf`).

Each result can be downloaded **only once**: the server deletes the
files as soon as the download starts.  Results that are never
downloaded are deleted once they are more than an hour old (the next
time anyone uses the site).  To get the ZIP again, process the PDF
again.

The site finds where each letter ends from the "Page X of Y" footer
on each page, and reads the envelope number and family name from the
first page of each letter.

---

**Everything below is for advanced users.**  Nothing below is needed
to install or use the desktop app or the website.

## What the installer sets up

- Docker, from Ubuntu's packages (unless Docker and Docker Compose
  are already installed).
- The app's image, `ghcr.io/jsquyres/ps-pdf:latest` (public, so the
  server needs no GitHub credentials), behind
  [Caddy](https://caddyserver.com).  Caddy gets and renews an HTTPS
  certificate from Let's Encrypt, and redirects HTTP to HTTPS.  The
  app logs the real client addresses (see `TRUSTED_PROXY_COUNT`,
  below).
- A systemd timer that, every day between 03:00 and 04:00 (server
  time), pulls the latest images (the app's `:latest` tag, which is
  published on every merge to `main`, and Caddy's), restarts
  anything that changed, and removes the old images it replaced
  (other images on the server are left alone).  Every merge to
  `main` therefore reaches the server within a day.
- Weekly rotation of the app's logs (8 weeks are kept).

The installer also checks the reCAPTCHA keys as far as it can: it
asks Google whether the site key allows the DNS name, and checks
that the two keys look like a pair.  Google cannot check a secret
key without a token from a browser, so a wrong secret key shows up
only when an upload fails.

Everything lives in `/opt/ps-pdf`: the settings (`.env`), the
`compose.yaml`, the Caddy configuration, and the app's logs.  Useful
commands:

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

## Running the container yourself

The image is published as `ghcr.io/jsquyres/ps-pdf` (for amd64 and
arm64), or you can build it from the top of this repository:

```bash
docker build -t ps-pdf .
```

Run it:

```bash
docker run -d --name ps-pdf --restart unless-stopped \
  -p 5000:5000 \
  -v ~/ps-pdf-logs:/var/log/pdf-processor \
  ghcr.io/jsquyres/ps-pdf:latest
```

Then open `http://localhost:5000`.  To use reCAPTCHA, add both of
its keys (replace `YOUR_SITE_KEY` and `YOUR_SECRET_KEY` with the real
keys):

```bash
docker run -d --name ps-pdf --restart unless-stopped \
  -p 5000:5000 \
  -v ~/ps-pdf-logs:/var/log/pdf-processor \
  -e RECAPTCHA_SITE_KEY=YOUR_SITE_KEY \
  -e RECAPTCHA_SECRET_KEY=YOUR_SECRET_KEY \
  ghcr.io/jsquyres/ps-pdf:latest
```

- `-p 8080:5000` serves it on port 8080 instead.
- The `-v` option keeps gunicorn's `access.log` and `error.log` on
  the host; without it, they are lost when the container is removed.
- Without the reCAPTCHA keys, the app skips the reCAPTCHA check.
  reCAPTCHA only works on the domains listed for its key (add
  `localhost` to test locally).
- `docker logs ps-pdf`, `docker stop ps-pdf`, `docker start ps-pdf`
  and `docker rm ps-pdf` manage the container.

### Behind a reverse proxy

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

## Technical details

- **Flask** web app, served by **gunicorn** (4 workers), using
  **pypdf** and **pdfplumber** to split and read the PDFs.
- Uploads are limited to 100 MB, and each request to 5 minutes.
- Uploaded and generated files live in `/tmp/pdf-processor` (inside
  the container) until they are deleted, as described in
  [Using the website](#using-the-website).
- `/robots.txt` asks search engines not to index the site.
- There is no login: anyone who knows the site's address can use it.
  reCAPTCHA keeps bots out, but not people.

## Development

To run the website without Docker, with Python 3.11 or later:

```bash
pip install -r requirements.txt
flask --app app run
```

Then open `http://localhost:5000`.  (On macOS, port 5000 may be taken
by AirPlay Receiver: add `--port 5001`.)

### The desktop app

New work on the desktop app happens in ParishKit, as
[ParishKit Statements][statements]; the code here is the v1.0.0
version.

The desktop app (`desktop_app.py`) uses the same PDF processing as
the website (`letters.py`), with a [Tkinter][tkinter] window.  To run
it from source, with a Python that includes Tkinter:

```bash
pip install -r requirements-desktop.txt
python desktop_app.py
```

To package it for the computer you are on (a zipped `.app` on macOS,
a single `.exe` on Windows) with [PyInstaller][pyinstaller]:

```bash
python desktop/build.py
```

The result is in `dist/`.  For a commit with a version tag (e.g.,
`v1.2.0`), the app shows "Version 1.2.0"; for any other commit, it
shows "Development build", with the commit (e.g., "Development build
after 1.2.0 (a6b9a12)").

[tkinter]: https://docs.python.org/3/library/tkinter.html
[pyinstaller]: https://pyinstaller.org

### Running the tests

The tests generate their own sample master PDF (made-up letters laid
out the way the app expects), so no real data is needed:

```bash
pip install -r requirements-dev.txt
pytest
```

The desktop app's tests need a Python that includes Tkinter, and a
display; without them, they are skipped.

### GitHub Actions and Dependabot

On every push and pull request, GitHub Actions runs the tests (with
the same Python version as the `Dockerfile`), then builds the Docker
image.  For pushes to `main`, it also publishes the image to
`ghcr.io/jsquyres/ps-pdf` as `:latest`, which servers installed with
the install command pick up within a day.

It also builds the desktop apps (on Apple Silicon and Intel Macs, and
on Windows), and checks that each one can process a sample PDF.  To
publish them as a release, push a version tag on a commit on `main`:

```bash
git tag v1.0.0
git push origin v1.0.0
```

That runs the tests too; if they pass, and the apps build, the
release has the three apps, and the first-run instructions from
`desktop/release-notes.md`.  (A tag on a commit that is not on `main`
is not released.)

The actions are pinned to commit SHAs.  Dependabot opens weekly pull
requests to update the actions, the Python packages, and the Docker
base image.

## License

This project is licensed under the BSD 3-Clause License: see
[LICENSE](LICENSE).  You may use, copy, modify and share it, as long
as you keep the copyright notice, and it comes with no warranty.

The [ParishKit](https://github.com/epiphany40223/parishkit) logo (in
`desktop/`) is from the ParishKit project, which is also licensed
under the BSD 3-Clause License.  The desktop app's icon is the logo's
emblem, with an envelope badge added (by `desktop/build.py`).
