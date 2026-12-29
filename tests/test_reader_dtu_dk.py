"""The DTU reader on answers saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

SEARCH, CATEGORY, DETAIL = "recruitingCEJobRequisitions?", "selectedCategoriesFacet=300000003514094", "recruitingCEJobRequisitionDetails?"


class DtuTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "dtu_dk"

    def serve_site(self):
        self.answer(SEARCH, self.saved_json("all_posts.json"))
        self.answer(SEARCH, self.saved_json("phd_category.json"), also=CATEGORY)
        self.answer(DETAIL, self.saved_json("advert_8893.json"))

    def a_post(self):
        return Stub("dtu_dk", "8893", "https://efzu.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/8893",
                    "PhD Scholarships in Machine Learning", "Technical University of Denmark (DTU)", "Kgs. Lyngby, Denmark")

    def test_an_advert_that_cannot_be_read_is_reported(self):  # the advert text comes from the API, not from the public page
        self.answer(DETAIL, reader_case.MAINTENANCE)
        with self.assertRaises(ValueError):
            self.reader.fetch_detail(self.a_post())
        self.answer(DETAIL, {"items": []})
        with self.assertRaisesRegex(RuntimeError, "no detail returned"):
            self.reader.fetch_detail(self.a_post())

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual(sorted(posts), ["8834", "8868", "8893"])  # not the postdoc 8888 and the consultant 8889
        p = posts["8834"]
        self.assertEqual((p.title, p.url, p.employer, p.location),
                         ("PhD scholarship in training and feedback for myoelectric prosthetics - DTU Engineering Technology",
                          "https://efzu.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/8834",
                          "Technical University of Denmark (DTU), DTU Engineering Technology", "Ballerup, Denmark"))

    def test_category_and_title_each_suffice(self):
        everything, phd = self.saved_json("all_posts.json"), self.saved_json("phd_category.json")
        posts = everything["items"][0]["requisitionList"]
        next(r for r in posts if r["Id"] == "8868")["Title"] = "Context-Aware AI for Travellers"  # in the category, but no PhD in the title
        phd["items"][0]["requisitionList"] = [r for r in phd["items"][0]["requisitionList"] if r["Id"] != "8834"]  # the other way round
        phd["items"][0]["TotalJobsCount"] = 2
        self.answer(SEARCH, everything)
        self.answer(SEARCH, phd, also=CATEGORY)
        self.assertEqual(sorted(self.listed()), ["8834", "8868", "8893"])

    def test_without_the_phd_category_the_titles_still_count(self):
        everything = self.saved_json("all_posts.json")
        everything["items"][0]["categoriesFacet"] = []
        self.answer(SEARCH, everything)
        posts = self.listed()
        self.assertEqual(sorted(posts), ["8834", "8868", "8893"])
        self.assertIn("category not found", posts["8893"].extra["warning"])

    def test_the_advert_gives_text_deadline_and_start(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertTrue(post.text.startswith("DTU job category: Phd / PhD student\n"))
        self.assertIn("As wind and solar take over the power system", post.text)
        self.assertEqual((post.deadline, post.extra["posting_end"], post.location), ("2027-01-31", "2027-01-31", "Kgs. Lyngby, Denmark"))
        self.assertEqual(show_start(extract_start(post.text)), "in 2027")  # "The PhD project must start in 2027."

    def test_without_a_deadline_in_the_text_the_closing_time_counts_in_danish_time(self):
        self.answer(DETAIL, {"items": [{"ExternalDescriptionStr": "<p>A PhD position.</p>", "ExternalPostedEndDate": "2027-01-31T22:59:00+00:00"}]})
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-01-31")
        self.answer(DETAIL, {"items": [{"ExternalDescriptionStr": "<p>A PhD position.</p>", "ExternalPostedEndDate": "2027-01-31T23:30:00+00:00"}]})
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-02-01")  # half past midnight in Denmark

    # A real mistake once: the first "no later than" in the text becomes the deadline, also when it is about something else.
    # The reader then ignores the closing date that DTU gives. The wrong date is later, so the person may miss it.
    def test_a_date_for_the_degree_is_not_the_deadline(self):
        self.answer(DETAIL, {"items": [{"ExternalPostedEndDate": "2027-01-31T22:59:00+00:00", "ExternalDescriptionStr":
                    "<p>You must have a master's degree no later than 1 July 2027.</p>"
                    "<p>Your complete online application must be submitted no later than 31 January 2027 (23:59 Danish time).</p>"}]})
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-01-31")

    def test_changes_of_the_api_are_reported(self):
        for name, change in {
            "another form": {"rows": []},
            "no posts at all": {"items": [{"TotalJobsCount": 0, "requisitionList": []}]},
        }.items():
            with self.subTest(name):
                self.answer(SEARCH, change)
                self.assert_listing_fails("RuntimeError")
        everything = self.saved_json("all_posts.json")
        for post in everything["items"][0]["requisitionList"]:
            post["JobTitle"] = post.pop("Title")
        self.serve_site()
        self.answer(SEARCH, everything)
        self.assert_listing_fails("no posts")

    def test_a_long_list_is_read_to_the_end(self):
        item = self.saved_json("all_posts.json")["items"][0]
        self.serve_site()
        self.answer(SEARCH, {"items": [{**item, "requisitionList": item["requisitionList"][:3]}]}, also=",offset=0,")
        self.answer(SEARCH, {"items": [{**item, "requisitionList": item["requisitionList"][3:]}]}, also=",offset=200,")
        self.answer(SEARCH + "onlyData=true", self.saved_json("phd_category.json"), also=CATEGORY)
        self.assertEqual(sorted(self.listed()), ["8834", "8868", "8893"])
        self.assertEqual([url.partition("offset=")[2].partition(",")[0] for url, _ in self.requests], ["0", "200", "0"])

    # A real mistake once: the API says how many posts there are. When it hands out fewer, the reader stops and reports no
    # error. The readers of KU Leuven and JKU raise an error in this case.
    def test_a_list_that_is_cut_short_is_reported(self):
        item = {**self.saved_json("all_posts.json")["items"][0], "TotalJobsCount": 111}
        self.answer(SEARCH, {"items": [item]}, also=",offset=0,")
        self.answer(SEARCH, {"items": [{**item, "requisitionList": []}]}, also=",offset=200,")
        self.answer(SEARCH + "onlyData=true", self.saved_json("phd_category.json"), also=CATEGORY)
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
