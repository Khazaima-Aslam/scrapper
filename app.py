"""Open the LeadFinder web app in your browser:  python app.py  [--port 8765] [--no-browser]"""

import argparse

from dotenv import load_dotenv

from leadfinder.server import serve

if __name__ == "__main__":
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    serve(port=a.port, open_browser=not a.no_browser)
