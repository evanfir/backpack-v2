"""Capture the Persian edition of Radio Zamaneh for offline reading."""
import hashlib
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import certifi
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.assets import download
from shared.engine import capture as capture_site, run_cli

HOME = "https://www.radiozamaneh.com/"
DOMAINS = ("radiozamaneh.com", "zamaneh.media")
# Numeric WordPress articles, Persian sections, tags and paginated listing pages.
PAGE_PATH = re.compile(r"/(?:[0-9]+|(?:section|tag|author)/[^/.]+(?:/page/\d+)?|page/\d+)/?")
EDITORIAL_PATHS = {"/labor-rights", "/hagh-e-zendegi", "/tribun", "/opinion-panel",
                   "/censorship-circumvention-checklist", "/about", "/contact"}


def page_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("https", "http") or url.netloc not in ("www.radiozamaneh.com", "radiozamaneh.com"):
        return None
    if url.path in ("", "/"):
        return HOME if not url.query else None
    path = url.path.rstrip("/")
    if path == "/section/audio" or not (PAGE_PATH.fullmatch(path) or path in EDITORIAL_PATHS):
        return None
    return HOME + quote(url.path.strip("/"), safe="/%") + "/"


def filename(url):
    if url == HOME:
        return "index.html"
    return "page-" + hashlib.sha256(url.encode()).hexdigest()[:20] + ".html"


class PageRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not page_url(req.full_url, newurl):
            raise ValueError("redirect outside the Persian edition")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    context = ssl.create_default_context(cafile=certifi.where())
    request = Request(url, headers={"User-Agent": "Backpack-Offline-Capture/1.0"})
    with build_opener(PageRedirect(), HTTPSHandler(context=context)).open(request, timeout=30) as resp:
        if resp.headers.get_content_type() != "text/html":
            raise ValueError("not HTML")
        return resp.url, resp.read().decode("utf-8-sig")


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.main or not doc.html or not doc.html.get("lang", "").lower().startswith("fa"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    for tag in doc.select("footer,.app-footer,.mobile-navigation__footer,.social-links,.newsletter-subscribe,"
                          ".post__social-share,#share-instructions,.modal,.settings-menu,.desktop-navigation__search,"

                          ".newsletter-subscribe-trigger,.share-links,.share-buttons,script,iframe,object,"
                          "embed,video,audio,source,track,canvas,form,base,template,noscript,meta[http-equiv]"):
        tag.decompose()
    policy = doc.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy",
        "content": "default-src 'none'; img-src 'self' file: data:; style-src 'self' file: 'unsafe-inline'; font-src 'self' file: data:"})
    doc.head.insert(0, policy)
    links = []
    for tag in doc.find_all(True):
        for attr in list(tag.attrs):
            if attr.startswith("on") or attr in ("ping", "nonce"):
                del tag[attr]
    for anchor in doc.select("a[href]"):
        href = anchor.attrs.pop("href")
        parsed = urlsplit(urljoin(base, href))
        if (parsed.hostname == "en.radiozamaneh.com" or
                parsed.path.rstrip("/") in ("/shortwave-radio", "/section/audio", "/live", "/newsletter")):
            anchor.decompose()
            continue
        target = page_url(url if href.startswith("#") else base, href)
        if target:
            links.append(target)
            anchor["href"] = filename(target) + ("#" + parsed.fragment if parsed.fragment else "")
    assets.localize(doc, base)
    # Capture stories before menus at the same depth, especially in small previews.
    links.sort(key=lambda link: not urlsplit(link).path.strip("/").isdigit())
    return str(doc), links


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    return capture_site(output, depth, limit, delay, loader, asset_loader, home=HOME,
                        filename=filename, flatten=flatten, domains=DOMAINS, compact=True)


if __name__ == "__main__":
    run_cli(capture, __doc__, "radiozamaneh.bpack")
