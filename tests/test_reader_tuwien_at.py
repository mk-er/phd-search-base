"""The TU Wien reader on pages saved on 29 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST, ADVERT = "https://jobs.tuwien.ac.at/Jobs", "https://jobs.tuwien.ac.at/Job/274937"


class TuWienTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "tuwien_at"

    def serve_site(self):
        self.answer(LIST, self.saved("jobs.html"))
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "tuwien_at", "source_id": "274937", "url": ADVERT, "title": "University Assistant Prae-Doc (all genders)",
                       "employer": "TU Wien", "location": "Vienna", **changes})

    def test_prae_doc_and_project_posts_are_listed(self):
        self.serve_site()
        posts = self.listed()
        # No postdoc and no student job. 274734 is a project post, and the text of its advert decides later.
        self.assertEqual(sorted(posts), ["273092", "274330", "274734", "274937"])
        p = posts["274937"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("University Assistant Prae-Doc (all genders), Institute of Computer Engineering", ADVERT,
                          "TU Wien, Institute of Computer Engineering", "Vienna", "2027-02-04"))
        self.assertEqual(p.extra["hours"], "40 hours/week | limited to 4 years")
        self.assertEqual(posts["274330"].employer, "TU Wien, Institut für Strömungsmechanik und Wärmeübertragung")
        self.assertIsNone(posts["273092"].deadline)  # "ON HOLD" in place of a date

    def test_the_advert_is_read(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertIn("Machine Learning for Cyber-Physical-Human Systems", post.text)
        self.assertEqual(show_start(extract_start(post.text)), "March 2027")

    def test_a_changed_list_is_an_error(self):
        for old, new, words in (('"RegionsViewModel"', '"Regions"', "no list of jobs"), ('"TotalJobsCount":6', '"TotalJobsCount":60', "announces 60 jobs and lists 6"),
                                ('"Location":', '"Place":', "no number, title or institute")):
            with self.subTest(old):
                self.answer(LIST, self.changed(self.saved("jobs.html"), old, new))
                self.assert_listing_fails(words)


if __name__ == "__main__":
    unittest.main()
