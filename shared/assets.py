"""Localize static assets from the configured site and its CDNs."""
import base64
import hashlib
from io import BytesIO
import mimetypes
import re
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urldefrag, urljoin, urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

import certifi

CSS_URL = re.compile(r"""url\(\s*(?:(["'])(.*?)\1|([^)]*))\s*\)""", re.I | re.S)
CSS_IMPORT = re.compile(r"""(@import\s+)(["'])([^"']+)\2""", re.I)


def download(url):
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    # urllib needs an ASCII request target; media filenames can contain Farsi.
    request = Request(quote(url, safe=":/?%&=+@!$'()*,;~-._"),
                      headers={"User-Agent": "Backpack-Offline-Capture/1.0"})
    with build_opener(HTTPSHandler(context=context)).open(request, timeout=25) as response:
        return response.url, response.headers.get_content_type(), response.read()


def compact_photo(data):
    """Keep small photos untouched and never enlarge the downloaded file."""
    if len(data) <= 4 * 1024:
        return data
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(data)) as source:
            if (source.format not in ("JPEG", "WEBP", "PNG") or getattr(source, "is_animated", False)
                    or (source.format != "PNG" and source.mode not in ("RGB", "L"))
                    or source.width * source.height > 32_000_000):
                return data
            photo = ImageOps.exif_transpose(source)
            output = BytesIO()
            if source.format == "PNG":
                # Logos and text graphics benefit from lossless optimization.
                photo.save(output, "PNG", optimize=True)
            else:
                photo.thumbnail((800, 1000), Image.Resampling.LANCZOS)
                photo.save(output, source.format, quality=55, optimize=True,
                           icc_profile=source.info.get("icc_profile") or b"")
            result = output.getvalue()
            return result if len(result) < len(data) else data
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return data


def responsive_photo(img):
    """Select one publisher-provided photo near the expected display width."""
    raw = img.get("data-srcset") or img.get("srcset") or ""
    if "data:" in raw:
        return None
    sizes = []
    for candidate in raw.split(","):
        parts = candidate.split()
        if len(parts) == 2 and re.fullmatch(r"[1-9][0-9]{0,5}w", parts[1]):
            sizes.append((int(parts[1][:-1]), parts[0]))
    if not sizes:
        return None
    width = img.get("width", "")
    target = min(960, max(320, int(width))) if re.fullmatch(r"[0-9]{1,5}", width) else 800
    sizes.sort()
    return next((url for size, url in sizes if size >= target), sizes[-1][1])


class Assets:
    def __init__(self, stage, loader, domains, *, compact=False):
        self.compact = compact
        self.directory = stage / "assets"
        self.directory.mkdir()
        self.loader = loader
        self.domains = domains
        self.names = {}

    def save(self, url):
        if url in self.names:
            return self.names[url]
        host = urlsplit(url).hostname or ""
        if urlsplit(url).scheme != "https" or not any(
            host == domain or host.endswith("." + domain)
            for domain in self.domains
        ):
            return ""
        self.names[url] = ""
        try:
            final, mime, data = self.loader(url)
            if mime.startswith(("video/", "audio/")) or mime == "text/html":
                raise ValueError("not a static page asset")
            ext = mimetypes.guess_extension(mime) or Path(urlsplit(final).path).suffix
            name = hashlib.sha256(url.encode()).hexdigest()[:24] + ext
            if self.compact and mime in ("image/jpeg", "image/webp", "image/png"):
                data = compact_photo(data)
            self.names[url] = name
            if mime == "text/css" or ext == ".css":
                data = self.css(data.decode("utf-8-sig"), final, prefix="").encode()
            (self.directory / name).write_bytes(data)
            return name
        except (ValueError, OSError) as exc:
            print(f"Skipped asset {url}: {exc}", file=sys.stderr)
            self.names[url] = ""
            return ""

    def ref(self, base, value, prefix="assets/"):
        if value.startswith(("data:", "#")):
            return value
        url, fragment = urldefrag(urljoin(base, value))
        name = self.save(url)
        return prefix + name + ("#" + fragment if fragment else "") if name else ""

    def css(self, css, base, prefix="assets/"):
        def replace(match):
            value = (match[2] or match[3] or "").strip()
            if value.startswith("data:"):
                return match[0]
            local = self.ref(base, value, prefix) if value else ""
            # file:// origins can block even sibling files for fonts and SVG masks.
            name, fragment = urldefrag(local.removeprefix(prefix))
            if name.endswith((".svg", ".woff", ".woff2", ".ttf", ".otf")):
                data = (self.directory / name).read_bytes()
                mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                local = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
                if fragment:
                    local += "#" + fragment
            return 'url("' + local + '")'
        css = CSS_URL.sub(replace, css)
        return CSS_IMPORT.sub(lambda m: m[1] + '"' + self.ref(base, m[3], prefix) + '"', css)

    def localize(self, doc, base):
        if self.compact and doc.head and not doc.head.select_one('meta[name="viewport" i]'):
            doc.head.append(doc.new_tag("meta", attrs={"name": "viewport",
                "content": "width=device-width, initial-scale=1"}))

        images = {}
        for img in doc.select("img"):
            if img.get("width") in ("1", "1px") and img.get("height") in ("1", "1px"):
                img.decompose()
                continue
            # One local rendition per image instead of every viewport variant.
            src = img.get("data-src") or img.get("src")
            if not src:
                candidates = (img.get("srcset") or "").split(",")
                src = candidates[-1].strip().split()[0] if candidates[-1].strip() else ""
            fallback = src
            if self.compact:
                src = responsive_photo(img) or src
            if src:
                images.setdefault(urljoin(base, src), []).append((img, fallback if src != fallback else None))
            for key in ("sizes", "srcset", "crossorigin", "loading", "data-src", "data-srcset"):
                img.attrs.pop(key, None)
        urls = list(images)
        # Unique image keys only; recursive CSS localization happens after this pool.
        with ThreadPoolExecutor(max_workers=6) as pool:
            for url, local in zip(urls, pool.map(lambda url: self.ref(base, url), urls)):
                for img, fallback in images[url]:
                    resolved = local or (self.ref(base, fallback) if fallback else "")
                    if resolved:
                        img["src"] = resolved
                    else:
                        img.attrs.pop("src", None)
        for link in doc.select("link"):
            if "stylesheet" not in link.get("rel", []) or not link.get("href"):
                link.decompose()
                continue
            path = self.ref(base, link["href"])
            if path:
                link["href"] = path
                for key in ("integrity", "crossorigin"):
                    link.attrs.pop(key, None)
            else:
                link.decompose()
        for style in doc.select("style"):
            style.string = self.css(style.get_text(), base)
        for tag in doc.select("[style]"):
            tag["style"] = self.css(tag["style"], base)
        for tag in doc.select("use, image"):
            for key in ("href", "xlink:href"):
                if tag.get(key):
                    tag[key] = self.ref(base, tag[key])
