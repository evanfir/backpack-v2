import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename


class VOACaptureTests(unittest.TestCase):
    def test_links_lazy_photo_and_broadcast_filter(self):
        story = HOME + "a/news/12345.html"
        image = "https://gdb.voanews.com/photo.jpg"
        pages = {
            HOME: f'<a href="{story}#report">خبر</a><a href="/live/video/86">TV</a>'
                  f'<noscript class="nojs-img"><img src="{image}"></noscript><img data-src="/tiny.jpg">'
                  '<aside class="content-sharing"><a href="/p/123.html">share</a></aside>',
            story: '<h1 id="report">گزارش</h1><a href="/">خانه</a><video src="/live.mp4"></video>',
        }

        def load(url):
            return url, '<html lang="fa" dir="rtl"><head></head><body><main>' + pages[url] + '</main></body></html>'

        def asset(url):
            self.assertEqual(url, image)
            return url, "image/jpeg", b"fixture"

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, load, asset), (2, 0))
            with ZipFile(output) as pack:
                home = BeautifulSoup(pack.read("index.html"), "html.parser")
                article = BeautifulSoup(pack.read(filename(story)), "html.parser")
                self.assertEqual([a["href"] for a in home.select("a[href]")], [filename(story) + "#report"])
                self.assertEqual(pack.read(home.img["src"]), b"fixture")
                self.assertEqual(article.a["href"], "index.html")
                self.assertFalse(article.select("video, script"))
