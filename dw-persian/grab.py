"""Capture DW Persian for offline reading."""
import gzip
import hashlib
import json
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import unquote, quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import certifi
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.assets import download
from shared.engine import capture as capture_site, run_cli

HOME = "https://www.dw.com/fa-ir/"
DOMAINS = ("dw.com",)
HOSTS = {"www.dw.com", "dw.com"}
ARTICLE = re.compile(r"/a-\d+$")


def page_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("https", "http") or url.netloc.lower() not in HOSTS:
        return None
    path = url.path.rstrip("/")
    if path == "/fa-ir" or (path.startswith("/fa-ir/") and path.endswith("/s-9993")):
        return HOME
    if not path.startswith("/fa-ir/"):
        return None
    if not re.search(r"/(?:a|s|t|g|live)-\d+$", path) and path != "/fa-ir/headlines-fa-ir":
        return None
    return "https://www.dw.com" + quote(path, safe="/%")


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


def restore_photos(doc):
    # Inline article figures expose a URL template directly on the placeholder.
    for img in doc.select("img[data-url]"):
        if not img.get("src") and "${formatId}" in img["data-url"]:
            img["src"] = img["data-url"].replace("${formatId}", "604")
            img["style"] = "height:auto;max-height:none;max-width:100%"
    by_title = {}
    by_page = {}

    def visit(value):
        if isinstance(value, dict):
            if value.get("__typename") == "Image" and value.get("staticUrl"):
                by_title.setdefault(value.get("name"), set()).add(value["staticUrl"])
            image = value.get("mainContentImage") or {}
            if value.get("namedUrl") and isinstance(image, dict) and image.get("staticUrl"):
                by_page[unquote(value["namedUrl"])] = image["staticUrl"]
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    for script in doc.find_all("script"):
        assignment = re.match(r"\s*window\.__APP_STATE__\s*=\s*", script.string or "")
        if assignment:
            state, _ = json.JSONDecoder().raw_decode(script.string[assignment.end():])
            visit(state)
    for img in doc.select("img.hq-img"):
        link = img.find_parent("a", href=True)
        template = by_page.get(unquote(urlsplit(link["href"]).path)) if link else None
        candidates = by_title.get(img.get("alt"), set())
        if not template and len(candidates) == 1:
            template = next(iter(candidates))
        if template:
            img["src"] = template.replace("${formatId}", "604")
            img["style"] = "opacity:1;visibility:visible"


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.html or not doc.body or not doc.head:
        raise ValueError("incomplete HTML")
    if not doc.html.get("lang", "fa").lower().startswith("fa") or not doc.select_one("main,article,h1,h2"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    restore_photos(doc)
    for tag in doc.select("img.lq-img,button,.dw-player,.language-hint,footer,[role=contentinfo],.footer,.social-links,.social-icons,.share-buttons,"
                          ".newsletter,.language-switcher,script,iframe,object,embed,video,audio,source,"
                          "track,canvas,form,base,template,noscript,meta[http-equiv]"):
        tag.decompose()
    for img in doc.select("img[data-original], img[data-lazy-src]"):
        img["data-src"] = img.get("data-src") or img.get("data-original") or img["data-lazy-src"]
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
        path = parsed.path.rstrip("/")
        if parsed.hostname in HOSTS and (not path.startswith("/fa-ir") or re.search(r"/(?:av|video|audio)-\d+$", path)):
            anchor.decompose()
            continue
        target = page_url(url if href.startswith("#") else base, href)
        if target:
            links.append(target)
            anchor["href"] = filename(target) + ("#" + parsed.fragment if parsed.fragment else "")
    assets.localize(doc, base)
    # Capture stories before menus at the same depth, especially in small previews.
    links.sort(key=lambda link: not ARTICLE.search(urlsplit(link).path))
    return str(doc), links


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    return capture_site(output, depth, limit, delay, loader, asset_loader, home=HOME,
                        filename=filename, flatten=flatten, domains=DOMAINS, compact=True)


if __name__ == "__main__":
    run_cli(capture, __doc__, "dw-persian.bpack")


