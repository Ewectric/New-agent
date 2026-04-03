"""
LaserHaus Lead Scraper
Finds medical/aesthetic businesses in Reno/Tahoe/Northern CA
that are likely candidates for laser equipment purchases.
Scrapes Yellow Pages directly — no API key required, completely free.
Outputs results to a Google Sheet.
"""

import re
import time
import logging
import requests
import gspread
import os
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
GOOGLE_SHEET_ID      = os.getenv("GOOGLE_SHEET_ID", "YOUR_GOOGLE_SHEET_ID")
SERVICE_ACCOUNT_FILE = os.getenv("SERVICE_ACCOUNT_FILE", "service_account.json")

LOCATIONS = [
    "Reno, NV",
    "Sparks, NV",
    "Carson City, NV",
    "South Lake Tahoe, CA",
    "Truckee, CA",
    "Sacramento, CA",
    "Roseville, CA",
    "Chico, CA",
    "Redding, CA",
]

# (search term, [laser categories])
SEARCH_CATEGORIES = [
    ("medical spa",           ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("tattoo removal",        ["Tattoo Removal"]),
    ("laser hair removal",    ["Hair Removal"]),
    ("skin care clinic",      ["Rejuvenation"]),
    ("dermatologist",         ["Rejuvenation", "Tattoo Removal"]),
    ("plastic surgeon",       ["Rejuvenation"]),
    ("cosmetic surgeon",      ["Rejuvenation"]),
    ("aesthetician",          ["Hair Removal", "Rejuvenation"]),
    ("hair removal",          ["Hair Removal"]),
    ("laser clinic",          ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("day spa",               ["Rejuvenation", "Hair Removal"]),
    ("electrolysis",          ["Hair Removal"]),
]

REQUEST_DELAY   = 2.0   # seconds between requests (be polite, avoid blocks)
WEBSITE_TIMEOUT = 8
MAX_YP_PAGES    = 3     # Yellow Pages results pages per query (10 results each)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# ---------------------------------------------------------------------------
# Google Sheets
# ---------------------------------------------------------------------------
SHEET_HEADERS = [
    "Business Name",
    "Laser Category",
    "Description",
    "Contact Person",
    "Phone",
    "Email",
    "Website",
    "Address",
    "City/Region",
    "Source Search Term",
    "Date Scraped",
]

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def get_sheet(sheet_id: str, service_account_file: str):
    creds = Credentials.from_service_account_file(service_account_file, scopes=SCOPES)
    client = gspread.authorize(creds)
    return client.open_by_key(sheet_id).sheet1


def init_sheet_headers(sheet):
    if not sheet.row_values(1):
        sheet.append_row(SHEET_HEADERS)
        log.info("Sheet headers written.")


# ---------------------------------------------------------------------------
# Website scraping for email / contact person
# ---------------------------------------------------------------------------
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

SKIP_EMAIL_FRAGMENTS = {
    "example", "domain", "schema", "sentry", "w3.org",
    "placeholder", "yourdomain", "test", "sample",
}

CONTACT_TITLE_RE = re.compile(
    r"\b(MD|DO|NP|PA|RN|LE|CEO|owner|founder|director|manager|"
    r"aesthetician|nurse|doctor|physician|practitioner)\b",
    re.IGNORECASE,
)


def scrape_website(url: str) -> dict:
    result = {"email": "", "contact_person": ""}
    if not url or url.startswith("https://www.yellowpages.com"):
        return result
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=WEBSITE_TIMEOUT)
        if resp.status_code != 200:
            return result
        soup = BeautifulSoup(resp.text, "lxml")
        text = soup.get_text(separator=" ")

        emails = EMAIL_RE.findall(text)
        emails = [e for e in emails
                  if not any(s in e.lower() for s in SKIP_EMAIL_FRAGMENTS)]
        if emails:
            result["email"] = emails[0]

        for tag in soup.find_all(["h1", "h2", "h3", "p", "span", "div"]):
            tag_text = tag.get_text(separator=" ").strip()
            if CONTACT_TITLE_RE.search(tag_text) and 5 < len(tag_text) < 80:
                result["contact_person"] = tag_text[:80]
                break
    except Exception as exc:
        log.debug("Website scrape failed for %s: %s", url, exc)
    return result


# ---------------------------------------------------------------------------
# Yellow Pages scraper
# ---------------------------------------------------------------------------
YP_BASE = "https://www.yellowpages.com/search"


def scrape_yellowpages(search_term: str, location: str, page: int = 1) -> list[dict]:
    """Scrape one page of Yellow Pages results. Returns list of raw business dicts."""
    params = {
        "search_terms": search_term,
        "geo_location_terms": location,
        "page": page,
    }
    try:
        resp = requests.get(YP_BASE, params=params, headers=BROWSER_HEADERS, timeout=12)
        if resp.status_code != 200:
            log.warning("YP returned %d for '%s' in %s", resp.status_code, search_term, location)
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        return parse_yp_results(soup)
    except Exception as exc:
        log.warning("YP request failed: %s", exc)
        return []


def parse_yp_results(soup: BeautifulSoup) -> list[dict]:
    businesses = []
    for card in soup.select("div.result"):
        try:
            name_tag = card.select_one("a.business-name span")
            name     = name_tag.get_text(strip=True) if name_tag else ""
            if not name:
                continue

            phone_tag = card.select_one("div.phones.phone.primary")
            phone     = phone_tag.get_text(strip=True) if phone_tag else ""

            addr_street = card.select_one("span.street-address")
            addr_city   = card.select_one("span.locality")
            address     = ""
            if addr_street:
                address = addr_street.get_text(strip=True)
            if addr_city:
                address += (", " if address else "") + addr_city.get_text(strip=True)

            website_tag = card.select_one("a.track-visit-website")
            website     = website_tag["href"] if website_tag and website_tag.get("href") else ""

            desc_tag    = card.select_one("p.snippet")
            description = desc_tag.get_text(strip=True) if desc_tag else ""

            businesses.append({
                "name":        name,
                "phone":       phone,
                "address":     address,
                "website":     website,
                "description": description,
            })
        except Exception:
            continue
    return businesses


# ---------------------------------------------------------------------------
# Main scraping logic
# ---------------------------------------------------------------------------

def scrape_all_leads() -> list[dict]:
    seen = set()   # deduplicate by (name, address)
    leads = []
    today = datetime.today().strftime("%Y-%m-%d")

    for city in LOCATIONS:
        log.info("--- %s ---", city)
        for search_term, laser_categories in SEARCH_CATEGORIES:
            log.info("  '%s'", search_term)
            for page in range(1, MAX_YP_PAGES + 1):
                results = scrape_yellowpages(search_term, city, page)
                if not results:
                    break
                time.sleep(REQUEST_DELAY)

                for biz in results:
                    key = (biz["name"].lower(), biz["address"].lower())
                    if key in seen:
                        continue
                    seen.add(key)

                    web_data = scrape_website(biz["website"])
                    time.sleep(0.5)

                    leads.append({
                        "Business Name":      biz["name"],
                        "Laser Category":     ", ".join(laser_categories),
                        "Description":        biz["description"],
                        "Contact Person":     web_data["contact_person"],
                        "Phone":              biz["phone"],
                        "Email":              web_data["email"],
                        "Website":            biz["website"],
                        "Address":            biz["address"],
                        "City/Region":        city,
                        "Source Search Term": search_term,
                        "Date Scraped":       today,
                    })
                    log.info("    + %s", biz["name"])

    return leads


def write_leads_to_sheet(sheet, leads: list[dict]):
    rows = [[lead.get(h, "") for h in SHEET_HEADERS] for lead in leads]
    if rows:
        sheet.append_rows(rows, value_input_option="RAW")
        log.info("Wrote %d leads to Google Sheet.", len(rows))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    if GOOGLE_SHEET_ID == "YOUR_GOOGLE_SHEET_ID":
        raise SystemExit(
            "ERROR: Set GOOGLE_SHEET_ID env var (or edit scraper.py)."
        )

    log.info("Connecting to Google Sheet...")
    sheet = get_sheet(GOOGLE_SHEET_ID, SERVICE_ACCOUNT_FILE)
    init_sheet_headers(sheet)

    log.info("Starting LaserHaus lead scrape — Reno/Tahoe/Northern CA")
    leads = scrape_all_leads()
    log.info("Total unique leads: %d", len(leads))

    write_leads_to_sheet(sheet, leads)
    log.info("Done. Open your Google Sheet to see results.")


if __name__ == "__main__":
    main()
