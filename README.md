# LaserHaus Lead Scraper

Finds aesthetic/medical businesses in Reno, Tahoe, and Northern CA that are likely buyers of laser equipment. Results are written directly to a Google Sheet, categorized by laser type.

## Laser Categories

| Category | Target Businesses |
|---|---|
| **Hair Removal** | Medspas, salons, hair removal clinics, wellness spas |
| **Rejuvenation** | Dermatologists, plastic surgeons, skin care clinics, cosmetic centers |
| **Tattoo Removal** | Tattoo removal clinics, medspas, dermatologists |

---

## Setup (one-time)

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Google Places API Key

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a project → Enable **Places API**
3. Create an API key under **Credentials**
4. Set it: `export GOOGLE_PLACES_API_KEY="your_key_here"`

> Cost: Places Text Search is ~$17/1000 requests. A full run (~130 searches) costs roughly $2–5.

### 3. Google Sheets + Service Account

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Enable the **Google Sheets API** and **Google Drive API**
3. Create a **Service Account** → download the JSON key → save as `service_account.json` in this folder
4. Create a new Google Sheet
5. Share the sheet with the service account email (edit access)
6. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/THIS_PART/edit`
7. Set it: `export GOOGLE_SHEET_ID="your_sheet_id"`

---

## Running the Scraper

```bash
python scraper.py
```

Output columns in the sheet:

| Column | Description |
|---|---|
| Business Name | Company name |
| Laser Category | Hair Removal / Rejuvenation / Tattoo Removal |
| Description | Google's editorial summary of the business |
| Contact Person | Name/title extracted from their website (best effort) |
| Phone | Business phone number |
| Email | Email scraped from their website |
| Website | Business website URL |
| Address | Full street address |
| City/Region | Which search location found this lead |
| Source Search Term | What query found them |
| Date Scraped | When the record was created |

---

## Covered Locations

- Reno, NV
- Sparks, NV
- Carson City, NV
- Lake Tahoe, CA
- Truckee, CA
- Sacramento, CA
- Roseville, CA
- Chico, CA
- Redding, CA
