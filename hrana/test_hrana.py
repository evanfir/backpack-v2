import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename, page_url


class HranaTests(unittest.TestCase):
    def test_wordpress_urls(self):
        self.assertEqual(page_url(HOME, "/?p=546045/"), HOME + "?p=546045")
        self.assertEqual(page_url(HOME, "/category/labor/page/2/"), HOME + "category/labor/page/2/")
        self.assertIsNone(page_url(HOME, "/en/feed"))
        self.assertIsNone(page_url(HOME, "https://www.en-hrana.org/article/"))

    def test_slider_photo_and_local_article(self):
        story = HOME + "2026/hranews/a-abcd1234/"
        pages = {
            HOME: f'<div class="psacp-post-img-bg" data-src="/photo.jpg"><h2 class="psacp-post-title">'
                  f'<a href="{story}">خبر</a></h2></div><footer>footer</footer>',
            story: '<article><p>متن خبر</p><a href="/">خانه</a></article>',
        }
        def page(url):
            return url, '<html lang="fa-IR" dir="rtl"><head></head><body><main>' + pages[url] + '</main></body></html>'

        def asset(url):
            self.assertEqual(url, HOME + "photo.jpg")
            return url, "image/jpeg", b"fixture"

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, page, asset), (2, 0))
            with ZipFile(output) as pack:
                home = BeautifulSoup(pack.read("index.html").decode(), "html.parser")
                self.assertEqual(home.a["href"], filename(story))
                self.assertIsNone(home.footer)
                self.assertIn("scroll-snap-type", str(home.head))
                photo = next(name for name in pack.namelist() if name.startswith("assets/"))
                self.assertIn(photo, home.div["style"])
                self.assertEqual(pack.read(photo), b"fixture")
