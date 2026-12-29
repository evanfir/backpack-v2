import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup

from grab import Assets, HOME, capture, filename, flatten


class CaptureTests(unittest.TestCase):
    def test_staged_page_uses_local_links_before_packaging(self):
        target = HOME + "/articles/story"
        raw = f'<main><a href="{target}#part">story</a><a href="https://example.org">other</a></main>'
        with tempfile.TemporaryDirectory() as directory:
            html, targets = flatten(raw, HOME, Assets(Path(directory)))
        doc = BeautifulSoup(html, "html.parser")
        self.assertEqual(targets, [target])
        self.assertEqual([a.get("href") for a in doc.find_all("a")],
                         [filename(target) + "#part", None])

    def test_original_styles_and_dependencies(self):
        raw = """<html dir="rtl"><head><link rel="stylesheet" href="/style.css"></head>
            <body><header>BBC</header><main class="grid"><img src="/photo.webp">
            <img src="/photo.webp"><video src="/live.mp4"></video></main></body></html>"""
        resources = {
            "/style.css": ("text/css", b'.grid{background:image-set(url("photo.webp") 1x)}'),
            "/photo.webp": ("image/webp", b"picture"),
        }
        calls = []

        def asset(url):
            calls.append(url)
            return (url, *resources[url.removeprefix("https://www.bbc.com")])

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.bpack"
            capture(path, 0, None, 0, lambda url: (url, raw), asset)
            with ZipFile(path) as archive:
                doc = BeautifulSoup(archive.read("index.html"), "html.parser")
                self.assertIsNotNone(doc.select_one("header + main.grid"))
                self.assertIsNone(doc.video)
                self.assertEqual(archive.read(doc.img["src"]), b"picture")
                css = archive.read(doc.link["href"]).decode()
                self.assertIn(Path(doc.img["src"]).name, css)
                self.assertCountEqual(calls, ["https://www.bbc.com" + p for p in resources])

    def test_three_hops_and_offline_links(self):
        urls = [HOME] + [HOME + f"/articles/a{i}" for i in range(1, 5)]
        calls = []

        def load(url):
            calls.append(url)
            child = urls[urls.index(url) + 1]
            return url, f"""<main><a href="{child}">next</a><a href="{HOME}">home</a>
                <img src="https://ichef.bbci.co.uk/image.webp"><video src="clip.mp4"></video><script>alert(1)</script>
                <figure><figcaption>توضیح</figcaption></figure></main>"""

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.bpack"
            capture(path, 3, None, 0, load, lambda url: (url, "image/webp", b"fixture"))
            self.assertEqual(calls, urls[:4])
            with ZipFile(path) as archive:
                for level, url in enumerate(calls):
                    doc = BeautifulSoup(archive.read(filename(url)), "html.parser", from_encoding="utf-8")
                    self.assertFalse(doc.select("video, script"))
                    self.assertEqual(archive.read(doc.img["src"]), b"fixture")
                    self.assertEqual(doc.figcaption.string, "توضیح")
                    expected = filename(urls[level + 1]) if level < 3 else None
                    self.assertEqual(doc.a.get("href"), expected)
                    for link in doc.select("[href]"):
                        self.assertIn(link["href"], archive.namelist())

    def test_compact_photo_and_mobile_viewport(self):
        from io import BytesIO
        from PIL import Image

        source = BytesIO()
        Image.effect_noise((1800, 1000), 45).convert("RGB").save(source, "JPEG", quality=95)
        original = source.getvalue()
        raw = """<html><head></head><body><main><figure>
            <img alt="عکس" src="/original.jpg" srcset="/small.jpg 320w, /medium.jpg 800w, /large.jpg 1800w">
            <figcaption>شرح عکس</figcaption></figure></main></body></html>"""
        calls = []

        def asset(url):
            calls.append(url)
            return url, "image/jpeg", original

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.bpack"
            capture(path, 0, None, 0, lambda url: (url, raw), asset)
            with ZipFile(path) as archive:
                doc = BeautifulSoup(archive.read("index.html").decode(), "html.parser")
                self.assertEqual(doc.img["alt"], "عکس")
                self.assertEqual(doc.figcaption.string, "شرح عکس")
                self.assertEqual(len(doc.select('meta[name="viewport"]')), 1)
                self.assertEqual(calls, ["https://www.bbc.com/medium.jpg"])
                photo = archive.read(doc.img["src"])
                self.assertLess(len(photo), len(original))
                with Image.open(BytesIO(photo)) as decoded:
                    self.assertEqual(decoded.width, 1200)
