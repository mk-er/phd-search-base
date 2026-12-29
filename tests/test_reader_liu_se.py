"""The Linköping University reader on pages saved on 28 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

JSON_EN, JSON_SV = "liu.se/api/job/listings?sc_lang=en", "liu.se/api/job/listings"


class LiuTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "liu_se"

    def serve_site(self):
        self.answer("liu.se/en/work-at-liu/vacancies", self.saved("vacancies_en.html"))
        self.answer("liu.se/jobba-pa-liu/lediga-jobb", self.saved("vacancies_sv.html"))
        self.answer(JSON_EN, self.saved_json("listings_en.json"))
        self.answer(JSON_SV, self.saved_json("listings_sv.json"))
        self.answer("liu.se/en/work-at-liu/vacancies/30204", self.saved("advert_en.html"))
        self.answer("liu.se/jobba-pa-liu/lediga-jobb/30443", self.saved("advert_sv.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "liu_se", "source_id": "IDA-2026-00324", "url": "https://liu.se/en/work-at-liu/vacancies/30204",
                       "title": "PhD student in Computer Science", "employer": "Linköping University", "location": "Linköping", **changes})

    def test_posts_of_both_lists_are_joined_by_their_reference_number(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual(sorted(posts), ["IDA-2026-00324", "IEI-2026-00914", "LiU-2026-04949", "LiU-2026-05825"])
        both = posts["IDA-2026-00324"]  # advertised in both languages: the English title and link, the Swedish spelling of the city
        self.assertEqual((both.title, both.url, both.employer, both.location, both.deadline),
                         ("PhD student in Computer Science with focus on cybersecurity and privacy", "https://liu.se/en/work-at-liu/vacancies/30204",
                          "Linköping University, IDA - Department of Computer and Information Science", "Linköping", "2027-01-06"))
        self.assertEqual(both.extra["url_sv"], "https://liu.se/jobba-pa-liu/lediga-jobb/30195")
        swedish = posts["LiU-2026-05825"]
        self.assertEqual((swedish.title, swedish.url, swedish.location, swedish.deadline),
                         ("Doktorand inom Bygglogistik", "https://liu.se/jobba-pa-liu/lediga-jobb/30443", "Norrköping", "2027-01-07"))

    def test_postdocs_and_staff_are_left_out(self):
        self.serve_site()
        for part in ("Postdoc in generative AI", "AI Training Specialist"):
            self.assertIn(part, self.saved("listings_en.json"))
        self.assertIn("Professor i biostatistik", self.saved("listings_sv.json"))
        for p in self.listed().values():
            self.assertRegex(p.title, "^(PhD student|Doktorand)")

    def test_rows_in_the_page_itself_are_read_too(self):
        # Until 30 November 2026 the rows were in the page, and the reader still knows that form.
        rows = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in self.saved_json("listings_en.json")["data"])
        self.serve_site()
        self.answer("liu.se/en/work-at-liu/vacancies", self.changed(self.saved("vacancies_en.html"), "<tbody></tbody>", f"<tbody>{rows}</tbody>"))
        self.assertEqual(len(self.listed()), 4)
        self.assertNotIn("https://" + JSON_EN, [url for url, _ in self.requests])

    def test_advert_text_stops_before_the_share_links(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post(deadline="2027-01-06"))
        self.assertIn("cybersecurity and privacy in next-generation immersive and networked systems", post.text)
        self.assertNotIn("Facebook", post.text)
        self.assertEqual(post.deadline, "2027-01-06")
        self.assertNotIn("deadline_in_text", post.extra)  # it agrees with the list
        self.assertEqual(show_start(extract_start(post.text)), "by agreement, preferably early 2027")

    def test_deadline_from_the_text_in_both_languages(self):
        self.serve_site()
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2027-01-06")
        swedish = self.reader.fetch_detail(self.a_post(url="https://liu.se/jobba-pa-liu/lediga-jobb/30443"))
        self.assertEqual(swedish.deadline, "2027-01-07")
        self.assertNotIn("Facebook", swedish.text)
        self.assertEqual(show_start(extract_start(swedish.text)), "by agreement")
        other = self.reader.fetch_detail(self.a_post(deadline="2027-01-20"))  # the list wins, and the difference is recorded
        self.assertEqual((other.deadline, other.extra["deadline_in_text"]), ("2027-01-20", "2027-01-06"))

    def test_changes_of_the_page_are_reported(self):
        page, rows = self.saved("vacancies_en.html"), self.saved_json("listings_en.json")["data"]
        cases = {
            "another table id": ("liu.se/en/work-at-liu/vacancies", page.replace("jobListingsTable", "jobs"), "no job table"),
            "a renamed column": ("liu.se/en/work-at-liu/vacancies", page.replace("<th>Job</th>", "<th>Role</th>"), "'title' column"),
            "no JSON address": ("liu.se/en/work-at-liu/vacancies", page.replace("data-ajax-url", "data-source"), "has no rows"),
            "another JSON form": (JSON_EN, {"jobs": rows}, "not the expected JSON"),
            "one more cell in each row": (JSON_EN, {"data": [[*row, "new"] for row in rows]}, "has no rows"),
            "an empty list": (JSON_EN, {"data": []}, "has no rows"),
        }
        for name, (url, answer, reason) in cases.items():
            with self.subTest(name):
                self._answers.clear()
                self.serve_site()
                self.answer(url, answer)
                self.assert_listing_fails(reason)


if __name__ == "__main__":
    unittest.main()
