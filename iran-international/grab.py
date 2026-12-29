"""Capture the Persian edition of Iran International for offline reading."""
import gzip
import hashlib
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import certifi
from bs4 import BeautifulSoup, Comment

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.assets import download
from shared.engine import capture as capture_site, run_cli

HOME = "https://www.iranintl.com/"
DOMAINS = ("iranintl.com",)
EXCLUDED = {"en", "ar", "live", "video", "videos", "vod", "radio", "search", "map",
            "newsletter", "cookies", "podcast", "podcasts"}


def page_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("https", "http") or url.netloc.lower() not in ("www.iranintl.com", "iranintl.com"):
        return None
    path = url.path.strip("/")
    parts = path.split("/")
    if any(part.lower() in EXCLUDED for part in parts):
        return None
    if path and not re.fullmatch(r"(?:fa/(?:liveblog|author)/)?[\w%-]+", path):
        return None
    return HOME + quote(path, safe="/%")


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
    with build_opener(PageRedirect(), HTTPSHandler(context=context)).open(request, timeout=30) as resp:
        if resp.headers.get_content_type() != "text/html":
            raise ValueError("not HTML")
        data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        return resp.url, data.decode("utf-8-sig")


def place_streamed_content(doc):
    """Place Next.js HTML fragments at their placeholders without executing scripts."""
    for slot in doc.select("template[id^='P:'], template[id^='B:']"):
        if not slot.parent:
            continue
        kind, suffix = slot["id"].split(":", 1)
        segment = doc.find("div", id="S:" + suffix, hidden=True)
        if segment is None:
            continue
        if kind == "B":
            # Between the template and its closing boundary is the loading skeleton.
            nesting = 0
            fallback = []
            for node in slot.next_siblings:
                if isinstance(node, Comment):
                    if node == "/$":
                        if not nesting:
                            for placeholder in fallback:
                                placeholder.extract()
                            break
                        nesting -= 1
                    elif node in ("$", "$?", "$!"):
                        nesting += 1
                fallback.append(node)
        for child in list(segment.contents):
            slot.insert_before(child.extract())
        slot.decompose()
        segment.decompose()


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.main or not doc.html or not doc.html.get("lang", "").lower().startswith("fa"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    place_streamed_content(doc)
    for tag in doc.select("footer,[role=contentinfo],button,[class*='_LiveTVEmbed'],"
                          "[class*='_languageSwitcher'],[class*='_languageList'],[class*='_socialIcons'],"
                          "[class$='_share'],[class*='_newsletter'],script,iframe,object,embed,"
                          "video,audio,source,track,canvas,form,base,template,noscript,meta[http-equiv]"):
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
        if any(part in EXCLUDED for part in parsed.path.lower().split("/")):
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
    run_cli(capture, __doc__, "iranintl.bpack")

