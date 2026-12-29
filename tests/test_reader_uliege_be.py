"""The University of Liège reader on the page saved on 28 December 2026. No network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402

LIST = "uliege.be/cms/c_9131376/"


class LiegeTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "uliege_be"
    test_an_advert_that_cannot_be_read_is_reported = None  # the adverts are PDFs, and the reader does not open them

    def serve_site(self, page=None):
        self.answer(LIST, page or self.saved("posts.html"))

    def test_possible_phd_posts_are_listed_with_their_details(self):
        self.serve_site()
        posts = self.listed()
        # Of 16 posts: the doctoral grant, and one temporary assistant that may be a PhD track.
        self.assertEqual(sorted(posts), ["c_20773958", "c_20781417"])
        p = posts["c_20781417"]
        self.assertEqual((p.title, p.employer, p.deadline, p.extra["match"]),
                         ('Bourse doctorale en santé public, Fr-Ang (H/F/X) - Projet Européen Remocosan "Pedaya Live Cope" -',
                          "University of Liège (ULiège), Faculté de médecine", "2027-01-10", "doctoral title"))
        self.assertTrue(p.url.startswith("https://www.uliege.be/cms/c_20781417/fr/"))
        self.assertIn("Liège", p.location)
        self.assertEqual(posts["c_20773958"].deadline, "2026-12-20")

    def test_permanent_and_postdoc_posts_are_left_out(self):
        entry = lambda number, title: (f'<li><a href="https://www.uliege.be/cms/c_{number}/fr/x">{title}</a> - <strong>Echéance : 31/01/2027</strong></li>')
        titles = ["Poste de 1<sup>er</sup> assistant (H/F/X)", "Postdoc en physique (H/F/X)", "Logisticien de recherche", "Chargé de cours"]
        wanted = ["Doctorant en physique (H/F/X)", "Chercheur en biologie", "Assistant (H/F/X)"]
        html = "".join(entry(n, t) for n, t in enumerate(titles + wanted, 1))
        self.serve_site('<div itemprop="text"><h2>Scientifiques temporaires à charge du budget ordinaire</h2><h4>Gembloux Agro-Bio Tech</h4>'
                        f'<ul>{html}</ul><p class="text-right"></p></div>')
        posts = self.listed()
        self.assertEqual([p.title for p in posts.values()], wanted)
        self.assertEqual({p.location for p in posts.values()}, {"Gembloux (ULiège Gembloux Agro-Bio Tech)"})

    def test_the_text_says_that_the_advert_is_a_pdf(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.listed()["c_20781417"])
        self.assertIn("Échéance (deadline as listed): 10 janvier 2027", post.text)
        self.assertIn("Advert text not extracted", post.text)
        self.assertEqual(len(self.requests), 1)

    def test_a_page_without_the_list_or_its_headings_is_reported(self):
        self.serve_site(self.changed(self.saved("posts.html"), 'itemprop="text"', 'class="text"'))
        self.assert_listing_fails("content block not found")
        self.serve_site(re.sub(r"</?h2>", "", self.saved("posts.html")))
        self.assert_listing_fails("no section headings")

    # A real mistake once: an empty list is normal for Liège, so the watch does not report it. When the links change their
    # form, for example to links without the host name, the reader finds no post at all and returns such an empty list.
    def test_links_in_another_form_are_reported(self):
        self.serve_site(self.changed(self.saved("posts.html"), 'href="https://www.uliege.be/cms/', 'href="/cms/'))
        self.assert_listing_fails()


if __name__ == "__main__":
    unittest.main()
