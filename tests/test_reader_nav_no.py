"""The NAV reader (Norway) on pages saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

OSLO, SLUG, TAX = "3d5b9711-d046-451c-ac25-de1962a25f77", "60179539-0dfd-40a9-90a1-dce8b0bbb652", "71437230-f86b-4ad5-b997-d9d1a0c6e64f"
PAGE = "https://arbeidsplassen.nav.no/stillinger/stilling/"


class NavTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "nav_no"

    def serve_site(self, phd=None, stipendiat=None):
        self.answer("/stillinger?q=PhD&from=0", phd or self.saved("search_phd.html"))
        self.answer("/stillinger?q=stipendiat&from=0", stipendiat or self.saved("search_stipendiat.html"))
        self.answer(f"/stillinger/stilling/{OSLO}", self.saved("advert.html"))

    def a_post(self):
        return Stub("nav_no", OSLO, PAGE + OSLO, "PhD-fellowship", "University of Oslo", "Oslo", "2027-01-11")

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        p = posts[SLUG]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD Candidate in Adaptive Anti-Slug Control", PAGE + SLUG,
                          "NTNU - Norwegian University of Science and Technology", "Trondheim", "2027-01-17"))
        self.assertEqual((posts[OSLO].title, posts[OSLO].deadline), ("PhD-fellowship", "2027-01-11"))
        titles = sorted(p.title for p in posts.values())
        self.assertIn('Ph.d.-stipendiat i informatikk innan "Spatial Computing using Tile-Centric AI Accelerators"', titles)  # Norwegian title
        self.assertEqual(len(self.requests), 2)  # both searches; a page with fewer than 25 posts is the last one

    def test_postdocs_and_professors_are_left_out(self):
        self.serve_site()
        shown = self.saved("search_phd.html")
        self.assertIn("Postdoctoral Research Fellow in Economics", shown)
        self.assertIn("Associate Professor in underwater acoustics", shown)
        for title in (p.title for p in self.listed().values()):
            self.assertNotRegex(title, "Postdoctoral|Professor")

    # A real mistake once: the reader reads only the heading of a card. NAV shows the job title on a line below it. This
    # real post has the heading "Vil du forske på skatterett?" and below it "Stipendiat i skatterett" (a PhD post).
    def test_a_phd_post_with_an_advertising_heading_is_listed(self):
        self.serve_site()
        self.assertIn("Stipendiat i skatterett", self.saved("search_phd.html"))
        self.assertIn(TAX, self.listed())

    def test_every_page_of_a_long_result_is_read(self):
        # 25 cards fill a page, so the reader must ask for the next one.
        card = self.saved("search_phd.html").split("<article ")[2]
        page = lambda numbers, announced=30: f"<span>{announced} treff</span>" + "".join("<article " + card.replace(SLUG, f"{n:08d}-0000-0000-0000-000000000000") for n in numbers)
        self.answer("q=PhD&from=0", page(range(25)))
        self.answer("q=PhD&from=25", page(range(25, 30)))
        self.answer("q=stipendiat&from=0", page(range(3), 3))
        self.assertEqual(len(self.listed()), 30)
        self.assertEqual(len(self.requests), 3)
        self.assertGreaterEqual(len(self.pauses), 2)  # the reader waits between two requests

    def test_a_list_that_is_shorter_than_announced_is_an_error(self):
        self.serve_site(phd=self.changed(self.saved("search_phd.html"), "<span>5 treff</span>", "<span>60 treff</span>"))
        self.assert_listing_fails("announces 60 posts")

    def test_wordings_of_the_deadline(self):
        day = lambda text: self.reader._deadline(text, self.TODAY)
        for text, want in {"Søk senest mandag 11. januar": "2027-01-11", "Søk senest torsdag 31. desember": "2026-12-31",
                           "Søk senest i dag": "2026-12-28", "Søk senest i morgen": "2026-12-29", "Søk senest i overmorgen": "2026-12-30",
                           "Snarest": None, "Løpende": None}.items():
            self.assertEqual(day(text), want, text)

    def test_the_advert_page_gives_the_text_without_the_page_around_it(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertTrue(post.text.startswith("Om jobben"))
        self.assertIn("The Depression Research Initiative (DRIVE)", post.text)
        self.assertNotIn("Annonsedata", post.text)
        self.assertEqual(post.deadline, "2027-01-11")  # the listing's deadline stays when the text gives none
        self.assertEqual(show_start(extract_start(post.text)), "spring 2027")

    def test_a_deadline_in_the_text_wins(self):
        self.answer(f"/stillinger/stilling/{OSLO}", "<main>Om jobben <p>Application deadline: 5 February 2027</p> Annonsedata</main>")
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-02-05")

    def test_renamed_links_on_the_search_page_are_reported(self):
        renamed = lambda name: self.changed(self.saved(name), "/stillinger/stilling/", "/jobs/ad/")
        self.serve_site(renamed("search_phd.html"), renamed("search_stipendiat.html"))
        self.assert_listing_fails()

    # A real mistake once: the reader checks for the word "treff" to notice a page without cards, but the word is on every
    # page ("Laster treffliste"). So a search that breaks alone is not reported, and its posts are missing.
    def test_one_search_without_cards_is_reported(self):
        self.serve_site(phd=self.changed(self.saved("search_phd.html"), "/stillinger/stilling/", "/jobs/ad/"))
        self.assert_listing_fails()

    # A real mistake once: the reader takes any page as the advert. The watch then marks the post as read, although the
    # text was never seen, and the post is lost.
    def test_an_advert_that_cannot_be_read_is_reported(self):
        super().test_an_advert_that_cannot_be_read_is_reported()


if __name__ == "__main__":
    unittest.main()
