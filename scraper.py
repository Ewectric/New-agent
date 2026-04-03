"""
LaserHaus Lead Scraper
Finds medical/aesthetic businesses in Reno/Tahoe/Northern CA
that are likely candidates for laser equipment purchases.
Uses the FREE Yelp Fusion API (500 calls/day, no credit card).
Outputs results to a Google Sheet.
"""

import os
import re
import time
import logging
import requests
import gspread
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration — set these as environment variables or edit directly
# ---------------------------------------------------------------------------
YELP_API_KEY         = os.getenv("YELP_API_KEY", "YOUR_YELP_API_KEY")
GOOGLE_SHEET_ID      = os.getenv("GOOGLE_SHEET_ID", "YOUR_GOOGLE_SHEET_ID")
SERVICE_ACCOUNT_FILE = os.getenv("SERVICE_ACCOUNT_FILE", "service_account.json")

# Search locations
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

# (yelp_category_alias_or_term, [laser_categories])
# Yelp categories: https://www.yelp.com/developers/documentation/v3/category_list
SEARCH_CATEGORIES = [
    ("medical spas",              ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("tattoo removal",            ["Tattoo Removal"]),
    ("laser hair removal",        ["Hair Removal"]),
    ("skin care",                 ["Rejuvenation"]),
    ("dermatologists",            ["Rejuvenation", "Tattoo Removal"]),
    ("plastic surgeons",          ["Rejuvenation"]),
    ("cosmetic surgeons",         ["Rejuvenation"]),
    ("aestheticians",             ["Hair Removal", "Rejuvenation"]),
    ("hair removal",              ["Hair Removal"]),
    ("laser clinics",             ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("day spas",                  ["Rejuvenation", "Hair Removal"]),
    ("electrolysis",              ["Hair Removal"]),
    ("permanent makeup",          ["Hair Removal", "Rejuvenation"]),
]

YELP_SEARCH_URL = "https://api.yelp.com/v3/businesses/search"
RESULTS_PER_PAGE = 50   # Yelp max per request
MAX_PAGES        = 2    # up to 100 results per city/category combo
REQUEST_DELAY    = 0.5  # seconds between Yelp API calls
WEBSITE_TIMEOUT  = 8    # seconds for website scraping

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Google Sheets setup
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
# Website scraping helpers
# ---------------------------------------------------------------------------
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

CONTACT_TITLE_RE = re.compile(
    r"\b(MD|DO|NP|PA|RN|LE|CEO|owner|founder|director|manager|"
    r"aesthetician|nurse|doctor|physician|practitioner)\b",
    re.IGNORECASE,
)

SKIP_EMAIL_DOMAINS = {"example", "domain", "schema", "sentry", "w3.org", "placeholder",
                      "yourdomain", "email", "test", "sample"}


def scrape_website(url: str) -> dict:
    result = {"email": "", "contact_person": ""}
    if not url:
        return result
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=WEBSITE_TIMEOUT)
        if resp.status_code != 200:
            return result
        soup = BeautifulSoup(resp.text, "lxml")
        text = soup.get_text(separator=" ")

        emails = EMAIL_RE.findall(text)
        emails = [e for e in emails if not any(s in e.lower() for s in SKIP_EMAIL_DOMAINS)]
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
# Yelp API helpers
# ---------------------------------------------------------------------------

def yelp_search(api_key: str, term: str, location: str, offset: int = 0) -> list[dict]:
    headers = {"Authorization": f"Bearer {api_key}"}
    params = {
        "term":     term,
        "location": location,
        "limit":    RESULTS_PER_PAGE,
        "offset":   offset,
    }
    try:
        resp = requests.get(YELP_SEARCH_URL, headers=headers, params=params, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("businesses", [])
        else:
            log.warning("Yelp API error %d for '%s' in %s", resp.status_code, term, location)
    except Exception as exc:
        log.warning("Yelp request failed: %s", exc)
    return []


def format_address(business: dict) -> str:
    loc = business.get("location", {})
    parts = loc.get("display_address", [])
    return ", ".join(parts)


def build_lead(business: dict, web_data: dict, laser_categories: list[str],
               search_term: str, city_label: str) -> dict:
    name    = business.get("name", "")
    phone   = business.get("phone", "").replace("+1", "").strip()
    website = business.get("url", "")  # Yelp page URL as fallback
    # Prefer actual business website if Yelp returned one
    biz_url = business.get("website", "") or website
    address = format_address(business)
    cats    = ", ".join(laser_categories)
    today   = datetime.today().strftime("%Y-%m-%d")

    # Yelp doesn't provide a description field in search results
    yelp_cats = ", ".join(c["title"] for c in business.get("categories", []))

    return {
        "Business Name":      name,
        "Laser Category":     cats,
        "Description":        yelp_cats,
        "Contact Person":     web_data.get("contact_person", ""),
        "Phone":              phone,
        "Email":              web_data.get("email", ""),
        "Website":            biz_url,
        "Address":            address,
        "City/Region":        city_label,
        "Source Search Term": search_term,
        "Date Scraped":       today,
    }


# ---------------------------------------------------------------------------
# Main scraping logic
# ---------------------------------------------------------------------------

def scrape_all_leads() -> list[dict]:
    seen_ids  = set()
    all_leads = []

    for city in LOCATIONS:
        log.info("--- %s ---", city)
        for search_term, laser_categories in SEARCH_CATEGORIES:
            log.info("  '%s'", search_term)
            for page in range(MAX_PAGES):
                offset    = page * RESULTS_PER_PAGE
                businesses = yelp_search(YELP_API_KEY, search_term, city, offset)
                if not businesses:
                    break
                time.sleep(REQUEST_DELAY)

                for biz in businesses:
                    biz_id = biz.get("id")
                    if not biz_id or biz_id in seen_ids:
                        continue
                    seen_ids.add(biz_id)

                    # Try to get email/contact from their actual website
                    website  = biz.get("website") or ""
                    web_data = scrape_website(website) if website else {}

                    lead = build_lead(biz, web_data, laser_categories, search_term, city)
                    all_leads.append(lead)
                    log.info("    + %s", lead["Business Name"])

    return all_leads


def write_leads_to_sheet(sheet, leads: list[dict]):
    rows = [[lead.get(h, "") for h in SHEET_HEADERS] for lead in leads]
    if rows:
        sheet.append_rows(rows, value_input_option="RAW")
        log.info("Wrote %d leads to Google Sheet.", len(rows))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    if YELP_API_KEY == "YOUR_YELP_API_KEY":
        raise SystemExit(
            "ERROR: Set YELP_API_KEY env var (or edit scraper.py).\n"
            "Get a free key at: https://www.yelp.com/developers/v3/manage_app"
        )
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
