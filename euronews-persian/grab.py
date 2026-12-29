"""Capture the Persian edition of Euronews for offline reading."""
import gzip
import hashlib
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import parse_qs, quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import certifi
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.assets import download
from shared.engine import capture as capture_site, run_cli

HOME = "https://parsi.euronews.com/"
DOMAINS = ("euronews.com",)
EXCLUDED = {"live", "video", "videos", "nocomment", "bulletin", "podcasts", "audio",
            "newsletters", "login", "account", "search", "follow-us", "messaging-apps"}
SECTIONS = {"news", "business", "earth", "culture", "health", "travel", "next", "sport",
            "programs", "profiles", "location", "tag", "special", "just-in", "baigani"}
ARTICLE = re.compile(r"/(?:[\w-]+/)*\d{4}/\d{2}/\d{2}/[\w%-]+$")


def page_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.scheme not in ("https", "http") or url.netloc.lower() != "parsi.euronews.com":
        return None
    path = url.path.rstrip("/")
    if not path:
        return HOME
    parts = path.strip("/").split("/")
    if EXCLUDED.intersection(parts) or not all(re.fullmatch(r"[\w%-]+", p) for p in parts):
        return None
    if not ARTICLE.fullmatch(path) and parts[0] not in SECTIONS:
        return None
    page = parse_qs(url.query).get("p", [""])[0]
    suffix = "?p=" + page if re.fullmatch(r"[2-9]|[1-9]\d+", page) else ""
    return HOME + quote(path.lstrip("/"), safe="/%") + suffix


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


def remove_widgets(doc):
    for tag in doc.select(".c-article-share-comment,.c-article-share-comment-popup-overlay,"
                          ".c-article-share-comment-popup,.tc-image-live,.tc-dm-vertical-video-carousel,"
                          ".c-btn-live,.b-languages,.c-language-switcher,.c-social-share"):
        tag.decompose()


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.html or not doc.body or not doc.head:
        raise ValueError("incomplete HTML")
    if not doc.html.get("lang", "fa").lower().startswith("fa") or not doc.select_one("main,article,h1,h2"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    remove_widgets(doc)
    for tag in doc.select("footer,[role=contentinfo],.c-footer,.c-footer-search,.share-buttons,"
                          ".c-ad,.tc-advertising,.advertising,"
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
        parts = parsed.path.strip("/").lower().split("/")
        if parsed.hostname == "parsi.euronews.com" and EXCLUDED.intersection(parts):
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
    run_cli(capture, __doc__, "euronews.bpack")


