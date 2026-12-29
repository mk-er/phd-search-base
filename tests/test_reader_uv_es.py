"""The reader of the University of Valencia on pages saved on 29 December 2026. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reader_case  # noqa: E402
from watch.common import Stub  # noqa: E402

ALL, STATE, ADVERT = "convocatorias/investigador-formacion-1285931506678.html", "convocatorias/fpi-1285937983159.html", "ConvPASInves.html?id=1286517318584"
LINK = ("https://www.uv.es/uvweb/servicio-recursos-humanos-pas/es/gestion-personal-investigacion/convocatorias/investigador-formacion/"
        "cpi-26-747-1285931506678/ConvPASInves.html?id=1286517318584")


class ValenciaTests(reader_case.SharedReaderTests, reader_case.ReaderCase):
    SOURCE = "uv_es"

    def serve_site(self):
        self.answer(ALL, self.saved("list_all.html"))
        self.answer(STATE, self.saved("list_state.html"))
        self.answer(ADVERT, self.saved("advert.html"))

    def a_post(self):
        return Stub("uv_es", "CPI-26-747", LINK, "PhD contract: Estabilidad de los ecosistemas acuáticos", "University of Valencia", "Valencia")

    def test_only_open_calls_are_listed(self):
        self.serve_site()
        posts = self.listed()
        self.assertEqual(sorted(posts), ["CPI-26-742", "CPI-26-747"])
        p = posts["CPI-26-747"]
        self.assertEqual((p.title, p.url, p.employer, p.location, p.deadline),
                         ("PhD contract: Estabilidad de los ecosistemas acuáticos ante la contaminación química a lo largo de un gradiente bioclimático",
                          LINK, "University of Valencia (Universitat de València)", "Valencia", None))

    def test_a_call_of_the_state_projects_is_listed_too(self):
        self.serve_site()
        self.answer(STATE, self.changed(self.saved("list_state.html"), "Estado: Resolución", "Estado: Presentación de solicitudes"))
        self.assertIn("CPI-26-614", self.listed())

    def test_the_advert_gives_leader_and_deadline(self):
        self.serve_site()
        post = self.reader.fetch_detail(self.a_post())
        self.assertEqual(post.deadline, "2027-01-08")
        self.assertIn("MARTA EJEMPLO SOLER", post.text)
        self.assertIn("CPI-26-742-747-ING.pdf", post.text)

    def test_the_last_date_counts_in_both_languages(self):
        for words, day in (("Del 23 de desembre de 2026 fins al 8 de gener de 2027.", "2027-01-08"), ("Del 1 al 15 de octubre de 2026", "2026-10-15"),
                           ("Fins al 3 d'abril de 2027", "2027-04-03"), ("Del 26 de setembre al 9 d’octubre de 2026", "2026-10-09"), ("cerrado", None)):
            self.assertEqual(self.reader._last_date(words), day, words)

    def test_changes_of_the_pages_are_reported(self):
        page = self.saved("list_all.html")
        for name, changed, reason in (("no calls", page.replace("text grande", "text"), "no calls on the page"),
                                      ("no state", page.replace("Estado:", "Fase:"), "no project or no state"),
                                      ("a new word for open", page.replace("Presentación de solicitudes", "Abierta"), "unknown state")):
            with self.subTest(name):
                self.serve_site()
                self.answer(ALL, changed)
                self.assert_listing_fails(reason)

    def test_an_advert_without_dates_is_reported(self):
        self.answer(ADVERT, self.changed(self.saved("advert.html"), "Plazo de presentación", "Periodo"))
        with self.assertRaisesRegex(RuntimeError, "no days for applications"):
            self.reader.fetch_detail(self.a_post())


if __name__ == "__main__":
    unittest.main()
