import json
import unittest

from bs4 import BeautifulSoup
from grab import HOME, page_url, restore_photos


class DWPersianTests(unittest.TestCase):
    def test_persian_routes(self):
        self.assertEqual(page_url(HOME, "/fa-ir/دویچه-وله/s-9993"), HOME)
        self.assertEqual(page_url(HOME, "/fa-ir/news/live-42#update"), HOME + "news/live-42")
        self.assertIsNone(page_url(HOME, "/fa-ir/player/video-42"))
        self.assertIsNone(page_url(HOME, "/en/news/a-42"))

    def test_lazy_photo_uses_linked_story_not_an_ambiguous_caption(self):
        records = [
            {"namedUrl": f"/fa-ir/report/a-{i}", "mainContentImage":
             {"__typename": "Image", "name": "آرشیو",
              "staticUrl": "https://static.dw.com/image/%d_${formatId}.jpg" % i}}
            for i in [1, 2]
        ]
        doc = BeautifulSoup('<a href="/fa-ir/report/a-2"><img class="hq-img" alt="آرشیو"></a>'
                            '<script>window.__APP_STATE__=' + json.dumps(records) + ';</script>',
                            "html.parser")
        restore_photos(doc)
        self.assertEqual(doc.img["src"], "https://static.dw.com/image/2_604.jpg")
