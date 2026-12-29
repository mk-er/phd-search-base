"""The JKU Linz reader on pages saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST, DETAIL = "karriere.jku.at/hcm/jobexchange/showJobOfferList.do", "karriere.jku.at/hcm/jobexchange/showJobOfferDetail.do?jobOfferId="


class LinzTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "jku_at"

    def serve_site(self, shell=None, result=None, cards=None):
        self.answer(LIST, shell or self.saved("shell.html"))
        self.answer(LIST + "?search=true", result or self.saved("search_result.html"), body="_csrf=00000000-token")
        self.answer(LIST, cards or self.saved("next_posts.html"), body="showNextJobOffers=true&j=&_csrf=00000000-token")

    def a_post(self, **changes):
        return Stub(**{"source": "jku_at", "source_id": "8a7e", "url": f"https://{DETAIL}8a7e", "title": "Graduate Project Assistant",
                       "employer": "JKU Linz", "location": "Campus Linz", **changes})

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = {re.sub(r"\W+", " ", p.title): p for p in self.listed().values()}
        phd = next(p for title, p in posts.items() if "PhD student" in title)
        self.assertEqual((phd.title, phd.employer, phd.location),
                         ("Graduate Project Assistant with Diploma/Master (PhD student)", "JKU Linz, Institut für Chemische Technologie Organischer Stoffe",
                          "Campus Linz"))
        self.assertEqual(phd.url, f"https://{DETAIL}{phd.source_id}")
        self.assertIn("MED Campus I, Linz", [p.location for p in posts.values()])  # the city is added for the match by city
        self.assertEqual(sum(t.startswith("Graduate") for t in posts), 3)
        self.assertEqual([t for t in posts if t.startswith(("University", "Administrative"))], [])

    def test_who_needs_a_doctorate_is_left_out(self):
        for title, phd in {"Graduate Teaching Assistant (must hold a Diploma/Master's degree)": True,
                           "University Assistant (must hold a Doctorate/Ph.D. degree)": False,
                           "Graduate Teaching Assistant (must hold a Diploma/Master's degree) or University Assistant (must hold a Doctorate)": True,
                           "University Project Assistant (Post-Doc position, must hold a Doctorate/Ph.D. degree)": False,
                           "Universitätsassistent*in (prae doc)": True, "PhD position in robotics": True, "PhD Student in the group of Professor Beispiel": True, "Doctoral Candidate and Lecturer": True, "Administrative*r Assistent*in": False}.items():
            self.assertEqual(self.reader.is_phd_title(title), phd, title)

    # A real mistake once: every title with "Diploma/Master" counts as a PhD post. This real post is for a lecturer.
    def test_a_senior_lecturer_is_left_out(self):
        self.serve_site()
        self.assertIn("Senior Lecturer (must hold a Diploma/Master degree)", self.saved("next_posts.html"))
        self.assertEqual([p.title for p in self.listed().values() if "Lecturer" in p.title], [])

    def test_the_advert_gives_text_deadline_and_start_with_the_month_first(self):
        self.answer(DETAIL, self.saved("advert.html"))
        post = self.reader.fetch_detail(self.a_post(location="MED Campus I"))
        self.assertIn("Multi-Agent Systems and Agentic AI", post.text)
        self.assertNotIn("The end of the page", post.text)
        self.assertEqual(post.deadline, "2027-01-07")  # the page says 01/07/2027
        self.assertEqual(post.location, "MED Campus I, Altenberger Straße 69, 4040 Linz")
        self.assertEqual(show_start(extract_start(post.text, month_first=self.reader.MONTH_FIRST_DATES)), "1 February 2027")
        self.assertEqual(self.reader._date("07.01.2027"), "2027-01-07")  # some fields are typed in the European way

    def test_the_list_is_loaded_in_steps(self):
        cards = self.saved("next_posts.html").split('<li class="jobOffer"')[1:]
        card = lambda part: "".join('<li class="jobOffer"' + c for c in part)
        answers = iter([card(cards[:4]), card(cards[4:])])
        self.serve_site()
        self.answer(LIST, lambda: reader_case.Answer(next(answers).encode("utf-8")), body="showNextJobOffers=true&j=&_csrf=00000000-token")
        self.listed()
        self.assertEqual(len(self.requests), 4)
        self.assertGreaterEqual(len(self.pauses), 3)

    def test_changes_of_the_page_are_reported(self):
        cards = self.saved("next_posts.html")
        self.serve_site(shell="<form></form>")
        self.assert_listing_fails("no CSRF token")
        self.serve_site(result="<p>7 posts</p>")
        self.assert_listing_fails("no hit count")
        self.serve_site(cards="<ul></ul>")
        self.assert_listing_fails("reported 7 posts but 0 were loaded")
        self.serve_site(cards=self.changed(cards, 'class="jobOfferDescription"', 'class="title"'))
        self.assert_listing_fails("without id or title")


if __name__ == "__main__":
    unittest.main()
