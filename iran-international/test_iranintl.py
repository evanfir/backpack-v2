import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename


class IranIntlTests(unittest.TestCase):
    def test_streamed_article_and_offline_routes(self):
        story = HOME + "202612242422"
        image = "https://i.iranintl.com/photo.jpg"
        pages = {
            HOME: '<a href="/202612242422">خبر</a><a href="/en/story">English</a>'
                  '<a href="/live">پخش زنده</a><footer><a href="/footer-only">footer</a></footer>',
            story: '<!--$?--><template id="B:0"></template><p>Loading</p><!--/$-->'
                   '<div hidden id="S:0"><template id="P:1"></template></div>'
                   '<div hidden id="S:1"><article><h1>عنوان</h1><p>متن خبر</p>'
                   f'<picture><source srcset="/other.jpg"><img src="{image}"></picture>'
                   '<a href="/">خانه</a></article></div>',
        }

        def page(url):
            raw = '<html lang="fa" dir="rtl"><head></head><body><main>' + pages[url] + '</main></body></html>'
            return url, raw

        def asset(url):
            self.assertEqual(url, image)
            return url, "image/jpeg", b"picture"

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, page, asset), (2, 0))
            with ZipFile(output) as pack:
                home = BeautifulSoup(pack.read("index.html"), "html.parser")
                article = BeautifulSoup(pack.read(filename(story)).decode(), "html.parser")
                self.assertEqual([a["href"] for a in home.select("a[href]")], [filename(story)])
                self.assertEqual(article.select_one("main article p").string, "متن خبر")
                self.assertFalse(article.select("[hidden], template, source"))
                self.assertNotIn("Loading", article.get_text())
                self.assertEqual(article.a["href"], "index.html")
                self.assertEqual(pack.read(article.img["src"]), b"picture")
