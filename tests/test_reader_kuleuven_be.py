"""The KU Leuven reader on answers saved on 28 December 2026. No network."""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub  # noqa: E402

JOBSITE, PHD, ACADEMIC = "kuleuven.be/personeel/jobsite/jobs/phd", "projects/Jobsite_phd/search", "projects/Jobsite_academic/search"
ADVERT = "https://www.kuleuven.be/personeel/jobsite/jobs/60771008?lang=en"


class LeuvenTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "kuleuven_be"

    def serve_site(self):
        self.answer(JOBSITE, self.saved("jobsite.html"))
        self.answer(PHD, self.saved_json("search_phd.json"))
        self.answer(ACADEMIC, self.saved_json("search_academic.json"))
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self, **changes):
        return Stub(**{"source": "kuleuven_be", "source_id": "60771008", "url": ADVERT, "title": "PhD position in numerical analysis",
                       "employer": "KU Leuven", "location": "Leuven", "extra": {"phd_tagged": True}, **changes})

    def test_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        p = posts["60771008"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD position in numerical analysis for high-dimensional function approximation", ADVERT,
                          "KU Leuven, Numerical Analysis and Applied Mathematics (NUMA), Leuven (Arenberg)", "Leuven (Arenberg)", "2026-12-31"))
        # Everything under the PhD tab counts, also without "PhD" in the title.
        self.assertEqual((posts["60787348"].title, posts["60787348"].deadline), ("The language expert as teacher leader", "2027-01-04"))
        # From the academic tab only titles that read as a PhD post: no professor, no postdoc, no untagged research post.
        self.assertEqual(set(posts) - {h["_source"]["id"] for h in self.saved_json("search_phd.json")["hits"]}, {"60804915"})
        self.assertEqual(posts["60804915"].title, "PhD/Postdoc position in high-resolution fluorescence imaging")

    def test_the_campus_is_named_when_it_is_not_in_the_city(self):
        self.serve_site()
        places = {p.source_id: p.location for p in self.listed().values()}
        self.assertEqual([places[i] for i in ("60786233", "60789281", "60784851", "60799473")],
                         ["Brugge – Bruges Campus", "Leuven", "De Nayer (Sint-Katelijne-Waver) Campus (jobsite city: Leuven)", "Leuven/Antwerpen"])

    def test_the_search_host_is_read_from_the_jobsite(self):
        self.serve_site()
        self.answer(JOBSITE, re.sub(r'https://icts[^"]+', "https://new-host.kuleuven.be/", self.saved("jobsite.html")))
        self.listed()
        searches = [url for url, _ in self.requests if "/search" in url]
        self.assertEqual({url.split("/api/")[0] for url in searches}, {"https://new-host.kuleuven.be"})
        self.assertEqual(json.loads(self.requests[1][1])["_locale"], "en")
        self.requests.clear()
        self.answer(JOBSITE, reader_case.http_error(404))  # without the page, the known host is asked
        self.assertEqual(len(self.listed()), 7)

    def test_the_advert_gives_text_and_deadline(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertTrue(post.text.startswith("KU Leuven jobsite category: PhD\nTags: Mathematics\nPhD position in numerical analysis"))
        self.assertIn("quasi-Monte Carlo methods", post.text)
        self.assertNotIn("Working at KU Leuven", post.text)
        self.assertEqual(post.deadline, "2026-12-31")

    def test_the_deadline_beside_the_advert_is_the_fallback(self):
        page = re.sub(r'<script type="application/ld\+json">.*?</script>', "", self.saved("advert.html"), flags=re.S)
        self.answer(ADVERT, page)
        self.assertEqual(self.reader.fetch_detail(self.a_post()).deadline, "2026-12-31")
        self.answer(ADVERT, page.replace("31/12/2026", "soon"))
        self.assertEqual(self.reader.fetch_detail(self.a_post(deadline="2027-01-05")).deadline, "2027-01-05")  # the listing's date stays

    def test_changes_of_the_api_are_reported(self):
        phd = self.saved_json("search_phd.json")
        for name, change, reason in (("another form", {"results": phd["hits"], "total": 6}, "unexpected response shape"),
                                     ("fewer posts than announced", {**phd, "total_nb_hits": 40}, "got .* of 40 hits")):
            with self.subTest(name):
                self.serve_site()
                self.answer(PHD, change)
                self.answer(PHD + "?page=1", {**change, "hits": []})
                self.assert_listing_fails(reason)
        renamed = {**phd, "hits": [{"_id": h["_id"], "_source": {**h["_source"], "posting": {"name": "x"}}} for h in phd["hits"]]}
        self.serve_site()
        self.answer(PHD, renamed)
        self.answer(ACADEMIC, renamed)
        self.assert_listing_fails("no posts")

    # A real mistake once, seen live on 28 December 2026: the pages of one search are not stable. Post 60803473 came on two
    # pages, and post 60802917 on none. The reader counts the repeated post twice, so the number looks right.
    def test_a_repeated_post_that_hides_another_one_is_reported(self):
        self.serve_site()
        hits = self.saved_json("search_phd.json")["hits"]
        self.answer(PHD + "?page=0", {"total_nb_hits": 6, "hits": hits[:4]})
        self.answer(PHD + "?page=1", {"total_nb_hits": 6, "hits": [hits[3], hits[5]]})  # hits[4] is missing
        self.answer(PHD + "?page=2", {"total_nb_hits": 6, "hits": []})
        self.assert_listing_fails()

    def test_an_incomplete_list_is_read_again(self):
        hits = self.saved_json("search_phd.json")["hits"][:6]
        with mock.patch.object(self.reader, "_read_pages", side_effect=[(hits[:4] + hits[3:4], 6), (hits[2:], 6)]) as read:
            self.assertEqual(len(self.reader._search("https://example.org", "Jobsite_phd")), 6)
        self.assertEqual(read.call_count, 2)


if __name__ == "__main__":
    unittest.main()
