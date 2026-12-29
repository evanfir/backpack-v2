"""Capture the Persian edition of VOA for offline reading."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.engine import run_cli
from shared.persian_news import PersianNewsSite

HOME = "https://ir.voanews.com/"
DOMAINS = ("ir.voanews.com", "gdb.voanews.com")
EXCLUDED_PATHS = {"/voa-radio-broadcast", "/voa-tv-satellite-frequencies", "/newsletter",
                  "/s", "/navigation/allsites", "/programs/tv", "/p/6980.html"}

site = PersianNewsSite(HOME, DOMAINS, EXCLUDED_PATHS, compact=True)
page_url = site.page_url
filename = site.filename
fetch = site.fetch
flatten = site.flatten
capture = site.capture


if __name__ == "__main__":
    run_cli(capture, __doc__, "voafarsi.bpack")
