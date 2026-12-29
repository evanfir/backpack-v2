"""Capture the Persian edition of HRANA for offline reading."""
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

HOME = "https://www.hra-news.org/"
DOMAINS = ("hra-news.org",)
HOSTS = {"www.hra-news.org", "hra-news.org"}
SECTIONS = {"category", "tag", "page", "all_posts", "articles", "bank", "interviews",
            "letters", "library", "periodical", "periodical-reports", "publications", "reports",
            "statements", "about", "contact"}
ARTICLE = re.compile(r"/\d{4}/[\w-]+/[\w%-]+/?$")
OFFLINE_LAYOUT = (".psacp-post-slider-wrap.owl-carousel{display:flex!important;overflow-x:auto;"
                  "scroll-snap-type:x mandatory}.psacp-post-slide{flex:0 0 100%;scroll-snap-align:start}"
                  ".tab-content,.tab2-content{display:block!important}")


def page_url(base, href):
    url = urlsplit(urljoin(base, href.strip()))
    if url.scheme not in ("https", "http") or url.netloc.lower() not in HOSTS:
        return None
    path = url.path.strip("/")
    if not path:
        post = parse_qs(url.query).get("p", [""])[0].rstrip("/")
        if re.fullmatch(r"[1-9]\d*", post):
            return HOME + "?p=" + post
        return HOME if not url.query else None
    parts = path.split("/")
    if parts[0] not in SECTIONS and not ARTICLE.fullmatch("/" + path):
        return None
    if not all(re.fullmatch(r"[\w%-]+", part) for part in parts) or "feed" in parts:
        return None
    return HOME + quote(path, safe="/%") + "/"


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


def remove_english_feed(doc):
    for link in doc.select("a.rss-widget-feed"):
        if urlsplit(link.get("href", "")).path.rstrip("/") == "/en/feed":
            title = link.find_next_sibling("a")
            if title and "rss-widget-title" in title.get("class", []):
                title.decompose()
            link.decompose()


def flatten(raw, url, assets):
    doc = BeautifulSoup(raw, "html.parser")
    if not doc.html or not doc.body or not doc.head:
        raise ValueError("incomplete HTML")
    if not doc.html.get("lang", "fa").lower().startswith("fa") or not doc.select_one("main,article,h1,h2"):
        raise ValueError("no Persian main content")
    base = urljoin(url, doc.base["href"]) if doc.base and doc.base.has_attr("href") else url
    remove_english_feed(doc)
    # The original slider installs image backgrounds and reveals slides in JS.
    for block in doc.select(".psacp-post-img-bg[data-src]"):
        block["style"] = 'background-image:url("' + block.attrs.pop("data-src") + '");opacity:1'
    for widget in doc.select(".textwidget"):
        anchors = widget.select("a[href]")
        if anchors and all(urlsplit(a["href"]).hostname in
                           {"www.facebook.com", "twitter.com", "plus.google.com", "www.youtube.com"}
                           for a in anchors):
            previous = widget.previous_sibling
            if isinstance(previous, str) and previous.strip() == "شبکه های اجتماعی":
                previous.extract()
            widget.decompose()
    for tag in doc.select(".menu1 .ico,.flag,.addtoany_share_save_container,.a2a_kit,.hdwplayer,"
                          "footer,[role=contentinfo],.footer,.social-links,.social-icons,.share-buttons,"
                          ".newsletter,.language-switcher,script,iframe,object,embed,video,audio,source,"
                          "track,canvas,form,base,template,noscript,meta[http-equiv]"):
        tag.decompose()
    for img in doc.select("img[data-original], img[data-lazy-src]"):
        img["data-src"] = img.get("data-src") or img.get("data-original") or img["data-lazy-src"]
    layout = doc.new_tag("style")
    layout.string = OFFLINE_LAYOUT
    policy = doc.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy",
        "content": "default-src 'none'; img-src 'self' file: data:; style-src 'self' file: 'unsafe-inline'; font-src 'self' file: data:"})
    doc.head.insert(0, policy)
    links = [target for a in doc.select(".psacp-post-title a[href]")
             if (target := page_url(base, a["href"]))]
    for tag in doc.find_all(True):
        for attr in list(tag.attrs):
            if attr.startswith("on") or attr in ("ping", "nonce"):
                del tag[attr]
    for anchor in doc.select("a[href]"):
        href = anchor.attrs.pop("href")
        parsed = urlsplit(urljoin(base, href))
        if (parsed.hostname or "").removeprefix("www.") == "en-hrana.org" or (
            parsed.hostname in {"telegram.me", "t.me"} and anchor.find("img")
        ):
            anchor.decompose()
            continue
        target = page_url(url if href.startswith("#") else base, href)
        if target:
            links.append(target)
            anchor["href"] = filename(target) + ("#" + parsed.fragment if parsed.fragment else "")
    assets.localize(doc, base)
    doc.head.append(layout)
    # Capture stories before menus at the same depth, especially in small previews.
    links.sort(key=lambda link: not ARTICLE.search(urlsplit(link).path))
    return str(doc), links


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    return capture_site(output, depth, limit, delay, loader, asset_loader, home=HOME,
                        filename=filename, flatten=flatten, domains=DOMAINS, compact=True)


if __name__ == "__main__":
    run_cli(capture, __doc__, "hrana.bpack")
