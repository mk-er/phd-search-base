"""The University of Göttingen reader on answers saved on 29 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, looks_like_phd, show_start  # noqa: E402

LIST, ADVERT = "uni-goettingen.de/api/v1/get/vacancies?lang=en", "uni-goettingen.de/api/v1/get/vacancies/76778"


class GoettingenTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "uni_goettingen_de"

    def serve_site(self, **changes):
        self.answer(LIST, {**self.saved_json("list.json"), **changes})
        self.answer(ADVERT, self.saved_json("advert.json"))

    def a_post(self, **changes):
        return Stub(**{"source": "uni_goettingen_de", "source_id": "76778", "url": "https://" + ADVERT, "title": "Research assistant",
                       "employer": "University of Göttingen", "location": "Göttingen", "extra": {"pay_grade": "13 TV-L"}, **changes})

    def advert(self, **changes):
        self.answer(ADVERT, {**self.saved_json("advert.json"), **changes})
        return self.reader.fetch_detail(self.a_post())

    def test_posts_that_can_lead_to_a_doctorate_are_listed(self):
        self.serve_site()
        posts = self.listed()
        # Not the post-doc, the permanent lecturer, the developer of the administration, and the technician (grade 9a).
        self.assertEqual(sorted(posts), ["2848", "3441", "76778", "76839"])
        p = posts["76839"]
        self.assertEqual((p.title, p.employer, p.location, p.deadline, p.url),
                         ("Research assistant (all genders welcome)", "University of Göttingen, Mathematisches Institut", "Göttingen", "2027-01-29",
                          "https://www.uni-goettingen.de/en/644546.html?details=76839"))
        self.assertEqual(posts["3441"].employer, "Max Planck Institute for Multidisciplinary Sciences")  # not the university
        self.assertTrue(self.reader.LOOSE_PHD_FILTER)

    def test_the_advert_gives_text_deadline_and_start(self):
        post = self.advert()
        self.assertTrue(post.text.startswith(self.reader.YES))
        self.assertIn("silicon isotope", post.text)
        self.assertEqual(post.deadline, "2027-01-03")
        # The English text says "Starting date is 3/1/2027", which is 1 March.
        self.assertEqual(show_start(extract_start(post.text, month_first=self.reader.MONTH_FIRST_DATES)), "1 March 2027")
        self.assertIsNone(self.advert(ApplicationDeadline="31.12.9999").deadline)

    def test_a_post_without_a_doctorate_is_no_phd_post(self):
        long = "Sie arbeiten in einem Projekt über Wälder. " * 10
        plain = {"DescriptionEng": "", "ApplicationTextEng": "", "ApplicationText": ""}
        for text, phd in {long: False, long + "Die Möglichkeit zur Promotion besteht.": True, long + "You can pursue a PhD.": True,
                          long + "Voraussetzung ist eine abgeschlossene Promotion.": False}.items():
            post = self.advert(**plain, Description=text)
            self.assertEqual(post.text.startswith(self.reader.YES), phd, text[-60:])
            self.assertEqual(looks_like_phd(post.title, post.text), phd, text[-60:])

    def test_a_professorship_is_left_out_and_a_post_at_its_chair_is_kept(self):
        keep = lambda title: self.reader._keep(title, title, "13 TV-L", "befristet auf 3 Jahre")
        self.assertTrue(keep("wissenschaftliche*r Mitarbeiter*in an der Professur für Bodenkunde"))
        self.assertEqual([keep(title) for title in ("Professur für Bodenkunde", "Juniorprofessur (W1) für Physik", "W2-Professur für Chemie", "Professor of Law")], [False] * 4)

    def test_changes_of_the_site_are_reported(self):
        self.serve_site(rows=[])
        self.assert_listing_fails("no rows")
        self.serve_site(total=57)
        self.assert_listing_fails("announces 57 posts and holds 8")
        self.serve_site(rows=[{("name" if k == "titel" else k): v for k, v in row.items()} for row in self.saved_json("list.json")["rows"]])
        self.assert_listing_fails("has no titel")

    def test_an_advert_without_text_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "missing or too short"):
            self.advert(Description="", DescriptionEng="", ApplicationText="", ApplicationTextEng="")


if __name__ == "__main__":
    unittest.main()
