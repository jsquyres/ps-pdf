#!/usr/bin/env python3
"""
Package the desktop app (desktop_app.py) for the platform this runs
on, with PyInstaller:

- macOS: dist/<FILE_NAME>-<version>-macOS-<arch>.zip, which holds
  "<APP_NAME>.app"
- Windows: dist/<FILE_NAME>-<version>-Windows.exe, a single file

The version comes from the commit's git tag (e.g., "v1.2.0"); a
commit without one is a development build (see version_names()).

Usage: python desktop/build.py [--self-test SAMPLE.pdf]

With --self-test, run the packaged app on SAMPLE.pdf (e.g., from
"python tests/sample_pdf.py SAMPLE.pdf") and check its output.
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / 'build'
DIST = ROOT / 'dist'
LOGO = ROOT / 'desktop' / 'parishkit-logo.png'

APP_NAME = 'ParishKit EOY PDF contribution processor'
FILE_NAME = 'ParishKit-EOY-PDF-Contribution-Processor'
BUNDLE_ID = 'com.github.jsquyres.ps-pdf'

# The part of the logo with the house (without the "ParishKit" text),
# for the app icon
ICON_CROP = (230, 0, 800, 450)
ICON_SIZE = 1024
# This app's badge, on the emblem's corner: an envelope, in the amber
# of the logo's third tile.  (Other ParishKit apps can use the same
# emblem, with their own badge.)
BADGE_COLOR = '#E7A83D'
BADGE_CENTER = (768, 768)
BADGE_RADIUS = 215
BADGE_RING = 30
# Draw the badge this many times bigger, then shrink it, to smooth
# its edges
BADGE_SCALE = 4

MAC_ARCH_NAMES = {'arm64': 'AppleSilicon', 'x86_64': 'Intel'}
# The app's own self-test gives up after 120 seconds
SELF_TEST_TIMEOUT = 300


def git(*args):
    """The output of a git command in ROOT ("" if it fails)."""
    result = subprocess.run(['git', *args], cwd=ROOT,
                            capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ''


def version_names(tag, last_tag, commit, pr_number):
    """
    The version for the file names, and the text that the app shows.
    tag is the commit's own version tag (e.g., "v1.2.0"), if any;
    last_tag is the latest version tag before it, if any; commit is
    its short hash; and pr_number is its pull request's number, if it
    is built for one.  E.g.:

    - "1.2.0" and "Version 1.2.0", for a commit tagged "v1.2.0"
    - "dev-pr10-a6b9a12" and "Development build after 1.2.0 (PR #10,
      a6b9a12)", for a later commit in pull request 10
    """
    if tag:
        version = tag.removeprefix('v')
        return version, f'Version {version}'
    after = f' after {last_tag.removeprefix("v")}' if last_tag else ''
    pr = [f'pr{pr_number}'] if pr_number else []
    where = [f'PR #{pr_number}'] if pr_number else []
    return ('-'.join(['dev', *pr, commit]),
            f'Development build{after} ({", ".join([*where, commit])})')


def build_version():
    """version_names() for the commit being built: SOURCE_COMMIT (and
    PR_NUMBER), from the workflow, or else HEAD."""
    commit = os.environ.get('SOURCE_COMMIT') or 'HEAD'
    return version_names(
        tag=git('describe', '--tags', '--exact-match', '--match', 'v*',
                commit),
        last_tag=git('describe', '--tags', '--abbrev=0', '--match', 'v*',
                     commit),
        commit=git('rev-parse', '--short', commit) or 'unknown',
        pr_number=os.environ.get('PR_NUMBER', ''))


def write_version_file(text):
    """Write _version.py, with the version text that desktop_app.py
    shows."""
    (ROOT / '_version.py').write_text(
        f'# Written by desktop/build.py\nVERSION_TEXT = {text!r}\n')


def make_emblem():
    """The logo's emblem, on a white square of ICON_SIZE."""
    emblem = Image.open(LOGO).convert('RGBA').crop(ICON_CROP)
    side = max(emblem.size)
    square = Image.new('RGBA', (side, side), 'white')
    square.paste(emblem, ((side - emblem.width) // 2,
                          (side - emblem.height) // 2))
    return square.resize((ICON_SIZE, ICON_SIZE),
                         Image.Resampling.LANCZOS)


def make_badge():
    """The badge, on a clear square of ICON_SIZE: a white-ringed
    circle holding a white envelope."""
    k = BADGE_SCALE
    badge = Image.new('RGBA', (ICON_SIZE * k,) * 2, (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    x, y = (c * k for c in BADGE_CENTER)
    r = BADGE_RADIUS * k
    ring = r + BADGE_RING * k
    draw.ellipse((x - ring, y - ring, x + ring, y + ring), 'white')
    draw.ellipse((x - r, y - r, x + r, y + r), BADGE_COLOR)

    # The envelope, and its flap
    w, h = 0.6 * r, 0.42 * r
    left, top, right, bottom = x - w, y - h, x + w, y + h
    draw.rounded_rectangle((left, top, right, bottom),
                           radius=0.05 * r, fill='white')
    inset = 0.07 * r
    draw.line([(left + inset, top + inset), (x, y + 0.08 * r),
               (right - inset, top + inset)],
              fill=BADGE_COLOR, width=round(0.09 * r), joint='curve')
    return badge.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)


def make_icon_image():
    """The app icon: the ParishKit emblem, with this app's badge."""
    return Image.alpha_composite(make_emblem(), make_badge())


def make_icon():
    """Make the app icon (.icns or .ico)."""
    suffix = '.icns' if sys.platform == 'darwin' else '.ico'
    path = BUILD / f'icon{suffix}'
    BUILD.mkdir(exist_ok=True)
    make_icon_image().save(path)
    return path


def run_pyinstaller(icon):
    args = [
        str(ROOT / 'desktop_app.py'),
        '--name', APP_NAME,
        '--windowed',
        '--noconfirm',
        '--clean',
        '--icon', str(icon),
        '--add-data', f'{LOGO}{os.pathsep}.',
        '--paths', str(ROOT),
        '--distpath', str(DIST),
        '--workpath', str(BUILD / 'pyinstaller'),
        '--specpath', str(BUILD),
    ]
    if sys.platform == 'darwin':
        args += ['--osx-bundle-identifier', BUNDLE_ID]
    else:
        args += ['--onefile']
    subprocess.run([sys.executable, '-m', 'PyInstaller', *args],
                   check=True)


def app_executable():
    """The packaged app's executable, as PyInstaller left it."""
    if sys.platform == 'darwin':
        return DIST / f'{APP_NAME}.app' / 'Contents' / 'MacOS' / APP_NAME
    return DIST / f'{APP_NAME}.exe'


def package(version):
    """Make the file to publish; return its path."""
    if sys.platform == 'darwin':
        arch = MAC_ARCH_NAMES.get(platform.machine(), platform.machine())
        path = DIST / f'{FILE_NAME}-{version}-macOS-{arch}.zip'
        # ditto keeps the app bundle's symlinks and signature intact
        subprocess.run(['ditto', '-c', '-k', '--keepParent',
                        str(DIST / f'{APP_NAME}.app'), str(path)],
                       check=True)
    else:
        path = DIST / f'{FILE_NAME}-{version}-Windows.exe'
        shutil.copyfile(app_executable(), path)
    return path


def self_test(sample_pdf):
    """Run the packaged app on sample_pdf, and check its output."""
    output = BUILD / 'self-test'
    shutil.rmtree(output, ignore_errors=True)
    try:
        result = subprocess.run([str(app_executable()), '--self-test',
                                 str(sample_pdf), str(output)],
                                check=False, timeout=SELF_TEST_TIMEOUT)
        status = f'exit {result.returncode}'
        failed = result.returncode != 0
    except subprocess.TimeoutExpired:
        status, failed = f'no exit after {SELF_TEST_TIMEOUT}s', True
    error_file = output / 'self-test-error.txt'
    if failed or error_file.exists():
        details = error_file.read_text() if error_file.exists() else ''
        sys.exit(f'Self-test failed ({status})\n{details}')
    letters = list((output / 'individual-letters').glob('*.pdf'))
    # As named by letters.double_sided_name()
    double_sided = output / f'{Path(sample_pdf).stem}-double-sided.pdf'
    if not letters or not double_sided.exists():
        sys.exit('Self-test failed: the output is missing')
    print(f'Self-test passed: {len(letters)} letters')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--self-test', metavar='SAMPLE_PDF', type=Path)
    args = parser.parse_args()

    version, text = build_version()
    write_version_file(text)
    print(f'Building: {text}', flush=True)
    run_pyinstaller(make_icon())
    path = package(version)
    print(f'Built {path}', flush=True)
    if args.self_test:
        self_test(args.self_test)


if __name__ == '__main__':
    main()
