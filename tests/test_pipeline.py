from openpyxl import load_workbook

from leadfinder import pipeline
from leadfinder.dedupe import dedupe, name_key
from leadfinder.export_excel import known_keys_from_excel, write_excel
from leadfinder.geocode import Place
from leadfinder.models import Lead, Person
from leadfinder.scoring import score
from leadfinder.sources import google_places, osm

PLACE = Place("Dubai, UAE", "Dubai", 25.2, 55.3, "United Arab Emirates", "AE", "Dubai", "relation", 4479752,
              (24.7, 25.4, 54.9, 56.2))


def test_overpass_query_uses_area_and_tags():
    q = osm.build_query(PLACE, ["architect", "contractor"])
    assert "area(3604479752)" in q
    assert 'nwr["office"="architect"](area.a);' in q
    assert 'nwr["craft"="builder"](area.a);' in q
    q2 = osm.build_query(PLACE, ["architect"], radius_km=10)
    assert "around:10000,25.2,55.3" in q2


def test_osm_element_to_lead():
    el = {"type": "node", "id": 1, "lat": 25.1, "lon": 55.2,
          "tags": {"name": "Sand Architects", "office": "architect", "website": "sand.ae",
                   "phone": "+971 4 111 2222;+971 50 000 0000", "email": "hi@sand.ae"}}
    lead = osm.element_to_lead(el, PLACE, ["architect"])
    assert lead.category == "Architecture firm"
    assert lead.phones == ["+971 4 111 2222", "+971 50 000 0000"]
    assert lead.emails == ["hi@sand.ae"]
    assert osm.element_to_lead({"tags": {"office": "architect"}}, PLACE, ["architect"]) is None


def test_google_place_to_lead():
    p = {"displayName": {"text": "Gulf Builders LLC"}, "formattedAddress": "Al Quoz, Dubai",
         "websiteUri": "https://gulfbuilders.ae/", "internationalPhoneNumber": "+971 4 222 3333",
         "rating": 4.6, "userRatingCount": 51, "googleMapsUri": "https://maps.google.com/?cid=1"}
    lead = google_places.place_to_lead(p, "Construction company / general contractor", PLACE)
    assert lead.domain == "gulfbuilders.ae" and lead.reviews == 51
    assert google_places.place_to_lead({**p, "businessStatus": "CLOSED_PERMANENTLY"}, "", PLACE) is None


def test_dedupe_merges_by_domain_and_name():
    a = Lead("Gulf Builders LLC", city="Dubai", website="https://www.gulfbuilders.ae", sources=["Google Places"])
    b = Lead("Gulf Builders", city="Dubai", emails=["info@gulfbuilders.ae"], sources=["OpenStreetMap"])
    c = Lead("Other Co", city="Dubai", website="gulfbuilders.ae/about")
    out = dedupe([a, b, c])
    assert len(out) == 1 and out[0].emails == ["info@gulfbuilders.ae"]
    assert out[0].sources == ["Google Places", "OpenStreetMap"]
    assert dedupe([a], exclude_keys={"gulfbuilders.ae"}) == []
    assert name_key("Gulf Builders L.L.C.") == name_key("gulf builders")


def test_score_ranges():
    hot = Lead("A", category="Property / real estate developer", website="a.com", website_status="ok",
               emails=["info@a.com"], phones=["+1"], linkedin="x", keywords=["design and build", "boq", "villa"])
    cold = Lead("B", category="Real estate agency / property management")
    assert score(hot).fit == "Hot" and score(cold).fit == "Cold"
    assert 0 <= cold.score <= hot.score <= 100


def test_excel_roundtrip(tmp_path):
    lead = score(Lead("Acme", category="Architecture firm", website="https://acme.ae", emails=["info@acme.ae"],
                      phones=["+971 4 123 4567"], linkedin="https://www.linkedin.com/company/acme"))
    lead.people.append(Person("Acme", "Sara Khan", "Director", "sara@acme.ae", source="Hunter.io"))
    path = write_excel([lead], tmp_path / "out.xlsx", {"Locations": "Dubai"})
    wb = load_workbook(path)
    ws = wb["Leads"]
    header = [c.value for c in ws[1]]
    row = {h: c for h, c in zip(header, ws[2])}
    assert row["Company"].value == "Acme" and row["Email 1"].hyperlink.target == "mailto:info@acme.ae"
    assert row["Status"].value == "New"
    assert wb["People"]["B2"].value == "Sara Khan"
    assert known_keys_from_excel([path]) >= {"acme.ae", "acme"}


def test_run_end_to_end_with_fakes(monkeypatch):
    monkeypatch.setattr(pipeline, "geocode", lambda q, c: PLACE)
    monkeypatch.setattr(pipeline.osm, "search", lambda *a, **k: [
        Lead("Acme Builders", category="Construction company / general contractor", city="Dubai",
             website="https://acme.ae", sources=["OpenStreetMap"]),
        Lead("No Site Co", category="Architecture firm", city="Dubai", phones=["+971 4 000 0000"]),
    ])

    def fake_enrich(lead, client, region, pages):
        lead.website_status = "ok"
        lead.emails = ["info@acme.ae"]
        return lead

    monkeypatch.setattr(pipeline.website, "enrich", fake_enrich)
    opts = pipeline.SearchOptions(locations=["Dubai"], google_key="", hunter_key="", apollo_key="")
    opts.google_key = opts.hunter_key = opts.apollo_key = ""
    leads, warnings = pipeline.run(opts)
    assert [l.company for l in leads] == ["Acme Builders", "No Site Co"]
    assert leads[0].emails == ["info@acme.ae"] and not warnings
