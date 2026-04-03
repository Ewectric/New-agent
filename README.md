# LaserHaus Lead Scraper

Finds aesthetic/medical businesses in Reno, Tahoe, and Northern CA likely to need laser equipment. Results go directly into a Google Sheet, categorized by laser type.

**100% free to run** — uses Yelp Fusion API (free tier) + Google Sheets API (free with service account).

---

## Laser Categories

| Category | Target Businesses |
|---|---|
| **Hair Removal** | Medspas, salons, hair removal clinics, electrolysis, aestheticians |
| **Rejuvenation** | Dermatologists, plastic surgeons, skin care clinics, day spas |
| **Tattoo Removal** | Tattoo removal clinics, medspas, dermatologists |

---

## One-Time Setup

### Step 1 — Install Python dependencies

```bash
pip install -r requirements.txt
```

### Step 2 — Free Yelp API Key (2 minutes)

1. Go to [yelp.com/developers](https://www.yelp.com/developers)
2. Log in or create a free account
3. Click **Create App** — fill in any app name (e.g. "LaserHaus Leads")
4. Copy your **API Key**
5. Set it: `export YELP_API_KEY="your_key_here"`

> Free tier: 500 API calls/day. A full run uses ~117 calls — well within limits.

### Step 3 — Google Sheets (free, one-time setup)

**A. Enable the APIs:**
1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a project (or use an existing one)
3. Search for and enable: **Google Sheets API** and **Google Drive API**

**B. Create a Service Account:**
1. Go to **IAM & Admin → Service Accounts → Create Service Account**
2. Give it any name, click through to finish
3. Click the service account → **Keys** tab → **Add Key → JSON**
4. Save the downloaded file as `service_account.json` in this folder

**C. Set up your Google Sheet:**
1. Create a new blank Google Sheet at [sheets.google.com](https://sheets.google.com)
2. Open the `service_account.json` file — find the `client_email` field
3. Share your Google Sheet with that email address (give it **Editor** access)
4. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/**THIS_PART**/edit`
5. Set it: `export GOOGLE_SHEET_ID="your_sheet_id"`

---

## Running the Scraper

```bash
export YELP_API_KEY="your_key"
export GOOGLE_SHEET_ID="your_sheet_id"
python scraper.py
```

The script will log progress and write results in batches. Full run takes ~5–10 minutes.

---

## Output Columns

| Column | What it contains |
|---|---|
| Business Name | Company name |
| Laser Category | Hair Removal / Rejuvenation / Tattoo Removal |
| Description | Yelp business categories |
| Contact Person | Name/title scraped from their website (best effort) |
| Phone | Business phone number |
| Email | Email scraped from their website (when available) |
| Website | Business website URL |
| Address | Full street address |
| City/Region | Which search location found this lead |
| Source Search Term | The Yelp query that found them |
| Date Scraped | Date the record was created |

---

## Covered Locations

Reno NV · Sparks NV · Carson City NV · South Lake Tahoe CA · Truckee CA · Sacramento CA · Roseville CA · Chico CA · Redding CA
