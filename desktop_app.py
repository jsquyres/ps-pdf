#!/usr/bin/env python3
"""
A desktop (Windows and macOS) app for ParishSoft's end of year
contribution letters: choose the master PDF, an output folder, and
what to make (a PDF for double-sided printing, and/or the individual
letters), press Go, and the app writes them into that folder.

Run it from source with "python desktop_app.py"; desktop/build.py
packages it as a stand-alone app.
"""

import faulthandler
import os
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path

SELF_TEST_ERROR_FILE = 'self-test-error.txt'
# In a self-test, if the app has not finished by then, dump where it
# is stuck and exit
SELF_TEST_TIMEOUT = 120


def self_test_output():
    """The output folder, when run with --self-test; or None."""
    if len(sys.argv) == 4 and sys.argv[1] == '--self-test':
        return Path(sys.argv[3])
    return None


def fail_self_test():
    """Write the current exception to the self-test's output folder,
    and exit.  (A packaged Windows app has no console.)"""
    output = self_test_output()
    output.mkdir(parents=True, exist_ok=True)
    (output / SELF_TEST_ERROR_FILE).write_text(traceback.format_exc())
    sys.exit(1)


# If an import fails, a packaged app shows a dialog and waits for a
# click: in a self-test, report the failure instead
try:
    import tkinter as tk
    from tkinter import filedialog, font, messagebox, ttk

    from PIL import Image, ImageTk

    import letters
except Exception:
    if self_test_output():
        fail_self_test()
    raise

APP_TITLE = 'End of year contribution PDF processing'
LOGO_FILE = 'parishkit-logo.png'
LOGO_WIDTH = 260
PATH_WIDTH = 380
POLL_MS = 100
LINK_COLOR = '#0b62c4'

NO_LETTERS_MESSAGE = (
    'No letters were found in this PDF.  Make sure that it is a '
    'ParishSoft contribution-letter PDF: each page needs a '
    '"Page X of Y" footer.'
)

INPUT_IS_AN_OUTPUT_MESSAGE = (
    'The PDF you chose is one of the results of an earlier run in this '
    'folder, so making the letters here would delete it.  Choose a '
    'different folder for the results.'
)


def version_text():
    """The version text written by desktop/build.py, if any."""
    try:
        from _version import VERSION_TEXT
    except ImportError:
        return 'Development version'
    return VERSION_TEXT


def resource_path(name):
    """The path of a data file, in the packaged app or in the repo."""
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / name
    return Path(__file__).resolve().parent / 'desktop' / name


def load_logo():
    """The logo, scaled to LOGO_WIDTH, as a Tk image."""
    image = Image.open(resource_path(LOGO_FILE))
    height = round(image.height * LOGO_WIDTH / image.width)
    image = image.resize((LOGO_WIDTH, height), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(image)


def open_path(path):
    """Open a file, or show a folder, as Finder or File Explorer
    would."""
    if sys.platform == 'win32':
        os.startfile(path)
    elif sys.platform == 'darwin':
        subprocess.run(['open', str(path)], check=False)
    else:
        subprocess.run(['xdg-open', str(path)], check=False)


def make_sharp_on_windows():
    """Without this, Windows scales the window up and blurs it."""
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


class LetterProcessorWindow:
    """The app's one window: four steps, then the results."""

    def __init__(self, root):
        self.root = root
        self.pdf_path = None
        self.output_dir = None
        self.events = queue.Queue()
        self.running = False

        root.title(APP_TITLE)
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', self.quit)
        if sys.platform == 'darwin':
            root.createcommand('tk::mac::Quit', self.quit)

        self.bold = font.nametofont('TkDefaultFont').copy()
        self.bold.configure(weight='bold')
        self.title_font = font.nametofont('TkDefaultFont').copy()
        self.title_font.configure(size=18, weight='bold')
        self.link_font = font.nametofont('TkDefaultFont').copy()
        self.link_font.configure(underline=True)

        frame = ttk.Frame(root, padding=24)
        frame.grid(sticky='nsew')
        # Room to spare (from the title) goes to the chosen paths
        frame.columnconfigure(1, weight=1)
        self.build_header(frame)
        self.build_steps(frame)
        self.build_footer(frame)
        self.start_over()

    # -- Layout ------------------------------------------------------

    def build_header(self, frame):
        self.logo = load_logo()
        ttk.Label(frame, image=self.logo).grid(columnspan=2)
        ttk.Label(frame, text=APP_TITLE, font=self.title_font).grid(
            columnspan=2, pady=(12, 0))
        ttk.Label(frame, text=version_text()).grid(columnspan=2)
        ttk.Separator(frame).grid(columnspan=2, sticky='ew', pady=16)

    def build_step(self, frame, title, button_text, command):
        """A step: a title, then a button and the chosen path."""
        ttk.Label(frame, text=title, font=self.bold).grid(
            columnspan=2, sticky='w', pady=(8, 4))
        button = ttk.Button(frame, text=button_text, command=command)
        label = ttk.Label(frame, wraplength=PATH_WIDTH)
        row = frame.grid_size()[1]
        button.grid(row=row, column=0, sticky='w')
        label.grid(row=row, column=1, sticky='w', padx=(12, 0))
        return button, label

    def build_steps(self, frame):
        self.pdf_button, self.pdf_label = self.build_step(
            frame, '1.  Choose the ParishSoft PDF', 'Choose PDF…',
            self.choose_pdf)
        self.folder_button, self.folder_label = self.build_step(
            frame, '2.  Choose the folder for the results',
            'Choose Folder…', self.choose_folder)
        self.build_choices(frame)
        ttk.Label(frame, text='4.  Make them', font=self.bold).grid(
            columnspan=2, sticky='w', pady=(8, 4))
        self.go_button = ttk.Button(frame, text='Go', command=self.go)
        self.go_button.grid(columnspan=2, sticky='w')

    def build_choices(self, frame):
        """Step 3: a checkbox for each output."""
        ttk.Label(frame, text='3.  Choose what to make',
                  font=self.bold).grid(columnspan=2, sticky='w',
                                       pady=(8, 4))
        self.make_even = tk.BooleanVar(value=True)
        self.make_letters = tk.BooleanVar(value=True)
        self.even_check = ttk.Checkbutton(
            frame, variable=self.make_even, command=self.choices_changed,
            text='Make a new PDF that will be friendly for printing '
                 'double sided')
        self.letters_check = ttk.Checkbutton(
            frame, variable=self.make_letters,
            command=self.choices_changed,
            text='Make individual output letters')
        self.even_check.grid(columnspan=2, sticky='w')
        self.letters_check.grid(columnspan=2, sticky='w')

    def build_footer(self, frame):
        self.progress = ttk.Progressbar(frame, length=PATH_WIDTH + 100)
        self.progress.grid(columnspan=2, sticky='ew', pady=(20, 4))
        self.status = ttk.Label(frame, wraplength=PATH_WIDTH + 100)
        self.status.grid(columnspan=2, sticky='w')
        self.build_results(frame)

        buttons = ttk.Frame(frame)
        buttons.grid(columnspan=2, sticky='e', pady=(16, 0))
        self.start_over_button = ttk.Button(
            buttons, text='Start Over', command=self.start_over)
        self.quit_button = ttk.Button(buttons, text='Quit',
                                      command=self.quit)
        self.start_over_button.grid(row=0, column=0, padx=(0, 8))
        self.quit_button.grid(row=0, column=1)

    def build_results(self, frame):
        """When the work is done: a link to each output that was
        made."""
        results = ttk.Frame(frame)
        results.grid(columnspan=2, sticky='w', pady=(8, 0))
        self.result_rows = {
            letters.DOUBLE_SIDED_PDF: self.build_result(
                results, 'Double-sided PDF:', letters.DOUBLE_SIDED_PDF),
            letters.INDIVIDUAL_LETTERS: self.build_result(
                results, 'Individual letters:',
                letters.INDIVIDUAL_LETTERS),
        }

    def build_result(self, results, title, output):
        """A row of the results: a title, and a link that opens the
        output."""
        name = ttk.Label(results, text=title)
        link = ttk.Label(results, wraplength=PATH_WIDTH,
                         foreground=LINK_COLOR, font=self.link_font,
                         cursor='hand2', takefocus=True)
        row = results.grid_size()[1]
        name.grid(row=row, column=0, sticky='nw', padx=(0, 8), pady=2)
        link.grid(row=row, column=1, sticky='w', pady=2)
        for event in ('<Button-1>', '<Return>', '<space>'):
            link.bind(event, lambda e: self.open_output(output))
        return name, link

    # -- States ------------------------------------------------------

    def chosen_outputs(self):
        """The outputs chosen in step 3."""
        chosen = []
        if self.make_letters.get():
            chosen.append(letters.INDIVIDUAL_LETTERS)
        if self.make_even.get():
            chosen.append(letters.DOUBLE_SIDED_PDF)
        return tuple(chosen)

    def set_steps_enabled(self, enabled):
        state = '!disabled' if enabled else 'disabled'
        for widget in (self.pdf_button, self.folder_button,
                       self.even_check, self.letters_check):
            widget.state([state])
        ready = (enabled and self.pdf_path and self.output_dir and
                 self.chosen_outputs())
        self.go_button.state(['!disabled' if ready else 'disabled'])

    def show_results(self, outputs):
        """Show a link to each of the outputs; hide the others."""
        for output, (name, link) in self.result_rows.items():
            if output in outputs:
                link.configure(text=str(self.output_path(output)))
                name.grid()
                link.grid()
            else:
                name.grid_remove()
                link.grid_remove()

    def start_over(self):
        """Clear everything, ready for step 1."""
        self.pdf_path = None
        self.output_dir = None
        self.pdf_label.configure(text='No PDF chosen')
        self.folder_label.configure(text='No folder chosen')
        self.make_even.set(True)
        self.make_letters.set(True)
        self.progress.configure(value=0)
        self.status.configure(text='')
        self.show_results(())
        self.start_over_button.state(['!disabled'])
        self.set_steps_enabled(True)

    def show_running(self):
        self.running = True
        self.set_steps_enabled(False)
        self.start_over_button.state(['disabled'])
        self.progress.configure(value=0, maximum=1)
        self.status.configure(text='Working…')

    def show_done(self, count, outputs):
        self.running = False
        self.progress.configure(value=self.progress['maximum'])
        noun = 'letter' if count == 1 else 'letters'
        self.status.configure(
            text=f'Done!  The PDF had {count} {noun}.  Click to open '
                 f'the results:')
        self.show_results(outputs)
        self.start_over_button.state(['!disabled'])

    def show_failed(self, message):
        self.running = False
        self.progress.configure(value=0)
        self.status.configure(text='')
        self.start_over_button.state(['!disabled'])
        self.set_steps_enabled(True)
        messagebox.showerror(APP_TITLE, message, parent=self.root)

    # -- Actions -----------------------------------------------------

    def choose_pdf(self):
        path = filedialog.askopenfilename(
            parent=self.root, title='Choose the ParishSoft PDF',
            filetypes=[('PDF files', '*.pdf')])
        if path:
            self.pdf_path = Path(path)
            self.pdf_label.configure(text=str(self.pdf_path))
            self.set_steps_enabled(True)

    def choose_folder(self):
        start = self.pdf_path.parent if self.pdf_path else None
        # Without mustexist, the dialog can make a new folder (on
        # macOS, Tk turns its New Folder button off with mustexist)
        path = filedialog.askdirectory(
            parent=self.root, title='Choose the folder for the results',
            initialdir=start, mustexist=False)
        if path:
            self.output_dir = Path(path)
            self.folder_label.configure(text=str(self.output_dir))
            self.set_steps_enabled(True)

    def choices_changed(self):
        self.set_steps_enabled(True)

    def confirm_replace(self, outputs):
        """If earlier results are in the way, ask to replace them.  (They
        are replaced only once the new results are made.)"""
        existing = letters.existing_outputs(self.pdf_path,
                                            self.output_dir, outputs)
        if not existing:
            return True
        names = '\n'.join(f'    {path.name}' for path in existing)
        return messagebox.askyesno(
            APP_TITLE,
            f'This folder already has results from an earlier '
            f'run:\n\n{names}\n\nReplace them?',
            icon='warning', parent=self.root)

    def go(self):
        outputs = self.chosen_outputs()
        if letters.is_an_output(self.pdf_path, self.output_dir,
                                outputs):
            messagebox.showerror(APP_TITLE, INPUT_IS_AN_OUTPUT_MESSAGE,
                                 parent=self.root)
            return
        if not self.confirm_replace(outputs):
            return
        self.show_running()
        worker = threading.Thread(target=self.work, args=(outputs,),
                                  daemon=True)
        worker.start()
        self.root.after(POLL_MS, self.poll)

    def work(self, outputs):
        """Make the outputs (in a background thread)."""
        def on_progress(done, total):
            self.events.put(('progress', done, total))

        try:
            results = letters.process_and_replace(
                self.pdf_path, self.output_dir, on_progress, outputs)
            self.events.put(('done', results.letter_count, outputs))
        except letters.ReplaceError as e:
            self.events.put(('error', str(e)))
        except Exception as e:
            self.events.put(('error', f'This PDF could not be '
                                      f'processed:\n\n{e}'))

    def poll(self):
        """Show the background thread's progress, until it is done."""
        while not self.events.empty():
            event = self.events.get()
            if event[0] == 'progress':
                self.progress.configure(value=event[1], maximum=event[2])
            elif event[0] == 'done' and event[1] == 0:
                self.show_failed(NO_LETTERS_MESSAGE)
            elif event[0] == 'done':
                self.show_done(event[1], event[2])
            else:
                self.show_failed(event[1])
        if self.running:
            self.root.after(POLL_MS, self.poll)

    def output_path(self, output):
        return letters.output_path(self.pdf_path, self.output_dir, output)

    def open_output(self, output):
        open_path(self.output_path(output))

    def quit(self):
        if self.running and not messagebox.askyesno(
                APP_TITLE, 'The letters are still being made.  Quit '
                          'anyway?', parent=self.root):
            return
        self.root.destroy()


def self_test(input_pdf, output_dir):
    """
    Check that the packaged app works, without showing a window: load
    the window (and the logo), then process input_pdf into output_dir.
    Exits 0 on success.  A packaged Windows app has no console, so a
    failure is written to output_dir/SELF_TEST_ERROR_FILE.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Kept open until the process exits, for faulthandler
    hang_file = open(output_dir / SELF_TEST_ERROR_FILE, 'w')
    faulthandler.dump_traceback_later(SELF_TEST_TIMEOUT, exit=True,
                                      file=hang_file)
    try:
        root = tk.Tk()
        root.withdraw()
        LetterProcessorWindow(root)
        root.update()
        root.destroy()
        results = letters.process_master_pdf(input_pdf, output_dir)
        if results.letter_count == 0:
            raise RuntimeError(NO_LETTERS_MESSAGE)
    except Exception:
        faulthandler.cancel_dump_traceback_later()
        hang_file.close()
        fail_self_test()
    faulthandler.cancel_dump_traceback_later()
    hang_file.close()
    (output_dir / SELF_TEST_ERROR_FILE).unlink()
    sys.exit(0)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--self-test':
        self_test(sys.argv[2], sys.argv[3])
    make_sharp_on_windows()
    root = tk.Tk()
    LetterProcessorWindow(root)
    root.mainloop()


if __name__ == '__main__':
    main()
