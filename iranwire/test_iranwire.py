import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename, page_url


class IranWireTests(unittest.TestCase):
    def test_persian_slug_pagination_and_offline_archive(self):
        category = HOME + "category/news-1/"
        path = "/fa/features/12345-خبر/"
        story = page_url(HOME, path)
        self.assertIn("%D8", story)
        self.assertEqual(page_url(category, "?page=2&utm_source=x"), category + "?page=2")
        self.assertIsNone(page_url(category, "/fa/category/shndr/"))
        pages = {
            HOME: '<a href="/fa/category/news-1/">اخبار</a><a href="/en/">English</a>'
                  '<a href="/fa/category/videos/">ویدیو</a><footer>footer</footer>',
            category: f'<a href="{path}#text">گزارش</a>',
            story: '<p id="text">متن گزارش</p><img data-lazy-src="/images/report.jpg">'
                   '<a href="/fa/">خانه</a><iframe src="/player"></iframe>',
        }

        def page(url):
            return url, ('<html lang="fa" dir="rtl"><head><link rel="stylesheet" href="/site.css">'
                         '</head><body><main>' + pages[url] + '</main></body></html>')

        def asset(url):
            data = {"/site.css": ("text/css", b"body{direction:rtl}"),
                    "/images/report.jpg": ("image/jpeg", b"photo")}
            return (url, *data[url.removeprefix("https://iranwire.com")])

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, page, asset), (3, 0))
            with ZipFile(output) as pack:
                home, section, article = (BeautifulSoup(pack.read(filename(url)).decode(), "html.parser")
                                          for url in (HOME, category, story))
                self.assertEqual([a["href"] for a in home.select("a[href]")], [filename(category)])
                self.assertEqual(section.a["href"], filename(story) + "#text")
                self.assertEqual(article.a["href"], "index.html")
                self.assertEqual(pack.read(article.img["src"]), b"photo")
                self.assertIn(article.link["href"], pack.namelist())
                self.assertFalse(article.iframe or home.footer)
