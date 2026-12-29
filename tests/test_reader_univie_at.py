"""The University of Vienna reader on pages saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST = "jobs.univie.ac.at/go/Praedoc/8877001/"
ENGLISH, GERMAN = "https://jobs.univie.ac.at/job/University-assistant-predoctoral/1452464233/", "https://jobs.univie.ac.at/job/Praedoc/1452464133/"


class ViennaTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "univie_at"

    def serve_site(self):
        self.answer(LIST, self.saved("praedoc.html"))
        self.answer("/1452464233/", self.saved("advert_en.html"))
        self.answer("/1452464133/", self.saved("advert_de.html"))

    def a_post(self, url=ENGLISH, **changes):
        return Stub(**{"source": "univie_at", "source_id": url.split("/")[-2], "url": url, "title": "University assistant predoctoral",
                       "employer": "University of Vienna", "location": "Vienna", **changes})

    def test_posts_are_listed_once_for_both_languages(self):
        self.serve_site()
        posts = self.listed()
        # Six rows: two German-English pairs (Law, Social Sciences) and two posts with an English advert only.
        self.assertEqual(sorted(posts), ["1452464233", "1465916433", "1467180433", "1468237533"])
        p = posts["1452464233"]
        self.assertEqual((p.title, p.employer, p.location, p.extra["twin_id"], p.extra["posted"]),
                         ("University assistant predoctoral", "University of Vienna, Faculty of Law", "Vienna", "1452464133", "2026-12-26"))
        self.assertTrue(p.url.startswith("https://jobs.univie.ac.at/job/") and p.url.endswith("/1452464233/"))
        self.assertNotIn("twin_id", posts["1468237533"].extra)

    def test_a_german_advert_without_an_english_one_stays(self):
        page = self.saved("praedoc.html")
        rows = re.findall(r'<tr class="data-row">.*?</tr>', page, re.S)
        self.answer(LIST, page.replace(next(r for r in rows if "/1465916433/" in r), "").replace("bis 6 von 6", "bis 5 von 5"))
        self.assertIn("1465916333", self.listed())

    def test_all_pages_are_read(self):
        page = self.saved("praedoc.html")
        row = re.search(r'<tr class="data-row">.*?</tr>', page, re.S)[0]
        many = lambda numbers: f'<table aria-label="Ergebnisse 1 bis 25 von 30">' + "".join(row.replace("1452464133", str(2000000000 + 10000 * n)) for n in numbers)
        self.answer(LIST, many(range(25)))
        self.answer(LIST + "25/", many(range(25, 30)))
        self.assertEqual(len(self.listed()), 30)

    def test_the_english_advert_writes_the_month_first(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertIn("International Corporate and Commercial law", post.text)
        self.assertNotIn("The end of the page", post.text)
        self.assertEqual((post.deadline, post.extra["job_id"]), ("2026-12-31", "6387"))
        self.assertTrue(self.reader.MONTH_FIRST_DATES)
        self.assertEqual(show_start(extract_start(post.text, month_first=True)), "15 January 2027")
        self.assertEqual(self.reader._deadline("<strong>Application deadline:</strong> 01/12/2027"), "2027-01-12")  # not 1 December

    def test_the_german_advert_writes_the_day_first(self):
        self.serve_site()
        self.assertEqual(self.reader.fetch_detail(self.a_post(GERMAN)).deadline, "2026-12-31")
        self.assertEqual(self.reader._deadline("<strong>Bewerbungsfrist:</strong> 12.01.2027"), "2027-01-12")

    def test_the_date_in_the_page_head_is_the_fallback(self):
        page = re.sub(r"<p><strong>Application deadline:.*?</p>", "", self.saved("advert_en.html"), flags=re.S)
        self.assertNotIn("Application deadline", page)
        self.answer("/1452464233/", page)
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2026-12-31")

    def test_changes_of_the_page_are_reported(self):
        page = self.saved("praedoc.html")
        for old, new in (('class="jobTitle-link"', 'class="title"'), ('class="data-row"', 'class="row"')):
            with self.subTest(old):
                self.answer(LIST, self.changed(page, old, new))
                self.assert_listing_fails()

    # A real mistake once: the page says how many posts there are. When it shows fewer than 25 per page, the reader takes
    # the first page for the last one and reports no error.
    def test_fewer_posts_than_the_page_announces_are_reported(self):
        self.answer(LIST, self.changed(self.saved("praedoc.html"), "Ergebnisse 1 bis 6 von 6", "Ergebnisse 1 bis 6 von 26"))
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
