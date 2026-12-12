# LeadFinder: overseas construction client finder

Finds construction-industry companies anywhere in the world, collects the business
contact details they publish, scores how well each one fits The Buildstruct's services, and
exports everything to a ready-to-work Excel sheet.

Built for **The Buildstruct**'s exportable services: architectural and structural design,
2D drawings, 3D visualisation, working drawings, BOQ and cost estimation, quantity surveying
and drawing review.

## What you get in the Excel file

| Sheet | Contents |
|---|---|
| **Leads** | Score (0-100), Hot/Warm/Cold fit, company, category, country, city, address, website, emails, phones, WhatsApp, company LinkedIn / Facebook / Instagram / X pages, contact page, map link, Google rating, employees, industry, fit keywords found on their site, and **Status / Last contacted / Notes** columns with a drop-down for tracking outreach. Filters and frozen header are on, and links are clickable. |
| **People** | Named staff with role and email. Filled only when you add a Hunter.io key. |
| **Summary** | Search settings and counts by category and fit. |

## Who it looks for

| Category | Why they fit |
|---|---|
| Property / real estate developers | Need design sets, BOQs and cost plans for every project |
| Construction companies / general contractors | Outsource shop drawings, estimation and tender BOQs |
| Architecture firms | Outsource drafting, working drawings and 3D renders |
| Structural / civil / MEP engineering consultants | Outsource modelling, detailing and drafting |
| Quantity surveyors / cost consultants | Outsource take-offs and BOQ preparation |
| Interior / fit-out companies (optional) | Need 3D visualisation and fit-out drawings |
| Real estate agencies (optional) | Lower fit; off by default |

## Where the data comes from

1. **OpenStreetMap** (free, no key). Good in Europe and the Gulf, thinner elsewhere.
2. **Google Places API** (your own key). Finds far more companies, with ratings and phone numbers. Google gives a monthly free allowance, then bills per request.
3. **Each company's own website**. Reads the home page and up to a few contact/about pages to collect published emails, phones, WhatsApp links and company social pages. It respects `robots.txt` and waits between requests to the same site.
4. **Hunter.io** (optional, your key). Adds published business emails and named staff for each domain.
5. **Apollo.io** (optional, your key). Adds the company LinkedIn page, size and industry.

## Install

You need Python 3.10 or newer.

```bash
git clone https://github.com/khazaima-aslam/scrapper.git
cd scrapper
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then paste in any API keys you have
```

On Windows you can double-click **`run_app.bat`** instead. It sets everything up and opens the app.

## Use it: web app

```bash
python app.py
```

The app opens in your browser at `http://127.0.0.1:8765` and runs only on your computer.
It is styled in The Buildstruct design system: grey and white cards, Geist type and one
orange accent.

1. Type a city or country and press Enter. It drops a pin on the **3D globe** (a white
   card-model desk globe you can drag to turn).
2. Pick who to look for, and open **Options** for limits, API keys, or earlier sheets to skip.
3. Press **Find leads**. When it's done, each place on the globe becomes a small stacked
   tower, one floor per batch of leads, and the results table fills in.
4. Press **Download Excel**.

## Use it: command line

```bash
# Gulf, default categories
python -m leadfinder "Dubai, UAE" "Abu Dhabi, UAE" "Riyadh, Saudi Arabia"

# UK architects and engineers only, with a CSV copy
python -m leadfinder "London, UK" "Manchester, UK" -c architect,engineering --csv

# Everything within 30 km of central Toronto, only leads with an email or phone
python -m leadfinder "Toronto, Canada" -c all --radius-km 30 --only-with-contact

# A new city, skipping companies already in last month's sheet
python -m leadfinder "Doha, Qatar" --exclude output/leads_Dubai_20261201.xlsx
```

Run `python -m leadfinder --help` for every option. Files are saved in `output/`.

**Locations** can be any city, region or country: `"Texas, USA"`, `"Qatar"`, `"Auckland"`.
A whole country can return thousands of results, so use `--max` or `--radius-km` to keep runs short.

## Tips for overseas markets

* Pakistani-diaspora-heavy markets for design/BOQ outsourcing: UAE, Saudi Arabia, Qatar, Oman, UK, Canada, USA, Australia.
* Sort by **Score**, start with **Hot** leads, and use the **Fit keywords** column to tailor your first line ("I saw you do design and build villas...").
* Use the **Status** column so you never email the same company twice, and pass old sheets to `--exclude`.

## Responsible use (please read)

This tool collects **only business contact details that companies publish themselves** on
their own websites or in public business listings. On purpose, it does **not**:

* **Scrape LinkedIn.** LinkedIn's User Agreement bans scraping and automated access, and
  LinkedIn bans the accounts involved and takes legal action. The tool saves a company's
  LinkedIn page link only when the company publishes it on its own site, or when Apollo/Hunter
  returns it through their licensed APIs.
* **Log into Gmail or any account**, get past logins, or collect private personal data.
* Ignore `robots.txt` or hammer websites. Requests are throttled per site.

Third-party files in `web/assets`: Three.js (MIT), world-atlas land outlines (ISC, from Natural Earth, public domain), Geist fonts (SIL OFL).

**Before emailing:** outreach laws apply wherever the recipient is.

* **UK / EU (GDPR, PECR):** business-to-business email is allowed under "legitimate interest"
  when it is relevant to their business, you say who you are, and you give an easy opt-out.
* **USA (CAN-SPAM):** honest subject line, your physical address, and a working unsubscribe.
* **Canada (CASL):** stricter. Cold email is allowed only to addresses a business publishes
  publicly, with no statement refusing marketing messages, and the message must relate to
  their business role. Include your contact details and an unsubscribe.
* **UAE / Saudi Arabia:** keep it relevant, identify yourself, and stop when asked.

Send individual, relevant messages, not bulk blasts. Mark anyone who opts out as
**Do not contact**. Doing this also protects your email domain from being blacklisted.

## Project layout

```
app.py                     Starts the web app (python app.py)
web/                       The page: HTML, CSS, Three.js globe, Geist fonts, brand mark
leadfinder/
  cli.py, pipeline.py      Command line and the search pipeline
  server.py                Local JSON API behind the web page
  categories.py            Target categories, OSM tags, Google queries, fit keywords
  geocode.py               Place name -> coordinates/area (Nominatim)
  sources/osm.py           OpenStreetMap / Overpass search
  sources/google_places.py Google Places API (New) text search
  enrich/website.py        Polite website contact extraction
  enrich/hunter.py         Hunter.io domain search
  enrich/apollo.py         Apollo.io organization enrichment
  scoring.py, dedupe.py    Lead scoring and de-duplication
  export_excel.py          Excel / CSV writer
tests/                     pytest suite (python -m pytest)
```
