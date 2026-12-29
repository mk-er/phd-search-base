"""The reader for the Swedish system Varbi on pages saved on 29 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub  # noqa: E402

ADVERT = "https://uu.varbi.com/en/what:job/jobID:991075/"


class VarbiTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "varbi_se"

    def serve_site(self):
        for code in ("uu", "kth", "su"):
            self.answer(f"https://{code}.varbi.com/en/", self.saved(f"{code}.html"))
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "varbi_se", "source_id": "uu-991075", "url": ADVERT, "title": "PhD position in Bayesian modelling of PET data",
                       "employer": "Uppsala University", "location": "Uppsala", **changes})

    def test_the_phd_posts_of_all_universities_are_listed(self):
        self.serve_site()
        posts = self.listed()
        # uu-1000025 is a postdoc and is left out. "Doktorand i nordiska språk" is a PhD post with a Swedish title.
        self.assertEqual(sorted(posts), ["kth-991927", "kth-992451", "su-994744", "uu-973076", "uu-991075", "uu-999840"])
        p = posts["uu-999840"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD student in Data-Driven Cardiovascular Biology", "https://uu.varbi.com/en/what:job/jobID:999840/",
                          "Uppsala University, Department of Immunology, Genetics and Pathology", "Uppsala", "2027-01-07"))
        self.assertEqual(posts["kth-992451"].employer, "KTH Royal Institute of Technology, School of Electrical Engineering and Computer Science")
        self.assertEqual(len(self.pauses), 2)  # a pause between two universities

    def test_the_advert_is_read(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertIn("PET (positron emission tomography)", post.text)
        self.assertIn("Published", post.text)
        self.assertEqual(post.deadline, "2027-01-04")  # from the table of facts. The running text of this advert has a wrong year.
        self.assertEqual(self.reader.fetch_detail(self.a_post(deadline="2027-01-09")).deadline, "2027-01-09")

    def test_a_changed_list_is_an_error(self):
        for old, new in (('id="table-position"', 'id="jobs"'), ("pos-ends", "pos-last-day"), ("jobID:", "job=")):
            with self.subTest(old):
                self.serve_site()
                self.answer("https://kth.varbi.com/en/", self.changed(self.saved("kth.html"), old, new))
                self.assert_listing_fails("kth.varbi.com")

    def test_an_empty_list_is_an_error(self):
        self.serve_site()
        page = self.saved("su.html")
        self.answer("https://su.varbi.com/en/", page[:page.index("<tr", page.index("<tbody"))] + "</tbody></table>")
        self.assert_listing_fails("su.varbi.com.* empty")


if __name__ == "__main__":
    unittest.main()
