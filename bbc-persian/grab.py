"""Capture BBC Persian as a static offline .bpack (ZIP)."""
import hashlib
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.engine import capture as capture_site, run_cli
from shared.assets import download, Assets as SiteAssets

import certifi
from bs4 import BeautifulSoup

HOME = "https://www.bbc.com/persian"
DOMAINS = ("bbc.com", "bbc.co.uk", "bbci.co.uk")
LIVE_TV_PATH = "/persian/watch/bbc_persian_tv/live"


def page_url(base, href):
    """Canonical crawl key. Keep BBC pagination, discard tracking and fragments."""
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("https", "http") or url.netloc.lower() not in (
        "bbc.com", "www.bbc.com", "bbc.co.uk", "www.bbc.co.uk"
    ):
        return None
    path = url.path.rstrip("/")
    if not re.fullmatch(r"/persian(?:/[a-zA-Z0-9_-]+)*", path):
        return None
    page = parse_qs(url.query).get("page", [""])[0]
    suffix = "?page=" + page if re.fullmatch(r"[1-9][0-9]*", page) and page != "1" else ""
    return "https://www.bbc.com" + path + suffix


class PersianRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = page_url(req.full_url, newurl)
        if not target or urlsplit(target).path == LIVE_TV_PATH:
            raise ValueError("redirect outside capture scope")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = Request(url, headers={"User-Agent": "Backpack-Offline-Capture/1.0"})
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    with build_opener(PersianRedirect(), HTTPSHandler(context=context)).open(request, timeout=25) as response:
        if response.headers.get_content_type() != "text/html":
            raise ValueError("not an HTML page")
        return page_url(url, response.url), response.read().decode("utf-8-sig")


def remove_language_and_newsletter_banners(doc):
    for banner in doc.select("[data-testid^='message-banner'], [data-e2e='podcast-promo']"):
        heading = banner.select_one("h2, #podcast-promo")
        if heading:
            title = "".join(heading.stripped_strings).replace("\u200c", "").replace(" ", "")
            if title in {"خبرنامه‌بی‌بی‌سی‌فارسی".replace("\u200c", ""), "اخباربهزبانهایدیگر"}:
                banner.decompose()


def flatten(raw, base, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.find("main"):
        raise ValueError("no main content")
    remove_language_and_newsletter_banners(doc)
    for tag in doc.select("script, iframe, template, object, embed, video, audio, source, track, "
                          "canvas, form, base, meta[http-equiv], noscript, footer, [role~='contentinfo'], "
                          "[data-testid='social-links'], [data-testid^='social-links-']"):
        tag.decompose()
    if doc.head:
        policy = doc.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy",
            "content": "default-src 'none'; img-src 'self' file: data:; style-src 'self' file: 'unsafe-inline'; font-src 'self' file: data:"})
        doc.head.insert(0, policy)
    for tag in doc.find_all(True):
        for key in list(tag.attrs):
            if key.startswith("on") or key in ("ping", "nonce", "background"):
                del tag[key]
    assets.localize(doc, base)
    targets = []
    for tag in doc.select("a[href]"):
        href = tag.attrs.pop("href")
        target = page_url(base, href)
        if target and urlsplit(target).path == LIVE_TV_PATH:
            tag.decompose()
            continue
        if target:
            fragment = urlsplit(href).fragment
            tag["href"] = filename(target) + ("#" + fragment if fragment else "")
            targets.append(target)
    return str(doc), targets


def filename(url):
    if url == HOME:
        return "index.html"
    path = urlsplit(url).path.strip("/").replace("/", "_")[:130]
    return f"{path}_{hashlib.sha256(url.encode()).hexdigest()[:16]}.html"


class Assets(SiteAssets):
    def __init__(self, stage, loader=download):
        super().__init__(stage, loader, DOMAINS, compact=True)


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    return capture_site(output, depth, limit, delay, loader, asset_loader, home=HOME,
                        filename=filename, flatten=flatten, domains=DOMAINS, compact=True)


if __name__ == "__main__":
    run_cli(capture, __doc__, "bbcpersian.bpack")
