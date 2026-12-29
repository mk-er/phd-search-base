"""The AcademicTransfer reader on pages saved on 28 December 2026. No network."""
import contextlib
import io
import json
import re
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from watch.common import Stub

AT_PAGES = Path(__file__).resolve().parent / "fixtures" / "academictransfer_nl"


class AcademicTransferTests(unittest.TestCase):
    """The AcademicTransfer reader on pages saved on 28 December 2026. Since about 23 December 2026 the search
    results hold no job type and no advert text; the advert page still holds both."""

    def setUp(self):
        from watch.sources import academictransfer_nl
        self.at = academictransfer_nl
        self.requests: list[str] = []
        self.addCleanup(self.at._records.clear)
        self.addCleanup(self.at.LAST_RUN_NOTES.clear)

    def serve(self, **pages):
        """Answer the reader's requests with saved pages: a search URL gets pages["search"], an advert URL pages["advert"]."""
        def get(url):
            self.requests.append(url)
            return (AT_PAGES / pages["search" if "/en/jobs/?" in url else "advert"]).read_text(encoding="utf-8")
        return mock.patch.object(self.at, "_get", side_effect=get)

    def test_search_page_without_job_types(self):
        with self.serve(search="search_phd_640_published.html"):
            count, results, _url = self.at._search(640, "published")
        self.assertEqual(count, 11)
        self.assertEqual(len(results), 10)
        self.assertTrue(all("function_types" not in r and "description" not in r for r in results))
        self.assertTrue(all(r["organisation"] == 640 for r in results))

    def test_search_page_that_ignores_the_filter_fails(self):
        # Maastricht's search without the job-type filter: postdocs, a trainer and a community manager among PhD posts.
        with self.serve(search="search_all_640_published.html"), self.assertRaisesRegex(RuntimeError, "probably not applied"):
            self.at._search(640, "published")

    def test_wrong_organisation_fails(self):
        with self.serve(search="search_phd_640_published.html"), self.assertRaisesRegex(RuntimeError, "filter not applied"):
            self.at._search(634, "published")

    def test_a_few_odd_titles_are_kept(self):
        payload = {"pinia": {"vacancies-store": {"searchData": {"count": 4, "results": [
            {"external_id": 1, "organisation": 118, "title": "PhD position in quantum algorithms"},
            {"external_id": 2, "organisation": 118, "title": "Researcher in cryptography (4 years)"},
            {"external_id": 3, "organisation": 118, "title": "Promovendus wiskunde"},
            {"external_id": 4, "organisation": 118, "title": "Doctoral candidate in machine learning"}]}}}}
        with mock.patch.object(self.at, "_get", return_value=""), mock.patch.object(self.at, "_nuxt_payload", return_value=payload):
            count, results, _url = self.at._search(118, "published")
        self.assertEqual((count, len(results)), (4, 4))

    def test_job_types_are_still_checked_when_present(self):
        # The format before 23 December 2026: each result names its job types.
        def page(results):
            return {"pinia": {"vacancies-store": {"searchData": {"count": 1, "results": results}}}}
        phd = {"external_id": 1, "organisation": 640, "function_types": [9], "title": "Researcher"}
        promoted = {"external_id": 2, "organisation": 359, "function_types": [3], "title": "Lecturer", "is_spotlight": True}
        postdoc = {"external_id": 3, "organisation": 640, "function_types": [3], "title": "PhD supervisor support"}
        with mock.patch.object(self.at, "_get", return_value=""):
            with mock.patch.object(self.at, "_nuxt_payload", return_value=page([phd, promoted])):
                self.assertEqual(self.at._search(640, "published")[1], [phd])
            with mock.patch.object(self.at, "_nuxt_payload", return_value=page([phd, postdoc])), \
                    self.assertRaisesRegex(RuntimeError, "filter not applied"):
                self.at._search(640, "published")

    def test_list_posts_and_fetch_detail(self):
        with mock.patch.dict(self.at.ORGANISATIONS, {640: "Maastricht University"}, clear=True), \
                self.serve(search="search_phd_640_published.html", advert="advert_366604.html"), \
                contextlib.redirect_stderr(io.StringIO()):
            stubs = self.at.list_posts()
            # Newest first, then soonest deadline first, then the page of the first listed post as a sample.
            self.assertEqual(len(self.requests), 3)
            self.assertEqual(self.requests[-1], "https://www.academictransfer.com/en/jobs/366604/"
                                                "phd-candidate-in-epilepsy-research-animal-model-development/")
            self.assertEqual(len(stubs), 10)
            self.assertEqual(self.at.LAST_RUN_NOTES, ["Maastricht University: 11 PhD posts on AcademicTransfer, 10 listed; "
                                                       "newest-first page reaches back to 2026-11-26"])
            stub = next(s for s in stubs if s.source_id == "366604")
            self.assertEqual((stub.title, stub.employer, stub.location, stub.deadline),
                             ("PhD Candidate in Epilepsy Research - Animal Model Development", "Maastricht University",
                              "Maastricht", "2027-01-11"))
            self.assertEqual(stub.extra["published"], "2026-12-17")
            stub = self.at.fetch_detail(stub)  # the sample's record is kept, so no second request
            self.assertEqual(len(self.requests), 3)
            other = self.at.fetch_detail(next(s for s in stubs if s.source_id == "366490"))
            self.assertEqual(len(self.requests), 4)  # any other advert: its own page
            self.assertTrue(other.text)
        self.assertGreater(len(stub.text), 5000)
        self.assertIn("epilepsy", stub.text)
        self.assertEqual((stub.employer, stub.location, stub.deadline),
                         ("Maastricht University", "P. Debyelaan 25, Maastricht", "2027-01-11"))
        self.assertEqual(stub.extra["function_types"], [9])
        self.assertTrue(stub.extra["apply_url"])

    def test_sample_advert_of_another_job_type_stops_the_source(self):
        postdoc = {"title": "Postdoc in epilepsy research", "description": "x" * 300, "function_types": [3], "organisation": 640}
        empty = {"title": "PhD Candidate", "description": "", "function_types": [9], "organisation": 640}
        with mock.patch.dict(self.at.ORGANISATIONS, {640: "Maastricht University"}, clear=True), \
                self.serve(search="search_phd_640_published.html"), contextlib.redirect_stderr(io.StringIO()):
            with mock.patch.object(self.at, "_advert_record", return_value=postdoc), \
                    self.assertRaisesRegex(RuntimeError, "filter not applied: the first listed post"):
                self.at.list_posts()
            with mock.patch.object(self.at, "_advert_record", return_value=empty), \
                    self.assertRaisesRegex(RuntimeError, "holds no advert text"):
                self.at.list_posts()

    def test_dutch_aio_title_reads_as_phd(self):
        self.assertTrue(self.at._reads_as_phd("AIO Bestuurskunde (1,0 fte)"))
        self.assertFalse(self.at._reads_as_phd("Postdoctoraal onderzoeker in de pijnpsychologie"))

    def test_fetch_detail_refuses_another_job_type(self):
        advert = {"title": "Postdoc in epilepsy research", "description": "x" * 300, "function_types": [3], "organisation": 640}
        listed = Stub("academictransfer_nl", "1", "https://www.academictransfer.com/en/jobs/1/", "Postdoc", "Maastricht University")
        with mock.patch.object(self.at, "_advert_record", return_value=advert), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "not a PhD post"):
                self.at.fetch_detail(listed)

    def test_incomplete_listing_says_how_far_back_it_reaches(self):
        page = [{"start_date": "2026-12-23T10:00:00+01:00"}, {"start_date": "2026-12-17T10:00:00+01:00"},
                {"start_date": "2026-11-01T10:00:00+01:00", "is_spotlight": True}]
        self.assertEqual(self.at._reach(page, date(2026, 12, 28)), "newest-first page reaches back to 2026-12-17")
        self.assertIn("new posts may be missing", self.at._reach(page, date(2026, 12, 19)))
        self.assertIn("new posts may be missing", self.at._reach([{"title": "PhD"}], date(2026, 12, 28)))

    def test_search_text_still_used_when_present(self):
        rec = {"external_id": 5, "organisation": 640, "function_types": [9], "title": "PhD in law",
               "description": "<p>" + "Advert text. " * 30 + "</p>", "end_date": "2027-02-01T23:59:59+01:00"}
        self.at._records["5"] = rec
        stub = Stub("academictransfer_nl", "5", "https://www.academictransfer.com/en/jobs/5/", "PhD in law", "Maastricht University")
        with self.serve(advert="advert_366604.html"):
            stub = self.at.fetch_detail(stub)
        self.assertEqual(self.requests, [])
        self.assertEqual(stub.deadline, "2027-02-01")


if __name__ == "__main__":
    unittest.main()
