"""The University of Copenhagen reader (HR-Manager) on answers saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST, ADVERT = "api.hr-manager.net/jobportal.svc/statensrekrutteringsloesning_tr/positionlist", "ProjectId=174455"
URL = "https://candidate.hr-manager.net/ApplicationInit.aspx?cid=3010&ProjectId=174455&DepartmentId=19992&MediaId=4918"


class CopenhagenTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "ku_dk"

    def serve_site(self, change=None):
        positions = self.saved_json("positions.json")
        for item in positions["Items"]:
            if change:
                change(item)
        self.answer(LIST, positions)
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "ku_dk", "source_id": "174455", "url": URL, "title": "PhD Fellow in Spatial Proteomics",
                       "employer": "University of Copenhagen", "location": "Blegdamsvej 3, 2200 København N.",
                       "extra": {"category": "Ph.d.-stillinger"}, **changes})

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual(sorted(posts), ["174264", "174455", "175687"])  # 169159, the postdoctoral fellowships, is left out
        p = posts["174455"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD Fellow in Spatial Proteomics and Cardiac Disease Mechanisms", URL,
                          "University of Copenhagen, Department of Biomedical Sciences (Biomedicinsk Institut), Faculty of Health and Medical Sciences",
                          "Blegdamsvej 3, 2200 København N.", "2027-01-10"))
        # The economists file their PhD posts under another category, so the title must count too.
        self.assertEqual((posts["174264"].extra["category"], posts["174264"].deadline), ("Videnskabelige stillinger", "2027-01-20"))

    def test_the_phd_category_suffices_without_phd_in_the_title(self):
        def change(item):
            if item["Id"] == 174455:
                item["Name"] = "Fellow in Spatial Proteomics"
        self.serve_site(change)
        self.assertIn("174455", self.listed())

    def test_the_advert_gives_text_and_start(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post(deadline="2027-01-10"))
        self.assertTrue(post.text.startswith("UCPH position category: Ph.d.-stillinger\nPosition Overview"))
        self.assertIn("spatial proteomics to uncover the molecular architecture", post.text)
        self.assertNotIn("The column beside the advert", post.text)
        self.assertEqual((post.deadline, post.extra["deadline_in_text"]), ("2027-01-10", "2027-01-10"))
        self.assertEqual(show_start(extract_start(post.text)), "March 2027, no later than September 2027")

    def test_the_deadline_comes_from_the_text_when_the_list_gives_none(self):
        self.serve_site()
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-01-10")
        for text, want in {"Deadline for applications: 3 February 2027": "2027-02-03", "Ansøgningsfristen er den 1. marts 2027": "2027-03-01",
                           "Applications no later than 15.01.2027": "2027-01-15", "The deadline is soon": None}.items():
            self.assertEqual(self.reader.text_deadline(text), want, text)

    def test_dates_of_the_api_are_danish_dates(self):
        self.assertEqual(self.reader.hrm_date("/Date(1799621999000+0100)/"), "2027-01-10")  # 23:59:59 in Denmark
        self.assertEqual(self.reader.hrm_date("/Date(1799622000000+0100)/"), "2027-01-11")  # midnight
        self.assertIsNone(self.reader.hrm_date(None))
        self.assertIsNone(self.reader.hrm_date("2027-01-10"))

    def test_changes_of_the_api_are_reported(self):
        self.serve_site(lambda item: item.pop("DepartmentTree"))  # the posts no longer name the university
        self.assert_listing_fails("none under Københavns Universitet")
        self.serve_site(lambda item: item.update(Title=item.pop("Name")))  # the title has another name
        self.assert_listing_fails("no posts")
        self.answer(LIST, {"TransactionStatus": {"StatusCode": 5}, "Items": None})
        self.assert_listing_fails("status 5")
        self.answer(LIST, {"TransactionStatus": {"StatusCode": 0}, "Items": []})
        self.assert_listing_fails("returned 0 posts")


if __name__ == "__main__":
    unittest.main()
