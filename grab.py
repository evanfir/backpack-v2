"""Capture BBC Persian as a static offline .bpack (ZIP)."""
import argparse
import hashlib
import os
import re
import ssl
import sys
import time
from collections import deque
from assets import Assets, download
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from zipfile import ZIP_DEFLATED, ZipFile

import certifi
from bs4 import BeautifulSoup

HOME = "https://www.bbc.com/persian"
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


def capture(output, depth, limit, delay, loader=fetch, asset_loader=download):
    queue = deque([(HOME, 0)])
    seen = {HOME}
    files = {}
    failed = 0
    count = 0
    with TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory)
        assets = Assets(stage, asset_loader)
        while queue and (limit is None or count < limit):
            url, level = queue.popleft()
            if url in files:
                continue
            try:
                if count or failed:
                    time.sleep(delay)
                final, raw = loader(url)
                if final in files:
                    files[url] = files[final]
                    continue
                html, links = flatten(raw, final, assets)
            except (ValueError, HTTPError, URLError, OSError) as exc:
                if url == HOME:
                    raise RuntimeError(f"homepage capture failed: {exc}") from exc
                print(f"Skipped {url}: {exc}", file=sys.stderr)
                failed += 1
                continue
            name = filename(HOME if url == HOME else final)
            files[url] = files[final] = name
            (stage / name).write_text(html, encoding="utf-8")
            count += 1
            print(f"[depth {level}] {url}", flush=True)
            if level < depth:
                for link in links:
                    if link not in seen:
                        seen.add(link)
                        queue.append((link, level + 1))

        archive = stage / "capture.zip"
        destinations = {filename(url): name for url, name in files.items()}
        with ZipFile(archive, "w", ZIP_DEFLATED) as pack:
            for asset in assets.directory.iterdir():
                pack.write(asset, "assets/" + asset.name)
            for name in sorted(set(files.values())):
                doc = BeautifulSoup((stage / name).read_text(encoding="utf-8"), "html.parser")
                for anchor in doc.select("a[href]"):
                    target, sep, fragment = anchor["href"].partition("#")
                    if target in destinations:
                        anchor["href"] = destinations[target] + sep + fragment
                    else:
                        del anchor["href"]
                pack.writestr(name, str(doc))
        os.replace(archive, output)
    return count, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth", type=int, choices=range(4), default=3)
    parser.add_argument("--max-pages", type=int, help="optional limit including the homepage")
    parser.add_argument("--output", type=Path, default=Path("bbcpersian.bpack"))
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be positive")
    try:
        count, failed = capture(args.output, args.depth, args.max_pages, 0.5)
    except (RuntimeError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Saved {count} pages to {args.output}; {failed} failed.")


if __name__ == "__main__":
    main()
