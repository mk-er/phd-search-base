"""The EPFL reader on pages saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub, extract_start, show_start  # noqa: E402

LIST = "careers.epfl.ch/search/"


class EpflTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "epfl_ch"

    def a_post(self, number="1"):
        return Stub("epfl_ch", number, f"https://careers.epfl.ch/job/Lausanne-PhD/{number}/", "PhD position", "EPFL", "Lausanne")

    def advert(self, name):
        self.answer("/job/Lausanne-PhD/1/", self.saved(name))
        return self.reader.fetch_detail(self.a_post())

    def test_phd_posts_are_listed_with_their_details(self):
        self.answer(LIST, self.saved("search.html"))
        posts = self.listed()
        p = posts["1165538855"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.extra["category"]),
                         ("PhD position in Aerodynamic Design of Small-Scale Turbomachinery",
                          "https://careers.epfl.ch/job/Neuch%C3%A2tel-PhD-position-in-Aerodynamic-Design-of-Small-Scale-Turbomachinery/1165538855/",
                          "EPFL", "Neuchâtel", "PhD Student"))
        self.assertEqual([p.location for p in posts.values() if "Human-Oriented" in p.title], ["Fribourg"])
        for title in (p.title for p in posts.values()):
            self.assertNotRegex(title, "Postdoctoral|Lecturer|Apprenti")

    def test_a_postdoc_who_needs_a_phd_is_left_out(self):
        page = self.changed(self.saved("search.html"), ">Postdoctoral Position in Computational Genomics", ">Postdoctoral Position (PhD required) in Computational Genomics")
        self.answer(LIST, page)
        self.assertEqual([p.title for p in self.listed().values() if "Genomics" in p.title], [])

    # A real mistake once: "Doctorant·es" in the title counts, although the category says "Administratif". This real post
    # is for somebody in the staff office, not for a PhD student.
    def test_a_staff_post_for_the_doctoral_office_is_left_out(self):
        self.answer(LIST, self.saved("search.html"))
        self.assertEqual([p.title for p in self.listed().values() if "Partenaire" in p.title], [])

    def test_all_pages_are_read(self):
        row = next(r for r in re.findall(r'<tr class="data-row">.*?</tr>', self.saved("search.html"), re.S) if "/1165538855/" in r)
        many = lambda numbers: '<table aria-label="Results 1 to 25 of 30">' + "".join(row.replace("1165538855", str(1000 + n)) for n in numbers)
        self.answer(LIST, many(range(25)))
        self.answer("sortDirection=desc&startrow=25", many(range(25, 30)))
        self.assertEqual(len(self.listed()), 30)

    def test_the_first_of_two_deadlines_counts(self):
        post = self.advert("advert_deadline.html")  # "Application deadlines: January 15, 2027 and April 15, 2027."
        self.assertEqual((post.deadline, post.employer), ("2027-01-15", "EPFL, Chair of Operations, Economics and Strategy"))
        self.assertNotIn("The end of the page", post.text)
        self.assertEqual(show_start(extract_start(post.text)), "1 September 2027")

    def test_a_deadline_before_the_publication_is_not_believed(self):
        post = self.advert("advert_old_deadline.html")  # published on 27 December 2026 with "Application deadline: 30/09/2026"
        self.assertIsNone(post.deadline)
        self.assertIn("2026-09-30 is before the posting date", post.extra["deadline_suspect"])

    # A real mistake once, seen live on 28 December 2026 in three posts: "Your complete online application must be submitted
    # no later than 31 December 2026" is not read as a deadline. The post shows no deadline.
    def test_a_deadline_written_as_no_later_than_is_read(self):
        self.assertEqual(self.advert("advert_no_later_than.html").deadline, "2026-12-31")

    # A real mistake once, seen live on 28 December 2026: the advert says "starting September 1, 2027" and, further down,
    # "Contract Start Date: 09/01/2027" with the month first. The watch shows 9 January 2027.
    def test_a_start_with_the_month_first_is_not_turned_around(self):
        post = self.advert("advert_month_first.html")
        start = extract_start(post.text, month_first=getattr(self.reader, "MONTH_FIRST_DATES", False))
        self.assertNotEqual(show_start(start), "9 January 2027")

    def test_changes_of_the_page_are_reported(self):
        page = self.saved("search.html")
        for old, new, reason in (('class="jobTitle-link"', 'class="title"', "without a job link"),
                                 ('class="data-row"', 'class="row"', "no result rows"), ("Results 1 to", "Posts 1 to", "no result rows or count")):
            with self.subTest(old):
                self.answer(LIST, self.changed(page, old, new))
                self.assert_listing_fails(reason)

    # A real mistake once: the page says how many posts there are. When it shows fewer than 25 per page, the reader takes
    # the first page for the last one and reports no error.
    def test_fewer_posts_than_the_page_announces_are_reported(self):
        self.answer(LIST, self.changed(self.saved("search.html"), "Results 1 to 7 of 7", "Results 1 to 7 of 96"))
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
