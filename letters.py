"""
Split a ParishSoft contribution-letter master PDF into one PDF per
letter, and make a copy of the master PDF with a blank page after each
letter that has an odd number of pages (for double-sided printing).

The web app (app.py) and the desktop app (desktop_app.py) both use
this module.
"""

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import NamedTuple

import pdfplumber
from pypdf import PdfReader, PdfWriter

# The outputs that can be made
INDIVIDUAL_LETTERS = 'individual letters'
DOUBLE_SIDED_PDF = 'double-sided PDF'
ALL_OUTPUTS = (INDIVIDUAL_LETTERS, DOUBLE_SIDED_PDF)

# Their names, inside the output directory: the individual letters'
# folder, and the end of the double-sided PDF's name (after the input
# PDF's name)
INDIVIDUAL_LETTERS_DIR = 'individual-letters'
DOUBLE_SIDED_SUFFIX = '-double-sided.pdf'


def extract_info(pdf_path):
    """
    Extract the Family Envelope Number and Name from the first page of a PDF letter.
    Returns a tuple (envelope_number, name).
    """
    with pdfplumber.open(pdf_path) as pdf:
        first_page = pdf.pages[0]
        text = first_page.extract_text()

        # Split text into lines
        lines = text.split('\n')

        envelope_num = None
        name = None

        # Find the line before the address (which should contain the envelope number)
        for i, line in enumerate(lines):
            stripped = line.strip()

            # Check for envelope number line
            match = re.match(r'^(\d+)\s+Date Printed:', stripped)
            if match:
                envelope_num = int(match.group(1))

                # The name should be on the next line
                if i + 1 < len(lines):
                    name = lines[i+1].strip()
                break

    return envelope_num, name

def sanitize_filename(name):
    """Sanitize a string to be safe for filenames."""
    # Remove invalid characters
    s = re.sub(r'[<>:"/\\|?*]', '', name)
    # Replace spaces with underscores
    s = s.replace(' ', '_')
    return s

# The "Page X of Y" footer on each page of a letter
FOOTER_RE = re.compile(r'Page\s+(\d+)\s+of\s+(\d+)')


def group_letter_pages(reader, on_page=None):
    """
    Group the pages of a master PDF (a PdfReader) into letters, using
    the "Page X of Y" footer on each page: a letter starts at "Page 1
    of Y", and ends at "Page Y of Y".  A page without a footer belongs
    to the letter before it.  A letter whose last footer is missing
    (or misread) ends where the next letter starts.  Pages before the
    first letter are skipped.

    Returns a list of letters, each a list of pages.  If given,
    on_page() is called after each page is read.
    """
    letters = []
    current = []

    for page in reader.pages:
        match = FOOTER_RE.search(page.extract_text() or '')
        if match:
            number, total = int(match.group(1)), int(match.group(2))
            if number == 1:
                if current:
                    letters.append(current)
                current = [page]
            else:
                current.append(page)
            if number == total:
                letters.append(current)
                current = []
        elif current:
            current.append(page)

        if on_page:
            on_page()

    if current:
        letters.append(current)
    return letters


def write_individual_letters(letter_pages, output_folder, on_page=None):
    """
    Write each letter (a list of pages, from group_letter_pages()) as
    its own PDF in output_folder, named from its envelope number and
    family name.
    Returns a dictionary mapping Family Envelope Number to filename.
    If given, on_page() is called after each page is written.
    """
    # Create output folder if it doesn't exist
    output_path = Path(output_folder)
    output_path.mkdir(parents=True, exist_ok=True)

    # Dictionary to store the mapping
    family_mapping = {}

    def save_letter(pages):
        """Helper to save a list of pages as a PDF."""
        # Create a temporary writer to extract info
        temp_writer = PdfWriter()
        temp_writer.add_page(pages[0])

        # We need to save to a temp file to use pdfplumber for extraction
        temp_filename = output_path / "temp_extract.pdf"
        with open(temp_filename, 'wb') as f:
            temp_writer.write(f)

        envelope_num, name = extract_info(temp_filename)

        # Clean up temp file
        if temp_filename.exists():
            os.remove(temp_filename)

        if name:
            safe_name = sanitize_filename(name)
            # Include envelope number to help ensure uniqueness
            if envelope_num:
                filename = f"{envelope_num}_{safe_name}.pdf"
            else:
                filename = f"{safe_name}.pdf"
        else:
            # Fallback if name not found
            filename = f"letter_unknown_{len(family_mapping)}.pdf"

        filepath = output_path / filename

        # Ensure filename is unique - add counter if file exists
        counter = 1
        while filepath.exists():
            if name:
                safe_name = sanitize_filename(name)
                if envelope_num:
                    filename = f"{envelope_num}_{safe_name}_{counter}.pdf"
                else:
                    filename = f"{safe_name}_{counter}.pdf"
            else:
                filename = f"letter_unknown_{len(family_mapping)}_{counter}.pdf"
            filepath = output_path / filename
            counter += 1

        # Write the full letter
        writer = PdfWriter()
        for p in pages:
            writer.add_page(p)

        with open(filepath, 'wb') as f:
            writer.write(f)

        return filename, envelope_num, name, len(pages)

    for pages in letter_pages:
        filename, envelope_num, name, page_count = save_letter(pages)
        if envelope_num:
            family_mapping[envelope_num] = {
                'filename': filename,
                'salutation': name,
                'page_count': page_count
            }
        if on_page:
            for _ in pages:
                on_page()

    return family_mapping


def write_even_page_pdf(letter_pages, output_pdf_path):
    """
    Write all the letters (from group_letter_pages()) to one PDF, with
    a blank page after each letter that has an odd number of pages, so
    that each letter has an even number of pages.
    """
    writer = PdfWriter()

    for pages in letter_pages:
        # Add all pages of the letter
        for page in pages:
            writer.add_page(page)

        # If the letter has an odd number of pages, add a blank page
        # with the same dimensions as its last page
        if len(pages) % 2 == 1:
            writer.add_blank_page(
                width=pages[-1].mediabox.width,
                height=pages[-1].mediabox.height
            )

    # Write the output PDF
    with open(output_pdf_path, 'wb') as f:
        writer.write(f)


def split_pdf_into_letters(input_pdf_path, output_folder):
    """
    Split a master PDF into individual letter PDFs in output_folder.
    Returns a dictionary mapping Family Envelope Number to filename.
    """
    letter_pages = group_letter_pages(PdfReader(input_pdf_path))
    return write_individual_letters(letter_pages, output_folder)


def create_even_page_pdf(input_pdf_path, output_pdf_path):
    """
    Copy a master PDF to output_pdf_path, with a blank page after each
    letter that has an odd number of pages.
    """
    letter_pages = group_letter_pages(PdfReader(input_pdf_path))
    write_even_page_pdf(letter_pages, output_pdf_path)


class Results(NamedTuple):
    """What process_master_pdf() made."""
    # The number of letters found in the master PDF
    letter_count: int
    # From write_individual_letters(); empty if the individual
    # letters were not made
    family_mapping: dict


def process_master_pdf(input_pdf_path, output_dir, on_progress=None,
                       outputs=ALL_OUTPUTS):
    """
    Write the chosen outputs into output_dir (making it, if need be):
    the individual letters and/or the double-sided PDF (see
    output_path()).  Both come from the same grouping of pages into
    letters, so they always agree.

    Returns a Results.  If given, on_progress(done, total) is called
    as the work proceeds.
    """
    reader = PdfReader(input_pdf_path)
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    # Each page is read once, then written once for the letters
    make_letters = INDIVIDUAL_LETTERS in outputs
    total = (1 + make_letters) * len(reader.pages)
    done = 0

    def on_page():
        nonlocal done
        done += 1
        if on_progress:
            on_progress(done, total)

    letter_pages = group_letter_pages(reader, on_page)
    family_mapping = {}
    if make_letters:
        family_mapping = write_individual_letters(
            letter_pages,
            output_path(input_pdf_path, output_dir, INDIVIDUAL_LETTERS),
            on_page)
    if DOUBLE_SIDED_PDF in outputs:
        write_even_page_pdf(
            letter_pages,
            output_path(input_pdf_path, output_dir, DOUBLE_SIDED_PDF))

    # Pages before the first letter are never written
    if on_progress and done < total:
        on_progress(total, total)
    return Results(len(letter_pages), family_mapping)


class ReplaceError(Exception):
    """The earlier outputs could not be replaced with the new ones."""


def process_and_replace(input_pdf_path, output_dir, on_progress=None,
                        outputs=ALL_OUTPUTS):
    """
    Like process_master_pdf(), but replace any earlier outputs in
    output_dir only once the new ones are made, and only if the master
    PDF has letters: if it has none, or cannot be processed, the
    earlier outputs are kept.  (The new outputs are made in a
    temporary folder inside output_dir, so that moving them is quick
    and cannot fail for lack of room.)

    Returns a Results.  Raises ReplaceError if the earlier outputs
    cannot be replaced.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix='.new-results-', dir=output_dir)
    try:
        results = process_master_pdf(input_pdf_path, scratch, on_progress,
                                     outputs)
        if results.letter_count:
            replace_outputs(input_pdf_path, scratch, output_dir, outputs)
        return results
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def replace_outputs(input_pdf_path, new_dir, output_dir, outputs):
    """Replace the given outputs in output_dir with those in new_dir."""
    try:
        remove_outputs(input_pdf_path, output_dir, outputs)
        for new in output_paths(input_pdf_path, new_dir, outputs):
            new.rename(Path(output_dir) / new.name)
    except OSError as e:
        raise ReplaceError(
            f'Could not replace the earlier results: {e}') from e


def double_sided_name(input_pdf_path):
    """The double-sided PDF's name: e.g., "letters-double-sided.pdf"
    for "letters.pdf"."""
    return Path(input_pdf_path).stem + DOUBLE_SIDED_SUFFIX


def output_path(input_pdf_path, output_dir, output):
    """Where process_master_pdf() writes an output (one of
    ALL_OUTPUTS) for input_pdf_path."""
    if output == INDIVIDUAL_LETTERS:
        return Path(output_dir) / INDIVIDUAL_LETTERS_DIR
    return Path(output_dir) / double_sided_name(input_pdf_path)


def output_paths(input_pdf_path, output_dir, outputs):
    """The paths of the given outputs, in the order of ALL_OUTPUTS."""
    return [output_path(input_pdf_path, output_dir, output)
            for output in ALL_OUTPUTS if output in outputs]


def existing_outputs(input_pdf_path, output_dir, outputs=ALL_OUTPUTS):
    """Return the paths of the given outputs for input_pdf_path that
    already exist in output_dir."""
    return [path
            for path in output_paths(input_pdf_path, output_dir, outputs)
            if path.exists()]


def is_an_output(input_pdf_path, output_dir, outputs=ALL_OUTPUTS):
    """
    True if input_pdf_path is one of its own given outputs in
    output_dir (or is inside one), which remove_outputs() would
    delete.  (This compares files, not names, so it allows for
    symlinks, and for file systems that ignore case.)
    """
    path = Path(input_pdf_path).resolve()
    candidates = [path, *path.parents]
    return any(same_file(candidate, output)
               for output in output_paths(input_pdf_path, output_dir,
                                          outputs)
               for candidate in candidates)


def same_file(a, b):
    """True if a and b both exist, and are the same file."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def remove_outputs(input_pdf_path, output_dir, outputs=ALL_OUTPUTS):
    """Remove the given outputs for input_pdf_path of an earlier run
    from output_dir."""
    for path in existing_outputs(input_pdf_path, output_dir, outputs):
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
