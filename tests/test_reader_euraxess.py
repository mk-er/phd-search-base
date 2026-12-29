"""The EURAXESS reader on pages saved on 28 December 2026. No network. On that day
EURAXESS ignored the search filters when GitHub's servers asked, and answered a home computer."""
import re
import sys
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, looks_like_phd, show_start  # noqa: E402

SEARCH = "euraxess.ec.europa.eu/jobs/search?"


class EuraxessTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "euraxess"

    def a_post(self):
        return Stub("euraxess", "490425", "https://euraxess.ec.europa.eu/jobs/490425", "University assistant without doctorate (m/f/d)",
                    "Department of Civil Law", "Foreign Private Law and Private International Law", "2027-01-13")

    def test_phd_offers_are_listed_with_their_details(self):
        self.answer(SEARCH, self.saved("search.html"))
        posts = self.listed()
        # Not the offer in Italy for every career stage, and not the postdoc that is tagged as R1.
        self.assertEqual(sorted(posts), ["490425", "490440", "490441"])
        p = posts["490440"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD-candidate in Translational Prostate Cancer Biology", "https://euraxess.ec.europa.eu/jobs/490440", "Maastro",
                          "Maastricht", "2027-02-22"))
        self.assertFalse(looks_like_phd(posts["490441"].title))  # kept because R1 is its only career stage
        self.assertTrue(self.reader.LOOSE_PHD_FILTER)  # so the engine checks the advert's text as well

    def test_the_search_asks_for_the_watched_countries_and_the_first_career_stage(self):
        query = [value for _, value in parse_qsl(urlsplit(self.reader.search_url(2)).query)]
        self.assertEqual(sum(v.startswith("job_country:") for v in query), len(self.reader.COUNTRIES))  # nothing uses the reader here
        region = lambda country: {"status": "watched", "country": country, "universities": [{"readers": ["euraxess"]}]}
        with reader_case.mock.patch.object(self.reader, "read_records", return_value={"a": region("Spain"), "b": {**region("Norway"), "status": "found"}}):
            self.assertEqual(self.reader.search_url(0).count("job_country"), 1)
            self.assertIn("job_country%3A788", self.reader.search_url(0))
        with reader_case.mock.patch.object(self.reader, "read_records", return_value={"a": region("Atlantis")}):
            with self.assertRaisesRegex(RuntimeError, "no number for Atlantis"):
                self.reader.list_posts()
        self.assertIn("job_research_profile:447", query)
        self.assertEqual(query[-1], "2")
        self.assertNotIn("page=", self.reader.search_url(0))

    def test_reading_stops_at_offers_that_are_two_weeks_old(self):
        card = self.saved("search.html").split('<article class="ecl-content-item">')[1]
        posted = re.search(r"Posted on:\s*([^<]+)", card)[1]
        page = lambda first, day: "".join('<article class="ecl-content-item">' + card.replace("490440", str(first + n)).replace(posted, day) for n in range(10))
        self.answer(SEARCH, page(100, "25 December 2026"))
        self.answer(SEARCH, page(200, "10 December 2026"), also="&page=1")
        self.assertEqual(len(self.listed()), 10)
        self.assertEqual(len(self.requests), 2)
        self.use(reader_case.mock.patch.object(self.reader, "date", reader_case.fixed_date(date(2026, 12, 20))))
        self.answer(SEARCH, page(300, "1 December 2026"), also="&page=2")
        self.assertEqual(len(self.listed()), 20)  # a week earlier, the second page was still new

    def test_the_first_pages_are_kept_when_the_site_stops_answering(self):
        # A real mistake once: "too many requests" on the eleventh page, and all offers of the first ten were lost.
        card = self.saved("search.html").split('<article class="ecl-content-item">')[1]
        self.answer(SEARCH, "".join('<article class="ecl-content-item">' + card.replace("490440", str(100 + n)) for n in range(10)))
        self.answer(SEARCH, lambda: reader_case.http_error(429), also="&page=1")
        self.assertEqual(len(self.listed()), 10)
        self.assertRegex(self.reader.LAST_RUN_NOTES[0], "only the first 1 pages could be read.*429")
        self.answer(SEARCH, "", also="&page=1")
        self.listed()
        self.assertEqual(self.reader.LAST_RUN_NOTES, [])

    def test_the_offer_corrects_employer_and_city(self):
        self.answer("euraxess.ec.europa.eu/jobs/490425", self.saved("advert_490425.html"))
        post = self.reader.fetch_detail(self.a_post())
        self.assertEqual((post.employer, post.location, post.deadline),
                         ("University of Graz, Department of Civil Law, Foreign Private Law and Private International Law", "Graz", "2027-01-13"))
        self.assertIn("Writing a dissertation at the University of Graz", post.text)
        self.assertEqual(show_start(extract_start(post.text)), "1 February 2027")

    def test_changes_of_the_page_are_reported(self):
        page = self.saved("search.html")
        for name, changed, reason in (
                ("no cards", page.replace("ecl-content-item", "card"), "no result cards"),
                ("no date", page.replace("Posted on:", "Published:"), "without id, title or date"),
                ("country filter ignored", re.sub("Netherlands|Austria|Sweden|Italy", "Atlantis", page), "no offer in the selected countries"),
                ("career filter ignored", page.replace("First Stage Researcher (R1)", "Established Researcher (R3)"), "mostly non-R1")):
            with self.subTest(name):
                self.answer(SEARCH, changed)
                self.assert_listing_fails(reason)


if __name__ == "__main__":
    unittest.main()
