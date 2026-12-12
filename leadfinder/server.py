"""Local web app: a small JSON API plus the static page in /web.
Runs only on this computer (127.0.0.1). Start with:  python app.py"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import tempfile
import threading
import uuid
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .categories import CATEGORIES, DEFAULT_CATEGORIES
from .export_excel import known_keys_from_excel, write_excel
from .geocode import geocode
from .http import PoliteClient
from .models import Lead
from .pipeline import SearchOptions, run

log = logging.getLogger(__name__)
WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")


class Job:
    def __init__(self, opts: SearchOptions):
        self.id = uuid.uuid4().hex[:12]
        self.opts = opts
        self.progress = 0.0
        self.message = "Starting"
        self.done = False
        self.error = ""
        self.warnings: list[str] = []
        self.leads: list[Lead] = []
        self.excel: bytes = b""
        self.places: list[dict] = []

    def start(self, client: PoliteClient) -> None:
        threading.Thread(target=self._run, args=(client,), daemon=True).start()

    def _run(self, client: PoliteClient) -> None:
        try:
            self.leads, self.warnings = run(self.opts, self._progress, client)
            if self.leads:
                with tempfile.TemporaryDirectory() as d:
                    path = write_excel(self.leads, Path(d) / "leads.xlsx", {
                        "Locations": "; ".join(self.opts.locations),
                        "Categories": ", ".join(CATEGORIES[c].label for c in self.opts.categories)})
                    self.excel = path.read_bytes()
        except Exception as e:  # report, don't crash the server
            log.exception("search failed")
            self.error = str(e)
        finally:
            self.progress, self.done = 1.0, True

    def _progress(self, msg: str, frac: float) -> None:
        self.message, self.progress = msg, max(self.progress, min(frac, 0.99))

    def as_json(self, with_leads: bool) -> dict:
        d = {"id": self.id, "progress": round(self.progress, 3), "message": self.message,
             "done": self.done, "error": self.error, "warnings": self.warnings,
             "count": len(self.leads), "has_excel": bool(self.excel)}
        if with_leads:
            d["leads"] = [lead_json(l) for l in self.leads]
        return d


def lead_json(l: Lead) -> dict:
    return {"score": l.score, "fit": l.fit, "company": l.company, "category": l.category,
            "city": l.city, "country": l.country, "address": l.address, "website": l.website,
            "emails": l.emails[:3], "phones": l.phones[:2], "whatsapp": l.whatsapp[:1],
            "linkedin": l.linkedin, "facebook": l.facebook, "instagram": l.instagram,
            "lat": l.lat, "lon": l.lon, "maps_url": l.maps_url, "people": len(l.people)}


class App:
    def __init__(self):
        self.client = PoliteClient()
        self.jobs: dict[str, Job] = {}
        self.geo_cache: dict[str, dict] = {}
        self.lock = threading.Lock()

    def geocode(self, q: str) -> dict:
        key = q.strip().lower()
        if key not in self.geo_cache:
            p = geocode(q, self.client)
            self.geo_cache[key] = {"query": q, "name": p.display_name, "lat": p.lat, "lon": p.lon,
                                   "country": p.country, "city": p.city}
        return self.geo_cache[key]

    def start_search(self, body: dict) -> Job:
        exclude: set[str] = set()
        for f in body.get("exclude_files", [])[:10]:
            with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
                tmp.write(base64.b64decode(f.split(",", 1)[-1]))
            try:
                exclude |= known_keys_from_excel([tmp.name])
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        keys = body.get("keys") or {}
        opts = SearchOptions(
            locations=[l for l in body.get("locations", []) if str(l).strip()][:20],
            categories=body.get("categories") or list(DEFAULT_CATEGORIES),
            use_osm=bool(body.get("use_osm", True)),
            radius_km=float(body["radius_km"]) if body.get("radius_km") else None,
            max_leads=max(1, min(int(body.get("max_leads", 200)), 3000)),
            visit_websites=bool(body.get("visit_websites", True)),
            pages_per_site=max(1, min(int(body.get("pages_per_site", 4)), 10)),
            only_with_contact=bool(body.get("only_with_contact", False)),
            min_score=int(body.get("min_score", 0)),
            exclude_keys=exclude,
            google_key=keys.get("google", ""), hunter_key=keys.get("hunter", ""), apollo_key=keys.get("apollo", ""),
        )
        if not opts.locations:
            raise ValueError("Add at least one location.")
        job = Job(opts)
        with self.lock:
            self.jobs[job.id] = job
        job.start(self.client)
        return job


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LeadFinder"

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

        def _json(self, data, status=200):
            raw = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 50 * 1024 * 1024:
                raise ValueError("Request too large")
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/api/config":
                return self._json({
                    "categories": [{"key": k, "label": c.label, "default": k in DEFAULT_CATEGORIES}
                                   for k, c in CATEGORIES.items()],
                    "keys": {"google": bool(os.getenv("GOOGLE_PLACES_API_KEY")),
                             "hunter": bool(os.getenv("HUNTER_API_KEY")),
                             "apollo": bool(os.getenv("APOLLO_API_KEY"))}})
            if path.startswith("/api/jobs/"):
                parts = path.split("/")
                job = app.jobs.get(parts[3]) if len(parts) > 3 else None
                if not job:
                    return self._json({"error": "Unknown job"}, 404)
                if len(parts) > 4 and parts[4] == "excel":
                    if not job.excel:
                        return self._json({"error": "No file yet"}, 404)
                    slug = "_".join("".join(ch for ch in l.split(",")[0] if ch.isalnum())
                                    for l in job.opts.locations)[:40] or "leads"
                    name = f"leads_{slug}_{datetime.now():%Y%m%d}.xlsx"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                    self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                    self.send_header("Content-Length", str(len(job.excel)))
                    self.end_headers()
                    return self.wfile.write(job.excel)
                return self._json(job.as_json(with_leads=job.done))
            return self._static(path)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._body()
                if path == "/api/geocode":
                    return self._json(app.geocode(str(body.get("q", ""))))
                if path == "/api/search":
                    return self._json(app.start_search(body).as_json(False))
            except Exception as e:
                return self._json({"error": str(e)}, 400)
            self._json({"error": "Not found"}, 404)

        def _static(self, path: str):
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (WEB_ROOT / rel).resolve()
            if WEB_ROOT not in target.parents or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    app = App()
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    url = f"http://{host}:{port}/"
    print(f"The Buildstruct lead finder is running at {url}  (Ctrl+C to stop)")
    if open_browser:
        import webbrowser
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
