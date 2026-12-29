"""The Aalto University reader on pages saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub  # noqa: E402

WIND = "doctoral-researcher-in-physics-enhanced-machine-learning-for-floating-offshore-wind-digital-twins"
LIST = "aalto.fi/en/open-positions"


class AaltoTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "aalto_fi"

    def serve_site(self):
        # The site had four pages. Pages 2 and 3 answer with page 4 here, which holds no doctoral post.
        self.answer(LIST, self.saved("positions_page1.html"))
        for number in (1, 2, 3):
            self.answer(f"{LIST}?page={number}", self.saved("positions_page4.html"))
        self.answer(f"{LIST}/{WIND}", self.saved("advert.html"))

    def a_post(self):
        return Stub("aalto_fi", WIND, f"https://www.aalto.fi/en/open-positions/{WIND}",
                    "Doctoral Researcher in Physics-Enhanced Machine Learning for Floating Offshore Wind Digital Twins",
                    "Aalto University", "Otaniemi, Espoo")

    def test_doctoral_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual([p.title for p in posts.values()],
                         ["Doctoral Researcher in Physics-Enhanced Machine Learning for Floating Offshore Wind Digital Twins",
                          "Doctoral Researcher in Theoretical Quantum Materials"])  # no postdoc, no project controller
        p = posts[WIND]
        self.assertEqual((p.url, p.employer, p.location, p.deadline, p.extra["published"]),
                         (f"https://www.aalto.fi/en/open-positions/{WIND}", "Aalto University, School of Engineering", "Otaniemi, Espoo",
                          "2026-12-28", "2026-11-06"))

    def test_all_pages_are_read(self):
        page4 = self.saved("positions_page4.html")
        self.serve_site()
        self.answer(f"{LIST}?page=3", self.changed(page4, "Postdoctoral Researcher in Urban Economics", "Doctoral Researcher in Urban Economics"))
        self.assertIn("Doctoral Researcher in Urban Economics", [p.title for p in self.listed().values()])
        self.assertEqual([url.partition("?")[2] for url, _ in self.requests], ["", "page=1", "page=2", "page=3"])
        self.assertEqual(len(self.pauses), 3)  # the reader waits between two pages

    def test_the_advert_page_gives_text_deadline_and_department(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertTrue(post.text.startswith("Doctoral Researcher in Physics-Enhanced"))
        self.assertIn("Koopman operator theory", post.text)
        self.assertNotIn("URL copied!", post.text)
        self.assertEqual((post.deadline, post.employer), ("2026-12-28", "Aalto University, School of Engineering"))
        self.assertEqual((post.extra["job_category"], post.extra["department_mentioned"]),
                         ("Doctoral Researchers", "Department of Energy and Mechanical Engineering"))

    def test_renamed_items_and_links_are_reported(self):
        page = self.saved("positions_page1.html")
        for old, new in (("aalto-listing__item--vacancy", "aalto-listing__item--job"), ('class="aalto-listing__link"', 'class="link"')):
            with self.subTest(old):
                self.serve_site()
                self.answer(LIST, self.changed(page, old, new))
                self.assert_listing_fails("no positions found" if "item" in old else "has no link")

    def test_a_later_page_without_positions_is_reported(self):
        self.serve_site()
        self.answer(f"{LIST}?page=2", "<html><body>Under maintenance</body></html>")
        self.assert_listing_fails("although the first page names it")

    # A real mistake once: without the page numbers, the reader takes the first page for the whole list and reports no
    # error. The list is sorted by closing date, so new posts are on the later pages, and all of them would be missed.
    def test_a_full_first_page_without_page_numbers_is_reported(self):
        self.serve_site()
        page = re.sub(r'<nav class="aalto-pager".*?</nav>', "", self.saved("positions_page1.html"), flags=re.S)
        one = re.search(r'<div class="aalto-listing__section">.*?(?=<div class="aalto-listing__section">)', page, re.S)[0]
        self.answer(LIST, page.replace(one, one * 8))  # 12 positions, a full page
        self.assertEqual(len(self.reader._parse_items(page.replace(one, one * 8))), 12)
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
