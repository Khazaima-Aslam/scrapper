import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from leadfinder import server
from leadfinder.geocode import Place
from leadfinder.models import Lead

PLACE = Place("Dubai", "Dubai, UAE", 25.2, 55.3, "United Arab Emirates", "AE", "Dubai", "relation", 1, (0, 0, 0, 0))


@pytest.fixture()
def base(monkeypatch):
    monkeypatch.setattr(server, "geocode", lambda q, c: PLACE)
    monkeypatch.setattr(server, "run", lambda opts, progress, client: (
        [Lead("Acme Builders", category="Architecture firm", city="Dubai", lat=25.1, lon=55.2,
              emails=["info@acme.ae"], score=80, fit="Hot")], []))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(server.App()))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, r.headers, r.read()


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_static_and_config(base):
    status, headers, body = get(base + "/")
    assert status == 200 and b"Find clients" in body
    status, headers, _ = get(base + "/assets/js/globe.js")
    assert headers["Content-Type"].startswith("text/javascript")
    cfg = json.loads(get(base + "/api/config")[2])
    assert any(c["key"] == "architect" for c in cfg["categories"])


def test_path_traversal_blocked(base):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(base + "/../leadfinder/server.py")
    assert e.value.code == 404


def test_geocode_and_search_flow(base):
    assert post(base + "/api/geocode", {"q": "Dubai"})["lat"] == 25.2
    job = post(base + "/api/search", {"locations": ["Dubai"], "categories": ["architect"]})
    for _ in range(50):
        j = json.loads(get(f"{base}/api/jobs/{job['id']}")[2])
        if j["done"]:
            break
        time.sleep(0.05)
    assert j["leads"][0]["company"] == "Acme Builders" and j["has_excel"]
    status, headers, body = get(f"{base}/api/jobs/{job['id']}/excel")
    assert body[:2] == b"PK" and "attachment" in headers["Content-Disposition"]


def test_search_needs_location(base):
    with pytest.raises(urllib.error.HTTPError) as e:
        post(base + "/api/search", {"locations": []})
    assert e.value.code == 400
