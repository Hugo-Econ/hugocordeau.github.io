# %% Setup
"""Put my current CV on the website.

The CV always comes from one place: CV_SOURCE below (my Dropbox CV folder).
Run the whole file. It copies that PDF over cv.pdf, checks that no phone
number is printed in it, then commits and pushes. GitHub rebuilds the site
about a minute later.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pdfplumber

CV_SOURCE = Path(r"C:\Users\Hugo\Dropbox\0. Research\CV\Hugo_Cordeau_CV.pdf")

try:
    SITE_DIR = Path(__file__).resolve().parent.parent
except NameError:  # running a single cell in Spyder: start it from the site folder
    SITE_DIR = Path.cwd()

SITE_CV = SITE_DIR / "cv.pdf"

# A North American phone number: 514 555 0123, (514) 555-0123, +1 514.555.0123
PHONE_PATTERN = re.compile(r"(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}")


def run_git(*args):
    result = subprocess.run(["git", *args], cwd=SITE_DIR, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


# %% Stop if the CV is already on the site
if SITE_CV.read_bytes() == CV_SOURCE.read_bytes():
    raise SystemExit("The site already has this CV. Nothing to do.")


# %% Stop if the CV prints a phone number (the site is public)
with pdfplumber.open(CV_SOURCE) as pdf:
    n_pages = len(pdf.pages)
    cv_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

phone_numbers = [match.group(0) for match in PHONE_PATTERN.finditer(cv_text)]
if phone_numbers:
    raise SystemExit(f"Not published: the CV prints {phone_numbers}. Remove it and run again.")
print(f"CV checked: {n_pages} pages, no phone number")


# %% Copy, commit and push
run_git("pull", "--ff-only")   # edits made on github.com land on main
shutil.copyfile(CV_SOURCE, SITE_CV)
run_git("add", "cv.pdf")
run_git("commit", "-m", f"Update the CV (from {CV_SOURCE.name})")
run_git("push")
print("Pushed:", run_git("log", "-1", "--format=%h %s"))
print("Live in about a minute: https://www.cordeauhugo.com/cv.pdf")
