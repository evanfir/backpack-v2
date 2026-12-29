"""Capture the Persian edition of Radio Farda for offline reading."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.engine import run_cli
from shared.persian_news import PersianNewsSite

HOME = "https://www.radiofarda.com/"
DOMAINS = ("www.radiofarda.com", "gdb.rferl.org")
EXCLUDED_PATHS = {"/live", "/radio-programs", "/radio/digitalaudio", "/farda-podcasts",
                  "/video-reports", "/p/3021.html", "/rssfeeds", "/s", "/navigation/allsites", "/newsletter"}

site = PersianNewsSite(HOME, DOMAINS, EXCLUDED_PATHS, home_aliases=("/p/2831.html",), compact=True)
page_url = site.page_url
filename = site.filename
fetch = site.fetch
flatten = site.flatten
capture = site.capture


if __name__ == "__main__":
    run_cli(capture, __doc__, "radiofarda.bpack")
