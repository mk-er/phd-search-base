"""The IT University of Copenhagen reader (HR-Manager) on answers saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST, ADVERT = "api.hr-manager.net/jobportal.svc/ituniversitetet/positionlist", "ProjectId=181924"


class ItuTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "itu_dk"

    def serve_site(self, change=None):
        positions = self.saved_json("positions.json")
        for item in positions["Items"]:
            if change:
                change(item)
        self.answer(LIST, positions)
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self):
        return Stub("itu_dk", "181924", "https://candidate.hr-manager.net/ApplicationInit.aspx?cid=119&ProjectId=181924", "PhD position",
                    "IT University of Copenhagen", "2300 København S", extra={"category": "PhD Studerende"})

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual(sorted(posts), ["181924", "181928"])  # no postdoc, no head tutors
        p = posts["181924"]
        self.assertEqual((p.title, p.employer, p.location, p.deadline),
                         ("PhD position in Modular Algebraic Verification of Compilers (MAVERIC) at IT University of Copenhagen",
                          "IT University of Copenhagen", "Rued Langgaards Vej 7, 2300 København S", "2027-01-01"))
        self.assertIn("ProjectId=181924", p.url)

    def test_weeks_without_a_phd_post_are_normal(self):
        self.answer(LIST, {**self.saved_json("positions.json"), "Items": [i for i in self.saved_json("positions.json")["Items"] if "PhD" not in i["Name"]]})
        self.assertEqual(self.listed(), {})
        self.assertIsNone(self.listing_error())

    def test_the_advert_gives_text_deadline_and_start(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertTrue(post.text.startswith("ITU position category: PhD Studerende\nThe IT University of Copenhagen invites"))
        self.assertIn("Compilers are a cornerstone", post.text)
        self.assertNotIn("The column beside the advert", post.text)
        self.assertEqual(post.deadline, "2027-01-01")
        self.assertEqual(show_start(extract_start(post.text)), "1 April 2027")

    def test_changes_of_the_api_are_reported(self):
        self.answer(LIST, {"TransactionStatus": {"StatusCode": 0}, "Items": []})
        self.assert_listing_fails("no ITU positions of any kind")
        self.answer(LIST, {"TransactionStatus": {"StatusCode": 5}, "Items": None})
        self.assert_listing_fails("status 5")
        self.answer(LIST, {**self.saved_json("positions.json"), "CustomerAlias": "someone_else"})
        self.assert_listing_fails("not 'ituniversitetet'")

    # A real mistake once: an empty list is normal for ITU, so the watch does not report it. When the API renames the title
    # or the link, the reader skips every post and returns such an empty list.
    def test_a_renamed_title_or_link_is_reported(self):
        for name, change in {"title": lambda item: item.update(Title=item.pop("Name")),
                             "link": lambda item: (item.pop("AdvertisementUrl"), item.pop("AdvertisementUrlSecure"))}.items():
            self.serve_site(change)
            self.assertIsNotNone(self.listing_error(), name)


if __name__ == "__main__":
    unittest.main()
