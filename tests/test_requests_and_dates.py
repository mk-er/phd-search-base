"""The helpers that every job-site reader uses: web requests, plain text, dates and PhD titles. No network."""
import gzip
import http.client
import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import extract_start, fold, html_to_text, http_get, http_json, looks_like_phd, parse_date, show_start  # noqa: E402

URL = "https://example.org/jobs"


class RequestTests(reader_case.SiteCase):
    def answers(self, *pages):
        pages = iter(pages)
        self.answer(URL, lambda: next(pages))

    def test_a_short_failure_is_tried_again(self):
        for failure in (reader_case.http_error(503), urllib.error.URLError("no route"), TimeoutError("slow"), ConnectionResetError("closed")):
            with self.subTest(type(failure).__name__):
                self.requests.clear()
                self.answers(failure, "the page")
                self.assertEqual(http_get(URL), "the page")
                self.assertEqual(len(self.requests), 2)
        self.assertTrue(all(pause >= 2 for pause in self.pauses))

    def test_a_site_that_asks_to_wait_gets_the_time(self):
        for asked, pause in (("35", 35), ("900", 60), (None, 20)):
            busy = reader_case.http_error(429)
            if asked:
                busy.headers["Retry-After"] = asked
            self.pauses.clear()
            self.answers(busy, "the page")
            self.assertEqual(http_get(URL), "the page")
            self.assertEqual(self.pauses, [pause])

    def test_a_lasting_failure_names_the_address(self):
        self.answer(URL, lambda: reader_case.http_error(500))
        with self.assertRaisesRegex(RuntimeError, "GET failed for https://example.org/jobs: .*500"):
            http_get(URL)
        self.assertEqual(len(self.requests), 3)

    def test_a_missing_or_forbidden_page_is_not_asked_for_again(self):
        for code in (401, 403, 404, 410):
            self.requests.clear()
            self.answer(URL, reader_case.http_error(code))
            with self.assertRaisesRegex(RuntimeError, str(code)):
                http_get(URL)
            self.assertEqual(len(self.requests), 1, code)

    def test_a_page_that_breaks_off_is_an_error_and_no_short_page(self):
        broken = reader_case.Answer(b"")
        broken.read = lambda: (_ for _ in ()).throw(http.client.IncompleteRead(b"half a page", 500))
        self.answer(URL, lambda: broken)
        with self.assertRaises(Exception):
            http_get(URL)

    def test_compressed_pages_and_other_letters_are_decoded(self):
        self.answers(reader_case.Answer(gzip.compress("Søknadsfrist på LKT".encode("utf-8")), Content_Encoding="gzip"),
                     reader_case.Answer("Universität Zürich".encode("latin-1"), "text/html; charset=iso-8859-1"),
                     reader_case.Answer("Linköping".encode("utf-8"), "text/html"))
        self.assertEqual([http_get(URL) for _ in range(3)], ["Søknadsfrist på LKT", "Universität Zürich", "Linköping"])

    def test_json_and_forms(self):
        self.answer(URL, {"title": "Prüfung"})
        self.assertEqual(http_json(URL), {"title": "Prüfung"})
        http_get(URL, data=b"page=2")
        self.assertEqual(self.requests[-1], (URL, "page=2"))
        self.answer(URL, reader_case.MAINTENANCE)
        with self.assertRaises(ValueError):
            http_json(URL)


class TextTests(unittest.TestCase):
    def test_only_the_visible_text_stays_with_its_lines(self):
        page = ("<style>p{color:red}</style><h1>PhD&nbsp;position</h1><p>One &amp; two<br>three</p><script>var x = '<p>no</p>';</script>"
                "<!-- <b>hidden</b> --><ul><li>a</li><li>b</li></ul><svg><title>icon</title></svg>")
        self.assertEqual([line.strip() for line in html_to_text(page).splitlines()], ["PhD position", "One & two", "three", "a", "b"])

    def test_letters_are_compared_without_accents_and_capitals(self):
        for a, b in (("Müller", "MULLER"), ("Kovačić", "kovacic"), ("Öberg", "oberg"), ("København", "kobenhavn"), ("straße", "strasse")):
            self.assertEqual(fold(a), fold(b))
        self.assertEqual(fold(None), "")

    # A real mistake once: the letters ø, æ and ł are replaced before the text is put in small letters, so the capitals
    # Ø, Æ and Ł stay. "KØBENHAVN" is then not "København", and "øystein" does not find "Øystein".
    def test_capital_letters_with_a_stroke_are_replaced_too(self):
        for a, b in (("KØBENHAVN", "København"), ("Øystein", "øystein"), ("ÆRØ", "Ærø"), ("Łódź", "łódź")):
            self.assertEqual(fold(a), fold(b))


class DateTests(unittest.TestCase):
    TODAY = date(2026, 12, 28)

    def read(self, text):
        return parse_date(text, today=self.TODAY)

    def test_dates_in_the_languages_of_the_readers(self):
        for text, want in {
            "31 January 2027, 23:59 CET": "2027-01-31", "January 15, 2027": "2027-01-15", "Jan. 15th, 2027": "2027-01-15", "2027-01-05": "2027-01-05",
            "5.1.2027": "2027-01-05", "05/01/2027": "2027-01-05", "15-01-2027": "2027-01-15",
            "1. februar 2027": "2027-02-01", "den 11 maj 2027": "2027-05-11", "7 januari 2027": "2027-01-07", "3 maart 2027": "2027-03-03",
            "6. Oktober 2027": "2027-10-06", "10 décembre 2027": "2027-12-10", "1 août 2027": "2027-08-01", "23:59 on 15 January 2027": "2027-01-15",
        }.items():
            self.assertEqual(self.read(text), want, text)

    def test_dates_with_the_month_first(self):
        self.assertEqual(parse_date("03/04/2027", month_first=True), "2027-03-04")
        self.assertEqual((self.read("03/04/2027"), self.read("01/15/2027"), parse_date("15/01/2027", month_first=True)), ("2027-04-03", "2027-01-15", "2027-01-15"))

    def test_what_is_no_date_gives_none(self):
        for text in ("", None, "as soon as possible", "31.02.2027", "2027-13-01", "3 years", "week 5 2027", "40 hours"):
            self.assertIsNone(self.read(text), text)

    def test_a_date_without_a_year_is_the_next_one(self):
        self.assertEqual(self.read("Søk senest torsdag 31. desember"), "2026-12-31")
        self.assertEqual(self.read("28. desember"), "2026-12-28")  # today
        self.assertEqual(self.read("Søk senest fredag 15. januar"), "2027-01-15")

    # A real mistake once: "15th January 2027" and "1st of March 2027" are common in English adverts and are not read, so the
    # post gets no deadline. "January 15th, 2027" is read.
    def test_days_written_as_15th_are_read(self):
        for text, want in {"15th January 2027": "2027-01-15", "1st of March 2027": "2027-03-01", "1er février 2027": "2027-02-01"}.items():
            self.assertEqual(self.read(text), want, text)

    # A real mistake once: accents are removed from the text and not from the list of months, so "März" and "Jänner" are
    # never found. The start reader has the right list (_MONTHS_FOLDED).
    def test_german_months_with_an_umlaut_are_read(self):
        for text, want in {"bis 10. März 2027": "2027-03-10", "15. Jänner 2027": "2027-01-15"}.items():
            self.assertEqual(self.read(text), want, text)

    # A real mistake once: the list of months has "sep" and not "sept".
    def test_sept_is_september(self):
        self.assertEqual((self.read("1 Sept 2027"), self.read("Sept. 1, 2027")), ("2027-09-01", "2027-09-01"))

    # A real mistake once: German adverts of the University of Vienna write the start as "Besetzung ab: 15.01.2027".
    def test_the_start_of_a_german_vienna_advert_is_read(self):
        self.assertEqual(show_start(extract_start("Besetzung ab: 15.01.2027 | Stundenausmaß: 30,00")), "15 January 2027")


class TitleTests(unittest.TestCase):
    def test_phd_titles_in_the_languages_of_the_sites(self):
        for title in ("PhD position in robotics", "Ph.D. student", "Doctoral Researcher in physics", "Doktorand i datalogi", "Doktorandin (m/w/d)",
                      "Ph.d.-stipendiat i informatikk", "Promovendus wiskunde", "Doctoraatsbursaal", "Doctorant en chimie", "Early Stage Researcher (ESR 4)",
                      "Universitätsassistent*in (prae doc)", "Doctoral Candidates (DC1-DC10)", "DPhil in statistics", "Funded studentship: optimisation", "Offre de thèse en chimie", "Thèse CIFRE", "Promotionsstelle in der Geologie", "Stelle zum Promovieren", "Contrato de doctorado en química",
                      "Dottorato di ricerca in fisica", "Bolsa de doutoramento", "Doktorant w projekcie", "Doktorské studium", "Väitöskirjatutkija", "Doktora öğrencisi"):
            self.assertTrue(looks_like_phd(title), title)

    def test_titles_of_other_posts(self):
        for title in ("Postdoctoral Fellow", "Post-doctoral researcher", "Associate Professor", "Research engineer", "Student assistant", "Lecturer in law", "Lecturer in health promotion", "Synthesis of polymers", "Hypothese", "Investigador posdoctoral",
                      "Pós-doutoramento em física", "Promotion manager"):
            self.assertFalse(looks_like_phd(title), title)

    def test_the_text_decides_when_the_title_is_vague(self):
        self.assertTrue(looks_like_phd("Research position", "The position leads to a PhD degree."))
        self.assertFalse(looks_like_phd("Postdoc in biology", "You hold a PhD degree."))
        self.assertFalse(looks_like_phd("Researcher", "x " * 1000 + "PhD"))  # only the beginning of the text counts


if __name__ == "__main__":
    unittest.main()
