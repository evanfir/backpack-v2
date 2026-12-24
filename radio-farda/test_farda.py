import unittest

from grab import HOME, filename, page_url


class RadioFardaRouteTests(unittest.TestCase):
    def test_home_alias_and_sections(self):
        self.assertEqual(filename(page_url(HOME, "/p/2831.html")), "index.html")
        self.assertEqual(page_url(HOME, "/z/23398"), HOME + "z/23398")

    def test_broadcasts_and_other_editions_are_not_crawled(self):
        for path in ("/live", "/live/audio/1", "/radio-programs", "/p/3021.html",
                     "/schedule/radio.html#live-now", "https://www.rferl.org/"):
            with self.subTest(path=path):
                self.assertIsNone(page_url(HOME, path))
