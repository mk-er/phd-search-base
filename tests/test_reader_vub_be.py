"""The Vrije Universiteit Brussel reader on pages saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

DUTCH = "https://jobs.vub.be/job/Jette-Doctoraatsbeurs-onderzoek-naar-de-neurologische-gevolgen-van-obesitas/1469009933/"
ENGLISH = "https://jobs.vub.be/job/Jette-PhD-Scholarship-on-the-neurological-consequences-of-obesity/1469009833/"


class BrusselsTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "vub_be"

    def serve_site(self):
        self.answer("/go/NL_ALL-JOBS/3776001/", self.saved("nl_all.html"))
        self.answer("/go/EN_ALL-JOBS/3775601/", self.saved("en_all.html"))
        self.answer("/go/NL_PHD/3776201/", self.saved("nl_phd.html"))
        self.answer("/go/EN_PHD/3775801/", self.saved("en_phd.html"))
        self.answer(DUTCH, self.saved("advert_nl.html"))
        self.answer(ENGLISH, self.saved("advert_en.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "vub_be", "source_id": "1469009933", "url": DUTCH, "title": "Doctoraatsbeurs", "employer": "Vrije Universiteit Brussel (VUB)",
                       "location": "Jette, BE (Brussels)", "extra": {"locale": "nl_NL"}, **changes})

    def test_phd_posts_are_listed_once_for_both_languages(self):
        self.serve_site()
        posts = self.listed()
        # 1469009833 and 1466808433 are the English versions of two Dutch adverts. No childcare worker, postdoc or professor.
        self.assertEqual(sorted(posts), ["1462947133", "1466792833", "1466793133", "1466808333", "1469009933"])
        p = posts["1469009933"]
        self.assertEqual((p.title, p.url, p.employer, p.location),
                         ("Doctoraatsbeurs: onderzoek naar de neurologische gevolgen van obesitas", DUTCH,
                          "Vrije Universiteit Brussel (VUB), Faculteit Geneeskunde en Farmacie", "Jette, BE (Brussels)"))
        self.assertEqual(p.extra["probable_english_version"]["id"], 1469009833)
        self.assertEqual((p.extra["phd_category"], posts["1466808333"].extra["phd_category"]), (False, True))

    def test_the_advert_is_read_in_english_with_the_dutch_text_below(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertEqual((post.title, post.url, post.deadline), ("PhD Scholarship on the neurological consequences of obesity", ENGLISH, "2027-02-28"))
        english, dutch = post.text.split("--- Nederlandstalige versie ---")
        self.assertIn("You hold a Master’s degree in Sciences", english)
        self.assertIn("ten laatste op", dutch)
        self.assertEqual(post.extra["nl_url"], DUTCH)
        self.assertEqual(show_start(extract_start(post.text)), "1 April 2027")

    def test_an_advert_in_one_language_is_read_as_it_is(self):
        self.answer(DUTCH, self.changed(self.saved("advert_nl.html"), 'lang="en-GB"', 'lang="fr-FR"'))
        post = self.reader.fetch_detail(self.a_post())
        self.assertEqual((post.title, post.url, post.deadline), ("Doctoraatsbeurs", DUTCH, "2027-02-28"))

    def test_the_closing_date_of_the_page_is_the_fallback(self):
        page = self.changed(self.saved("advert_nl.html"), "28-02-2027", "de sluitingsdatum")
        self.answer(DUTCH, self.changed(page, 'lang="en-GB"', 'lang="fr-FR"'))
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-02-28")
        self.assertEqual(self.reader._rmk_date("Wed Dec 02 23:00:00 UTC 2026"), "2026-12-02")

    def test_wordings_of_the_deadline(self):
        for text, want in {"apply, at the latest on 28/02/2027 , via": "2027-02-28", "Solliciteer uiterlijk op 15-01-2027": "2027-01-15",
                           "vóór 1 maart 2027": "2027-03-01", "Deadline: 31.01.2027": "2027-01-31", "voor onbepaalde duur": None}.items():
            self.assertEqual(self.reader._text_deadline(text), want, text)

    # A real mistake once: any date after "no later than", "before", "voor" or "uiterlijk" becomes the deadline, also the
    # date for the degree or the start, although the page gives the closing date in a field of its own.
    def test_a_date_for_the_degree_is_not_the_deadline(self):
        page = self.saved("advert_nl.html").replace("Je hebt ervaring met experimenteel onderzoek", "Je behaalt je masterdiploma vóór 01/09/2027")
        self.assertIn("masterdiploma vóór 01/09/2027", page)
        self.answer(DUTCH, self.changed(page, 'lang="en-GB"', 'lang="fr-FR"'))
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-02-28")

    def test_a_category_without_posts_shows_posts_of_other_categories_that_do_not_count(self):
        self.serve_site()
        self.assertIn('class="data-row"', self.saved("empty_category.html"))
        self.answer("/go/NL_PHD/3776201/", self.saved("empty_category.html"))
        self.assertEqual(self.reader._read_category("/go/NL_PHD/3776201/"), {})

    def test_a_long_category_is_read_to_the_end(self):
        page = self.saved("nl_all.html")
        first = self.changed(page, "<b>6</b></span>", "<b>8</b></span>")
        second = first.replace("1469009933", "1500000001").replace("995990201", "1500000002")
        self.answer("/go/NL_ALL-JOBS/3776001/", first)
        self.answer("/go/NL_ALL-JOBS/3776001/6/", second)
        self.assertEqual(len(self.reader._read_category("/go/NL_ALL-JOBS/3776001/")), 8)
        self.assertEqual(len(self.pauses), 1)

    def test_changes_of_the_pages_are_reported(self):
        for name, old, new, reason in (("renamed rows", 'class="data-row"', 'class="row"', "no postings in either language"),
                                       ("renamed links", 'class="jobTitle-link"', 'class="title"', "without a job link"),
                                       ("no counter and no rows", "", "", "neither result rows nor the result counter")):
            with self.subTest(name):
                self.serve_site()
                for key, file in (("/go/NL_ALL-JOBS/3776001/", "nl_all.html"), ("/go/EN_ALL-JOBS/3775601/", "en_all.html"),
                                  ("/go/NL_PHD/3776201/", "nl_phd.html"), ("/go/EN_PHD/3775801/", "en_phd.html")):
                    self.answer(key, self.changed(self.saved(file), old, new) if old else reader_case.MAINTENANCE)
                self.assert_listing_fails(reason)

    # A real mistake once: the link is taken from the page without turning "&amp;" back into "&". So the link in the table
    # differs from the one in the browser, and a link that a deep search copied does not match it.
    def test_links_with_special_characters_are_decoded(self):
        self.serve_site()
        self.assertNotIn("&amp;", self.listed()["1462947133"].url)


if __name__ == "__main__":
    unittest.main()
