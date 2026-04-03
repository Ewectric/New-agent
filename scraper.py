"""
LaserHaus Lead Scraper
Finds medical/aesthetic businesses in Reno/Tahoe/Northern CA
that are likely candidates for laser equipment purchases.
Outputs results to a Google Sheet.
"""

import os
import re
import time
import logging
import googlemaps
import requests
import gspread
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration — edit these or set as environment variables
# ---------------------------------------------------------------------------
GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY", "YOUR_PLACES_API_KEY")
GOOGLE_SHEET_ID       = os.getenv("GOOGLE_SHEET_ID", "YOUR_GOOGLE_SHEET_ID")
SERVICE_ACCOUNT_FILE  = os.getenv("SERVICE_ACCOUNT_FILE", "service_account.json")

# Search locations: (city label, lat, lng)
LOCATIONS = [
    ("Reno, NV",             39.5296, -119.8138),
    ("Sparks, NV",           39.5349, -119.7527),
    ("Carson City, NV",      39.1638, -119.7674),
    ("Lake Tahoe, CA",       38.9399, -119.9772),
    ("Truckee, CA",          39.3280, -120.1833),
    ("Sacramento, CA",       38.5816, -121.4944),
    ("Roseville, CA",        38.7521, -121.2880),
    ("Chico, CA",            39.7285, -121.8375),
    ("Redding, CA",          40.5865, -122.3917),
]

# Search categories mapped to which laser type they likely need
# Each entry: (search_term, [laser_categories])
SEARCH_CATEGORIES = [
    ("medical spa",                  ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("medspa",                       ["Hair Removal", "Rejuvenation", "Tattoo Removal"]),
    ("tattoo removal clinic",        ["Tattoo Removal"]),
    ("laser hair removal",           ["Hair Removal"]),
    ("laser skin treatment",         ["Rejuvenation"]),
    ("dermatologist",                ["Rejuvenation", "Tattoo Removal"]),
    ("plastic surgeon",              ["Rejuvenation"]),
    ("aesthetic clinic",             ["Hair Removal", "Rejuvenation"]),
    ("skin care clinic",             ["Rejuvenation"]),
    ("cosmetic surgery center",      ["Rejuvenation"]),
    ("hair removal salon",           ["Hair Removal"]),
    ("electrolysis hair removal",    ["Hair Removal"]),
    ("wellness spa",                 ["Hair Removal", "Rejuvenation"]),
]

SEARCH_RADIUS_METERS = 40000  # ~25 miles
REQUEST_DELAY        = 1.0    # seconds between API calls (be polite)
WEBSITE_TIMEOUT      = 8      # seconds to wait for website response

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

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]


def get_sheet(sheet_id: str, service_account_file: str):
    creds = Credentials.from_service_account_file(service_account_file, scopes=SCOPES)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(sheet_id).sheet1
    return sheet


def init_sheet_headers(sheet):
    """Write headers if the sheet is empty."""
    existing = sheet.row_values(1)
    if not existing:
        sheet.append_row(SHEET_HEADERS)
        log.info("Sheet headers written.")


# ---------------------------------------------------------------------------
# Website scraping helpers
# ---------------------------------------------------------------------------
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

# Titles that suggest a contact person
CONTACT_TITLE_RE = re.compile(
    r"\b(MD|DO|NP|PA|RN|LE|CEO|owner|founder|director|manager|aesthetician|"
    r"nurse|doctor|physician|practitioner)\b",
    re.IGNORECASE,
)


def scrape_website(url: str) -> dict:
    """Attempt to extract email and contact name from a business website."""
    result = {"email": "", "contact_person": ""}
    if not url:
        return result
    try:
        resp = requests.get(url, headers=HEADERS, timeout=WEBSITE_TIMEOUT)
        if resp.status_code != 200:
            return result
        soup = BeautifulSoup(resp.text, "lxml")
        text = soup.get_text(separator=" ")

        # Email
        emails = EMAIL_RE.findall(text)
        # Filter out common non-contact emails
        skip = {"example", "domain", "schema", "sentry", "w3.org", "placeholder"}
        emails = [e for e in emails if not any(s in e for s in skip)]
        if emails:
            result["email"] = emails[0]

        # Contact person — look for structured markup first
        for tag in soup.find_all(["h1", "h2", "h3", "p", "span", "div"]):
            tag_text = tag.get_text(separator=" ").strip()
            if CONTACT_TITLE_RE.search(tag_text) and 5 < len(tag_text) < 80:
                result["contact_person"] = tag_text[:80]
                break

    except Exception as exc:
        log.debug("Website scrape failed for %s: %s", url, exc)
    return result


# ---------------------------------------------------------------------------
# Google Places scraping
# ---------------------------------------------------------------------------

def search_places(gmaps, query: str, lat: float, lng: float) -> list[dict]:
    """Run a Places text search and return all results (handles pagination)."""
    results = []
    try:
        response = gmaps.places(
            query=query,
            location=(lat, lng),
            radius=SEARCH_RADIUS_METERS,
        )
        results.extend(response.get("results", []))
        # Follow next_page_token for up to 2 extra pages
        for _ in range(2):
            token = response.get("next_page_token")
            if not token:
                break
            time.sleep(2)  # Google requires a short delay before using the token
            response = gmaps.places(query=query, page_token=token)
            results.extend(response.get("results", []))
    except Exception as exc:
        log.warning("Places search failed for '%s': %s", query, exc)
    return results


def get_place_details(gmaps, place_id: str) -> dict:
    """Fetch detailed info (phone, website) for a place."""
    try:
        time.sleep(REQUEST_DELAY)
        result = gmaps.place(
            place_id=place_id,
            fields=["name", "formatted_phone_number", "website", "editorial_summary"],
        )
        return result.get("result", {})
    except Exception as exc:
        log.debug("Place details failed for %s: %s", place_id, exc)
        return {}


# ---------------------------------------------------------------------------
# Main scraping logic
# ---------------------------------------------------------------------------

def build_lead(place: dict, details: dict, web_data: dict,
               laser_categories: list[str], search_term: str,
               city_label: str) -> dict:
    name        = place.get("name", "")
    phone       = details.get("formatted_phone_number", "")
    website     = details.get("website", "")
    summary     = details.get("editorial_summary", {}).get("overview", "")
    address     = place.get("formatted_address", "")
    email       = web_data.get("email", "")
    contact     = web_data.get("contact_person", "")
    categories  = ", ".join(laser_categories)
    today       = datetime.today().strftime("%Y-%m-%d")

    return {
        "Business Name":    name,
        "Laser Category":   categories,
        "Description":      summary,
        "Contact Person":   contact,
        "Phone":            phone,
        "Email":            email,
        "Website":          website,
        "Address":          address,
        "City/Region":      city_label,
        "Source Search Term": search_term,
        "Date Scraped":     today,
    }


def scrape_all_leads(gmaps) -> list[dict]:
    seen_place_ids = set()
    all_leads = []

    for city_label, lat, lng in LOCATIONS:
        log.info("--- Searching in: %s ---", city_label)
        for search_term, laser_categories in SEARCH_CATEGORIES:
            log.info("  Query: '%s'", search_term)
            places = search_places(gmaps, f"{search_term} {city_label}", lat, lng)
            time.sleep(REQUEST_DELAY)

            for place in places:
                place_id = place.get("place_id")
                if not place_id or place_id in seen_place_ids:
                    continue
                seen_place_ids.add(place_id)

                details  = get_place_details(gmaps, place_id)
                website  = details.get("website", "")
                web_data = scrape_website(website) if website else {}

                lead = build_lead(
                    place, details, web_data,
                    laser_categories, search_term, city_label
                )
                all_leads.append(lead)
                log.info("    + %s (%s)", lead["Business Name"], lead["Laser Category"])

    return all_leads


def write_leads_to_sheet(sheet, leads: list[dict]):
    rows = []
    for lead in leads:
        row = [lead.get(h, "") for h in SHEET_HEADERS]
        rows.append(row)
    if rows:
        sheet.append_rows(rows, value_input_option="RAW")
        log.info("Wrote %d leads to Google Sheet.", len(rows))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    if GOOGLE_PLACES_API_KEY == "YOUR_PLACES_API_KEY":
        raise SystemExit(
            "ERROR: Set your GOOGLE_PLACES_API_KEY env var (or edit scraper.py)."
        )
    if GOOGLE_SHEET_ID == "YOUR_GOOGLE_SHEET_ID":
        raise SystemExit(
            "ERROR: Set your GOOGLE_SHEET_ID env var (or edit scraper.py)."
        )

    log.info("Initializing Google Maps client...")
    gmaps = googlemaps.Client(key=GOOGLE_PLACES_API_KEY)

    log.info("Connecting to Google Sheet...")
    sheet = get_sheet(GOOGLE_SHEET_ID, SERVICE_ACCOUNT_FILE)
    init_sheet_headers(sheet)

    log.info("Starting lead scrape for LaserHaus — Reno/Tahoe/Northern CA")
    leads = scrape_all_leads(gmaps)
    log.info("Total unique leads found: %d", len(leads))

    write_leads_to_sheet(sheet, leads)
    log.info("Done. Check your Google Sheet for results.")


if __name__ == "__main__":
    main()
