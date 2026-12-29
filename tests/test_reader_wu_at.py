"""The WU Vienna reader on pages saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST = "jobs.wu.ac.at/stellenangebote.html"


class WuTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "wu_at"

    def a_post(self, number="2983"):
        return Stub("wu_at", number, f"https://jobs.wu.ac.at/x-j{number}.html", "Research and Teaching Associate", "WU Vienna", "Vienna")

    def advert(self, name):
        self.answer("jobs.wu.ac.at/x-j2983.html", self.saved(name))
        return self.reader.fetch_detail(self.a_post())

    def test_prae_doc_posts_are_listed_with_their_details(self):
        self.answer(LIST, self.saved("stellenangebote.html"))
        posts = self.listed()
        # Not the student assistants, the office, the tenure-track professor and the post doc.
        self.assertEqual({p.source_id: p.title for p in posts.values()},
                         {"2983": "2x Research and Teaching Associate", "2989": "2x wissenschaftliche*r Projektmitarbeiter*in (prae doc)",
                          "2977": "Research and Teaching Associate"})
        p = posts["2983"]
        self.assertEqual((p.url, p.employer), ("https://jobs.wu.ac.at/2x-Research-and-Teaching-Associate-eng-j2983.html",
                                               "WU Vienna, Institute for Responsibility and Sustainability in Global Business"))
        self.assertIn("1020 Vienna", p.location)

    def test_english_and_german_adverts_give_text_deadline_and_start(self):
        english = self.advert("advert_en.html")
        self.assertTrue(english.text.startswith("2x Research and Teaching Associate"))
        self.assertNotIn("The end of the page", english.text)
        self.assertEqual(english.deadline, "2027-01-06")  # "submit your application by January 6, 2027 (ID 2983)"
        german = self.advert("advert_de.html")
        self.assertEqual(german.deadline, "2027-01-06")  # "bewerben Sie sich bitte bis spätestens 06.01.2027"
        self.assertNotIn("deadline_basis", {**english.extra, **german.extra})  # both dates come from the sentence on applying
        self.assertEqual(show_start(extract_start(self.advert("advert_wrong_year.html").text)), "19 May 2027")

    def test_the_end_of_the_publication_is_the_fallback(self):
        page = re.sub(r"Then please submit your application by[^<]*", "", self.saved("advert_en.html"))
        self.assertNotIn("submit your application", page)
        self.answer("jobs.wu.ac.at/x-j2983.html", page)
        post = self.reader.fetch_detail(self.a_post())
        self.assertEqual((post.deadline, post.extra["deadline_basis"]), ("2027-01-06", "advert end date"))

    # A real mistake once, seen live on 28 December 2026: advert 2958 is published until 6 January 2027 and says "submit your
    # application by January 6, 2026", which is a typing mistake of WU. The reader believes the text, so the table shows
    # the open post as closed.
    def test_a_deadline_long_before_the_end_of_the_publication_is_not_believed(self):
        self.assertEqual(self.advert("advert_wrong_year.html").deadline, "2027-01-06")

    def test_changes_of_the_page_are_reported(self):
        page = self.saved("stellenangebote.html")
        for old, new, reason in (('id="joboffer_table_container"', 'id="jobs"', "container not found"),
                                 ('class="joboffer_container"', 'class="job"', "no job cards"),
                                 ("https://jobs.wu.ac.at/", "/", "without an advert link"),
                                 ('data-all-count="7"', 'data-all-count="120"', "paging is now needed")):
            with self.subTest(old):
                self.answer(LIST, self.changed(page, old, new))
                self.assert_listing_fails(reason)

    # A real mistake once: only the line with the career level says that a "Research and Teaching Associate" is a PhD post.
    # When that line changes its form, the reader drops these posts and reports no error.
    def test_cards_without_a_career_level_are_reported(self):
        self.answer(LIST, self.changed(self.saved("stellenangebote.html"), 'class="job_details_second"', 'class="job_level"'))
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
