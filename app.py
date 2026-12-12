"""Web interface:  streamlit run app.py"""

from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from leadfinder.categories import CATEGORIES, DEFAULT_CATEGORIES
from leadfinder.export_excel import known_keys_from_excel, write_excel
from leadfinder.pipeline import SearchOptions, run

load_dotenv()
st.set_page_config(page_title="LeadFinder · overseas construction clients", page_icon="🏗️", layout="wide")
st.title("🏗️ LeadFinder")
st.caption("Find construction developers, contractors, architects and engineers anywhere in the world, "
           "with the contact details they publish, and download them as Excel.")

with st.sidebar:
    st.header("API keys (optional)")
    st.caption("Leave blank to use the free OpenStreetMap search only. Keys stay in this session; set them in .env to keep them.")
    google_key = st.text_input("Google Places API key", value=os.getenv("GOOGLE_PLACES_API_KEY", ""), type="password")
    hunter_key = st.text_input("Hunter.io API key", value=os.getenv("HUNTER_API_KEY", ""), type="password")
    apollo_key = st.text_input("Apollo.io API key", value=os.getenv("APOLLO_API_KEY", ""), type="password")
    st.divider()
    st.header("Skip companies you already have")
    previous = st.file_uploader("Earlier LeadFinder Excel files", type=["xlsx"], accept_multiple_files=True)

locations_text = st.text_area("Locations (one per line)", "Dubai, UAE\nRiyadh, Saudi Arabia",
                              help="Any city, region or country, e.g. 'London, UK', 'Texas, USA', 'Qatar'.")
labels = {c.label: k for k, c in CATEGORIES.items()}
chosen = st.multiselect("Who to look for", list(labels),
                        default=[CATEGORIES[k].label for k in DEFAULT_CATEGORIES])

c1, c2, c3, c4 = st.columns(4)
with c1:
    max_leads = st.number_input("Max companies", 10, 2000, 200, step=50)
with c2:
    radius = st.number_input("Radius km (0 = whole area)", 0, 500, 0, step=5)
with c3:
    pages = st.slider("Pages per website", 1, 8, 4)
with c4:
    min_score = st.slider("Minimum score", 0, 100, 0, step=5)
c5, c6, c7 = st.columns(3)
with c5:
    use_osm = st.checkbox("OpenStreetMap (free)", True)
with c6:
    visit = st.checkbox("Read company websites for emails/phones", True)
with c7:
    only_contact = st.checkbox("Only leads with email or phone", False)

if st.button("Find leads", type="primary", use_container_width=True):
    locations = [l.strip() for l in locations_text.splitlines() if l.strip()]
    if not locations or not chosen:
        st.error("Add at least one location and one category.")
        st.stop()
    exclude: set[str] = set()
    for f in previous or []:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(f.getvalue())
        exclude |= known_keys_from_excel([tmp.name])
        os.unlink(tmp.name)
    opts = SearchOptions(
        locations=locations, categories=[labels[c] for c in chosen], use_osm=use_osm,
        use_google=bool(google_key), radius_km=radius or None, max_leads=int(max_leads),
        visit_websites=visit, pages_per_site=pages, only_with_contact=only_contact, min_score=min_score,
        exclude_keys=exclude, google_key=google_key, hunter_key=hunter_key, apollo_key=apollo_key,
    )
    bar = st.progress(0.0, "Starting")
    leads, warnings = run(opts, lambda msg, frac: bar.progress(min(1.0, frac), msg))
    for w in warnings:
        st.warning(w)
    if not leads:
        st.error("No leads found. Try a larger area, more categories, or add a Google Places key.")
        st.stop()

    buf = io.BytesIO()
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = tmp.name
    write_excel(leads, path, {"Locations": "; ".join(locations), "Categories": ", ".join(chosen)})
    with open(path, "rb") as f:
        buf.write(f.read())
    os.unlink(path)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Leads", len(leads))
    m2.metric("With email", sum(1 for l in leads if l.emails))
    m3.metric("With phone", sum(1 for l in leads if l.phones))
    m4.metric("Hot leads", sum(1 for l in leads if l.fit == "Hot"))
    slug = "_".join("".join(ch for ch in l.split(",")[0] if ch.isalnum()) for l in locations)[:40]
    st.download_button("⬇️ Download Excel", buf.getvalue(), file_name=f"leads_{slug}_{datetime.now():%Y%m%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary", use_container_width=True)
    st.dataframe([{"Score": l.score, "Fit": l.fit, "Company": l.company, "Category": l.category,
                   "City": l.city, "Country": l.country, "Email": ", ".join(l.emails[:2]),
                   "Phone": ", ".join(l.phones[:2]), "Website": l.website, "LinkedIn": l.linkedin}
                  for l in leads], use_container_width=True, hide_index=True)

st.caption("Collects only business contact details that companies publish themselves. "
           "It does not log in to or scrape LinkedIn, Gmail or other personal accounts. See README → Responsible use.")
