# %% Setup
"""Put my current CV on the website.

The CV always comes from one place: CV_SOURCE below (my Dropbox CV folder).
Run the whole file. It copies that PDF over cv.pdf, checks that no phone
number is printed in it, then commits and pushes. GitHub rebuilds the site
about a minute later.

Windows also runs this file every hour by itself (Task Scheduler, task
"Website CV update", with --auto). Those runs do nothing while the CV is
unchanged, note each publication in update_cv_log.txt, and show a message
box when they could not publish.
"""
import ctypes
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pdfplumber

CV_SOURCE = Path(r"C:\Users\Hugo\Dropbox\0. Research\CV\Hugo_Cordeau_CV.pdf")

RUN_BY_WINDOWS = "--auto" in sys.argv
MIN_AGE_MINUTES = 2   # automatic runs leave alone a CV that Dropbox may still be writing

try:
    SITE_DIR = Path(__file__).resolve().parent.parent
except NameError:  # running a single cell in Spyder: start it from the site folder
    SITE_DIR = Path.cwd()

SITE_CV = SITE_DIR / "cv.pdf"
LOG_FILE = SITE_DIR / "_tools" / "update_cv_log.txt"

# A North American phone number: 514 555 0123, (514) 555-0123, +1 514.555.0123
PHONE_PATTERN = re.compile(r"(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}")


def report(message, problem=False):
    """Print; in automatic runs also log it, and show a message box for a problem.

    A problem that is still the last thing logged (the same CV refused again,
    the same error) is not logged or shown again: one message box per problem.
    """
    print(message)
    if RUN_BY_WINDOWS:
        if LOG_FILE.exists() and LOG_FILE.read_text(encoding="utf-8").endswith(f"  {message}\n"):
            return
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            log.write(f"{datetime.now():%Y-%m-%d %H:%M}  {message}\n")
        if problem:
            warning_icon_on_top = 0x30 | 0x1000
            ctypes.windll.user32.MessageBoxW(None, message, "Website CV update", warning_icon_on_top)


def run_git(*args):
    result = subprocess.run(["git", *args], cwd=SITE_DIR, capture_output=True, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


if RUN_BY_WINDOWS:  # nobody watches the console: an unexpected error goes to the log and a message box
    sys.excepthook = lambda kind, error, trace: report(f"CV not published: {error}", problem=True)


# %% Stop if the CV is already on the site (or, in automatic runs, still being saved)
if SITE_CV.read_bytes() == CV_SOURCE.read_bytes():
    print("The site already has this CV. Nothing to do.")
    sys.exit()

minutes_since_saved = (time.time() - CV_SOURCE.stat().st_mtime) / 60
if RUN_BY_WINDOWS and minutes_since_saved < MIN_AGE_MINUTES:
    sys.exit()   # the next hourly run publishes it


# %% Stop if the CV prints a phone number (the site is public)
with pdfplumber.open(CV_SOURCE) as pdf:
    n_pages = len(pdf.pages)
    cv_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

phone_numbers = [match.group(0) for match in PHONE_PATTERN.finditer(cv_text)]
if phone_numbers:
    report(f"CV not published: it prints the phone number {', '.join(phone_numbers)}. "
           f"Remove it from {CV_SOURCE.name}; the next run will publish it.", problem=True)
    sys.exit()
print(f"CV checked: {n_pages} pages, no phone number")


# %% Copy, commit and push
run_git("pull", "--ff-only")   # edits made on github.com land on main
shutil.copyfile(CV_SOURCE, SITE_CV)
run_git("commit", "-m", f"Update the CV (from {CV_SOURCE.name})", "--", "cv.pdf")   # cv.pdf only
try:
    run_git("push")
except RuntimeError:
    # Take the commit and the new cv.pdf back, so the next run sees a new CV and tries again.
    run_git("reset", "--soft", "HEAD~1")
    run_git("restore", "--staged", "--worktree", "cv.pdf")
    raise
report(f"CV published: {run_git('log', '-1', '--format=%h')}, "
       f"live in about a minute at https://www.cordeauhugo.com/cv.pdf")
