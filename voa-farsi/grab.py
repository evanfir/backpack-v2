"""Capture the Persian edition of VOA for offline reading."""
import gzip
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

HOME = "https://ir.voanews.com/"
DOMAINS = ("ir.voanews.com", "gdb.voanews.com")
PAGE_PATH = re.compile(r"/(?:a/(?:[^/]+/)?\d+\.html|p/\d+\.html|z/\d+|[\w-]+)")
EXCLUDED_PATHS = {"/voa-radio-broadcast", "/voa-tv-satellite-frequencies", "/newsletter",
                  "/s", "/navigation/allsites", "/programs/tv", "/p/6980.html"}


def page_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("http", "https") or url.netloc.lower() != "ir.voanews.com":
        return None
    path = url.path.rstrip("/")
    if not path:
        return HOME
    if path in EXCLUDED_PATHS or not PAGE_PATH.fullmatch(path):
        return None
    return HOME + quote(path.lstrip("/"), safe="/%")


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
    request = Request(url, headers={"User-Agent": "Backpack-Offline-Capture/1.0", "Accept-Encoding": "gzip"})
    with build_opener(PageRedirect(), HTTPSHandler(context=context)).open(request, timeout=60) as resp:
        if resp.headers.get_content_type() != "text/html":
            raise ValueError("not HTML")
        data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        return resp.url, data.decode("utf-8-sig")


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.select_one("main, #content, [role=main]") or not doc.html or not doc.html.get("lang", "").lower().startswith("fa"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    # Use the publisher's no-JS image, not its tiny lazy-loading placeholder.
    for fallback in doc.select("noscript.nojs-img"):
        photo = fallback.find("img", src=True)
        if photo:
            lazy = fallback.find_next_sibling("img")
            if lazy:
                lazy.decompose()
            fallback.replace_with(photo.extract())
    for heading in doc.select(".media-block-wrap > .section-head"):
        if heading.get_text(strip=True) in {"پخش زنده یوتیوب", "خبرنامه"}:
            heading.parent.decompose()
    for tag in doc.select("footer, [role=contentinfo], .foot, .footer-toolbar, .live-b-drop, "
                          ".content-sharing, .article-share, .share--box, .externalMedia, .menu-pnl__item--social, "
                          ".js-social-btn, .share, .share-menu, .newsletter, .media-player, "
                          "script, iframe, object, embed, video, audio, source, track, canvas, form, "
                          "base, template, noscript, meta[http-equiv]"):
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
        if parsed.path.rstrip("/") in EXCLUDED_PATHS or parsed.path.startswith(("/live/", "/schedule/")):
            anchor.decompose()
            continue
        target = page_url(url if href.startswith("#") else base, href)
        if target:
            links.append(target)
            anchor["href"] = filename(target) + ("#" + parsed.fragment if parsed.fragment else "")
    assets.localize(doc, base)
    for placeholder in doc.select("img"):
        if not placeholder.get("src") and not placeholder.get("alt"):
            placeholder.decompose()
    # Capture stories before menus at the same depth, especially in small previews.
    links.sort(key=lambda link: not urlsplit(link).path.startswith("/a/"))
    return str(doc), links


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    return capture_site(output, depth, limit, delay, loader, asset_loader, home=HOME,
                        filename=filename, flatten=flatten, domains=DOMAINS)


if __name__ == "__main__":
    run_cli(capture, __doc__, "voafarsi.bpack")

