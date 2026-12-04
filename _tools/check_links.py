# %% Setup
"""Check every external link of the site.

For each http(s) link in the Markdown pages: is it still reachable, where does
it end up, and (on the media page) does the date written next to it match the
date the page itself declares? Results go to _tools/link_report.csv
(link_report_new.csv if that file is still open in Excel).

Some sites refuse automatic visitors (status 401, 403 or 429, or no answer at
all). Those rows say "blocked" or "no answer": open them by hand before
concluding anything.
"""
import csv
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

try:
    SITE_DIR = Path(__file__).resolve().parent.parent
except NameError:  # running a single cell in Spyder: start it from the site folder
    SITE_DIR = Path.cwd()

PAGE_FILES = ["index.md", "research.md", "media.md"]
REPORT_FILE = SITE_DIR / "_tools" / "link_report.csv"

REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; personal-site-link-check/1.0)",
    "Accept-Language": "fr-CA,fr;q=0.9,en;q=0.8",
}
TIMEOUT_SECONDS = 30
PAUSE_BETWEEN_REQUESTS = 1.0
BLOCKED_STATUSES = {401, 403, 429}
DEAD_STATUSES = {404, 410}

FRENCH_MONTHS = {
    "janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "août": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12, "décembre": 12,
}


# %% Read the links written in the Markdown pages
LINK_PATTERN = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
LISTED_DATE_PATTERN = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")


def read_listed_date(line):
    """The date typed on the line, as day/month/year."""
    match = LISTED_DATE_PATTERN.search(line)
    if match is None:
        return None
    day, month, year = match.groups()
    return date(int(year), int(month), int(day))


def read_links(page_file):
    links = []
    lines = (SITE_DIR / page_file).read_text(encoding="utf-8").splitlines()
    for line_number, line in enumerate(lines, start=1):
        listed_date = read_listed_date(line)
        for text, url in LINK_PATTERN.findall(line):
            link = {"page": page_file, "line": line_number, "text": text, "url": url, "listed_date": listed_date}
            links.append(link)
    return links


# %% Dates: the one inside the address, and the one the page declares
NUMERIC_URL_DATE = re.compile(r"(20\d{2})[/-](\d{2})[/-](\d{2})")
FRENCH_URL_DATE = re.compile(r"(\d{1,2})-([a-zéûô]+)-(20\d{2})")
ISO_DATE = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")


def read_url_date(url):
    match = NUMERIC_URL_DATE.search(url)
    if match:
        year, month, day = match.groups()
        return date(int(year), int(month), int(day))

    match = FRENCH_URL_DATE.search(url)
    if match and match.group(2) in FRENCH_MONTHS:
        day, month_name, year = match.groups()
        return date(int(year), FRENCH_MONTHS[month_name], int(day))
    return None


def read_declared_date(soup, page_html):
    """The publication date the page states about itself, as raw text ('' if none)."""
    meta_names = [
        ("property", "article:published_time"),
        ("name", "article:published_time"),
        ("itemprop", "datePublished"),
        ("name", "date"),
        ("name", "pubdate"),
        ("name", "dc.date"),
    ]
    for attribute, value in meta_names:
        tag = soup.find("meta", attrs={attribute: value})
        if tag and tag.get("content"):
            return tag["content"].strip()

    json_match = re.search(r'"datePublished"\s*:\s*"([^"]+)"', page_html)
    if json_match:
        return json_match.group(1).strip()

    time_tag = soup.find("time", attrs={"datetime": True})
    if time_tag:
        return time_tag["datetime"].strip()
    return ""


def first_date_in(text):
    match = ISO_DATE.search(text)
    if match is None:
        return None
    year, month, day = match.groups()
    return date(int(year), int(month), int(day))


# %% Visit one link
def read_page_title(soup):
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        return og_title["content"].strip()
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return ""


def describe_state(status_code, original_url, final_url):
    if status_code in BLOCKED_STATUSES:
        return "blocked"
    if status_code in DEAD_STATUSES:
        return "DEAD"
    if status_code >= 400:
        return f"error {status_code}"

    final_host = urlsplit(final_url).netloc
    final_path = urlsplit(final_url).path
    original_path = urlsplit(original_url).path
    if "accounts.google.com" in final_host:
        return "NEEDS SIGN-IN"
    if final_path in ("", "/") and original_path not in ("", "/"):
        return "REDIRECTS TO HOME PAGE"
    return "ok"


def visit(link):
    result = {"state": "", "status": "", "final_url": "", "page_title": "", "declared_date": ""}
    try:
        response = requests.get(link["url"], headers=REQUEST_HEADERS, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as error:
        result["state"] = f"no answer ({type(error).__name__})"
        return result

    result["status"] = response.status_code
    result["final_url"] = response.url
    result["state"] = describe_state(response.status_code, link["url"], response.url)

    is_html = "html" in response.headers.get("Content-Type", "")
    if response.ok and is_html:
        soup = BeautifulSoup(response.text, "lxml")
        result["page_title"] = read_page_title(soup)
        result["declared_date"] = read_declared_date(soup, response.text)
    return result


# %% Compare the date typed on the site with the dates found
def compare_dates(listed_date, url_date, declared_text):
    if listed_date is None:
        return ""
    declared_date = first_date_in(declared_text)
    found_dates = [found for found in (url_date, declared_date) if found is not None]
    if not found_dates:
        return "no date found"
    if all(found == listed_date for found in found_dates):
        return "ok"
    return "DIFFERENT"


# %% Run: visit every link and write the report
all_links = []
for page_file in PAGE_FILES:
    all_links.extend(read_links(page_file))
print(f"{len(all_links)} external links to check")

report_rows = []
for link in all_links:
    result = visit(link)
    url_date = read_url_date(link["url"])
    date_check = compare_dates(link["listed_date"], url_date, result["declared_date"])

    row = {
        "page": link["page"],
        "line": link["line"],
        "state": result["state"],
        "status": result["status"],
        "date_check": date_check,
        "listed_date": link["listed_date"] or "",
        "url_date": url_date or "",
        "declared_date": result["declared_date"],
        "text": link["text"],
        "page_title": result["page_title"],
        "url": link["url"],
        "final_url": result["final_url"] if result["final_url"] != link["url"] else "",
    }
    report_rows.append(row)
    print(f'{row["page"]:12s} line {row["line"]:>3}  {row["state"]:22s} dates: {row["date_check"]:14s} {row["text"][:60]}', flush=True)
    time.sleep(PAUSE_BETWEEN_REQUESTS)

report_file = REPORT_FILE
try:
    report = open(report_file, "w", newline="", encoding="utf-8-sig")
except PermissionError:  # the last report is still open in Excel
    report_file = REPORT_FILE.with_name("link_report_new.csv")
    report = open(report_file, "w", newline="", encoding="utf-8-sig")

with report:
    writer = csv.DictWriter(report, fieldnames=list(report_rows[0].keys()))
    writer.writeheader()
    writer.writerows(report_rows)
print(f"Report written to {report_file}")


# %% Summary: what needs a look
needs_a_look = [row for row in report_rows if row["state"] != "ok" or row["date_check"] == "DIFFERENT"]
print(f"\n{len(needs_a_look)} of {len(report_rows)} links need a look:")
for row in needs_a_look:
    print(f'- {row["page"]} line {row["line"]}: {row["state"]}; dates {row["date_check"] or "n/a"}')
    print(f'    listed {row["listed_date"]} | in address {row["url_date"]} | page says {row["declared_date"]}')
    print(f'    {row["url"]}')
