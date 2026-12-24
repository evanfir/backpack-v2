import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from grab import HOME, capture, filename


class ZamanehCaptureTests(unittest.TestCase):
    def test_persian_articles_and_relative_assets(self):
        article = HOME + "123456/"
        raw = {
            HOME: '<base href="./"><a href="123456">خبر</a><a href="shortwave-radio">پخش</a>'
                  '<footer><a href="987654">footer</a></footer>',
            article: '<base href="../"><img src="assets/photo.jpg"><a href="">خانه</a>'
                     '<audio src="live.mp3"></audio><div class="social-links">social</div>',
        }
        def page(url):
            return url, '<html lang="fa-IR"><head></head><body><main>' + raw[url] + '</main></body></html>'

        def asset(url):
            self.assertEqual(url, HOME + "assets/photo.jpg")
            return url, "image/jpeg", b"photo"

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "edition.bpack"
            self.assertEqual(capture(output, 3, None, 0, page, asset), (2, 0))
            with ZipFile(output) as pack:
                home = BeautifulSoup(pack.read("index.html"), "html.parser")
                story = BeautifulSoup(pack.read(filename(article)), "html.parser")
                self.assertEqual([a["href"] for a in home.select("a[href]")], [filename(article)])
                self.assertEqual(story.a["href"], "index.html")
                self.assertFalse(story.select("audio,.social-links"))
                self.assertEqual(pack.read(story.img["src"]), b"photo")
