"""Command line:  python -m leadfinder "Dubai, UAE" "Riyadh" --out leads.xlsx"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from .categories import CATEGORIES, DEFAULT_CATEGORIES
from .export_excel import known_keys_from_excel, write_csv, write_excel
from .pipeline import SearchOptions, run


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="leadfinder",
                                 description="Find construction-industry companies anywhere in the world and export them to Excel.")
    ap.add_argument("locations", nargs="+", help='One or more places, e.g. "Dubai, UAE" "Toronto, Canada"')
    ap.add_argument("-c", "--categories", default=",".join(DEFAULT_CATEGORIES),
                    help=f"Comma list or 'all'. Options: {', '.join(CATEGORIES)}")
    ap.add_argument("-o", "--out", help="Output .xlsx path (default: output/leads_<place>_<date>.xlsx)")
    ap.add_argument("--csv", action="store_true", help="Also write a .csv next to the Excel file")
    ap.add_argument("--radius-km", type=float, help="Search within this radius of the place centre instead of its boundary")
    ap.add_argument("--max", type=int, default=300, help="Maximum companies to process (default 300)")
    ap.add_argument("--no-osm", action="store_true", help="Skip OpenStreetMap")
    ap.add_argument("--no-google", action="store_true", help="Skip Google Places even if a key is set")
    ap.add_argument("--no-websites", action="store_true", help="Don't visit company websites (much faster, fewer emails)")
    ap.add_argument("--pages", type=int, default=4, help="Pages to read per website (default 4)")
    ap.add_argument("--no-hunter", action="store_true")
    ap.add_argument("--no-apollo", action="store_true")
    ap.add_argument("--only-with-contact", action="store_true", help="Keep only leads with an email or phone")
    ap.add_argument("--min-score", type=int, default=0)
    ap.add_argument("--exclude", nargs="*", default=[], help="Earlier .xlsx files: skip companies already in them")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    cats = list(CATEGORIES) if a.categories.strip().lower() == "all" else [c.strip() for c in a.categories.split(",") if c.strip()]
    opts = SearchOptions(
        locations=a.locations, categories=cats, use_osm=not a.no_osm, use_google=not a.no_google,
        radius_km=a.radius_km, max_leads=a.max, visit_websites=not a.no_websites, pages_per_site=a.pages,
        use_hunter=not a.no_hunter, use_apollo=not a.no_apollo, only_with_contact=a.only_with_contact,
        min_score=a.min_score, exclude_keys=known_keys_from_excel(a.exclude) if a.exclude else set(),
    )
    if not opts.google_key and opts.use_google:
        print("Tip: set GOOGLE_PLACES_API_KEY in .env to find many more companies.", file=sys.stderr)

    def progress(msg: str, frac: float) -> None:
        print(f"\r[{int(frac * 100):3d}%] {msg[:70]:<70}", end="", file=sys.stderr, flush=True)

    leads, warnings = run(opts, progress)
    print(file=sys.stderr)
    for w in warnings:
        print(f"Warning: {w}", file=sys.stderr)
    if not leads:
        print("No leads found.", file=sys.stderr)
        return 1

    slug = "_".join("".join(ch for ch in l.split(",")[0] if ch.isalnum()) for l in a.locations)[:40]
    out = Path(a.out or f"output/leads_{slug}_{datetime.now():%Y%m%d_%H%M}.xlsx")
    write_excel(leads, out, {"Locations": "; ".join(a.locations),
                             "Categories": ", ".join(CATEGORIES[c].label for c in cats)})
    if a.csv:
        write_csv(leads, out.with_suffix(".csv"))
    with_email = sum(1 for l in leads if l.emails)
    print(f"Saved {len(leads)} leads ({with_email} with email) to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
