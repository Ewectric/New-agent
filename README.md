# LaserHaus Lead Scraper

Finds aesthetic/medical businesses in Reno, Tahoe, and Northern CA likely to need laser equipment. Scrapes Yellow Pages directly — **no API keys, no accounts, completely free**. Results go into a Google Sheet categorized by laser type.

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

### Step 2 — Google Sheets (free, one-time)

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
2. Open `service_account.json` — find the `client_email` field
3. Share your Google Sheet with that email address (give it **Editor** access)
4. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/**THIS_PART**/edit`
5. Set it: `export GOOGLE_SHEET_ID="your_sheet_id"`

---

## Running the Scraper

```bash
export GOOGLE_SHEET_ID="your_sheet_id"
python scraper.py
```

Full run takes ~10–15 minutes (intentional delays to avoid getting blocked by Yellow Pages).

---

## Output Columns

| Column | What it contains |
|---|---|
| Business Name | Company name |
| Laser Category | Hair Removal / Rejuvenation / Tattoo Removal |
| Description | Short blurb from Yellow Pages listing |
| Contact Person | Name/title scraped from their website (best effort) |
| Phone | Business phone number |
| Email | Email scraped from their website (when available) |
| Website | Business website URL |
| Address | Street address |
| City/Region | Which search location found this lead |
| Source Search Term | The query that found them |
| Date Scraped | Date the record was created |

---

## Covered Locations

Reno NV · Sparks NV · Carson City NV · South Lake Tahoe CA · Truckee CA · Sacramento CA · Roseville CA · Chico CA · Redding CA
