import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from bs4 import BeautifulSoup

from leadfinder.enrich import website
from leadfinder.http import PoliteClient
from leadfinder.models import Lead

HOME = """<html><head><meta name="description" content="Design and build contractor in Dubai."></head><body>
<a href="/contact-us">Contact</a> <a href="/about">About us</a> <a href="/private/">x</a>
<a href="https://www.linkedin.com/company/acme-builders/">LinkedIn</a>
<a href="https://www.facebook.com/sharer/sharer.php?u=x">share</a>
<a href="https://www.facebook.com/acmebuilders">fb</a>
<a href="https://wa.me/971501234567">WhatsApp</a>
<p>We deliver villas, fit-out and BOQ estimation. logo@2x.png</p></body></html>"""
CONTACT = """<html><body><a href="mailto:Info@AcmeBuilders.ae?subject=hi">email</a>
<p>Phone: +971 4 345 6789</p><p>Fax: +971 4 765 4321</p>
<span class="__cf_email__" data-cfemail="{cf}">[email protected]</span>
<p>projects [at] acmebuilders.ae</p></body></html>"""
ROBOTS = "User-agent: *\nDisallow: /private/\n"


def _cf(email, key=0x42):
    return f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in email)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        pages = {"/": HOME, "/contact-us": CONTACT.format(cf=_cf("sales@acmebuilders.ae")),
                 "/about": "<html><body>About</body></html>", "/robots.txt": ROBOTS,
                 "/private/": "<a href='mailto:secret@acmebuilders.ae'>x</a>"}
        body = pages.get(self.path)
        if body is None:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path.endswith(".txt") else "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    srv.shutdown()


def test_enrich_extracts_business_contacts(site):
    client = PoliteClient(delay=0)
    lead = website.enrich(Lead(company="Acme", website=site), client, region="AE", max_pages=4)
    assert lead.website_status == "ok"
    assert "info@acmebuilders.ae" in lead.emails
    assert "sales@acmebuilders.ae" in lead.emails  # Cloudflare-protected address decoded
    assert "projects@acmebuilders.ae" in lead.emails  # "[at]" obfuscation
    assert "secret@acmebuilders.ae" not in lead.emails  # robots.txt-disallowed page never read
    assert not any("2x" in e for e in lead.emails)
    assert "+971 4 345 6789" in lead.phones
    assert "+971 4 765 4321" not in lead.phones  # fax skipped
    assert lead.whatsapp == ["+971501234567"]
    assert lead.linkedin == "https://www.linkedin.com/company/acme-builders"
    assert lead.facebook == "https://www.facebook.com/acmebuilders"
    assert lead.contact_page.endswith("/contact-us")
    assert lead.description.startswith("Design and build")
    assert {"design and build", "villa", "boq", "fit-out"} <= set(lead.keywords)


def test_robots_blocks_disallowed(site):
    client = PoliteClient(delay=0)
    assert client.get(site + "private/") is None


def test_no_website():
    lead = website.enrich(Lead(company="X"), PoliteClient(delay=0))
    assert lead.website_status == "no website"


def test_cfemail_and_clean():
    assert website.decode_cfemail(_cf("a@b.com")) == "a@b.com"
    assert website.clean_email("mailto:Foo@Bar.com?subject=x") == "foo@bar.com"
    assert website.clean_email("noreply@bar.com") == ""


def test_prefer_company_emails():
    out = website.prefer_company_emails(["john@gmail.com", "ali@acme.ae", "info@acme.ae"], "acme.ae")
    assert out == ["info@acme.ae", "ali@acme.ae", "john@gmail.com"]


def test_candidate_pages_stay_on_domain():
    soup = BeautifulSoup('<a href="https://other.com/contact">c</a><a href="/contact">c</a>', "lxml")
    assert website.candidate_pages(soup, "https://acme.ae/", 3) == ["https://acme.ae/contact"]
