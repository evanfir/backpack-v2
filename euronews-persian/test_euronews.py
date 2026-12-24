import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename


class EuronewsTests(unittest.TestCase):
    def test_persian_story_section_and_exclusions(self):
        story = HOME + "2026/12/24/example"
        section = HOME + "news/europe"
        pages = {
            HOME: '<a href="/news/europe">اروپا</a><a href="/live">پخش زنده</a>'
                  '<div class="b-languages"><a href="https://fr.euronews.com/">Français</a></div>',
            section: '<a href="/2026/12/24/example">خبر</a>',
            story: '<img src="https://images.euronews.com/photo.jpg"><video src="/clip.mp4"></video>'
                   '<a href="/">خانه</a><footer>footer</footer>',
        }
        def page(url):
            return url, '<html lang="fa" dir="rtl"><head></head><body><main>' + pages[url] + '</main></body></html>'

        def asset(url):
            self.assertEqual(url, "https://images.euronews.com/photo.jpg")
            return url, "image/jpeg", b"fixture"

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, page, asset), (3, 0))
            with ZipFile(output) as pack:
                home, news, article = (BeautifulSoup(pack.read(filename(url)).decode(), "html.parser")
                                       for url in (HOME, section, story))
                self.assertEqual([a["href"] for a in home.select("a[href]")], [filename(section)])
                self.assertEqual(news.a["href"], filename(story))
                self.assertEqual(article.a["href"], "index.html")
                self.assertFalse(article.select("footer,video"))
                self.assertEqual(pack.read(article.img["src"]), b"fixture")
